import re
import threading
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

import yt_dlp

from .chinese import convert_chinese_text, is_chinese_lang, is_likely_pinyin_text
from .srt import cues_to_srt, parse_vtt_or_srt, sanitize_filename

_CJK_CHAR_RE = re.compile(r"[\u4e00-\u9fff]")


class YouTubeError(RuntimeError):
    pass


def _base_ydl_opts(timeout: int = 25) -> Dict[str, Any]:
    return {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "socket_timeout": timeout,
        "js_runtimes": {"node": {"path": None}, "deno": {"path": None}},
        "remote_components": ["ejs:github"],
    }


def _pick_best_ext(formats: List[Dict[str, Any]]) -> str:
    exts = [f.get("ext", "") for f in formats if isinstance(f, dict)]
    for pref in ("vtt", "srt", "ttml"):
        if pref in exts:
            return pref
    return exts[0] if exts else "vtt"


def _extract_caption_tracks(info: Dict[str, Any]) -> List[Dict[str, Any]]:
    tracks: List[Dict[str, Any]] = []
    seen = set()

    for is_auto, key in ((False, "subtitles"), (True, "automatic_captions")):
        raw_map = info.get(key) or {}
        if not isinstance(raw_map, dict):
            continue
        for lang, fmts in raw_map.items():
            if lang == "live_chat":
                continue
            dedup_key = (lang, is_auto)
            if dedup_key in seen:
                continue
            seen.add(dedup_key)

            name = lang
            if isinstance(fmts, list) and fmts:
                first_name = next((f.get("name") for f in fmts if isinstance(f, dict) and f.get("name")), None)
                if first_name:
                    name = first_name

            low_name = f"{lang} {name}".lower()
            is_zh = is_chinese_lang(lang)
            likely_pinyin = is_zh and any(tok in low_name for tok in ("pinyin", "romanized", "latn"))

            tracks.append(
                {
                    "lang": lang,
                    "name": name,
                    "is_auto": is_auto,
                    "ext": _pick_best_ext(fmts if isinstance(fmts, list) else []),
                    "is_chinese": is_zh,
                    "likely_pinyin": likely_pinyin,
                }
            )

    # Sort: manual first, Chinese first, then English, then alphabetical
    def sort_key(t: Dict[str, Any]):
        lang_low = t["lang"].lower()
        prio = 2
        if t["is_chinese"]:
            prio = 0
        elif lang_low.startswith("en"):
            prio = 1
        return (1 if t["is_auto"] else 0, prio, lang_low)

    tracks.sort(key=sort_key)
    return tracks


def get_youtube_info(url: str) -> Dict[str, Any]:
    ydl_opts = {
        **_base_ydl_opts(timeout=20),
        "skip_download": True,
    }
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as exc:
        raise YouTubeError(f"Could not inspect YouTube URL: {exc}") from exc

    if not info:
        raise YouTubeError("No video metadata returned for this URL.")

    tracks = _extract_caption_tracks(info)
    zh_tracks = [t for t in tracks if t["is_chinese"]]
    zh_manual = [t for t in zh_tracks if not t["is_auto"]]
    has_zh = len(zh_tracks) > 0

    warning = None
    title = info.get("title") or "YouTube Video"
    title_has_cjk = bool(_CJK_CHAR_RE.search(title))

    if zh_tracks and all(t["likely_pinyin"] for t in zh_tracks):
        warning = "YouTube only lists Pinyin/romanized Chinese captions. Use GPU Audio Transcription for real Simplified/Traditional Hanzi."
    elif not zh_manual and zh_tracks:
        warning = "Only YouTube auto-generated Chinese captions are listed (often Pinyin-only or unpunctuated). GPU Audio Transcription is recommended."
    elif not zh_tracks and title_has_cjk:
        warning = "No Chinese captions found on YouTube. GPU Audio Transcription will generate Hanzi directly from the audio."

    return {
        "id": str(info.get("id") or ""),
        "title": title,
        "uploader": info.get("uploader") or info.get("channel"),
        "duration": info.get("duration"),
        "thumbnail": info.get("thumbnail"),
        "webpage_url": info.get("webpage_url") or url,
        "captions": tracks[:40],
        "has_chinese_captions": has_zh,
        "chinese_caption_warning": warning,
    }


def download_youtube_audio(
    url: str,
    dest_dir: Path,
    progress_cb: Optional[Callable[[int, str], None]] = None,
    cancel_event: Optional[threading.Event] = None,
) -> Tuple[Path, Dict[str, Any]]:
    dest_dir.mkdir(parents=True, exist_ok=True)
    out_template = str(dest_dir / "source.%(ext)s")

    def hook(d: Dict[str, Any]):
        if cancel_event and cancel_event.is_set():
            raise InterruptedError("Download cancelled by user")
        status = d.get("status")
        if status == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            downloaded = d.get("downloaded_bytes") or 0
            pct = int(min(100, (downloaded / total) * 100)) if total else 0
            speed = d.get("_speed_str", "").strip()
            msg = f"Downloading audio ({pct}%)" + (f" • {speed}" if speed else "")
            if progress_cb:
                progress_cb(pct, msg)
        elif status == "finished":
            if progress_cb:
                progress_cb(100, "Audio download finished")

    attempts = [
        {
            **_base_ydl_opts(timeout=30),
            "format": "bestaudio/best",
            "outtmpl": out_template,
            "progress_hooks": [hook],
            "retries": 3,
            "fragment_retries": 3,
        },
        {
            **_base_ydl_opts(timeout=30),
            "format": "bestaudio[ext=m4a]/bestaudio/best",
            "outtmpl": out_template,
            "progress_hooks": [hook],
            "retries": 3,
            "fragment_retries": 3,
            "extractor_args": {"youtube": {"player_client": ["android_vr", "web"]}},
        },
    ]

    info = None
    downloaded_path = None
    last_exc: Optional[Exception] = None

    for idx, ydl_opts in enumerate(attempts):
        if cancel_event and cancel_event.is_set():
            raise InterruptedError("Download cancelled by user")
        try:
            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                info = ydl.extract_info(url, download=True)
                downloaded_path = Path(ydl.prepare_filename(info))
            break
        except InterruptedError:
            raise
        except Exception as exc:
            last_exc = exc
            if idx == 0 and "403" in str(exc):
                if progress_cb:
                    progress_cb(5, "Retrying YouTube audio stream with fallback client...")
                continue
            raise YouTubeError(f"Failed to download YouTube audio: {exc}") from exc

    if info is None or downloaded_path is None:
        raise YouTubeError(f"Failed to download YouTube audio: {last_exc}")

    if not downloaded_path.exists():
        matches = [p for p in dest_dir.glob("source.*") if p.is_file() and not p.name.endswith(".part")]
        if not matches:
            raise YouTubeError("Downloaded audio file could not be found on disk.")
        downloaded_path = matches[0]

    meta = {
        "id": str(info.get("id") or ""),
        "title": info.get("title") or "YouTube Video",
        "duration": info.get("duration"),
        "uploader": info.get("uploader") or info.get("channel"),
    }
    return downloaded_path, meta


def _choose_caption_track(
    tracks: List[Dict[str, Any]],
    caption_lang: Optional[str],
    preferred_language: str,
    video_language: Optional[str],
) -> Optional[Dict[str, Any]]:
    if not tracks:
        return None

    if caption_lang:
        for t in tracks:
            if t["lang"].lower() == caption_lang.lower():
                return t

    if preferred_language and preferred_language != "auto":
        pref = preferred_language.lower()
        exact = [t for t in tracks if t["lang"].lower() == pref or t["lang"].lower().startswith(f"{pref}-")]
        if exact:
            # Prefer non-pinyin Chinese track if possible
            non_pinyin = [t for t in exact if not t["likely_pinyin"]]
            return non_pinyin[0] if non_pinyin else exact[0]

    if video_language:
        vlang = video_language.lower()
        exact = [t for t in tracks if t["lang"].lower() == vlang or t["lang"].lower().startswith(f"{vlang}-")]
        if exact:
            non_pinyin = [t for t in exact if not t["likely_pinyin"]]
            return non_pinyin[0] if non_pinyin else exact[0]

    # Prefer manual non-pinyin track, then first track
    non_pinyin = [t for t in tracks if not t["likely_pinyin"]]
    return non_pinyin[0] if non_pinyin else tracks[0]


def fetch_youtube_captions(
    url: str,
    dest_dir: Path,
    caption_lang: Optional[str],
    preferred_language: str,
    chinese_script: str,
    cancel_event: Optional[threading.Event] = None,
) -> Dict[str, Any]:
    dest_dir.mkdir(parents=True, exist_ok=True)
    if cancel_event and cancel_event.is_set():
        raise InterruptedError("Cancelled by user")

    inspect_opts = {
        **_base_ydl_opts(timeout=20),
        "skip_download": True,
    }
    try:
        with yt_dlp.YoutubeDL(inspect_opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except Exception as exc:
        raise YouTubeError(f"Could not inspect captions: {exc}") from exc

    tracks = _extract_caption_tracks(info or {})
    chosen = _choose_caption_track(
        tracks=tracks,
        caption_lang=caption_lang,
        preferred_language=preferred_language,
        video_language=(info or {}).get("language"),
    )
    if not chosen:
        raise YouTubeError("This YouTube video has no captions available. Turn off Fast Mode to transcribe from audio on your GPU.")

    if cancel_event and cancel_event.is_set():
        raise InterruptedError("Cancelled by user")

    dl_opts = {
        **_base_ydl_opts(timeout=20),
        "skip_download": True,
        "writesubtitles": not chosen["is_auto"],
        "writeautomaticsub": chosen["is_auto"],
        "subtitleslangs": [chosen["lang"]],
        "subtitlesformat": "vtt/srt/best",
        "outtmpl": str(dest_dir / "subs.%(ext)s"),
    }
    try:
        with yt_dlp.YoutubeDL(dl_opts) as ydl:
            ydl.download([url])
    except Exception as exc:
        raise YouTubeError(f"Failed to download YouTube captions: {exc}") from exc

    sub_files = [p for p in dest_dir.glob("subs.*") if p.is_file() and p.suffix.lower() in {".vtt", ".srt"}]
    if not sub_files:
        raise YouTubeError(f"Could not retrieve subtitle file for language '{chosen['lang']}'. Try GPU Audio Transcription instead.")

    raw_text = sub_files[0].read_text(encoding="utf-8", errors="replace")
    cues = parse_vtt_or_srt(raw_text)
    if not cues:
        raise YouTubeError("Downloaded YouTube caption track was empty. Try GPU Audio Transcription instead.")

    pinyin_warning = None
    if is_chinese_lang(chosen["lang"]):
        if chosen["likely_pinyin"] or is_likely_pinyin_text([c["text"] for c in cues]):
            pinyin_warning = (
                "Pinyin-only Chinese captions detected! YouTube did not provide Hanzi for this track. "
                "Turn off Fast Mode to generate real Simplified/Traditional Chinese Hanzi from the audio on your GPU."
            )
        elif chinese_script in ("simplified", "traditional"):
            for cue in cues:
                cue["text"] = convert_chinese_text(cue["text"], chinese_script)

    title = (info or {}).get("title") or "YouTube Video"
    return {
        "title": title,
        "filename": f"{sanitize_filename(title)}.srt",
        "detected_language": chosen["lang"],
        "language_probability": 1.0,
        "source_mode": "captions",
        "is_auto_caption": chosen["is_auto"],
        "pinyin_warning": pinyin_warning,
        "cues": cues,
        "srt": cues_to_srt(cues),
    }
