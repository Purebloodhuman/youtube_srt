import gc
import threading
import wave
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

import numpy as np

from ..config import MODEL_PRESETS
from .chinese import get_chinese_initial_prompt, is_chinese_lang
from .gpu_env import configure_cuda_dlls
from .srt import cues_to_srt, format_timestamp, postprocess_cues, split_segment_to_cues


def _load_wav_float32(wav_path: Path) -> np.ndarray:
    """Read a 16 kHz mono 16-bit PCM WAV directly into a float32 numpy array (avoids PyAV 19 incompatibilities)."""
    with wave.open(str(wav_path), "rb") as wf:
        channels = wf.getnchannels()
        sampwidth = wf.getsampwidth()
        frames = wf.readframes(wf.getnframes())

    if sampwidth != 2:
        raise ValueError(f"Expected 16-bit PCM WAV (sampwidth=2), got sampwidth={sampwidth}")

    pcm = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
    if channels > 1:
        pcm = pcm.reshape(-1, channels).mean(axis=1)
    return np.ascontiguousarray(pcm, dtype=np.float32)


class TranscriberEngine:
    """Manages faster-whisper model lifecycle safely within 6 GB VRAM."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._model = None
        self._loaded_model_name: Optional[str] = None
        self._device: str = "cpu"
        self._compute_type: str = "int8"

    @property
    def loaded_model_name(self) -> Optional[str]:
        return self._loaded_model_name

    def _unload_current(self) -> None:
        if self._model is not None:
            del self._model
            self._model = None
            self._loaded_model_name = None
            gc.collect()

    def ensure_model(
        self,
        model_name: str,
        progress_cb: Optional[Callable[[str], None]] = None,
    ):
        configure_cuda_dlls()
        import ctranslate2
        from faster_whisper import WhisperModel

        preset = MODEL_PRESETS.get(model_name, MODEL_PRESETS["large-v3-turbo"])
        use_cuda = ctranslate2.get_cuda_device_count() > 0
        target_device = "cuda" if use_cuda else "cpu"
        target_compute = preset["cuda_compute"] if use_cuda else preset["cpu_compute"]

        with self._lock:
            if (
                self._model is not None
                and self._loaded_model_name == model_name
                and self._device == target_device
                and self._compute_type == target_compute
            ):
                return self._model, self._device, self._compute_type

            if self._model is not None:
                if progress_cb:
                    progress_cb(f"Unloading previous model ({self._loaded_model_name}) to free VRAM...")
                self._unload_current()

            if progress_cb:
                dev_label = f"GPU ({target_compute})" if target_device == "cuda" else "CPU (int8)"
                progress_cb(f"Loading Whisper '{model_name}' on {dev_label} (first download may take a minute)...")

            try:
                self._model = WhisperModel(
                    model_name,
                    device=target_device,
                    compute_type=target_compute,
                )
                self._loaded_model_name = model_name
                self._device = target_device
                self._compute_type = target_compute
            except Exception as cuda_err:
                if target_device == "cuda":
                    # Safe fallback to CPU if CUDA fails unexpectedly
                    self._unload_current()
                    if progress_cb:
                        progress_cb(f"CUDA init failed ({cuda_err}); falling back to CPU (int8)...")
                    self._model = WhisperModel(
                        model_name,
                        device="cpu",
                        compute_type=preset["cpu_compute"],
                    )
                    self._loaded_model_name = model_name
                    self._device = "cpu"
                    self._compute_type = preset["cpu_compute"]
                else:
                    raise

            return self._model, self._device, self._compute_type

    def _quick_detect_language(self, model, audio_np: np.ndarray) -> Optional[tuple[str, float]]:
        try:
            if audio_np is None or len(audio_np) == 0:
                return None
            # Analyze up to first 30 seconds for fast language detection
            sample = audio_np[: 30 * 16000]
            if hasattr(model, "detect_language"):
                lang, prob, _ = model.detect_language(sample)
                return str(lang), float(prob)
        except Exception:
            return None
        return None

    def transcribe(
        self,
        wav_path: Path,
        model_name: str = "large-v3-turbo",
        language: str = "auto",
        chinese_script: str = "simplified",
        vad_filter: bool = True,
        duration: Optional[float] = None,
        stage_cb: Optional[Callable[[str, int, str], None]] = None,
        language_cb: Optional[Callable[[str, float], None]] = None,
        cancel_event: Optional[threading.Event] = None,
    ) -> Dict[str, Any]:
        if cancel_event and cancel_event.is_set():
            raise InterruptedError("Cancelled by user")

        def model_status(msg: str) -> None:
            if stage_cb:
                stage_cb("loading_model", 35, msg)

        model, device, compute_type = self.ensure_model(model_name, progress_cb=model_status)

        if cancel_event and cancel_event.is_set():
            raise InterruptedError("Cancelled by user")

        audio_np = _load_wav_float32(wav_path)
        computed_duration = len(audio_np) / 16000.0 if len(audio_np) > 0 else (duration or 0.0)

        lang_arg: Optional[str] = None if language == "auto" else language
        initial_prompt: Optional[str] = None

        if lang_arg is None:
            if stage_cb:
                stage_cb("detecting_language", 42, "Detecting spoken audio language...")
            detected = self._quick_detect_language(model, audio_np)
            if detected:
                det_lang, det_prob = detected
                if language_cb:
                    language_cb(det_lang, det_prob)
                if is_chinese_lang(det_lang) and det_prob >= 0.45:
                    lang_arg = "zh"
                    initial_prompt = get_chinese_initial_prompt(chinese_script)
        else:
            if is_chinese_lang(lang_arg):
                initial_prompt = get_chinese_initial_prompt(chinese_script)

        if stage_cb:
            dev_tag = "GPU CUDA" if device == "cuda" else "CPU"
            stage_cb("transcribing", 45, f"Transcribing audio on {dev_tag} ({model_name})...")

        transcribe_kwargs: Dict[str, Any] = {
            "language": lang_arg,
            "task": "transcribe",
            "beam_size": 5,
            "vad_filter": vad_filter,
            "word_timestamps": True,
            "condition_on_previous_text": True,
        }
        if vad_filter:
            transcribe_kwargs["vad_parameters"] = {
                "min_silence_duration_ms": 280,
                "speech_pad_ms": 200,
                "max_speech_duration_s": 8.0,
            }
        if initial_prompt:
            transcribe_kwargs["initial_prompt"] = initial_prompt

        segments_iter, info = model.transcribe(audio_np, **transcribe_kwargs)

        detected_lang = getattr(info, "language", None) or lang_arg or "unknown"
        lang_prob = float(getattr(info, "language_probability", 1.0) or 0.0)
        total_duration = float(getattr(info, "duration", 0.0) or computed_duration or duration or 0.0)

        if language_cb:
            language_cb(detected_lang, lang_prob)

        is_zh = is_chinese_lang(detected_lang)

        cues: List[Dict[str, Any]] = []
        for seg in segments_iter:
            if cancel_event and cancel_event.is_set():
                raise InterruptedError("Transcription cancelled by user")

            seg_cues = split_segment_to_cues(
                segment=seg,
                language=detected_lang,
                is_chinese=is_zh,
                chinese_script=chinese_script,
                start_index=len(cues) + 1,
                word_aware_cjk_split=True,
            )

            for cue in seg_cues:
                # Guarantee non-overlapping monotonic timestamps
                if cues and cue["start"] < cues[-1]["end"]:
                    cue["start"] = cues[-1]["end"]
                    if cue["end"] <= cue["start"]:
                        cue["end"] = round(cue["start"] + 0.25, 3)
                    cue["start_tc"] = format_timestamp(cue["start"])
                    cue["end_tc"] = format_timestamp(cue["end"])
                cue["index"] = len(cues) + 1
                cues.append(cue)

            if stage_cb:
                if total_duration > 0:
                    ratio = min(1.0, max(0.0, seg.end / total_duration))
                    overall_pct = 45 + int(ratio * 52)  # 45% -> 97%
                else:
                    overall_pct = min(96, 45 + len(cues))
                stage_cb(
                    "transcribing",
                    overall_pct,
                    f"Transcribing ({len(cues)} cues • {int(seg.end)}s"
                    + (f" / {int(total_duration)}s)" if total_duration > 0 else ")"),
                )

        if stage_cb:
            stage_cb("finalizing", 99, "Refining cue boundaries & formatting SRT...")

        cues = postprocess_cues(cues, is_chinese=is_zh)

        return {
            "detected_language": detected_lang,
            "language_probability": round(lang_prob, 4),
            "duration": round(total_duration, 2) if total_duration else None,
            "device": device,
            "compute_type": compute_type,
            "model": model_name,
            "chinese_script": chinese_script,
            "cues": cues,
            "srt": cues_to_srt(cues),
        }


transcriber_engine = TranscriberEngine()
