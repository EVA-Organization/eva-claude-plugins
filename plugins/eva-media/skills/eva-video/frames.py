"""eva-video — extrae un fotograma por segundo y arma el índice para observarlos en orden.

Subcomandos:
  extract <video>   fotogramas a 1 fps + index.tsv + lotes de lectura
  batches <dir>     re-imprime los lotes (para retomar la observación)
"""

from __future__ import annotations

import argparse
import json
import math
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

HASH_SIZE = 64  # lado de la miniatura en escala de grises que se compara


def hms(seconds: int) -> str:
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def probe(video: Path) -> dict:
    out = subprocess.run(
        [
            "ffprobe", "-v", "error", "-select_streams", "v:0",
            "-show_entries", "stream=width,height,r_frame_rate:format=duration",
            "-of", "json", str(video),
        ],
        check=True, capture_output=True, text=True,
    )
    data = json.loads(out.stdout)
    if not data.get("streams"):
        sys.exit(f"ERROR: {video} no tiene pista de video")
    stream = data["streams"][0]
    return {
        "width": stream["width"],
        "height": stream["height"],
        "fps": stream.get("r_frame_rate"),
        "duration": float(data["format"]["duration"]),
    }


def diff_score(a: Image.Image, b: Image.Image) -> float:
    """Diferencia media por píxel (0–255) entre dos miniaturas en gris."""
    return ImageStat.Stat(ImageChops.difference(a, b)).mean[0]


def thumb(path: Path) -> Image.Image:
    with Image.open(path) as im:
        return im.convert("L").resize((HASH_SIZE, HASH_SIZE), Image.Resampling.BILINEAR)


def build_index(frames: list[Path], threshold: float) -> list[dict]:
    rows: list[dict] = []
    ref_img: Image.Image | None = None
    ref_sec = -1
    for sec, path in enumerate(frames):
        img = thumb(path)
        score = diff_score(img, ref_img) if ref_img is not None else 255.0
        if ref_img is not None and score < threshold:
            rows.append({"sec": sec, "file": path.name, "diff": score, "same_as": ref_sec})
            continue
        rows.append({"sec": sec, "file": path.name, "diff": score, "same_as": None})
        ref_img, ref_sec = img, sec
    return rows


def make_batches(rows: list[dict], size: int, include_dupes: bool) -> list[list[dict]]:
    todo = [r for r in rows if include_dupes or r["same_as"] is None]
    return [todo[i : i + size] for i in range(0, len(todo), size)]


def print_batches(out_dir: Path, rows: list[dict], size: int, include_dupes: bool) -> None:
    batches = make_batches(rows, size, include_dupes)
    print(f"\n{len(batches)} lote(s) de hasta {size} fotogramas — leer EN ORDEN:")
    for i, batch in enumerate(batches, 1):
        first, last = batch[0]["sec"], batch[-1]["sec"]
        print(f"\n# lote {i}/{len(batches)}  [{hms(first)} → {hms(last)}]")
        for r in batch:
            print(f"  {out_dir / r['file']}")


def load_rows(out_dir: Path) -> list[dict]:
    rows = []
    lines = (out_dir / "index.tsv").read_text().splitlines()[1:]
    for line in lines:
        sec, _t, file, diff, same_as = line.split("\t")
        rows.append({
            "sec": int(sec), "file": file, "diff": float(diff),
            "same_as": int(same_as) if same_as != "-" else None,
        })
    return rows


def cmd_extract(args: argparse.Namespace) -> None:
    video = Path(args.video).expanduser().resolve()
    if not video.is_file():
        sys.exit(f"ERROR: no existe {video}")
    out_dir = Path(args.out).expanduser().resolve() if args.out else video.with_suffix(".frames")
    if out_dir.exists() and any(out_dir.iterdir()):
        if not args.force:
            sys.exit(f"ERROR: {out_dir} ya tiene contenido. Usa `batches` para retomar o --force para rehacer.")
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    info = probe(video)
    span = (args.end or info["duration"]) - (args.start or 0)
    expected = math.ceil(span)
    print(f"{video.name}: {info['width']}x{info['height']}, {hms(int(info['duration']))} "
          f"→ ~{expected} fotogramas (1 por segundo)")
    if expected > args.max_frames and not args.force:
        sys.exit(f"ERROR: {expected} fotogramas superan --max-frames={args.max_frames}. "
                 "Acota con --start/--end o sube el límite a sabiendas.")

    # fps=1 toma el fotograma en t=0,1,2… s (relativo a --start). Después se renombran para que
    # el número de archivo sea el segundo ABSOLUTO del video.
    vf = f"fps=1,scale='min({args.width},iw)':-2"
    cmd = ["ffmpeg", "-hide_banner", "-loglevel", "error"]
    if args.start:
        cmd += ["-ss", str(args.start)]
    cmd += ["-i", str(video)]
    if args.end:
        cmd += ["-to", str(args.end - (args.start or 0))]
    cmd += ["-vf", vf, "-q:v", "3", "-start_number", "0", str(out_dir / "f_%06d.jpg")]
    started = datetime.now()
    subprocess.run(cmd, check=True)
    elapsed = (datetime.now() - started).total_seconds()

    offset = int(args.start or 0)
    frames = sorted(out_dir.glob("f_*.jpg"))
    if offset:
        # en orden inverso para no pisar un archivo que todavía no se renombró
        for path in reversed(frames):
            path.rename(out_dir / f"f_{int(path.stem[2:]) + offset:06d}.jpg")
        frames = sorted(out_dir.glob("f_*.jpg"))
    rows = build_index(frames, args.threshold)
    for r in rows:
        r["sec"] += offset
        if r["same_as"] is not None:
            r["same_as"] += offset
    with (out_dir / "index.tsv").open("w") as fh:
        fh.write("sec\ttime\tfile\tdiff\tsame_as\n")
        for r in rows:
            same = str(r["same_as"]) if r["same_as"] is not None else "-"
            fh.write(f"{r['sec']}\t{hms(r['sec'])}\t{r['file']}\t{r['diff']:.2f}\t{same}\n")

    distinct = sum(1 for r in rows if r["same_as"] is None)
    meta = {
        "source": str(video), **info, "start": args.start, "end": args.end,
        "width_out": args.width, "threshold": args.threshold,
        "frames": len(rows), "distinct": distinct,
        "extracted_at": started.isoformat(timespec="seconds"), "ffmpeg_seconds": round(elapsed, 1),
    }
    (out_dir / "meta.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False))

    print(f"{len(rows)} fotogramas en {out_dir} ({elapsed:.1f}s). "
          f"Distintos: {distinct}; repetidos (diff < {args.threshold}): {len(rows) - distinct}")
    print_batches(out_dir, rows, args.batch, args.all)


def cmd_batches(args: argparse.Namespace) -> None:
    out_dir = Path(args.dir).expanduser().resolve()
    print_batches(out_dir, load_rows(out_dir), args.batch, args.all)


def main() -> None:
    p = argparse.ArgumentParser(prog="eva-video")
    sub = p.add_subparsers(dest="cmd", required=True)

    e = sub.add_parser("extract", help="extrae 1 fotograma por segundo")
    e.add_argument("video")
    e.add_argument("-o", "--out", help="directorio de salida (default: <video>.frames/)")
    e.add_argument("--start", type=float, help="segundo inicial")
    e.add_argument("--end", type=float, help="segundo final")
    e.add_argument("--width", type=int, default=1280, help="ancho máximo en px (default 1280)")
    e.add_argument("--threshold", type=float, default=1.0,
                   help="diff medio 0–255 bajo el cual el fotograma se marca repetido (default 1.0)")
    e.add_argument("--max-frames", type=int, default=1800, help="tope de seguridad (default 1800 = 30 min)")
    e.add_argument("--batch", type=int, default=10, help="fotogramas por lote de lectura")
    e.add_argument("--all", action="store_true", help="incluir los repetidos en los lotes")
    e.add_argument("--force", action="store_true", help="rehacer / saltar el tope")
    e.set_defaults(func=cmd_extract)

    b = sub.add_parser("batches", help="re-imprime los lotes de un directorio ya extraído")
    b.add_argument("dir")
    b.add_argument("--batch", type=int, default=10)
    b.add_argument("--all", action="store_true")
    b.set_defaults(func=cmd_batches)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
