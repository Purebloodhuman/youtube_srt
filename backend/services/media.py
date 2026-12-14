import subprocess
import threading
import time
from pathlib import Path
from typing import Optional


class MediaError(RuntimeError):
    pass


def probe_duration(file_path: Path) -> Optional[float]:
    try:
        out = subprocess.check_output(
            [
                "ffprobe",
                "-v",
                "error",
                "-show_entries",
                "format=duration",
                "-of",
                "default=noprint_wrappers=1:nokey=1",
                str(file_path),
            ],
            stderr=subprocess.DEVNULL,
            timeout=15,
            text=True,
        ).strip()
        if out and out != "N/A":
            return float(out)
    except Exception:
        return None
    return None


def extract_audio_wav(
    input_path: Path,
    output_wav: Path,
    cancel_event: Optional[threading.Event] = None,
) -> Path:
    """Convert any audio/video file to 16 kHz mono 16-bit PCM WAV for Whisper."""
    cmd = [
        "ffmpeg",
        "-y",
        "-i",
        str(input_path),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(output_wav),
    ]
    proc = subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )

    while proc.poll() is None:
        if cancel_event and cancel_event.is_set():
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
            raise InterruptedError("Cancelled during audio extraction")
        time.sleep(0.15)

    stderr_text = proc.stderr.read() if proc.stderr else ""
    if proc.returncode != 0 or not output_wav.exists():
        tail = "\n".join(stderr_text.strip().splitlines()[-4:])
        raise MediaError(f"FFmpeg audio extraction failed: {tail or 'unknown error'}")

    return output_wav
