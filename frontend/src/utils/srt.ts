import type { SrtCue } from '../types/srt';

export function formatDuration(seconds: number | null | undefined): string {
  if (!seconds || seconds <= 0 || Number.isNaN(seconds)) return '--:--';
  const total = Math.floor(seconds);
  const h = Math.floor(total / 3600);
  const m = Math.floor((total % 3600) / 60);
  const s = total % 60;
  if (h > 0) {
    return `${h}:${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
  }
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`;
}

export function formatFileSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  if (bytes < 1024 * 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  return `${(bytes / (1024 * 1024 * 1024)).toFixed(2)} GB`;
}

export function cuesToSrt(cues: SrtCue[]): string {
  return (
    cues
      .filter((c) => c.text.trim().length > 0)
      .map((c, idx) => `${idx + 1}\n${c.start_tc.trim()} --> ${c.end_tc.trim()}\n${c.text.trim()}`)
      .join('\n\n') + (cues.length ? '\n' : '')
  );
}

const TC_RE = /(\d{2}:\d{2}:\d{2}[,.]\d{3})\s*-->\s*(\d{2}:\d{2}:\d{2}[,.]\d{3})/;

function tcToSeconds(tc: string): number {
  const [hms, msStr] = tc.replace(',', '.').split('.');
  const [h, m, s] = hms.split(':').map(Number);
  return h * 3600 + m * 60 + s + Number(`0.${msStr || '0'}`);
}

export function parseRawSrtToCues(raw: string): SrtCue[] {
  const blocks = raw.replace(/\r\n/g, '\n').split(/\n\s*\n/);
  const cues: SrtCue[] = [];
  for (const block of blocks) {
    const lines = block
      .split('\n')
      .map((l) => l.trim())
      .filter(Boolean);
    if (!lines.length) continue;
    const tcIdx = lines.findIndex((l) => TC_RE.test(l));
    if (tcIdx === -1) continue;
    const match = lines[tcIdx].match(TC_RE);
    if (!match) continue;
    const startTc = match[1].replace('.', ',');
    const endTc = match[2].replace('.', ',');
    const text = lines.slice(tcIdx + 1).join('\n').trim();
    if (!text) continue;
    cues.push({
      index: cues.length + 1,
      start: tcToSeconds(startTc),
      end: tcToSeconds(endTc),
      start_tc: startTc,
      end_tc: endTc,
      text,
    });
  }
  return cues;
}

export function downloadSrtFile(srtContent: string, filename: string, withBom: boolean): void {
  const safeName = filename.endsWith('.srt') ? filename : `${filename}.srt`;
  const payload = withBom ? `\uFEFF${srtContent}` : srtContent;
  const blob = new Blob([payload], { type: 'application/x-subrip;charset=utf-8' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = safeName;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

export function isLikelyYouTubeUrl(value: string): boolean {
  const v = value.trim();
  return /^(https?:\/\/)?(www\.|m\.)?(youtube\.com\/(watch\?v=|shorts\/|live\/)|youtu\.be\/)/i.test(v);
}

const LANGUAGE_LABELS: Record<string, string> = {
  zh: 'Chinese (中文)',
  'zh-cn': 'Chinese Simplified',
  'zh-hans': 'Chinese Simplified',
  'zh-tw': 'Chinese Traditional',
  'zh-hant': 'Chinese Traditional',
  yue: 'Cantonese (粤语)',
  en: 'English',
  ja: 'Japanese (日本語)',
  ko: 'Korean (한국어)',
  es: 'Spanish',
  fr: 'French',
  de: 'German',
  ru: 'Russian',
  pt: 'Portuguese',
  vi: 'Vietnamese',
  th: 'Thai',
  id: 'Indonesian',
  ms: 'Malay',
};

export function formatLanguageLabel(code: string | undefined): string {
  if (!code) return 'Auto';
  const low = code.toLowerCase();
  return LANGUAGE_LABELS[low] || code.toUpperCase();
}
