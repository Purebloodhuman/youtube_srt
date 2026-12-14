import os
import shutil
import site
import subprocess
import sys
from pathlib import Path
from typing import Dict, Any, Optional

_DLL_HANDLES = []
_CUDA_CONFIGURED = False


def configure_cuda_dlls() -> None:
    """Register pip-installed NVIDIA cuBLAS / cuDNN DLL paths on Windows."""
    global _CUDA_CONFIGURED
    if _CUDA_CONFIGURED:
        return
    _CUDA_CONFIGURED = True

    if os.name != "nt":
        return

    search_roots = []
    for sp in site.getsitepackages():
        search_roots.append(Path(sp))
    user_site = site.getusersitepackages()
    if user_site:
        search_roots.append(Path(user_site))
    for p in sys.path:
        if p and "site-packages" in p.lower():
            search_roots.append(Path(p))

    candidate_bins = []
    seen = set()
    for root in search_roots:
        nvidia_dir = root / "nvidia"
        if not nvidia_dir.is_dir():
            continue
        for sub in ("cublas", "cudnn", "cuda_runtime", "cuda_nvrtc"):
            bin_dir = nvidia_dir / sub / "bin"
            if bin_dir.is_dir():
                resolved = str(bin_dir.resolve())
                if resolved not in seen:
                    seen.add(resolved)
                    candidate_bins.append(resolved)

    if candidate_bins:
        current_path = os.environ.get("PATH", "")
        os.environ["PATH"] = os.pathsep.join(candidate_bins) + os.pathsep + current_path
        for bin_dir in candidate_bins:
            try:
                _DLL_HANDLES.append(os.add_dll_directory(bin_dir))
            except OSError:
                pass


def query_nvidia_smi() -> tuple[Optional[str], Optional[int]]:
    if not shutil.which("nvidia-smi"):
        return None, None
    try:
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name,memory.total",
                "--format=csv,noheader,nounits",
            ],
            stderr=subprocess.DEVNULL,
            timeout=5,
            text=True,
        ).strip()
        if not out:
            return None, None
        first_line = out.splitlines()[0]
        parts = [p.strip() for p in first_line.split(",")]
        gpu_name = parts[0] if parts else None
        vram_mb = int(float(parts[1])) if len(parts) > 1 and parts[1].isdigit() else None
        return gpu_name, vram_mb
    except Exception:
        return None, None


def get_system_capabilities() -> Dict[str, Any]:
    configure_cuda_dlls()
    gpu_name, vram_mb = query_nvidia_smi()
    cuda_device_count = 0
    try:
        import ctranslate2

        cuda_device_count = int(ctranslate2.get_cuda_device_count())
    except Exception:
        cuda_device_count = 0

    ffmpeg_available = shutil.which("ffmpeg") is not None
    ytdlp_version = "unknown"
    try:
        import yt_dlp.version

        ytdlp_version = yt_dlp.version.__version__
    except Exception:
        pass

    return {
        "gpu_name": gpu_name,
        "vram_total_mb": vram_mb,
        "cuda_available": cuda_device_count > 0,
        "cuda_device_count": cuda_device_count,
        "ffmpeg_available": ffmpeg_available,
        "ytdlp_version": ytdlp_version,
    }
