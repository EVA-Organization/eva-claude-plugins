"""Transcribe una reunión con faster-whisper en local y la deja lista para revisar.

Dos subcomandos:

    transcribe <video|audio> [-o base] [--model large-v3] [--device auto|cuda|cpu] [--vocab "..."]
        Corre el modelo, escribe <base>.segments.jsonl (salida CRUDA, nunca se edita) y
        renderiza <base>.md. Imprime los tramos sospechosos para revisar.

    render <base>.segments.jsonl [--fixes fixes.json] [--title "..."]
        Vuelve a generar el .md desde el .jsonl aplicando las correcciones revisadas.
        No vuelve a correr el modelo.

fixes.json:
    {
      "title": "Reunión de seguimiento (28-09-2026)",
      "replace": [["en caso Hando", "casos handoff"], ["cactus", "capturas"]],
      "drop": [127.0],                     # `start` de segmentos alucinados a eliminar
      "notes": "Texto libre para el recuadro de correcciones",
      "unreliable": "Tramos poco fiables: [00:07:52] …"
    }
"""
from __future__ import annotations

import argparse
import importlib
import json
import os
import re
import subprocess
import sys
import time
from datetime import date
from pathlib import Path

BLOCK_GAP_S = 80  # un bloque [hh:mm:ss] cada ~80 s: legible y citable


# --------------------------------------------------------------------------- CUDA


def _nvidia_lib_dirs() -> list[str]:
    # Por el módulo y no por `site.getsitepackages()`: con `uv run --with` las ruedas viven
    # en un overlay que site-packages no lista (visto el 2026-09-30).
    dirs = []
    for mod in ("nvidia.cublas", "nvidia.cudnn"):
        try:
            pkg = importlib.import_module(mod)
        except ImportError:
            continue
        for p in getattr(pkg, "__path__", []):
            d = Path(p) / "lib"
            if d.is_dir():
                dirs.append(str(d))
    return dirs


def _ensure_cuda_libs() -> None:
    """ctranslate2 carga cuBLAS/cuDNN con dlopen, que lee LD_LIBRARY_PATH al ARRANCAR el
    proceso: exportarlo desde Python no sirve. Se re-ejecuta una vez con la variable puesta."""
    if os.environ.get("_EVA_TRANSCRIPCION_REEXEC"):
        return
    dirs = _nvidia_lib_dirs()
    if not dirs:
        return
    env = dict(os.environ)
    env["LD_LIBRARY_PATH"] = ":".join(dirs + [env.get("LD_LIBRARY_PATH", "")]).rstrip(":")
    env["_EVA_TRANSCRIPCION_REEXEC"] = "1"
    os.execve(sys.executable, [sys.executable, *sys.argv], env)


def _load_model(name: str, device: str):
    from faster_whisper import WhisperModel

    if device in ("auto", "cuda"):
        try:
            m = WhisperModel(name, device="cuda", compute_type="float16")
            return m, "cuda float16"
        except RuntimeError as e:  # tras suspender el equipo: "CUDA failed with error unknown error"
            if device == "cuda":
                raise
            print(f"aviso: la GPU no inicializó ({e}). Sigo en CPU (int8).", file=sys.stderr)
            print("       Si el equipo se suspendió: `sudo rmmod nvidia_uvm && sudo modprobe nvidia_uvm`"
                  " en una terminal propia, o reiniciar.", file=sys.stderr)
    threads = max(1, (os.cpu_count() or 4) - 4)
    return WhisperModel(name, device="cpu", compute_type="int8", cpu_threads=threads), f"cpu int8 ({threads} hilos)"


# --------------------------------------------------------------------------- helpers


def _ts(x: float) -> str:
    x = int(x)
    return f"{x // 3600:02d}:{x % 3600 // 60:02d}:{x % 60:02d}"


def _duration(path: str) -> float | None:
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
            capture_output=True, text=True, check=True,
        ).stdout.strip()
        return float(out)
    except (OSError, subprocess.CalledProcessError, ValueError):
        return None


def _suspicious(segs: list[dict]) -> list[tuple[dict, str]]:
    """Tramos a revisar a mano: loops de repetición (alucinación típica de Whisper),
    confianza baja y probable silencio transcrito."""
    out = []
    for s in segs:
        words = re.findall(r"\w+", s["text"].lower())
        grams = [" ".join(words[i:i + 3]) for i in range(len(words) - 2)]
        rep = max((grams.count(g) for g in set(grams)), default=0)
        if rep >= 3:
            out.append((s, f"repetición ×{rep} (probable alucinación)"))
        elif s.get("avg_logprob", 0) < -1.0:
            out.append((s, f"confianza baja (logprob {s['avg_logprob']:.2f})"))
        elif s.get("no_speech_prob", 0) > 0.6:
            out.append((s, f"posible silencio transcrito (no_speech {s['no_speech_prob']:.2f})"))
    for a, b, c in zip(segs, segs[1:], segs[2:]):
        # Un «Chao.» ×3 al despedirse es normal: solo cuenta con 3 palabras o más.
        if len(a["text"].split()) >= 3 and a["text"] == b["text"] == c["text"]:
            out.append((a, "mismo texto 3 segmentos seguidos"))
    return out


# --------------------------------------------------------------------------- render


def render(jsonl: Path, fixes: dict | None, meta: dict | None = None) -> Path:
    raw = [json.loads(line) for line in jsonl.read_text().splitlines() if line.strip()]
    meta_path = jsonl.with_suffix("").with_suffix(".meta.json")
    meta = meta or (json.loads(meta_path.read_text()) if meta_path.exists() else {})
    fixes = fixes or {}
    drop = {round(float(x), 2) for x in fixes.get("drop", [])}
    n_fix = 0
    segs = []
    for s in raw:
        if round(float(s["start"]), 2) in drop:
            continue
        text = s["text"]
        for a, b in fixes.get("replace", []):
            if a in text:
                n_fix += text.count(a)
                text = text.replace(a, b)
        segs.append({**s, "text": text})

    blocks: list[list] = []
    for s in segs:
        if not blocks or s["start"] - blocks[-1][0] > BLOCK_GAP_S:
            blocks.append([s["start"], []])
        blocks[-1][1].append(s["text"])

    words = sum(len(s["text"].split()) for s in segs)
    dur = meta.get("duration")
    title = fixes.get("title") or meta.get("title") or jsonl.name.replace(".segments.jsonl", "")
    lines = [
        f"# {title}",
        "",
        "| | |",
        "|---|---|",
        f"| **Archivo** | `{meta.get('source', '?')}` |",
        f"| **Duración** | {_ts(dur) if dur else '?'} |",
        f"| **Transcrito** | {meta.get('transcribed', date.today().isoformat())} |",
        f"| **Modelo** | faster-whisper `{meta.get('model', '?')}` (local, {meta.get('device', '?')}) |",
        f"| **Segmentos / palabras** | {len(segs)} / {words:,}".replace(",", ".") + " |",
        "",
        (
            "> Transcripción automática sin diarización: no distingue quién habla. Las marcas de tiempo "
            "`[hh:mm:ss]` corresponden al inicio del bloque en el video."
        ),
    ]
    if fixes.get("replace") or drop:
        lines += [
            ">",
            f"> **Correcciones aplicadas sobre la salida cruda ({n_fix} sustituciones"
            + (f", {len(drop)} segmento(s) eliminado(s)" if drop else "") + ").** "
            + (fixes.get("notes") or "")
            + " La salida sin corregir está en el `.segments.jsonl` que acompaña a este archivo.",
        ]
    if fixes.get("unreliable"):
        lines += [">", f"> **Tramos poco fiables — no citar literalmente:** {fixes['unreliable']}"]
    lines += ["", "---", ""]
    for start, texts in blocks:
        lines += [f"**[{_ts(start)}]** {' '.join(texts)}", ""]
    out = jsonl.with_name(jsonl.name.replace(".segments.jsonl", ".md"))
    out.write_text("\n".join(lines))
    return out


# --------------------------------------------------------------------------- transcribe


def transcribe(args) -> None:
    src = Path(args.input).expanduser().resolve()
    if not src.exists():
        sys.exit(f"no existe: {src}")
    base = Path(args.output).expanduser() if args.output else src.with_suffix("")
    jsonl = base.with_name(base.name + ".segments.jsonl")
    if jsonl.exists() and not args.force:
        sys.exit(f"ya existe {jsonl} — la salida cruda no se pisa. Usá `render`, o --force para rehacerla.")

    if args.device != "cpu":
        _ensure_cuda_libs()
    t0 = time.time()
    model, device = _load_model(args.model, args.device)
    print(f"modelo {args.model} en {device}", file=sys.stderr)
    segments, info = model.transcribe(
        str(src), language=args.language, beam_size=5, vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 500},
        initial_prompt=args.vocab or None,
    )
    segs = []
    with jsonl.open("w") as f:
        for s in segments:
            row = {"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip(),
                   "avg_logprob": round(s.avg_logprob, 3), "no_speech_prob": round(s.no_speech_prob, 3)}
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            segs.append(row)
            if len(segs) % 50 == 0:
                print(f"  … {_ts(s.end)} / {_ts(info.duration)}", file=sys.stderr)
    elapsed = time.time() - t0
    meta = {"source": src.name, "duration": info.duration or _duration(str(src)), "model": args.model,
            "device": device, "transcribed": date.today().isoformat(), "elapsed_s": round(elapsed, 1),
            "title": args.title}
    base.with_name(base.name + ".meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))
    md = render(jsonl, None, meta)

    print(f"\naudio {_ts(info.duration)} · {len(segs)} segmentos · {elapsed:.0f} s en {device}")
    print(f"crudo: {jsonl}\nmd:    {md}")
    sus = _suspicious(segs)
    print(f"\n{len(sus)} tramo(s) a revisar:" if sus else "\nsin tramos sospechosos")
    for s, why in sus:
        print(f"  [{_ts(s['start'])}] start={s['start']}  {why}: {s['text'][:110]}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("transcribe")
    t.add_argument("input")
    t.add_argument("-o", "--output", help="ruta base sin extensión (default: junto al video)")
    t.add_argument("--model", default="large-v3")
    t.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
    t.add_argument("--language", default="es")
    t.add_argument("--vocab", help="nombres y términos del dominio, separados por comas (initial_prompt)")
    t.add_argument("--title")
    t.add_argument("--force", action="store_true")
    r = sub.add_parser("render")
    r.add_argument("jsonl")
    r.add_argument("--fixes")
    r.add_argument("--title")
    a = p.parse_args()
    if a.cmd == "transcribe":
        transcribe(a)
    else:
        fixes = json.loads(Path(a.fixes).read_text()) if a.fixes else {}
        if a.title:
            fixes["title"] = a.title
        print(render(Path(a.jsonl).expanduser(), fixes))


if __name__ == "__main__":
    main()
