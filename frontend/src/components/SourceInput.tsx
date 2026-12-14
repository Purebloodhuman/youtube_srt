import { useRef, useState } from 'react';
import {
  FileAudio,
  LinkSimple,
  MagnifyingGlass,
  SpinnerGap,
  UploadSimple,
  Warning,
  X,
} from '@phosphor-icons/react';
import type { JobMode, SourceTab, YouTubeInfo } from '../types/srt';
import { formatDuration, formatFileSize } from '../utils/srt';

interface SourceInputProps {
  sourceTab: SourceTab;
  onSourceTabChange: (tab: SourceTab) => void;
  youtubeUrl: string;
  onYoutubeUrlChange: (url: string) => void;
  youtubeInfo: YouTubeInfo | null;
  inspecting: boolean;
  inspectError: string | null;
  onInspect: () => void;
  jobMode: JobMode;
  onJobModeChange: (mode: JobMode) => void;
  captionLang: string;
  onCaptionLangChange: (lang: string) => void;
  uploadedFile: File | null;
  onUploadedFileChange: (file: File | null) => void;
  disabled: boolean;
}

export function SourceInput({
  sourceTab,
  onSourceTabChange,
  youtubeUrl,
  onYoutubeUrlChange,
  youtubeInfo,
  inspecting,
  inspectError,
  onInspect,
  jobMode,
  onJobModeChange,
  captionLang,
  onCaptionLangChange,
  uploadedFile,
  onUploadedFileChange,
  disabled,
}: SourceInputProps) {
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [dragActive, setDragActive] = useState(false);

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    setDragActive(false);
    if (disabled) return;
    const file = e.dataTransfer.files?.[0];
    if (file) onUploadedFileChange(file);
  };

  return (
    <div className="space-y-4">
      {/* Segmented Source Tabs */}
      <div
        className="grid grid-cols-2 p-1 rounded-xl bg-slate-950/75 border border-slate-700/40 text-xs font-medium"
        role="tablist"
        aria-label="Input source"
      >
        <button
          type="button"
          role="tab"
          aria-selected={sourceTab === 'youtube'}
          disabled={disabled}
          onClick={() => onSourceTabChange('youtube')}
          className={`py-2 px-3 rounded-lg flex items-center justify-center gap-2 cursor-pointer transition-all ${
            sourceTab === 'youtube'
              ? 'bg-slate-800/90 text-slate-100 shadow-sm border border-cyan-400/25'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          <LinkSimple size={15} weight="bold" aria-hidden="true" />
          YouTube Link
        </button>

        <button
          type="button"
          role="tab"
          aria-selected={sourceTab === 'upload'}
          disabled={disabled}
          onClick={() => onSourceTabChange('upload')}
          className={`py-2 px-3 rounded-lg flex items-center justify-center gap-2 cursor-pointer transition-all ${
            sourceTab === 'upload'
              ? 'bg-slate-800/90 text-slate-100 shadow-sm border border-cyan-400/25'
              : 'text-slate-400 hover:text-slate-200'
          }`}
        >
          <UploadSimple size={15} weight="bold" aria-hidden="true" />
          Upload Media
        </button>
      </div>

      {sourceTab === 'youtube' ? (
        <div className="space-y-3">
          <div className="space-y-1.5">
            <label htmlFor="yt-url-input" className="block text-xs font-medium text-slate-300">
              YouTube Video URL
            </label>
            <div className="flex gap-2">
              <input
                id="yt-url-input"
                type="url"
                value={youtubeUrl}
                disabled={disabled}
                onChange={(e) => onYoutubeUrlChange(e.target.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' && youtubeUrl.trim() && !inspecting) {
                    onInspect();
                  }
                }}
                placeholder="https://www.youtube.com/watch?v=..."
                className="bento-input flex-1 min-w-0 px-3 py-2.5 rounded-xl text-xs tech-mono placeholder:text-slate-500"
              />
              <button
                type="button"
                onClick={onInspect}
                disabled={disabled || inspecting || !youtubeUrl.trim()}
                className="px-3.5 py-2.5 rounded-xl bento-subcard hover:border-cyan-400/45 text-xs font-medium text-cyan-300 flex items-center gap-1.5 cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed shrink-0 transition-colors"
                title="Preview video title, duration, and available captions"
              >
                {inspecting ? (
                  <SpinnerGap size={15} className="animate-spin" aria-hidden="true" />
                ) : (
                  <MagnifyingGlass size={15} weight="bold" aria-hidden="true" />
                )}
                Inspect
              </button>
            </div>
          </div>

          {inspectError && (
            <div className="p-3 rounded-xl bg-red-500/12 border border-red-400/30 text-xs text-red-200 flex items-start gap-2">
              <Warning size={16} weight="fill" className="text-red-400 shrink-0 mt-0.5" aria-hidden="true" />
              <span className="break-words">{inspectError}</span>
            </div>
          )}

          {youtubeInfo && (
            <div className="p-3 rounded-xl bento-subcard flex items-start gap-3">
              {youtubeInfo.thumbnail ? (
                <img
                  src={youtubeInfo.thumbnail}
                  alt={youtubeInfo.title}
                  className="w-24 h-14 rounded-lg object-cover border border-slate-600/40 shrink-0 bg-slate-900"
                />
              ) : (
                <div className="w-24 h-14 rounded-lg bg-cyan-500/10 border border-cyan-400/25 flex items-center justify-center tech-mono text-xs text-cyan-300 shrink-0">
                  {formatDuration(youtubeInfo.duration)}
                </div>
              )}
              <div className="min-w-0 flex-1 space-y-1">
                <div className="text-xs font-semibold text-slate-100 line-clamp-2 leading-snug">
                  {youtubeInfo.title}
                </div>
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-slate-400">
                  {youtubeInfo.uploader && <span className="truncate max-w-[160px]">{youtubeInfo.uploader}</span>}
                  <span className="tech-mono text-cyan-300">{formatDuration(youtubeInfo.duration)}</span>
                  <span>• {youtubeInfo.captions.length} caption tracks</span>
                </div>
              </div>
            </div>
          )}

          {youtubeInfo?.chinese_caption_warning && (
            <div className="p-3 rounded-xl bg-amber-500/12 border border-amber-400/35 text-xs text-amber-200 flex items-start gap-2">
              <Warning size={16} weight="fill" className="text-amber-400 shrink-0 mt-0.5" aria-hidden="true" />
              <span>{youtubeInfo.chinese_caption_warning}</span>
            </div>
          )}

          {/* Fast Mode Toggle */}
          <div className="p-3 rounded-xl bento-subcard space-y-2.5">
            <label className="flex items-center justify-between gap-3 cursor-pointer text-xs">
              <div>
                <div className="font-medium text-slate-200">Fast Mode (Existing YouTube Captions)</div>
                <div className="text-slate-400 mt-0.5">
                  Instant download if available; turn off to transcribe audio on GPU.
                </div>
              </div>
              <input
                type="checkbox"
                checked={jobMode === 'captions'}
                disabled={disabled}
                onChange={(e) => onJobModeChange(e.target.checked ? 'captions' : 'audio')}
                className="w-4 h-4 accent-cyan-500 cursor-pointer shrink-0"
              />
            </label>

            {jobMode === 'captions' && youtubeInfo && youtubeInfo.captions.length > 0 && (
              <div className="pt-2 border-t border-slate-700/50 space-y-1.5">
                <label htmlFor="caption-track-sel" className="block text-xs text-slate-400">
                  Caption Track to Fetch
                </label>
                <select
                  id="caption-track-sel"
                  value={captionLang}
                  disabled={disabled}
                  onChange={(e) => onCaptionLangChange(e.target.value)}
                  className="bento-input w-full px-2.5 py-2 rounded-lg text-xs cursor-pointer"
                >
                  <option value="">Auto-select best track</option>
                  {youtubeInfo.captions.map((c) => (
                    <option key={`${c.lang}-${c.is_auto}`} value={c.lang}>
                      {c.name} ({c.lang}) {c.is_auto ? '[Auto]' : '[Manual]'}
                      {c.likely_pinyin ? ' — Likely Pinyin' : ''}
                    </option>
                  ))}
                </select>
              </div>
            )}
          </div>
        </div>
      ) : (
        <div className="space-y-3">
          <input
            ref={fileInputRef}
            type="file"
            accept=".mp4,.mkv,.mov,.webm,.avi,.m4v,.flv,.ts,.mp3,.wav,.m4a,.flac,.ogg,.opus,.aac,.wma,video/*,audio/*"
            disabled={disabled}
            onChange={(e) => {
              const f = e.target.files?.[0];
              if (f) onUploadedFileChange(f);
            }}
            className="hidden"
          />

          <div
            onDragOver={(e) => {
              e.preventDefault();
              if (!disabled) setDragActive(true);
            }}
            onDragLeave={() => setDragActive(false)}
            onDrop={handleDrop}
            onClick={() => !disabled && fileInputRef.current?.click()}
            role="button"
            tabIndex={0}
            onKeyDown={(e) => {
              if ((e.key === 'Enter' || e.key === ' ') && !disabled) {
                e.preventDefault();
                fileInputRef.current?.click();
              }
            }}
            className={`p-6 rounded-xl border-2 border-dashed text-center space-y-2 transition-all cursor-pointer ${
              dragActive
                ? 'border-cyan-400 bg-cyan-500/12'
                : 'border-slate-600/60 bg-slate-950/55 hover:border-cyan-400/50'
            } ${disabled ? 'opacity-50 cursor-not-allowed' : ''}`}
          >
            <UploadSimple size={28} weight="duotone" className="mx-auto text-cyan-400" aria-hidden="true" />
            <div className="text-xs font-medium text-slate-200">
              Drop a local video or audio file here, or click to browse
            </div>
            <div className="text-xs text-slate-400 tech-mono">
              MP4, MKV, MOV, WEBM, MP3, WAV, M4A, FLAC (up to 2 GB)
            </div>
          </div>

          {uploadedFile && (
            <div className="p-3 rounded-xl bento-subcard flex items-center justify-between gap-3">
              <div className="flex items-center gap-2.5 min-w-0">
                <FileAudio size={20} weight="duotone" className="text-cyan-400 shrink-0" aria-hidden="true" />
                <div className="min-w-0">
                  <div className="text-xs font-medium text-slate-100 truncate">{uploadedFile.name}</div>
                  <div className="text-xs text-slate-400 tech-mono">{formatFileSize(uploadedFile.size)}</div>
                </div>
              </div>
              <button
                type="button"
                disabled={disabled}
                onClick={() => {
                  onUploadedFileChange(null);
                  if (fileInputRef.current) fileInputRef.current.value = '';
                }}
                aria-label="Remove selected file"
                className="p-1.5 rounded-lg hover:bg-slate-700/60 text-slate-400 hover:text-slate-100 cursor-pointer"
              >
                <X size={15} weight="bold" aria-hidden="true" />
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
