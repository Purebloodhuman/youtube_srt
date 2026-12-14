# YouTube & Media to SRT Web App — Implementation Plan

## 1. Project Overview

A local, GPU-accelerated web application that generates accurate `.srt` subtitles from **YouTube links** or **uploaded local audio/video files**, automatically detecting the spoken language.

A core goal of this app is solving YouTube's missing Simplified Chinese subtitles (where videos only provide Pinyin captions or Traditional captions): by transcribing directly from the audio using `faster-whisper` on your local NVIDIA GPU and applying Chinese script normalization (`OpenCC`), the app reliably outputs clean **Simplified Chinese (简体中文)** or **Traditional Chinese (繁體中文)** Hanzi.

---

## 2. Verified Target Environment

| Component | Detected Spec | Notes |
| :--- | :--- | :--- |
| **OS** | Windows | Localhost web app with one-click launcher (`start.bat`) |
| **GPU** | NVIDIA GeForce RTX 4050 Laptop (6 GB VRAM) | Driver `596.21`; ideal for `faster-whisper` CUDA acceleration |
| **Python** | `3.13.5` | Backend + `faster-whisper` / `yt-dlp` |
| **Node.js** | `v24.13.0` | Frontend build tooling (Vite + React + TypeScript) |
| **FFmpeg** | `9.1-full_build` (in `PATH`) | Audio extraction & normalization |

---

## 3. Core Features & User Flows

### 3.1 Dual Input Modes
1. **YouTube URL Mode**
   - Paste any YouTube URL (`youtube.com/watch?v=...`, `youtu.be/...`, Shorts).
   - **Inspect / Preview Video:** Fetches video title, duration, thumbnail, and available YouTube caption tracks.
   - **Two Extraction Paths:**
     - **Transcribe from Audio (Default):** Downloads best audio via `yt-dlp`, transcribes locally with `faster-whisper` on GPU. Always produces real Hanzi for Chinese speech.
     - **Fast Mode (Fetch Existing YouTube Captions):** Instantly pulls existing YouTube subtitles if available. Automatically inspects Chinese captions for **Pinyin-only / non-Hanzi text** and displays a warning with a one-click option to switch to GPU audio transcription. Also supports converting fetched Traditional YouTube captions into Simplified Chinese via `OpenCC`.
2. **Local File Upload Mode**
   - Drag-and-drop or browse local video/audio files (`.mp4`, `.mkv`, `.mov`, `.webm`, `.mp3`, `.wav`, `.m4a`, `.flac`, `.ogg`).
   - Extracts 16 kHz mono audio using `ffmpeg` and runs the exact same GPU transcription pipeline.

### 3.2 Language & Chinese Script Handling
- **Spoken Language Selector:** `Auto-detect` (default) plus common manual overrides (`Chinese`, `English`, `Japanese`, `Korean`, `Cantonese`, `Spanish`, etc.).
- **Chinese Script Dropdown** (applied whenever Chinese is detected or selected):
  - `Simplified (简体中文)` *(default)* — Uses a Simplified Chinese Whisper prompt + `OpenCC (t2s)` post-processing to guarantee 100% Simplified Hanzi with clean punctuation.
  - `Traditional (繁體中文)` — Uses a Traditional Chinese Whisper prompt + `OpenCC (s2twp / s2t)` post-processing.
  - `Auto (Raw Whisper)` — Keeps raw model output without script conversion.

### 3.3 Whisper Model Selector & 6 GB VRAM Management
Designed specifically to run smoothly within **6 GB VRAM** alongside Windows desktop overhead:

| Model | Compute Type (GPU) | Est. VRAM | Best For |
| :--- | :--- | :---: | :--- |
| `small` | `float16` | ~1.5 GB | Fastest drafts, clear speech |
| `medium` | `float16` | ~3.0 GB | Good balance of speed and Hanzi accuracy |
| `large-v3-turbo` *(Default)* | `float16` | ~3.5–4.0 GB | **Best speed + Chinese accuracy sweet spot** |
| `large-v3` | `int8_float16` | ~4.0–4.5 GB | Highest accuracy for heavy accents / background music |

- **VRAM Safeguards:**
  - Single-GPU job queue (runs one transcription at a time to prevent CUDA OOM).
  - Unloads previous model + frees memory before switching to a different model.
  - Automatic CPU (`int8`) fallback if CUDA initialization fails.
  - **VAD Filter (`vad_filter=True`)** enabled by default (Silero VAD) to skip silence, improve subtitle timestamps, and prevent Whisper repetition hallucinations.

### 3.4 Live Progress Tracking
- Real-time status updates streamed from backend to frontend via **Server-Sent Events (SSE)**:
  - `Fetching video info` → `Downloading audio (0–100%)` / `Extracting audio` → `Loading Whisper model` → `Detected language: zh (99%)` → `Transcribing (segment timestamp / total duration %)` → `Post-processing & building SRT` → `Completed`.
- Ability to **Cancel** an in-progress download or transcription job cleanly.

### 3.5 Editable SRT Preview & Export
- **Cue-by-Cue Editor:** View and edit each subtitle block's start time, end time, and text; delete or split/add cues.
- **Raw `.srt` View Toggle:** Inspect or edit the full raw SRT text directly.
- **Find & Replace:** Quickly fix recurring proper nouns or character names across all subtitles.
- **Export Options:**
  - **Download `.srt`** (auto-named from video title/filename, UTF-8 encoding with optional UTF-8 BOM for Windows players).
  - **Copy to Clipboard** in one click.

---

## 4. Tech Stack & Architecture

### Backend (`backend/`)
- **Framework:** Python **FastAPI** + **Uvicorn**
- **Core Libraries:**
  - `faster-whisper` (`ctranslate2`) — Local GPU Whisper inference
  - `nvidia-cublas-cu12` & `nvidia-cudnn-cu12` — Self-contained CUDA runtime DLLs (no manual CUDA Toolkit setup needed)
  - `yt-dlp` — YouTube metadata, audio stream download, and caption extraction
  - `opencc-python-reimplemented` — Simplified ↔ Traditional Chinese conversion
  - `python-multipart` — Local file uploads
- **Processing Model:** In-memory job manager executing blocking download/transcription work in a dedicated worker thread, emitting structured progress events consumed by SSE endpoints.

### Frontend (`frontend/`)
- **Framework:** **Vite + React + TypeScript + Tailwind CSS**
- **Selected Theme:** **Option 4 — Midnight Bento Glass** (deep midnight navy `#070D19` canvas with subtle cyan/blue ambient glow, frosted translucent Bento cards, crisp slate hairlines, cyan-to-blue primary actions, emerald CUDA status badge, high-contrast Chinese Hanzi typography).
- **UI Architecture:** Clean, focused single-page studio layout:
  1. **Header:** App title + live GPU/CUDA readiness badge (e.g., `RTX 4050 • CUDA Ready`).
  2. **Input & Configuration Card:** Tabs for `YouTube Link` vs `Upload File`, video metadata preview card, Fast Mode toggle (YouTube), Model dropdown, Language dropdown, Chinese Script dropdown (`Simplified / Traditional / Auto`), and Generate button.
  3. **Live Progress Panel:** Stage stepper, animated progress bar, detected language badge, elapsed time, and Cancel button.
  4. **SRT Preview & Editor Panel:** Cue-by-cue editor + Raw `.srt` tab, Find & Replace bar, Copy and Download `.srt` buttons.

### Serving & Running Locally
- **Dev mode:** Run FastAPI (`localhost:8000`) + Vite dev server (`localhost:5173` with API proxy).
- **One-click daily mode:** Build frontend into `frontend/dist` and serve it directly from FastAPI on `http://localhost:8000`, launched via a single `start.bat` script.

---

## 5. Proposed Project Structure

```text
youtube_srt/
├── plan.md
├── start.bat                       # One-click launcher for Windows
├── backend/
│   ├── requirements.txt
│   ├── main.py                     # FastAPI app, routes, static serving, startup checks
│   ├── config.py                   # Paths, model VRAM presets, defaults
│   ├── schemas.py                  # Pydantic models for requests, cues, job status
│   ├── services/
│   │   ├── gpu_env.py              # Windows CUDA DLL path registration & GPU detection
│   │   ├── youtube.py              # yt-dlp metadata, audio download, fast captions + Pinyin check
│   │   ├── media.py                # ffmpeg audio extraction & duration probing
│   │   ├── transcriber.py          # faster-whisper model cache, VAD, progress callback
│   │   ├── chinese.py              # Whisper Chinese prompts + OpenCC conversion
│   │   ├── srt.py                  # Cue <-> SRT parsing & formatting
│   │   └── jobs.py                 # Background job queue, cancellation, SSE event pub/sub
│   └── temp/                       # Auto-cleaned temporary audio/upload files (gitignored)
└── frontend/
    ├── package.json
    ├── vite.config.ts
    ├── tsconfig.json
    ├── index.html
    └── src/
        ├── App.tsx
        ├── main.tsx
        ├── index.css
        ├── types/
        │   └── srt.ts              # Shared TypeScript interfaces
        ├── api/
        │   └── client.ts           # Fetch + SSE client helpers
        ├── utils/
        │   └── srt.ts              # Client-side SRT formatting, validation & file download
        └── components/
            ├── Header.tsx          # App header + GPU status indicator
            ├── SourceInput.tsx     # YouTube URL (with preview) & File Upload tabs
            ├── SettingsPanel.tsx   # Model, Language, Chinese Script, Fast Mode controls
            ├── ProgressPanel.tsx   # Live stage + progress bar + Cancel button
            └── SrtEditor.tsx       # Cue editor, Raw view, Find/Replace, Export buttons
```

---

## 6. API Contract

| Method | Endpoint | Purpose |
| :--- | :--- | :--- |
| `GET` | `/api/health` | Returns GPU name, CUDA availability, FFmpeg/yt-dlp status, currently loaded model |
| `POST` | `/api/youtube/info` | Takes `{ url }`; returns title, thumbnail, duration, and available caption tracks (flags if Chinese track is Pinyin-only) |
| `POST` | `/api/jobs/youtube` | Starts a YouTube job (`url`, `mode: "audio" \| "captions"`, `model`, `language`, `chinese_script`, `vad_filter`) → returns `{ job_id }` |
| `POST` | `/api/jobs/upload` | Accepts `multipart/form-data` (`file` + transcription options) → returns `{ job_id }` |
| `GET` | `/api/jobs/{job_id}/events` | SSE stream emitting `progress`, `language`, `complete` (with structured cues + raw SRT), `cancelled`, or `error` events |
| `POST` | `/api/jobs/{job_id}/cancel` | Signals cancellation for an active download or transcription job |

---

## 7. Implementation Phases

### Phase 1: Python Environment & CUDA Verification
1. Create a Python virtual environment (`backend/.venv`).
2. Install `fastapi`, `uvicorn[standard]`, `python-multipart`, `yt-dlp`, `faster-whisper`, `opencc-python-reimplemented`, `nvidia-cublas-cu12`, `nvidia-cudnn-cu12`.
3. Implement `gpu_env.py` to register `nvidia/cublas/bin` and `nvidia/cudnn/bin` via `os.add_dll_directory()` on Windows.
4. Run a quick verification script confirming `ctranslate2` sees the RTX 4050 CUDA device with Python 3.13.5 (if any wheel lacks Python 3.13 support, flag immediately and adjust).

### Phase 2: Backend Core Services
1. **`srt.py`:** Timestamp formatting (`HH:MM:SS,mmm`), SRT serializer/parser, and line-length hygiene.
2. **`chinese.py`:** Whisper prompts for Simplified/Traditional Chinese, `OpenCC` conversion helpers, and a CJK-vs-Latin heuristic to detect Pinyin-only YouTube subtitle tracks.
3. **`media.py`:** `ffprobe` duration check + `ffmpeg` conversion of uploaded videos/audio into 16 kHz mono WAV.
4. **`youtube.py`:** `yt-dlp` video metadata lookup, audio download with progress hooks, and Fast Mode caption extraction (converting YouTube `.vtt`/`.srv3` into clean cues).
5. **`transcriber.py`:** `faster-whisper` wrapper with model caching, 6 GB VRAM `compute_type` presets, safe model unloading on switch, VAD filtering, segment-level progress calculation, and cooperative cancellation.
6. **`jobs.py`:** Job lifecycle manager, SSE event queue, and automatic temp-file cleanup.

### Phase 3: FastAPI Server (`main.py`)
1. Wire all REST + SSE endpoints and CORS configuration.
2. Add startup cleanup for any leftover files in `backend/temp/`.
3. Serve production `frontend/dist` when present.

### Phase 4: Frontend Web App (`frontend/`)
1. Scaffold Vite + React + TypeScript + Tailwind CSS project.
2. Build `Header`, `SourceInput` (YouTube preview + drag-and-drop file upload), `SettingsPanel`, `ProgressPanel` (SSE), and `SrtEditor` (cue editor + raw editor + Find/Replace + Copy/Download).
3. Build production bundle and verify API proxy in dev mode.

### Phase 5: Launcher & End-to-End Verification
1. Create `start.bat` to launch the local web app easily on Windows.
2. End-to-end verification tests:
   - `/api/health` confirms RTX 4050 CUDA acceleration is active.
   - YouTube Chinese video → GPU transcription → verified **Simplified Chinese (简体中文)** Hanzi `.srt` output (and Traditional toggle check).
   - YouTube Fast Mode → fetches existing captions and flags Pinyin-only Chinese tracks properly.
   - Local audio/video file upload → produces valid `.srt`.
   - Model switch (e.g., `small` → `large-v3-turbo`) succeeds cleanly without VRAM OOM.

---

## 8. Key Risks & Mitigations

- **Python 3.13 Wheel Compatibility:** `ctranslate2` / `faster-whisper` / `av` wheels will be verified first in Phase 1 before writing application code.
- **Windows CUDA DLL Discovery:** Registering pip-installed `nvidia-cublas-cu12` and `nvidia-cudnn-cu12` directories via `os.add_dll_directory()` avoids needing a system-wide CUDA Toolkit installation.
- **6 GB VRAM Headroom:** Enforcing one transcription job at a time, using `int8_float16` for `large-v3`, and explicitly unloading the previous model on model switch prevents out-of-memory errors.
- **YouTube Changes / Bot Checks:** `yt-dlp` is isolated in `services/youtube.py` so it can be upgraded easily (`pip install -U yt-dlp`) without touching the rest of the app; optional browser cookie support can be added later if YouTube ever rate-limits requests.
- **Disk Usage:** Temporary audio/upload files are placed in `backend/temp/<job_id>/` and deleted automatically once a job finishes, fails, or is cancelled.
