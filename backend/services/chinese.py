import re
from typing import List, Optional

_CONVERTERS = {}
_JIEBA_READY = False


def get_chinese_word_boundaries(text: str) -> set[int]:
    """Return character offsets that fall on valid jieba Chinese word boundaries."""
    global _JIEBA_READY
    import jieba

    if not _JIEBA_READY:
        jieba.setLogLevel(20)  # suppress verbose init logs
        _JIEBA_READY = True

    boundaries: set[int] = {0}
    pos = 0
    for token in jieba.cut(text, cut_all=False):
        pos += len(token)
        boundaries.add(pos)
    return boundaries

# Minimal prompts using ONLY single-token '。' (avoids Whisper large-v3-turbo's [171, 120, ...] full-width token bug)
SIMPLIFIED_PROMPT = "简体中文。"
TRADITIONAL_PROMPT = "繁體中文。"

_CJK_RE = re.compile(r"[\u4e00-\u9fff\u3400-\u4dbf]")
_PINYIN_TONE_RE = re.compile(r"[āáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜĀÁǍÀĒÉĚÈĪÍǏÌŌÓǑÒŪÚǓÙǕǗǙǛ]")
_LATIN_RE = re.compile(r"[A-Za-zāáǎàēéěèīíǐìōóǒòūúǔùǖǘǚǜĀÁǍÀĒÉĚÈĪÍǏÌŌÓǑÒŪÚǓÙǕǗǙǛ]")

# Standalone full-width alphanumeric artifacts (e.g. ０, Ｖ) emitted by Whisper at CJK pauses
_STRAY_FULLWIDTH_ARTIFACT_RE = re.compile(r"(?<![0-9A-Za-z０-９Ａ-Ｚａ-ｚ])[０-９Ａ-Ｚａ-ｚ]+(?![0-9A-Za-z０-９Ａ-Ｚａ-ｚ])")
_REPLACEMENT_CHAR_RE = re.compile(r"\ufffd+")
_CJK_INTER_SPACE_RE = re.compile(r"(?<=[\u4e00-\u9fff\u3400-\u4dbf])\s+(?=[\u4e00-\u9fff\u3400-\u4dbf])")
_LEADING_JUNK_RE = re.compile(r"^[\s，,。、；;：:０-９Ａ-Ｚａ-ｚ\ufffd]+")
_TRAILING_SOFT_PUNCT_RE = re.compile(r"[，,、；;：:\ufffd]+$")


def is_chinese_lang(lang: Optional[str]) -> bool:
    if not lang:
        return False
    low = lang.lower().strip()
    return low in {"zh", "yue", "cmn", "chinese"} or low.startswith(("zh-", "zh_"))


def get_chinese_initial_prompt(chinese_script: str) -> Optional[str]:
    if chinese_script == "simplified":
        return SIMPLIFIED_PROMPT
    if chinese_script == "traditional":
        return TRADITIONAL_PROMPT
    return None


def _get_opencc(config_name: str):
    if config_name not in _CONVERTERS:
        from opencc import OpenCC

        _CONVERTERS[config_name] = OpenCC(config_name)
    return _CONVERTERS[config_name]


def convert_chinese_text(text: str, chinese_script: str) -> str:
    if not text or chinese_script == "auto":
        return text
    if chinese_script == "simplified":
        return _get_opencc("t2s").convert(text)
    if chinese_script == "traditional":
        return _get_opencc("s2twp").convert(text)
    return text


def has_whisper_pause_artifact(token_text: str) -> bool:
    """True when a Whisper token contains a stray full-width alphanumeric (０/Ｖ) or U+FFFD artifact."""
    if not token_text:
        return False
    if "\ufffd" in token_text:
        return True
    if _STRAY_FULLWIDTH_ARTIFACT_RE.search(token_text):
        return True
    return False


def strip_whisper_artifacts(text: str, replacement: str = "") -> str:
    """Remove stray U+FFFD and standalone full-width alphanumeric artifacts from Whisper Chinese output."""
    if not text:
        return ""
    cleaned = _REPLACEMENT_CHAR_RE.sub(replacement, text)
    cleaned = _STRAY_FULLWIDTH_ARTIFACT_RE.sub(replacement, cleaned)
    return cleaned


def clean_chinese_cue_text(text: str, chinese_script: str = "simplified") -> str:
    """Clean Whisper punctuation artifacts, normalize spacing/punctuation, and apply OpenCC script conversion."""
    if not text:
        return ""
    cleaned = re.sub(
        r"(?<=[\u4e00-\u9fff\u3400-\u4dbf])[０-９Ａ-Ｚａ-ｚ\ufffd]+(?=[\u4e00-\u9fff\u3400-\u4dbf])",
        "，",
        text,
    )
    cleaned = strip_whisper_artifacts(cleaned, "")
    cleaned = _CJK_INTER_SPACE_RE.sub("", cleaned)
    # Normalize ASCII punctuation immediately after CJK characters to crisp Chinese punctuation
    cleaned = re.sub(r"(?<=[\u4e00-\u9fff\u3400-\u4dbf])\?", "？", cleaned)
    cleaned = re.sub(r"(?<=[\u4e00-\u9fff\u3400-\u4dbf])!", "！", cleaned)
    cleaned = re.sub(r"(?<=[\u4e00-\u9fff\u3400-\u4dbf]),", "，", cleaned)
    cleaned = re.sub(r"[，,]{2,}", "，", cleaned)
    cleaned = re.sub(r"[。\.]{2,}", "。", cleaned)
    cleaned = _LEADING_JUNK_RE.sub("", cleaned)
    cleaned = _TRAILING_SOFT_PUNCT_RE.sub("", cleaned)
    cleaned = cleaned.strip()

    if chinese_script in ("simplified", "traditional"):
        cleaned = convert_chinese_text(cleaned, chinese_script)
    return cleaned


def is_likely_pinyin_text(texts: List[str]) -> bool:
    """Detect whether a Chinese subtitle track contains Pinyin/romanization instead of Hanzi."""
    joined = " ".join(texts)
    cjk_count = len(_CJK_RE.findall(joined))
    latin_count = len(_LATIN_RE.findall(joined))
    tone_count = len(_PINYIN_TONE_RE.findall(joined))
    total_alpha = cjk_count + latin_count

    if total_alpha < 15:
        return False

    cjk_ratio = cjk_count / total_alpha
    if tone_count >= 3 and cjk_ratio < 0.25:
        return True
    if cjk_ratio < 0.12 and latin_count >= 25:
        return True
    return False
