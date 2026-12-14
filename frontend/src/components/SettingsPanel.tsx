import { Microphone, Sparkle, Translate } from '@phosphor-icons/react';
import type { ChineseScript, JobMode, ModelSize, SourceTab } from '../types/srt';

interface SettingsPanelProps {
  sourceTab: SourceTab;
  jobMode: JobMode;
  model: ModelSize;
  onModelChange: (m: ModelSize) => void;
  language: string;
  onLanguageChange: (l: string) => void;
  chineseScript: ChineseScript;
  onChineseScriptChange: (s: ChineseScript) => void;
  vadFilter: boolean;
  onVadFilterChange: (v: boolean) => void;
  canGenerate: boolean;
  isRunning: boolean;
  onGenerate: () => void;
}

const LANGUAGES = [
  { value: 'auto', label: 'Auto-detect Audio Language' },
  { value: 'zh', label: 'Chinese — Mandarin (中文)' },
  { value: 'yue', label: 'Chinese — Cantonese (粤语)' },
  { value: 'en', label: 'English' },
  { value: 'ja', label: 'Japanese (日本語)' },
  { value: 'ko', label: 'Korean (한국어)' },
  { value: 'es', label: 'Spanish (Español)' },
  { value: 'fr', label: 'French (Français)' },
  { value: 'de', label: 'German (Deutsch)' },
  { value: 'vi', label: 'Vietnamese' },
  { value: 'th', label: 'Thai' },
  { value: 'id', label: 'Indonesian' },
  { value: 'ms', label: 'Malay' },
];

export function SettingsPanel({
  sourceTab,
  jobMode,
  model,
  onModelChange,
  language,
  onLanguageChange,
  chineseScript,
  onChineseScriptChange,
  vadFilter,
  onVadFilterChange,
  canGenerate,
  isRunning,
  onGenerate,
}: SettingsPanelProps) {
  const isFastCaptions = sourceTab === 'youtube' && jobMode === 'captions';

  return (
    <div className="space-y-4 pt-3 border-t border-slate-700/50">
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
        {/* Spoken Language */}
        <div className="space-y-1.5">
          <label htmlFor="lang-select" className="flex items-center gap-1.5 text-xs font-medium text-slate-300">
            <Translate size={14} weight="bold" className="text-cyan-400" aria-hidden="true" />
            Audio Language
          </label>
          <select
            id="lang-select"
            value={language}
            disabled={isRunning}
            onChange={(e) => onLanguageChange(e.target.value)}
            className="bento-input w-full px-2.5 py-2 rounded-xl text-xs cursor-pointer"
          >
            {LANGUAGES.map((l) => (
              <option key={l.value} value={l.value}>
                {l.label}
              </option>
            ))}
          </select>
        </div>

        {/* Chinese Script Selector */}
        <div className="space-y-1.5">
          <label htmlFor="zh-script-select" className="block text-xs font-medium text-slate-300">
            Chinese Hanzi Script
          </label>
          <select
            id="zh-script-select"
            value={chineseScript}
            disabled={isRunning}
            onChange={(e) => onChineseScriptChange(e.target.value as ChineseScript)}
            className="bento-input w-full px-2.5 py-2 rounded-xl text-xs cursor-pointer"
          >
            <option value="simplified">Simplified (简体中文 • OpenCC)</option>
            <option value="traditional">Traditional (繁體中文 • OpenCC)</option>
            <option value="auto">Auto (Raw Whisper Output)</option>
          </select>
        </div>
      </div>

      {/* Whisper GPU Model & VAD */}
      {!isFastCaptions && (
        <div className="space-y-3">
          <div className="space-y-1.5">
            <label htmlFor="model-select" className="flex items-center gap-1.5 text-xs font-medium text-slate-300">
              <Sparkle size={14} weight="bold" className="text-cyan-400" aria-hidden="true" />
              Whisper Model (Local RTX GPU)
            </label>
            <select
              id="model-select"
              value={model}
              disabled={isRunning}
              onChange={(e) => onModelChange(e.target.value as ModelSize)}
              className="bento-input w-full px-2.5 py-2 rounded-xl text-xs cursor-pointer"
            >
              <option value="small">small — ~1.5 GB VRAM (Fastest draft)</option>
              <option value="medium">medium — ~3.0 GB VRAM (Balanced)</option>
              <option value="large-v3-turbo">large-v3-turbo — ~3.5 GB VRAM (Recommended)</option>
              <option value="large-v3">large-v3 — ~4.5 GB VRAM int8_float16 (Max accuracy)</option>
            </select>
          </div>

          <label className="flex items-center justify-between gap-2 text-xs cursor-pointer">
            <span className="text-slate-300">
              Silero VAD Silence Filter <span className="text-slate-400">(cleaner timing &amp; fewer loops)</span>
            </span>
            <input
              type="checkbox"
              checked={vadFilter}
              disabled={isRunning}
              onChange={(e) => onVadFilterChange(e.target.checked)}
              className="w-4 h-4 accent-cyan-500 cursor-pointer shrink-0"
            />
          </label>
        </div>
      )}

      <button
        type="button"
        disabled={!canGenerate || isRunning}
        onClick={onGenerate}
        className="bento-primary-btn w-full py-3 px-4 rounded-xl text-xs sm:text-sm font-semibold flex items-center justify-center gap-2 cursor-pointer"
      >
        <Microphone size={17} weight="bold" aria-hidden="true" />
        {isRunning
          ? 'Processing...'
          : isFastCaptions
            ? 'Fetch YouTube Captions (Fast Mode)'
            : 'Generate SRT from Audio on GPU'}
      </button>
    </div>
  );
}
