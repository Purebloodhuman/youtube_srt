import { CheckCircle, StopCircle, Warning, Waveform } from '@phosphor-icons/react';
import type { ProgressState } from '../types/srt';
import { formatLanguageLabel } from '../utils/srt';

interface ProgressPanelProps {
  progress: ProgressState;
  pinyinWarning?: string | null;
  onCancel: () => void;
  onSwitchToAudioGpu?: () => void;
}

export function ProgressPanel({
  progress,
  pinyinWarning,
  onCancel,
  onSwitchToAudioGpu,
}: ProgressPanelProps) {
  if (progress.status === 'idle' && !pinyinWarning) {
    return null;
  }

  const isRunning = progress.status === 'running';
  const isDone = progress.status === 'completed';
  const isError = progress.status === 'error';
  const isCancelled = progress.status === 'cancelled';

  return (
    <section className="bento-glass rounded-2xl p-4 space-y-3" aria-live="polite">
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2 text-xs font-semibold text-slate-100">
          {isDone ? (
            <CheckCircle size={16} weight="fill" className="text-emerald-400" aria-hidden="true" />
          ) : isError ? (
            <Warning size={16} weight="fill" className="text-red-400" aria-hidden="true" />
          ) : (
            <Waveform
              size={16}
              weight="bold"
              className={`text-cyan-400 ${isRunning ? 'animate-pulse' : ''}`}
              aria-hidden="true"
            />
          )}
          <span>
            {isRunning
              ? 'Pipeline Running'
              : isDone
                ? 'Transcription Complete'
                : isCancelled
                  ? 'Job Cancelled'
                  : 'Pipeline Error'}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <span className="tech-mono text-xs font-semibold text-cyan-300">
            {Math.min(100, Math.max(0, progress.percent))}%
          </span>
          {isRunning && (
            <button
              type="button"
              onClick={onCancel}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-red-500/15 border border-red-400/35 text-xs font-medium text-red-200 hover:bg-red-500/25 cursor-pointer transition-colors"
            >
              <StopCircle size={14} weight="fill" aria-hidden="true" />
              Cancel
            </button>
          )}
        </div>
      </div>

      {/* Progress Bar */}
      <div className="h-2 w-full rounded-full bg-slate-900/90 border border-slate-700/40 overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-300 ${
            isError
              ? 'bg-red-500'
              : isCancelled
                ? 'bg-amber-500'
                : isDone
                  ? 'bg-gradient-to-r from-emerald-400 to-cyan-400'
                  : 'bg-gradient-to-r from-cyan-400 via-sky-400 to-blue-500'
          }`}
          style={{ width: `${Math.max(isRunning ? 4 : 0, progress.percent)}%` }}
        />
      </div>

      {/* Stage & Detected Language */}
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className={isError ? 'text-red-300' : 'text-slate-300'}>
          {progress.error || progress.message}
        </span>

        {progress.detectedLanguage && (
          <span className="px-2.5 py-0.5 rounded-lg bg-cyan-500/15 border border-cyan-400/30 text-cyan-200 tech-mono">
            {formatLanguageLabel(progress.detectedLanguage)}
            {typeof progress.languageProbability === 'number' && progress.languageProbability > 0
              ? ` (${Math.round(progress.languageProbability * 100)}%)`
              : ''}
          </span>
        )}
      </div>

      {/* Pinyin Warning with 1-click GPU Fallback */}
      {pinyinWarning && (
        <div className="p-3 rounded-xl bg-amber-500/14 border border-amber-400/40 text-xs text-amber-100 space-y-2">
          <div className="flex items-start gap-2">
            <Warning size={16} weight="fill" className="text-amber-400 shrink-0 mt-0.5" aria-hidden="true" />
            <span>{pinyinWarning}</span>
          </div>
          {onSwitchToAudioGpu && (
            <button
              type="button"
              onClick={onSwitchToAudioGpu}
              className="px-3 py-1.5 rounded-lg bg-amber-400/20 hover:bg-amber-400/30 border border-amber-300/40 text-amber-100 font-semibold cursor-pointer transition-colors"
            >
              Transcribe Audio on GPU for Hanzi Instead
            </button>
          )}
        </div>
      )}
    </section>
  );
}
