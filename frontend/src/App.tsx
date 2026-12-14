import { useCallback, useEffect, useRef, useState } from 'react';
import {
  cancelJob,
  fetchHealth,
  inspectYouTubeUrl,
  startUploadJob,
  startYouTubeJob,
  subscribeToJob,
} from './api/client';
import { Header } from './components/Header';
import { ProgressPanel } from './components/ProgressPanel';
import { SettingsPanel } from './components/SettingsPanel';
import { SourceInput } from './components/SourceInput';
import { SrtEditor } from './components/SrtEditor';
import type {
  ChineseScript,
  HealthInfo,
  JobMode,
  JobResult,
  ModelSize,
  ProgressState,
  SourceTab,
  SrtCue,
  YouTubeInfo,
} from './types/srt';
import { isLikelyYouTubeUrl } from './utils/srt';

const INITIAL_PROGRESS: ProgressState = {
  status: 'idle',
  stage: '',
  percent: 0,
  message: '',
};

export default function App() {
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [sourceTab, setSourceTab] = useState<SourceTab>('youtube');
  const [youtubeUrl, setYoutubeUrl] = useState('');
  const [youtubeInfo, setYoutubeInfo] = useState<YouTubeInfo | null>(null);
  const [inspecting, setInspecting] = useState(false);
  const [inspectError, setInspectError] = useState<string | null>(null);

  const [jobMode, setJobMode] = useState<JobMode>('audio');
  const [captionLang, setCaptionLang] = useState('');
  const [uploadedFile, setUploadedFile] = useState<File | null>(null);

  const [model, setModel] = useState<ModelSize>('large-v3-turbo');
  const [language, setLanguage] = useState('auto');
  const [chineseScript, setChineseScript] = useState<ChineseScript>('simplified');
  const [vadFilter, setVadFilter] = useState(true);

  const [activeJobId, setActiveJobId] = useState<string | null>(null);
  const [progress, setProgress] = useState<ProgressState>(INITIAL_PROGRESS);
  const [resultMeta, setResultMeta] = useState<JobResult | null>(null);
  const [cues, setCues] = useState<SrtCue[]>([]);

  const unsubscribeRef = useRef<(() => void) | null>(null);
  const lastInspectedUrlRef = useRef<string>('');

  const refreshHealth = useCallback(async () => {
    try {
      const data = await fetchHealth();
      setHealth(data);
    } catch {
      // ignore initial connection hiccup
    }
  }, []);

  useEffect(() => {
    refreshHealth();
    const timer = setInterval(refreshHealth, 15000);
    return () => {
      clearInterval(timer);
      unsubscribeRef.current?.();
    };
  }, [refreshHealth]);

  const handleInspect = useCallback(
    async (explicitUrl?: string) => {
      const target = (explicitUrl ?? youtubeUrl).trim();
      if (!target) return;
      setInspecting(true);
      setInspectError(null);
      try {
        const info = await inspectYouTubeUrl(target);
        lastInspectedUrlRef.current = target;
        setYoutubeInfo(info);
        setCaptionLang('');
      } catch (err) {
        setYoutubeInfo(null);
        setInspectError(err instanceof Error ? err.message : String(err));
      } finally {
        setInspecting(false);
      }
    },
    [youtubeUrl]
  );

  // Auto-inspect when user pastes a full YouTube URL
  useEffect(() => {
    const trimmed = youtubeUrl.trim();
    if (!trimmed) {
      setYoutubeInfo(null);
      setInspectError(null);
      lastInspectedUrlRef.current = '';
      return;
    }
    if (!isLikelyYouTubeUrl(trimmed) || trimmed === lastInspectedUrlRef.current) {
      return;
    }
    const t = setTimeout(() => {
      handleInspect(trimmed);
    }, 550);
    return () => clearTimeout(t);
  }, [youtubeUrl, handleInspect]);

  const attachJobStream = (jobId: string) => {
    unsubscribeRef.current?.();
    setActiveJobId(jobId);
    unsubscribeRef.current = subscribeToJob(jobId, {
      onProgress: ({ stage, percent, message }) => {
        setProgress((prev) => ({
          ...prev,
          status: 'running',
          stage,
          percent,
          message,
        }));
      },
      onLanguage: ({ language: detLang, probability }) => {
        setProgress((prev) => ({
          ...prev,
          detectedLanguage: detLang,
          languageProbability: probability,
        }));
      },
      onComplete: (result) => {
        setActiveJobId(null);
        setResultMeta(result);
        setCues(result.cues);
        setProgress((prev) => ({
          ...prev,
          status: 'completed',
          stage: 'completed',
          percent: 100,
          message: `Completed in ${result.elapsed_seconds}s (${result.cues.length} cues)`,
          detectedLanguage: result.detected_language,
          languageProbability: result.language_probability,
        }));
        refreshHealth();
      },
      onCancelled: ({ message }) => {
        setActiveJobId(null);
        setProgress((prev) => ({
          ...prev,
          status: 'cancelled',
          message: message || 'Job cancelled.',
        }));
      },
      onError: ({ message }) => {
        setActiveJobId(null);
        setProgress((prev) => ({
          ...prev,
          status: 'error',
          error: message,
          message,
        }));
      },
    });
  };

  const runJob = async (overrideMode?: JobMode) => {
    const effectiveMode = overrideMode ?? jobMode;
    setProgress({
      status: 'running',
      stage: 'starting',
      percent: 3,
      message:
        sourceTab === 'youtube'
          ? effectiveMode === 'captions'
            ? 'Requesting YouTube captions...'
            : 'Starting YouTube audio job...'
          : 'Uploading media file to local backend...',
    });

    try {
      if (sourceTab === 'youtube') {
        const { job_id } = await startYouTubeJob({
          url: youtubeUrl.trim(),
          mode: effectiveMode,
          model,
          language,
          chinese_script: chineseScript,
          vad_filter: vadFilter,
          caption_lang: captionLang || null,
        });
        attachJobStream(job_id);
      } else if (uploadedFile) {
        const { job_id } = await startUploadJob({
          file: uploadedFile,
          model,
          language,
          chinese_script: chineseScript,
          vad_filter: vadFilter,
        });
        attachJobStream(job_id);
      }
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setProgress({
        status: 'error',
        stage: 'error',
        percent: 0,
        message: msg,
        error: msg,
      });
    }
  };

  const handleCancel = async () => {
    if (!activeJobId) return;
    try {
      await cancelJob(activeJobId);
    } catch {
      // ignore
    }
  };

  const isRunning = progress.status === 'running';
  const canGenerate =
    sourceTab === 'youtube' ? youtubeUrl.trim().length > 5 : uploadedFile !== null;

  return (
    <div className="min-h-screen px-4 sm:px-6 lg:px-8 py-5 sm:py-6">
      <div className="max-w-7xl mx-auto space-y-5">
        <Header health={health} selectedModel={model} />

        <main className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          {/* Left Bento Column: Source + Settings + Progress */}
          <div className="lg:col-span-5 space-y-5">
            <section className="bento-glass rounded-2xl p-4 sm:p-5 space-y-4">
              <SourceInput
                sourceTab={sourceTab}
                onSourceTabChange={setSourceTab}
                youtubeUrl={youtubeUrl}
                onYoutubeUrlChange={setYoutubeUrl}
                youtubeInfo={youtubeInfo}
                inspecting={inspecting}
                inspectError={inspectError}
                onInspect={() => handleInspect()}
                jobMode={jobMode}
                onJobModeChange={setJobMode}
                captionLang={captionLang}
                onCaptionLangChange={setCaptionLang}
                uploadedFile={uploadedFile}
                onUploadedFileChange={setUploadedFile}
                disabled={isRunning}
              />

              <SettingsPanel
                sourceTab={sourceTab}
                jobMode={jobMode}
                model={model}
                onModelChange={setModel}
                language={language}
                onLanguageChange={setLanguage}
                chineseScript={chineseScript}
                onChineseScriptChange={setChineseScript}
                vadFilter={vadFilter}
                onVadFilterChange={setVadFilter}
                canGenerate={canGenerate}
                isRunning={isRunning}
                onGenerate={() => runJob()}
              />
            </section>

            <ProgressPanel
              progress={progress}
              pinyinWarning={resultMeta?.pinyin_warning}
              onCancel={handleCancel}
              onSwitchToAudioGpu={
                resultMeta?.pinyin_warning && sourceTab === 'youtube'
                  ? () => {
                      setJobMode('audio');
                      runJob('audio');
                    }
                  : undefined
              }
            />
          </div>

          {/* Right Bento Column: Interactive SRT Editor */}
          <div className="lg:col-span-7">
            <SrtEditor cues={cues} onCuesChange={setCues} resultMeta={resultMeta} />
          </div>
        </main>
      </div>
    </div>
  );
}
