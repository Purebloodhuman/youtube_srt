import { ClosedCaptioning, Cpu, Lightning } from '@phosphor-icons/react';
import type { HealthInfo, ModelSize } from '../types/srt';

interface HeaderProps {
  health: HealthInfo | null;
  selectedModel: ModelSize;
}

export function Header({ health, selectedModel }: HeaderProps) {
  const gpuLabel = health?.gpu_name
    ? health.gpu_name.replace('NVIDIA GeForce ', '').replace(' Laptop GPU', '')
    : 'Checking GPU...';
  const vramGb = health?.vram_total_mb ? `${Math.round(health.vram_total_mb / 1024)} GB` : null;

  return (
    <header className="bento-glass rounded-2xl px-4 sm:px-5 py-3.5 flex flex-wrap items-center justify-between gap-3">
      <div className="flex items-center gap-3 min-w-0">
        <div className="w-10 h-10 rounded-xl bento-primary-btn flex items-center justify-center shrink-0">
          <ClosedCaptioning size={22} weight="bold" aria-hidden="true" />
        </div>
        <div className="min-w-0">
          <h1 className="text-base sm:text-lg font-semibold tracking-tight text-slate-100 leading-tight">
            SubForge SRT
          </h1>
          <p className="text-xs text-slate-400 truncate">
            Local GPU YouTube &amp; Media Subtitle Studio
          </p>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2 text-xs">
        {health ? (
          health.cuda_available ? (
            <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-emerald-500/15 border border-emerald-400/30 text-emerald-300 tech-mono font-medium">
              <span className="w-2 h-2 rounded-full bg-emerald-400 shadow-[0_0_8px_#34d399]" />
              {gpuLabel}
              {vramGb ? ` (${vramGb})` : ''} • CUDA
            </span>
          ) : (
            <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-amber-500/15 border border-amber-400/30 text-amber-200 tech-mono font-medium">
              <Cpu size={14} weight="bold" aria-hidden="true" />
              CPU Mode (int8)
            </span>
          )
        ) : (
          <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bento-subcard text-slate-400 tech-mono">
            Connecting to backend...
          </span>
        )}

        <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-xl bento-subcard text-cyan-300 tech-mono">
          <Lightning size={13} weight="fill" aria-hidden="true" />
          {health?.loaded_model || selectedModel}
        </span>
      </div>
    </header>
  );
}
