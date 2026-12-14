from typing import List, Literal, Optional
from pydantic import BaseModel, Field

ChineseScript = Literal["simplified", "traditional", "auto"]
JobMode = Literal["audio", "captions"]
ModelSize = Literal["small", "medium", "large-v3-turbo", "large-v3"]


class SrtCue(BaseModel):
    index: int
    start: float
    end: float
    start_tc: str
    end_tc: str
    text: str


class CaptionTrackInfo(BaseModel):
    lang: str
    name: str
    is_auto: bool = False
    ext: str = "vtt"
    is_chinese: bool = False
    likely_pinyin: bool = False


class YouTubeInfoRequest(BaseModel):
    url: str = Field(..., min_length=5)


class YouTubeInfoResponse(BaseModel):
    id: str
    title: str
    uploader: Optional[str] = None
    duration: Optional[float] = None
    thumbnail: Optional[str] = None
    webpage_url: str
    captions: List[CaptionTrackInfo] = []
    has_chinese_captions: bool = False
    chinese_caption_warning: Optional[str] = None


class YouTubeJobRequest(BaseModel):
    url: str = Field(..., min_length=5)
    mode: JobMode = "audio"
    model: ModelSize = "large-v3-turbo"
    language: str = "auto"
    chinese_script: ChineseScript = "simplified"
    vad_filter: bool = True
    caption_lang: Optional[str] = None


class JobCreateResponse(BaseModel):
    job_id: str


class HealthResponse(BaseModel):
    status: str
    gpu_name: Optional[str] = None
    vram_total_mb: Optional[int] = None
    cuda_available: bool = False
    cuda_device_count: int = 0
    ffmpeg_available: bool = False
    ytdlp_version: str = "unknown"
    loaded_model: Optional[str] = None
    active_job_id: Optional[str] = None
