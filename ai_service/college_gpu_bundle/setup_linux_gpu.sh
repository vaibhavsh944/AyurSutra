#!/usr/bin/env bash
set -euo pipefail

echo "=== AyurSutra College Linux GPU Setup ==="

# 1. Check Python version (warn if < 3.11)
PY_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PY_BIN" >/dev/null 2>&1; then
  echo "ERROR: $PY_BIN not found. Please install Python 3.11+."
  exit 1
fi

PY_VER="$($PY_BIN -c 'import sys; print(f"{sys.version_info.major}.{sys.version_info.minor}")')"
PY_OK="$($PY_BIN -c 'import sys; print(1 if (sys.version_info.major, sys.version_info.minor) >= (3, 11) else 0)')"
echo "Detected Python: $PY_VER"
if [ "$PY_OK" -eq 0 ]; then
  echo "WARNING: Python < 3.11 detected ($PY_VER). Python 3.11+ is recommended for latest PyTorch CUDA wheels."
fi

# 2. Check NVIDIA GPU
if command -v nvidia-smi >/dev/null 2>&1; then
  echo "NVIDIA GPU detected:"
  nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader || nvidia-smi
else
  echo "WARNING: nvidia-smi not found. Training will fall back to CPU."
fi

# 3. Create & activate .venv
if [ ! -d ".venv" ]; then
  "$PY_BIN" -m venv .venv
fi
# shellcheck disable=SC1091
source .venv/bin/activate

python -m pip install --upgrade pip
pip install -r requirements_gpu.txt

# 4. Verify PyTorch CUDA
python - <<'PY'
import torch
print("PyTorch version:", torch.__version__)
print("CUDA available:", torch.cuda.is_available())
if torch.cuda.is_available():
    print("CUDA device:", torch.cuda.get_device_name(0))
PY

# 5. Lock dependencies for Phase 5 reproducibility
pip freeze > requirements_locked.txt
echo "Saved locked environment to requirements_locked.txt"
echo "Setup complete! Activate with: source .venv/bin/activate"
