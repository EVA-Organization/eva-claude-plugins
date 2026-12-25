#!/usr/bin/env python3
"""`claude plugin validate --strict` sobre el catálogo y cada plugin, a la vez.

Tolera una sola advertencia, la falta de `version`: es a propósito. Sin ella cada commit es una
versión nueva y nadie se queda con una skill vieja porque se olvidó subir el número.
"""

from __future__ import annotations

import json
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def validate(target: Path) -> list[str]:
    done = subprocess.run(
        ["claude", "plugin", "validate", str(target), "--strict", "--json"],
        capture_output=True, text=True, timeout=120, check=False,
    )
    label = target.relative_to(ROOT).as_posix()
    try:
        report = json.loads(done.stdout)
    except ValueError:
        return [f"{label}: no se pudo leer el informe: {done.stderr.strip()[:200]}"]
    problems, tolerated = [], 0
    for part in [report["manifest"], *report.get("contents", [])]:
        for issue in [*part.get("errors", []), *part.get("warnings", [])]:
            if "No version specified" in issue["message"]:
                tolerated += 1
            else:
                problems.append(f"{label}: {issue.get('path')}: {issue['message']}")
    if done.returncode and not problems and not tolerated:
        problems.append(f"{label}: falló sin detalle")
    return problems


def main() -> int:
    targets = [ROOT, *(p for p in sorted((ROOT / "plugins").iterdir()) if p.is_dir())]
    with ThreadPoolExecutor(max_workers=4) as pool:
        problems = [p for found in pool.map(validate, targets) for p in found]
    print("\n".join(problems) if problems else f"validate: {len(targets)} manifiestos en orden")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
