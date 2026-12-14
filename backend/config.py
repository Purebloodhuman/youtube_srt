from pathlib import Path
from typing import Dict, Any

BASE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = BASE_DIR.parent
TEMP_DIR = BASE_DIR / "temp"
FRONTEND_DIST_DIR = PROJECT_ROOT / "frontend" / "dist"

TEMP_DIR.mkdir(parents=True, exist_ok=True)

MODEL_PRESETS: Dict[str, Dict[str, Any]] = {
    "small": {
        "id": "small",
        "label": "small (~1.5 GB VRAM)",
        "vram_gb": 1.5,
        "cuda_compute": "float16",
        "cpu_compute": "int8",
        "description": "Fastest local model for clear speech",
    },
    "medium": {
        "id": "medium",
        "label": "medium (~3.0 GB VRAM)",
        "vram_gb": 3.0,
        "cuda_compute": "float16",
        "cpu_compute": "int8",
        "description": "Balanced speed and Hanzi accuracy",
    },
    "large-v3-turbo": {
        "id": "large-v3-turbo",
        "label": "large-v3-turbo (~3.5 GB VRAM)",
        "vram_gb": 3.5,
        "cuda_compute": "float16",
        "cpu_compute": "int8",
        "description": "Recommended: best speed and Chinese accuracy for 6 GB GPU",
    },
    "large-v3": {
        "id": "large-v3",
        "label": "large-v3 (~4.5 GB VRAM • int8_float16)",
        "vram_gb": 4.5,
        "cuda_compute": "int8_float16",
        "cpu_compute": "int8",
        "description": "Maximum accuracy for accents and background music",
    },
}

ALLOWED_MEDIA_EXTENSIONS = {
    ".mp4", ".mkv", ".mov", ".webm", ".avi", ".m4v", ".flv", ".ts",
    ".mp3", ".wav", ".m4a", ".flac", ".ogg", ".opus", ".aac", ".wma",
}

MAX_UPLOAD_BYTES = 2 * 1024 * 1024 * 1024  # 2 GB
