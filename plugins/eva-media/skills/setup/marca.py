#!/usr/bin/env python3
"""La marca que usan eva-imagen y eva-voz. Vive fuera del plugin: una actualización no la toca.

    eva-media marca                      muestra cuál se está usando
    eva-media marca init                 crea ~/.config/eva-media/marca.json desde el ejemplo
    eva-media marca instalar <archivo>   copia una marca ya hecha (respalda la anterior)

$EVA_MEDIA_MARCA apunta a otro archivo, para trabajar con más de una marca.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
from pathlib import Path

EXAMPLE = Path(__file__).resolve().parent / "marca.ejemplo.json"


def path() -> Path:
    custom = os.environ.get("EVA_MEDIA_MARCA")
    if custom:
        return Path(custom).expanduser()
    return Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "eva-media/marca.json"


def load() -> dict:
    """La marca configurada, o `{}`. Un archivo roto detiene todo: seguir sin marca pasaría inadvertido."""
    p = path()
    if not p.exists():
        if os.environ.get("EVA_MEDIA_MARCA"):
            sys.exit(f"[marca] EVA_MEDIA_MARCA apunta a {p}, que no existe")
        return {}
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except ValueError as exc:
        sys.exit(f"[marca] {p} no es JSON válido: {exc}")
    if not isinstance(data, dict):
        sys.exit(f"[marca] {p} tiene que ser un objeto JSON")
    return data


def install(source: Path) -> None:
    target = path()
    text = source.read_text(encoding="utf-8")
    json.loads(text)
    if target.exists():
        if target.read_text(encoding="utf-8") == text:
            print(f"[marca] {target} ya está al día")
            return
        backup = target.with_name(f"{target.name}.bak-{time.strftime('%Y%m%d-%H%M%S')}")
        shutil.copy2(target, backup)
        print(f"[marca] anterior en {backup}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    print(f"[marca] instalada en {target}")


def main() -> int:
    args = sys.argv[1:]
    if not args:
        data = load()
        voice = ((data.get("voz") or {}).get("voice") or {}).get("name") or "sin configurar"
        print(f"marca: {data.get('nombre') or 'neutra'}  ({path() if data else 'eva-media marca init para crear la tuya'})\nvoz:   {voice}")
    elif args == ["init"]:
        if path().exists():
            sys.exit(f"[marca] ya existe {path()}: edítala ahí")
        install(EXAMPLE)
    elif len(args) == 2 and args[0] == "instalar":
        install(Path(args[1]).expanduser())
    else:
        sys.exit(__doc__)
    return 0


if __name__ == "__main__":
    sys.exit(main())
