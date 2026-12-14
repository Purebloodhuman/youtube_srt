import type {
  ChineseScript,
  HealthInfo,
  JobMode,
  JobResult,
  ModelSize,
  YouTubeInfo,
} from '../types/srt';

async function parseError(res: Response): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data?.detail === 'string') return data.detail;
    return JSON.stringify(data);
  } catch {
    return `${res.status} ${res.statusText}`;
  }
}

export async function fetchHealth(): Promise<HealthInfo> {
  const res = await fetch('/api/health');
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function inspectYouTubeUrl(url: string): Promise<YouTubeInfo> {
  const res = await fetch('/api/youtube/info', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ url }),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function startYouTubeJob(params: {
  url: string;
  mode: JobMode;
  model: ModelSize;
  language: string;
  chinese_script: ChineseScript;
  vad_filter: boolean;
  caption_lang?: string | null;
}): Promise<{ job_id: string }> {
  const res = await fetch('/api/jobs/youtube', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(params),
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function startUploadJob(params: {
  file: File;
  model: ModelSize;
  language: string;
  chinese_script: ChineseScript;
  vad_filter: boolean;
}): Promise<{ job_id: string }> {
  const form = new FormData();
  form.append('file', params.file);
  form.append('model', params.model);
  form.append('language', params.language);
  form.append('chinese_script', params.chinese_script);
  form.append('vad_filter', String(params.vad_filter));

  const res = await fetch('/api/jobs/upload', {
    method: 'POST',
    body: form,
  });
  if (!res.ok) throw new Error(await parseError(res));
  return res.json();
}

export async function cancelJob(jobId: string): Promise<void> {
  await fetch(`/api/jobs/${jobId}/cancel`, { method: 'POST' });
}

export interface JobEventCallbacks {
  onProgress: (payload: { stage: string; percent: number; message: string }) => void;
  onLanguage: (payload: { language: string; probability: number }) => void;
  onComplete: (result: JobResult) => void;
  onCancelled: (payload: { message: string }) => void;
  onError: (payload: { message: string }) => void;
}

export function subscribeToJob(jobId: string, callbacks: JobEventCallbacks): () => void {
  const es = new EventSource(`/api/jobs/${jobId}/events`);
  let closed = false;

  const close = () => {
    if (!closed) {
      closed = true;
      es.close();
    }
  };

  es.addEventListener('progress', (ev) => {
    try {
      callbacks.onProgress(JSON.parse((ev as MessageEvent).data));
    } catch {
      // ignore malformed event
    }
  });

  es.addEventListener('language', (ev) => {
    try {
      callbacks.onLanguage(JSON.parse((ev as MessageEvent).data));
    } catch {
      // ignore
    }
  });

  es.addEventListener('complete', (ev) => {
    try {
      const data = JSON.parse((ev as MessageEvent).data) as JobResult;
      close();
      callbacks.onComplete(data);
    } catch (err) {
      close();
      callbacks.onError({ message: `Failed to parse result: ${String(err)}` });
    }
  });

  es.addEventListener('cancelled', (ev) => {
    try {
      const data = JSON.parse((ev as MessageEvent).data);
      close();
      callbacks.onCancelled(data);
    } catch {
      close();
      callbacks.onCancelled({ message: 'Job cancelled.' });
    }
  });

  es.addEventListener('error', (ev) => {
    const me = ev as MessageEvent;
    if (me.data) {
      try {
        const data = JSON.parse(me.data);
        close();
        callbacks.onError(data);
        return;
      } catch {
        // fall through
      }
    }
    if (!closed && es.readyState === EventSource.CLOSED) {
      close();
      callbacks.onError({ message: 'Connection to server lost while streaming progress.' });
    }
  });

  return close;
}
