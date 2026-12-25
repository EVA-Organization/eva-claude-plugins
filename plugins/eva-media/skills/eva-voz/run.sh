#!/usr/bin/env bash
# eva-voz — la clave llega por $ELEVENLABS_API_KEY; si no está, sale del llavero con agent-secrets.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SFX="$DIR/sfx-base.json"
cmd="${1:-}"; shift || true
audio() {
  case " $* " in *" --check "*) exec python3 -I "$DIR/eva_audio.py" "$@" ;; esac
  [ -n "${ELEVENLABS_API_KEY:-}" ] && exec python3 -I "$DIR/eva_audio.py" "$@"
  command -v secret >/dev/null || { echo "Falta ELEVENLABS_API_KEY, o agent-secrets: /eva-media:setup" >&2; exit 1; }
  exec secret run -e "ELEVENLABS_API_KEY=${EVA_MEDIA_ELEVENLABS_SECRET:-eva/elevenlabs/api-key}" -- python3 -I "$DIR/eva_audio.py" "$@"
}
case "$cmd" in
  voz|musica) audio "$cmd" "$@" ;;
  sfx) [ "${1:-}" = base ] && { shift; set -- "$SFX" "$@"; }; audio sfx "$@" ;;
  beats)     exec uv run --quiet --no-project --with librosa --with numpy python -I "$DIR/beats.py" "$@" ;;
  verificar) exec uv run --quiet --no-project --with faster-whisper python -I "$DIR/verificar.py" "$@" ;;
  *) echo "uso: run.sh voz <proyecto> [ids] [--check] [--seed N] | sfx base|<manifiesto> <dir> [ids] | musica <dir> --id X --prompt '…' --ms N [--bpm N] | beats <audio> | verificar <proyecto>" >&2; exit 2 ;;
esac
