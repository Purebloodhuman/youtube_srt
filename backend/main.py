import asyncio
import json
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from .config import ALLOWED_MEDIA_EXTENSIONS, FRONTEND_DIST_DIR, MAX_UPLOAD_BYTES, MODEL_PRESETS, TEMP_DIR
from .schemas import (
    HealthResponse,
    JobCreateResponse,
    YouTubeInfoRequest,
    YouTubeInfoResponse,
    YouTubeJobRequest,
)
from .services.gpu_env import configure_cuda_dlls, get_system_capabilities
from .services.jobs import job_manager
from .services.transcriber import transcriber_engine
from .services.youtube import YouTubeError, get_youtube_info


@asynccontextmanager
async def lifespan(_app: FastAPI):
    configure_cuda_dlls()
    job_manager.cleanup_stale_temp()
    yield
    job_manager.cleanup_stale_temp()


app = FastAPI(title="SubForge SRT Studio", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health", response_model=HealthResponse)
async def health():
    caps = await asyncio.to_thread(get_system_capabilities)
    return HealthResponse(
        status="ok",
        gpu_name=caps["gpu_name"],
        vram_total_mb=caps["vram_total_mb"],
        cuda_available=caps["cuda_available"],
        cuda_device_count=caps["cuda_device_count"],
        ffmpeg_available=caps["ffmpeg_available"],
        ytdlp_version=caps["ytdlp_version"],
        loaded_model=transcriber_engine.loaded_model_name,
        active_job_id=job_manager.active_job_id,
    )


@app.get("/api/models")
async def list_models():
    return {"models": list(MODEL_PRESETS.values())}


@app.post("/api/youtube/info", response_model=YouTubeInfoResponse)
async def youtube_info(req: YouTubeInfoRequest):
    try:
        data = await asyncio.to_thread(get_youtube_info, req.url.strip())
        return YouTubeInfoResponse(**data)
    except YouTubeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Unexpected error inspecting video: {exc}") from exc


@app.post("/api/jobs/youtube", response_model=JobCreateResponse)
async def create_youtube_job(req: YouTubeJobRequest):
    job_id = job_manager.submit_youtube_job(
        url=req.url.strip(),
        mode=req.mode,
        model=req.model,
        language=req.language,
        chinese_script=req.chinese_script,
        vad_filter=req.vad_filter,
        caption_lang=req.caption_lang,
    )
    return JobCreateResponse(job_id=job_id)


@app.post("/api/jobs/upload", response_model=JobCreateResponse)
async def create_upload_job(
    file: UploadFile = File(...),
    model: str = Form("large-v3-turbo"),
    language: str = Form("auto"),
    chinese_script: str = Form("simplified"),
    vad_filter: bool = Form(True),
):
    original_name = file.filename or "media.mp4"
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_MEDIA_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type '{ext or 'unknown'}'. Supported formats: {', '.join(sorted(ALLOWED_MEDIA_EXTENSIONS))}",
        )
    if model not in MODEL_PRESETS:
        raise HTTPException(status_code=400, detail=f"Invalid Whisper model '{model}'.")
    if chinese_script not in ("simplified", "traditional", "auto"):
        raise HTTPException(status_code=400, detail="chinese_script must be simplified, traditional, or auto.")

    job_id = uuid.uuid4().hex[:12]
    job_dir = TEMP_DIR / job_id
    job_dir.mkdir(parents=True, exist_ok=True)
    dest_path = job_dir / f"upload{ext}"

    total_written = 0
    try:
        with dest_path.open("wb") as out:
            while True:
                chunk = await file.read(1024 * 1024)
                if not chunk:
                    break
                total_written += len(chunk)
                if total_written > MAX_UPLOAD_BYTES:
                    raise HTTPException(status_code=413, detail="Uploaded file exceeds 2 GB limit.")
                out.write(chunk)
    except HTTPException:
        dest_path.unlink(missing_ok=True)
        raise
    except Exception as exc:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=500, detail=f"Failed to save uploaded file: {exc}") from exc
    finally:
        await file.close()

    job_manager.submit_upload_job(
        job_id=job_id,
        uploaded_path=dest_path,
        original_filename=original_name,
        model=model,
        language=language,
        chinese_script=chinese_script,
        vad_filter=vad_filter,
    )
    return JobCreateResponse(job_id=job_id)


@app.get("/api/jobs/{job_id}")
async def get_job_status(job_id: str):
    job = job_manager.get_job(job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found")
    return {
        "job_id": job.job_id,
        "kind": job.kind,
        "status": job.status,
        "result": job.result,
        "error": job.error,
    }


@app.post("/api/jobs/{job_id}/cancel")
async def cancel_job(job_id: str):
    ok = job_manager.cancel_job(job_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Job not found")
    return {"cancelled": True, "job_id": job_id}


def _format_sse(event_type: str, data: dict) -> str:
    return f"event: {event_type}\ndata: {json.dumps(data, ensure_ascii=False)}\n\n"


@app.get("/api/jobs/{job_id}/events")
async def stream_job_events(job_id: str):
    loop = asyncio.get_running_loop()
    sub = job_manager.subscribe(job_id, loop)
    if sub is None:
        raise HTTPException(status_code=404, detail="Job not found")

    history, queue = sub
    terminal_events = {"complete", "cancelled", "error"}

    async def event_generator():
        try:
            finished = False
            for item in history:
                yield _format_sse(item["event"], item["data"])
                if item["event"] in terminal_events:
                    finished = True
            if finished:
                return

            while True:
                try:
                    item = await asyncio.wait_for(queue.get(), timeout=15.0)
                    yield _format_sse(item["event"], item["data"])
                    if item["event"] in terminal_events:
                        break
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            job_manager.unsubscribe(job_id, loop, queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# Serve production React build when present
if (FRONTEND_DIST_DIR / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=str(FRONTEND_DIST_DIR / "assets")), name="assets")


@app.get("/{full_path:path}")
async def serve_spa(full_path: str):
    if full_path.startswith("api/"):
        raise HTTPException(status_code=404, detail="API route not found")
    if FRONTEND_DIST_DIR.is_dir():
        candidate: Optional[Path] = FRONTEND_DIST_DIR / full_path if full_path else None
        if candidate and candidate.is_file():
            return FileResponse(candidate)
        index_html = FRONTEND_DIST_DIR / "index.html"
        if index_html.is_file():
            return FileResponse(index_html)
    return {
        "message": "SubForge SRT backend is running. Build frontend (`cd frontend && npm run build`) or run Vite dev server.",
        "docs": "/docs",
    }
