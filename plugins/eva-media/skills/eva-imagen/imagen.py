#!/usr/bin/env python3
"""Genera un visual con GPT Image (OpenAI) y la línea visual de tu marca. Nunca texto ni logo: eso lo pone la plantilla.

    run.sh "<prompt en inglés>" --out assets/visual.png [--aspect 4:5] [--size 2K] [--quality high]
           [--estilo ilustracion|3d|producto|escena|libre] [--ref ruta.jpg ...] [--transparente] [--dry-run]

Deja <out>.prompt.txt al lado: un visual sin su prompt no se puede rehacer. Solo stdlib.
"""

from __future__ import annotations

import argparse
import base64
import json
import math
import mimetypes
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "setup"))
import marca  # noqa: E402

API = "https://api.openai.com/v1/images/"
MODEL = "gpt-image-2.6-flare"
USD_PER_OUTPUT_TOKEN = 30 / 1_000_000  # tabla de costos de OpenAI, 2026-12-25
MIN_PIXELS, MAX_PIXELS, MAX_EDGE = 655_360, 8_294_400, 3840
PIXELS = {"1K": 1024 * 1024, "2K": 2048 * 2048}

# Línea visual neutra. `imagen` de marca.json la reemplaza: base, fondo y cualquiera de los estilos.
BASE = ("Clean, modern, premium marketing visual. Restrained palette with one confident accent color. Soft studio "
        "lighting, simple uncluttered composition with one clear focal subject. ")
FONDO = "Bright airy light-neutral background, generous negative space. "
AISLADO = "Single isolated subject, fully inside the frame, on a transparent background, no ground and no scenery. "
ESTILOS = {
    "ilustracion": "Flat editorial vector illustration, geometric shapes, smooth gradients, subtle grain, friendly and precise. ",
    "3d": "Clean 3D render, soft rounded forms, matte and glossy plastic materials, soft shadows, shallow depth of field. ",
    "producto": ("Product shot of a smartphone showing a WhatsApp-style chat app, the screen filled with abstract rounded "
                 "message bubbles drawn as plain colored shapes with NO legible text, floating "
                 "UI cards and dashboard tiles made of abstract bars and charts, realistic soft shadows. "),
    "escena": ("Natural candid photograph of a small business (shop counter, workshop, clinic, restaurant, "
               "logistics warehouse) with an owner or employee looking at a phone, warm natural light, authentic and "
               "unposed, not stock-photo glossy. "),
    "libre": "",
}
GUARD = (" Absolutely no text, letters, numbers, words, signage, logos, watermarks, captions, borders or frames anywhere in "
         "the image; any screen or paper shows only abstract shapes. Avoid the clichés of AI marketing: no robots, no "
         "humanoid androids, no glowing brains, no circuit-board or matrix textures, no neon purple or pink, no blue "
         "holograms.")


def dimensions(aspect: str, size: str) -> str:
    """`4:5` y `2K` → `1792x2240`: proporción exacta con lados múltiplos de 16, como pide la API."""
    try:
        a, b = (int(n) for n in aspect.split(":"))
        if a < 1 or b < 1 or not 1 / 3 <= a / b <= 3:
            raise ValueError
    except ValueError:
        sys.exit(f"[imagen] proporción no válida: {aspect}. Va de 1:3 a 3:1, p. ej. 4:5")
    common = math.gcd(a, b)
    a, b = a // common * 16, b // common * 16
    k = max(1, round(math.sqrt(PIXELS[size] / (a * b))))
    while a * b * k * k < MIN_PIXELS:
        k += 1
    while k > 1 and (max(a, b) * k > MAX_EDGE or a * b * k * k > MAX_PIXELS):
        k -= 1
    if max(a, b) * k > MAX_EDGE or not MIN_PIXELS <= a * b * k * k <= MAX_PIXELS:
        sys.exit(f"[imagen] {aspect} no cabe en los límites de la API: usa una proporción más simple")
    return f"{a * k}x{b * k}"


def build(a: argparse.Namespace) -> tuple[str, dict]:
    own = marca.load().get("imagen") or {}
    style = (own.get("estilos") or {}).get(a.estilo, ESTILOS[a.estilo])
    line = "" if a.estilo == "libre" else own.get("base", BASE) + style + (
        "" if a.transparente else own.get("fondo", FONDO))
    prompt = line + (AISLADO if a.transparente else "") + a.prompt.strip() + GUARD
    body: dict = {"model": a.model, "prompt": prompt, "size": dimensions(a.aspect, a.size), "quality": a.quality,
                  "background": "transparent" if a.transparente else "opaque",
                  "output_format": {".jpg": "jpeg", ".jpeg": "jpeg", ".webp": "webp"}.get(a.out.suffix.lower(), "png")}
    if a.transparente and body["output_format"] == "jpeg":
        sys.exit("[imagen] JPG no admite transparencia: usa .png o .webp")
    if a.ref:
        body["images"] = [{"image_url": f"data:{mimetypes.guess_type(r)[0] or 'image/png'};base64,"
                                        + base64.b64encode(r.read_bytes()).decode()} for r in a.ref]
    return ("edits" if a.ref else "generations"), body


def parse(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("prompt")
    ap.add_argument("--out", type=Path, required=True, help=".png, .jpg o .webp")
    ap.add_argument("--aspect", default="4:5")
    ap.add_argument("--size", default="1K", choices=list(PIXELS))
    ap.add_argument("--quality", default="high", choices=["low", "medium", "high", "xhigh", "max"])
    ap.add_argument("--estilo", default="ilustracion", choices=list(ESTILOS))
    ap.add_argument("--ref", type=Path, action="append", default=[], help="imagen de referencia; hasta 16")
    ap.add_argument("--transparente", action="store_true", help="objeto recortado, sin fondo")
    ap.add_argument("--model", default=MODEL)
    ap.add_argument("--force", action="store_true", help="reemplaza --out si ya existe")
    ap.add_argument("--dry-run", action="store_true", help="muestra el pedido sin gastar")
    a = ap.parse_args(argv)
    if a.out.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
        ap.error("--out tiene que terminar en .png, .jpg o .webp")
    for ref in a.ref:
        if not ref.is_file():
            ap.error(f"no existe la referencia {ref}")
    if len(a.ref) > 16:
        ap.error("la API admite hasta 16 referencias")
    return a


def main() -> int:
    a = parse()
    endpoint, body = build(a)
    if a.dry_run:
        print(json.dumps({**body, "images": [str(r) for r in a.ref]}, indent=2, ensure_ascii=False))
        return 0
    if a.out.exists() and not a.force:
        sys.exit(f"[imagen] ya existe {a.out}: usa otro nombre o --force")
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        sys.exit("[imagen] falta OPENAI_API_KEY: usa run.sh, que la toma del llavero")
    req = urllib.request.Request(API + endpoint, data=json.dumps(body).encode(), headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=300) as resp:
            data = json.load(resp)
    except urllib.error.HTTPError as exc:
        sys.exit(f"[imagen] HTTP {exc.code}: {exc.read().decode(errors='replace')[:600]}")
    except (urllib.error.URLError, TimeoutError) as exc:
        sys.exit(f"[imagen] sin respuesta de OpenAI: {exc}")

    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_bytes(base64.b64decode(data["data"][0]["b64_json"]))
    a.out.with_suffix(".prompt.txt").write_text(
        f"model={data.get('model', a.model)} size={body['size']} quality={a.quality} estilo={a.estilo} "
        f"transparente={a.transparente} refs={[str(r) for r in a.ref]}\n\n"
        f"PROMPT (lo que se pidió):\n{a.prompt}\n\nPROMPT COMPLETO:\n{body['prompt']}\n", encoding="utf-8")
    tokens = (data.get("usage") or {}).get("output_tokens", 0)
    print(f"[imagen] {a.out}  {body['size']}  {a.out.stat().st_size // 1024} KB  "
          f"{tokens} tokens de salida ≈ US$ {tokens * USD_PER_OUTPUT_TOKEN:.3f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
