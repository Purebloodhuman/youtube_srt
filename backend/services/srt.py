import html
import re
from typing import Any, Dict, List, Optional, Tuple

from .chinese import (
    clean_chinese_cue_text,
    get_chinese_word_boundaries,
    has_whisper_pause_artifact,
    strip_whisper_artifacts,
)


def format_timestamp(seconds: float) -> str:
    """Format seconds as SRT timestamp HH:MM:SS,mmm with safe millisecond rounding."""
    safe = max(0.0, float(seconds))
    total_ms = int(round(safe * 1000))
    ms = total_ms % 1000
    total_s = total_ms // 1000
    s = total_s % 60
    total_m = total_s // 60
    m = total_m % 60
    h = total_m // 60
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def parse_timestamp(tc: str) -> float:
    """Parse VTT or SRT timestamp (HH:MM:SS.mmm or MM:SS.mmm or HH:MM:SS,mmm) to seconds."""
    cleaned = tc.strip().replace(",", ".")
    parts = cleaned.split(":")
    if len(parts) == 3:
        h, m, s = parts
        return int(h) * 3600 + int(m) * 60 + float(s)
    if len(parts) == 2:
        m, s = parts
        return int(m) * 60 + float(s)
    return float(cleaned)


def make_cue(index: int, start: float, end: float, text: str) -> Dict[str, Any]:
    s = max(0.0, float(start))
    e = max(s + 0.05, float(end))
    return {
        "index": index,
        "start": round(s, 3),
        "end": round(e, 3),
        "start_tc": format_timestamp(s),
        "end_tc": format_timestamp(e),
        "text": text.strip(),
    }


def cues_to_srt(cues: List[Dict[str, Any]]) -> str:
    blocks = []
    for idx, cue in enumerate(cues, start=1):
        start_tc = cue.get("start_tc") or format_timestamp(cue.get("start", 0.0))
        end_tc = cue.get("end_tc") or format_timestamp(cue.get("end", 0.0))
        text = str(cue.get("text", "")).strip()
        if not text:
            continue
        blocks.append(f"{idx}\n{start_tc} --> {end_tc}\n{text}")
    return "\n\n".join(blocks) + ("\n" if blocks else "")


_STRONG_END_PUNCT = ("。", "！", "？", "!", "?", "…")
_CLAUSE_PUNCT = ("，", "、", "；", "：", ",", ";", ":")
_ALL_SPLIT_PUNCT = _STRONG_END_PUNCT + _CLAUSE_PUNCT

_STANDALONE_ZH_SINGLE = {"哇", "不", "好", "嗯", "快", "啊", "哦", "哎", "哼", "嘿", "喂", "咦", "哈"}
_DANGLING_ZH_MODIFIERS = {"还", "的", "在", "都", "就", "很", "也", "不", "被", "把", "跟", "对", "向", "给", "和", "或", "而"}
_OUTRO_HALLUCINATIONS = {"感谢观看", "谢谢观看", "感谢收看", "谢谢收看", "请订阅", "感谢您的观看"}


def _is_cjk_script_lang(lang: str) -> bool:
    low = (lang or "").lower()
    return low in {"zh", "yue", "cmn", "ja", "ko"} or low.startswith(("zh-", "zh_"))


def _finalize_cue_text(raw: str, is_chinese: bool, chinese_script: str) -> str:
    if is_chinese:
        return clean_chinese_cue_text(raw, chinese_script)
    return re.sub(r"\s+", " ", raw.replace("\ufffd", "")).strip()


def _strip_punct_len(text: str) -> int:
    return len(re.sub(r"[\s，,。\.！!？?、；;：:…]+", "", text))


def _is_trailing_orphan_after_punct(buf_tokens: List[Tuple[str, float, float]], is_cjk: bool) -> Optional[int]:
    """
    If buf_tokens contains an internal punctuation boundary followed by a tiny 1-2 char fragment
    (e.g. '很久很久以前，' + '海' right before a pause), return the split index after that punctuation.
    """
    if len(buf_tokens) < 2:
        return None
    last_punct_idx = -1
    for i in range(len(buf_tokens) - 1):
        t = buf_tokens[i][0].strip()
        if t and t.endswith(_ALL_SPLIT_PUNCT):
            last_punct_idx = i
    if last_punct_idx == -1:
        return None
    tail_text = "".join(tok[0] for tok in buf_tokens[last_punct_idx + 1 :]).strip()
    tail_core = _strip_punct_len(tail_text)
    max_tail = 2 if is_cjk else 6
    if 0 < tail_core <= max_tail and not tail_text.endswith(_STRONG_END_PUNCT):
        return last_punct_idx + 1
    return None


def _find_internal_clause_split_index(
    buf_tokens: List[Tuple[str, float, float, int]],
    is_cjk: bool,
) -> Optional[int]:
    """
    When hitting the duration/length cap, prefer splitting at the latest earlier comma/clause
    boundary if the left side is a complete readable clause (>= 4 CJK chars / >= 12 Latin chars).
    """
    min_left = 4 if is_cjk else 12
    for idx in range(len(buf_tokens) - 1, 0, -1):
        t = buf_tokens[idx - 1][0].strip()
        if t and t.endswith(_ALL_SPLIT_PUNCT):
            left_text = "".join(tok[0] for tok in buf_tokens[:idx]).strip()
            if _strip_punct_len(left_text) >= min_left:
                return idx
    return None


def _find_jieba_split_index(
    buf_tokens: List[Tuple[str, float, float, int]],
    word_boundaries: set[int],
) -> Optional[int]:
    """
    Ensure forced cue splits land on a clean jieba Chinese word boundary and avoid
    leaving a dangling modifier/adverb (e.g. '还', '的', '把') stranded at the end of a cue.
    """
    if len(buf_tokens) < 2:
        return None

    last_text = buf_tokens[-1][0].strip()
    ends_dangling_modifier = last_text in _DANGLING_ZH_MODIFIERS

    # Already on a clean word boundary and not a dangling modifier -> safe to flush as-is
    if buf_tokens[-1][3] in word_boundaries and not ends_dangling_modifier:
        return None

    # Walk backwards to the latest clean jieba word boundary that isn't a dangling modifier
    for idx in range(len(buf_tokens) - 1, 0, -1):
        if buf_tokens[idx - 1][3] in word_boundaries:
            prev_text = buf_tokens[idx - 1][0].strip()
            if prev_text not in _DANGLING_ZH_MODIFIERS or idx <= 2:
                return idx

    return None


def split_segment_to_cues(
    segment: Any,
    language: str,
    is_chinese: bool,
    chinese_script: str,
    start_index: int = 1,
    word_aware_cjk_split: bool = True,
) -> List[Dict[str, Any]]:
    """
    Split a Whisper segment into readable, sentence-synced subtitle cues (typically 1-5s)
    using word-level timestamps, natural pauses, punctuation, DTW orphan re-attachment,
    and optional jieba word-aware CJK boundary alignment.
    """
    is_cjk = is_chinese or _is_cjk_script_lang(language)
    max_chars = 22 if is_cjk else 46
    soft_chars = 11 if is_cjk else 26
    min_strong_chars = 2 if is_cjk else 8
    pause_gap_s = 0.42 if is_cjk else 0.55
    max_cue_dur_s = 5.5

    words = getattr(segment, "words", None) or []
    results: List[Dict[str, Any]] = []

    if words:
        # Optional full-segment jieba word boundary lookahead (strictly opt-in)
        word_boundaries: Optional[set[int]] = None
        if word_aware_cjk_split and is_chinese:
            full_text_parts: List[str] = []
            for w in words:
                raw_part = str(getattr(w, "word", "") or "")
                if has_whisper_pause_artifact(raw_part):
                    raw_part = strip_whisper_artifacts(raw_part, "")
                if raw_part.strip():
                    full_text_parts.append(raw_part)
            full_seg_text = "".join(full_text_parts)
            if full_seg_text:
                word_boundaries = get_chinese_word_boundaries(full_seg_text)

        buf_tokens: List[Tuple[str, float, float, int]] = []
        prev_word_end: Optional[float] = None
        char_cursor = 0

        def emit_tokens(tokens: List[Tuple[str, float, float, int]]) -> None:
            if not tokens:
                return
            raw_text = "".join(t[0] for t in tokens)
            final_text = _finalize_cue_text(raw_text, is_chinese, chinese_script)
            if final_text:
                results.append(make_cue(start_index + len(results), tokens[0][1], tokens[-1][2], final_text))

        def flush_all() -> None:
            nonlocal buf_tokens
            if buf_tokens:
                emit_tokens(buf_tokens)
                buf_tokens = []

        for w in words:
            raw_w = str(getattr(w, "word", "") or "")
            w_start = float(getattr(w, "start", getattr(segment, "start", 0.0)))
            w_end = float(getattr(w, "end", w_start + 0.1))

            # Handle natural speech pause before this word
            if buf_tokens and prev_word_end is not None and (w_start - prev_word_end) >= pause_gap_s:
                gap = w_start - prev_word_end
                cur_text = "".join(t[0] for t in buf_tokens).strip()
                core_len = _strip_punct_len(cur_text)
                ends_strong = cur_text.endswith(_STRONG_END_PUNCT)

                # Case 1: Leading 1-2 char DTW early-anchor orphan (e.g. '很' placed 6s before '久很久以前')
                is_leading_orphan = (
                    is_cjk
                    and core_len <= 2
                    and not ends_strong
                    and cur_text not in _STANDALONE_ZH_SINGLE
                )
                if is_leading_orphan:
                    anchored_start = max(0.0, w_start - 0.12)
                    buf_tokens = [(t[0], anchored_start, w_start, t[3]) for t in buf_tokens]
                else:
                    # Case 2: Trailing 1-2 char fragment after internal punctuation (e.g. '很久很久以前，海' | '边有一座山')
                    split_at = _is_trailing_orphan_after_punct(
                        [(t[0], t[1], t[2]) for t in buf_tokens], is_cjk
                    )
                    if split_at is not None:
                        emit_tokens(buf_tokens[:split_at])
                        tail = buf_tokens[split_at:]
                        anchored_start = max(0.0, w_start - 0.12)
                        buf_tokens = [(t[0], anchored_start, w_start, t[3]) for t in tail]
                    elif word_boundaries is not None and buf_tokens[-1][3] not in word_boundaries:
                        # Opt-in jieba guard: avoid splitting inside a Chinese word on a short pause
                        jieba_idx = _find_jieba_split_index(buf_tokens, word_boundaries)
                        if jieba_idx is not None and (core_len >= 6 or gap >= 0.85):
                            emit_tokens(buf_tokens[:jieba_idx])
                            tail = buf_tokens[jieba_idx:]
                            anchored_start = max(0.0, w_start - 0.12)
                            buf_tokens = [(t[0], anchored_start, w_start, t[3]) for t in tail]
                        elif gap >= 0.85:
                            flush_all()
                        # else: brief pause inside a single Chinese word -> keep attached
                    else:
                        flush_all()

            # Detect Whisper Chinese pause artifacts (stray full-width alnum or U+FFFD)
            if is_chinese and has_whisper_pause_artifact(raw_w):
                cleaned_part = strip_whisper_artifacts(raw_w, "").strip()
                if cleaned_part:
                    char_cursor += len(cleaned_part)
                    buf_tokens.append((cleaned_part, w_start, w_end, char_cursor))
                if buf_tokens:
                    flush_all()
                prev_word_end = w_end
                continue

            if not raw_w.strip():
                prev_word_end = w_end
                continue

            char_cursor += len(raw_w)
            buf_tokens.append((raw_w, w_start, w_end, char_cursor))
            prev_word_end = w_end

            cur_text = "".join(t[0] for t in buf_tokens).strip()
            char_len = len(cur_text)
            cue_dur = buf_tokens[-1][2] - buf_tokens[0][1]

            ends_strong = cur_text.endswith(_STRONG_END_PUNCT) or (
                not is_cjk and cur_text.endswith(".") and not cur_text.endswith("...")
            )
            ends_clause = cur_text.endswith(_CLAUSE_PUNCT)

            if ends_strong and _strip_punct_len(cur_text) >= min_strong_chars:
                flush_all()
            elif ends_clause and (char_len >= soft_chars or cue_dur >= 2.8):
                flush_all()
            elif char_len >= max_chars or cue_dur >= max_cue_dur_s:
                # 1. Prefer splitting cleanly at an earlier internal comma/clause boundary
                clause_idx = _find_internal_clause_split_index(buf_tokens, is_cjk)
                if clause_idx is not None:
                    emit_tokens(buf_tokens[:clause_idx])
                    buf_tokens = buf_tokens[clause_idx:]
                elif word_boundaries is not None:
                    # 2. Keep Chinese words intact and avoid dangling modifiers using jieba
                    jieba_idx = _find_jieba_split_index(buf_tokens, word_boundaries)
                    if jieba_idx is not None:
                        emit_tokens(buf_tokens[:jieba_idx])
                        buf_tokens = buf_tokens[jieba_idx:]
                    else:
                        flush_all()
                else:
                    flush_all()

        flush_all()
        if results:
            return results

    # Fallback when word timestamps are unavailable
    seg_start = float(getattr(segment, "start", 0.0))
    seg_end = float(getattr(segment, "end", seg_start + 1.0))
    raw_seg = str(getattr(segment, "text", "") or "").strip()
    if not raw_seg:
        return []

    if is_chinese:
        raw_parts = re.split(r"(?<=[。！？!?])|[０-９Ａ-Ｚａ-ｚ\ufffd]+", raw_seg)
    else:
        raw_parts = re.split(r"(?<=[.!?])\s+", raw_seg)

    pieces = [_finalize_cue_text(p, is_chinese, chinese_script) for p in raw_parts]
    pieces = [p for p in pieces if p]
    if not pieces:
        return []

    merged: List[str] = []
    for piece in pieces:
        if merged and len(merged[-1]) + len(piece) <= max_chars and len(merged[-1]) < soft_chars:
            joiner = "" if is_cjk else " "
            merged[-1] = f"{merged[-1]}{joiner}{piece}"
        else:
            merged.append(piece)

    total_chars = sum(len(p) for p in merged) or 1
    total_dur = max(0.2, seg_end - seg_start)
    cursor = seg_start

    for idx, piece in enumerate(merged):
        frac = len(piece) / total_chars
        part_end = seg_end if idx == len(merged) - 1 else cursor + total_dur * frac
        results.append(make_cue(start_index + len(results), cursor, part_end, piece))
        cursor = part_end

    return results


def postprocess_cues(cues: List[Dict[str, Any]], is_chinese: bool) -> List[Dict[str, Any]]:
    """
    Final cue hygiene across Whisper segment boundaries:
    1. Drop impossible sub-250ms hallucinations (e.g. 10+ chars crammed into 50ms at video outro).
    2. Re-attach cross-segment 1-char leading orphans (e.g. '孙' + '悟空又上天了。') and
       tiny contiguous word-ending suffixes (e.g. '孙悟' + '空？', '会' + '的。').
    3. Re-index and enforce clean monotonic timestamps.
    """
    if not cues:
        return []

    # Step 1: Filter impossible micro-duration hallucinations
    filtered: List[Dict[str, Any]] = []
    last_end = cues[-1]["end"]
    for cue in cues:
        text = cue["text"].strip()
        if not text:
            continue
        dur = max(0.001, cue["end"] - cue["start"])
        core = _strip_punct_len(text)

        # Impossible speaking speed over a tiny sliver (< 0.22s with >= 4 chars)
        if dur < 0.22 and core >= 4:
            continue
        # Common trailing Whisper outro hallucination in the final 1s lasting < 0.35s
        stripped_core = re.sub(r"[。！？!?，,\s]+", "", text)
        if stripped_core in _OUTRO_HALLUCINATIONS and (last_end - cue["start"]) < 1.2 and dur < 0.35:
            continue
        filtered.append(dict(cue))

    if not is_chinese or len(filtered) < 2:
        return _reindex_cues(filtered)

    # Step 2a: Merge 1-char leading orphans forward into the next cue (cross-segment DTW quirk)
    forward_merged: List[Dict[str, Any]] = []
    i = 0
    while i < len(filtered):
        cur = filtered[i]
        text = cur["text"].strip()
        core = _strip_punct_len(text)
        ends_strong = text.endswith(_STRONG_END_PUNCT)

        if (
            i + 1 < len(filtered)
            and core == 1
            and not ends_strong
            and text not in _STANDALONE_ZH_SINGLE
        ):
            nxt = filtered[i + 1]
            nxt_text = nxt["text"].strip()
            if len(nxt_text) <= 24:
                gap = nxt["start"] - cur["end"]
                # If Whisper placed this 1 char way too early before a silence gap, snap to nxt.start
                new_start = max(0.0, nxt["start"] - 0.12) if gap > 0.45 else cur["start"]
                merged_text = text + nxt_text
                nxt = make_cue(0, new_start, nxt["end"], merged_text)
                filtered[i + 1] = nxt
                i += 1
                continue

        forward_merged.append(cur)
        i += 1

    # Step 2b: Merge tiny contiguous word-tail suffixes backward (e.g. '孙悟' + '空？', '会' + '的。', '都不' + '老。')
    final_cues: List[Dict[str, Any]] = []
    for cur in forward_merged:
        text = cur["text"].strip()
        core = _strip_punct_len(text)
        if final_cues and core == 1 and text.endswith(_STRONG_END_PUNCT) and text[0] not in _STANDALONE_ZH_SINGLE:
            prev = final_cues[-1]
            prev_text = prev["text"].strip()
            gap = cur["start"] - prev["end"]
            if not prev_text.endswith(_STRONG_END_PUNCT) and gap <= 0.65 and len(prev_text) <= 22:
                final_cues[-1] = make_cue(0, prev["start"], cur["end"], prev_text + text)
                continue
        final_cues.append(cur)

    return _reindex_cues(final_cues)


def _reindex_cues(cues: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for cue in cues:
        start = float(cue["start"])
        end = float(cue["end"])
        if out and start < out[-1]["end"]:
            start = out[-1]["end"]
        if end <= start:
            end = round(start + 0.25, 3)
        out.append(make_cue(len(out) + 1, start, end, cue["text"]))
    return out


_TAG_RE = re.compile(r"<[^>]+>")
_TIMECODE_LINE_RE = re.compile(
    r"(?P<start>(?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3})\s*-->\s*(?P<end>(?:\d{1,2}:)?\d{2}:\d{2}[.,]\d{3})"
)


def parse_vtt_or_srt(content: str) -> List[Dict[str, Any]]:
    """Parse WebVTT or SRT text into clean, deduplicated cue dicts."""
    normalized = content.replace("\r\n", "\n").replace("\r", "\n")
    raw_blocks = re.split(r"\n\s*\n", normalized)

    parsed: List[Dict[str, Any]] = []
    for block in raw_blocks:
        lines = [line.strip() for line in block.split("\n") if line.strip()]
        if not lines:
            continue
        if lines[0].startswith(("WEBVTT", "NOTE", "STYLE", "REGION", "Kind:", "Language:")):
            continue

        tc_idx = -1
        match = None
        for i, line in enumerate(lines):
            m = _TIMECODE_LINE_RE.search(line)
            if m:
                tc_idx = i
                match = m
                break
        if match is None or tc_idx == -1:
            continue

        start = parse_timestamp(match.group("start"))
        end = parse_timestamp(match.group("end"))
        text_lines = lines[tc_idx + 1 :]
        if not text_lines:
            continue

        cleaned_lines = []
        for tl in text_lines:
            no_tags = _TAG_RE.sub("", tl)
            unescaped = html.unescape(no_tags).strip()
            if unescaped and (not cleaned_lines or cleaned_lines[-1] != unescaped):
                cleaned_lines.append(unescaped)

        text = "\n".join(cleaned_lines).strip()
        if not text:
            continue

        if parsed:
            prev_text = parsed[-1]["text"]
            prev_lines = prev_text.split("\n")
            cur_lines = text.split("\n")
            if cur_lines and cur_lines[0] == prev_lines[-1]:
                cur_lines = cur_lines[1:]
                text = "\n".join(cur_lines).strip()
                if not text:
                    if end > parsed[-1]["end"]:
                        parsed[-1]["end"] = round(end, 3)
                        parsed[-1]["end_tc"] = format_timestamp(end)
                    continue
            elif text == prev_text:
                if end > parsed[-1]["end"]:
                    parsed[-1]["end"] = round(end, 3)
                    parsed[-1]["end_tc"] = format_timestamp(end)
                continue

        parsed.append(make_cue(len(parsed) + 1, start, end, text))

    for idx, cue in enumerate(parsed, start=1):
        cue["index"] = idx
    return parsed


def sanitize_filename(name: str, fallback: str = "subtitles") -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name).strip(" .")
    return cleaned[:120] if cleaned else fallback
