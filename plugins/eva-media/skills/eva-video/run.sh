#!/usr/bin/env bash
# eva-video — wrapper efímero con uv (no deja venv ni instala nada global).
# ffmpeg/ffprobe vienen del sistema; Pillow solo se usa para detectar fotogramas repetidos.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec uv run --quiet --python 3.11 --with "pillow>=10" python "$DIR/frames.py" "$@"
