#!/usr/bin/env bash
# eva-imagen — la clave llega por $OPENAI_API_KEY; si no está, sale del llavero con agent-secrets.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
case " $* " in
  *" --dry-run "*|*" --help "*|*" -h "*) exec python3 -I "$DIR/imagen.py" "$@" ;;
esac
[ -n "${OPENAI_API_KEY:-}" ] && exec python3 -I "$DIR/imagen.py" "$@"
command -v secret >/dev/null || { echo "Falta OPENAI_API_KEY, o agent-secrets: /eva-media:setup" >&2; exit 1; }
exec secret run -e "OPENAI_API_KEY=${EVA_MEDIA_OPENAI_SECRET:-eva/openai/api-key}" -- python3 -I "$DIR/imagen.py" "$@"
