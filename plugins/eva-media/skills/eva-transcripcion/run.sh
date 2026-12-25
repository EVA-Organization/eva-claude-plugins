#!/usr/bin/env bash
# eva-transcripcion — wrapper efímero con uv (no deja venv ni instala nada global).
# Las ruedas de cuBLAS/cuDNN van en el entorno: la GPU funciona sin CUDA toolkit instalado.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# Esas ruedas no existen para macOS: allí corre en CPU.
GPU=(--with "nvidia-cublas-cu12" --with "nvidia-cudnn-cu12==9.*")
[ "$(uname -s)" = Linux ] || GPU=()
exec uv run --quiet --python 3.11 --with "faster-whisper>=1.1" ${GPU[@]+"${GPU[@]}"} \
  python "$DIR/transcribe.py" "$@"
