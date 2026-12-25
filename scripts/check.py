#!/usr/bin/env python3
"""Comprobaciones del marketplace que `claude plugin validate` no hace.

- Ningún secreto en archivos versionados.
- Ninguna ruta de una máquina concreta dentro de `plugins/`: el plugin se copia a una caché.
- Nada interno de EVA: este repo es público.
- Cada skill se llama como su directorio, y cada plugin está en el catálogo.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SECRET = re.compile(
    r"sbp_[a-f0-9]{30}|sk-(?:proj-|ant-)?[A-Za-z0-9_-]{30}|gh[pousr]_[A-Za-z0-9]{30}"
    r"|github_pat_[A-Za-z0-9_]{30}|AIza[A-Za-z0-9_-]{30}|xox[bap]-[A-Za-z0-9-]{20}"
    r"|eyJ[A-Za-z0-9_-]{20,}\.eyJ[A-Za-z0-9_-]{10}|sb_secret_[A-Za-z0-9_-]{20}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY-----"
)
INTERNAL = re.compile(  # nombres que solo existen en los repos privados, y datos de contacto
    r"motion-resources|genai-resources|eva-claude-marketplace|eva-projects|eva-infra|agent-platform"
    r"|drive\.google\.com|\.supabase\.co|\.run\.app|[\w.+-]+@(?!v\d)[\w-]+\.(?:com|ec|net)\b", re.I)
MACHINE_PATH = re.compile(r"/home/[a-z]\w+/|/Users/[A-Za-z]\w+/|~/\.claude/skills/eva-"
                          r"|(?:eva-claude-marketplace|genai-resources)/(?:skills|brand-assets|bin)/")


def tracked() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT, capture_output=True, text=True, check=True,
    ).stdout
    return [ROOT / p for p in out.split("\0") if p]


def main() -> int:
    errors: list[str] = []
    for path in tracked():
        if path.is_symlink() or not path.is_file():
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        rel = path.relative_to(ROOT).as_posix()
        for number, line in enumerate(text.splitlines(), 1):
            if SECRET.search(line):
                errors.append(f"{rel}:{number}: parece un secreto")  # nunca se imprime el valor
            if rel != "scripts/check.py" and INTERNAL.search(line):
                errors.append(f"{rel}:{number}: dato interno en un repo público")
            if rel.startswith("plugins/") and MACHINE_PATH.search(line):
                errors.append(f"{rel}:{number}: ruta de una máquina concreta")

    for skill in sorted(ROOT.glob("plugins/*/skills/*/SKILL.md")):
        name = re.search(r"^name:\s*(\S+)", skill.read_text(encoding="utf-8"), re.M)
        if not name or name.group(1) != skill.parent.name:
            errors.append(f"{skill.relative_to(ROOT)}: `name` no coincide con el directorio")

    catalog = json.loads((ROOT / ".claude-plugin/marketplace.json").read_text(encoding="utf-8"))
    listed = {p["name"] for p in catalog["plugins"]}
    present = {p.parent.parent.name for p in ROOT.glob("plugins/*/.claude-plugin/plugin.json")}
    if present - listed:
        errors.append(f"plugins fuera del catálogo: {', '.join(sorted(present - listed))}")

    print("\n".join(errors) if errors else "check: sin problemas")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
