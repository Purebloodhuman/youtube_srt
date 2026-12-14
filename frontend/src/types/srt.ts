export type ChineseScript = 'simplified' | 'traditional' | 'auto';
export type ModelSize = 'small' | 'medium' | 'large-v3-turbo' | 'large-v3';
export type SourceTab = 'youtube' | 'upload';
export type JobMode = 'audio' | 'captions';

export interface HealthInfo {
  status: string;
  gpu_name: string | null;
  vram_total_mb: number | null;
  cuda_available: boolean;
  cuda_device_count: number;
  ffmpeg_available: boolean;
  ytdlp_version: string;
  loaded_model: string | null;
  active_job_id: string | null;
}

export interface CaptionTrackInfo {
  lang: string;
  name: string;
  is_auto: boolean;
  ext: string;
  is_chinese: boolean;
  likely_pinyin: boolean;
}

export interface YouTubeInfo {
  id: string;
  title: string;
  uploader: string | null;
  duration: number | null;
  thumbnail: string | null;
  webpage_url: string;
  captions: CaptionTrackInfo[];
  has_chinese_captions: boolean;
  chinese_caption_warning: string | null;
}

export interface SrtCue {
  index: number;
  start: number;
  end: number;
  start_tc: string;
  end_tc: string;
  text: string;
}

export interface JobResult {
  title: string;
  filename: string;
  detected_language: string;
  language_probability: number;
  source_mode: 'audio' | 'captions' | 'upload';
  elapsed_seconds: number;
  duration?: number | null;
  device?: string;
  compute_type?: string;
  model?: string;
  chinese_script?: ChineseScript;
  is_auto_caption?: boolean;
  pinyin_warning?: string | null;
  cues: SrtCue[];
  srt: string;
}

export interface ProgressState {
  status: 'idle' | 'running' | 'completed' | 'cancelled' | 'error';
  stage: string;
  percent: number;
  message: string;
  detectedLanguage?: string;
  languageProbability?: number;
  error?: string;
}
