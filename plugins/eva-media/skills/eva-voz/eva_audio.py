#!/usr/bin/env python3
"""eva-voz — voz en off, efectos y música para video con ElevenLabs (solo stdlib + ffmpeg).

La API key NUNCA se lee de un archivo: llega por $ELEVENLABS_API_KEY; `run.sh` la toma del llavero.
La voz sale del guion o, si no fija una, de `voz` en marca.json.

Subcomandos:
    voz <proyecto> [ids...] [--check] [--seed N]
        Lee <proyecto>/voz/guion.json, genera cada bloque (crudo en voz/raw/<id>.mp3), lo recorta a
        assets/voz/<id>.wav (48 kHz mono) y mide duración contra su ventana. Sin ids: solo los que faltan.
    sfx <manifiesto.json> <dir_salida> [ids...]
        Genera la librería de efectos del manifiesto en <dir_salida>/<id>.wav + catalogo.json.
    musica <dir_salida> --id <id> --prompt "<texto>" --ms <duración> [--bpm N]
        Genera una cama musical instrumental en <dir_salida>/<id>.mp3 + <id>.json (prompt, bpm, duración).
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

API = "https://api.elevenlabs.io"

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "setup"))
import marca  # noqa: E402

VOICE_SETTINGS = {"stability": 0.35, "similarity_boost": 0.8, "speed": 1.0}
MODELO_VOZ = "eleven_v4"
MODELO_SFX = "eleven_text_to_sound_v3"


def _key() -> str:
    k = os.environ.get("ELEVENLABS_API_KEY")
    if not k:
        sys.exit("Falta ELEVENLABS_API_KEY: usa run.sh, que la toma del llavero")
    return k


def _post(path: str, body: dict, key: str, timeout: int = 300) -> bytes:
    req = urllib.request.Request(API + path, data=json.dumps(body).encode(), method="POST",
                                 headers={"xi-api-key": key, "Content-Type": "application/json",
                                          "Accept": "audio/mpeg"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code} {e.read().decode(errors='replace')[:400]}") from None


def _dur(p: Path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                         capture_output=True, text=True, check=True)
    return float(out.stdout.strip())


def _peak_db(p: Path) -> float:
    out = subprocess.run(["ffmpeg", "-hide_banner", "-i", str(p), "-af", "volumedetect", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    for line in out.splitlines():
        if "max_volume:" in line:
            return float(line.split("max_volume:")[1].split()[0])
    return 0.0


def _to_wav(src: Path, dst: Path, trim_tail: bool = True, gain_db: float = 0.0, peak: float | None = None) -> None:
    """Recorta silencio al inicio (y al final) y deja wav 48 kHz mono. Con `peak`, normaliza el pico
    a ese valor en dBFS ANTES de recortar (los efectos llegan a veces a −40 dB y el umbral se los come)."""
    pre = f"volume={peak - _peak_db(src):.2f}dB," if peak is not None else ""
    af = pre + "silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.04"
    if trim_tail:
        af += ",areverse,silenceremove=start_periods=1:start_threshold=-45dB:start_silence=0.08,areverse"
    if gain_db:
        af += f",volume={gain_db}dB"
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", af, "-ar", "48000", "-ac", "1", str(dst)],
                   check=True)


# ───────────────────────────── voz ─────────────────────────────

def tts_text(block: dict) -> str:
    """Texto que va a la API: etiquetas de dirección + texto. Las etiquetas no se leen en voz alta."""
    tags = block.get("tags") or []
    return (" ".join(f"[{t}]" for t in tags) + " " + block["text"]).strip()


def cmd_voz(args: list[str]) -> None:
    proj = Path(args[0]).resolve()
    rest = args[1:]
    check = "--check" in rest
    seed = 4
    if "--seed" in rest:
        seed = int(rest[rest.index("--seed") + 1])
    ids = [a for a in rest if not a.startswith("--") and not a.isdigit()]
    g = json.loads((proj / "voz" / "guion.json").read_text())
    own = marca.load().get("voz") or {}
    voice = g.get("voice") or own.get("voice") or {}
    if not check:
        if not voice.get("voice_id"):
            sys.exit("Falta la voz: pon `voice.voice_id` en el guion o en tu marca (eva-media marca init)")
        print(f"voz: {voice.get('name') or voice['voice_id']}")
    model = g.get("model_id") or own.get("model_id") or MODELO_VOZ
    language = g.get("language_code") or own.get("language_code") or "es"
    raw_dir, wav_dir = proj / "voz" / "raw", proj / "assets" / "voz"
    raw_dir.mkdir(parents=True, exist_ok=True)
    key = None if check else _key()
    blocks = g["blocks"]
    total = 0.0
    for i, b in enumerate(blocks):
        raw, wav = raw_dir / f"{b['id']}.mp3", wav_dir / f"{b['id']}.wav"
        if not check and (b["id"] in ids or (not ids and not raw.exists())):
            base = {**VOICE_SETTINGS, **(own.get("voice_settings") or {})}
            vs = {"stability": b.get("stability", g.get("stability", base["stability"])),
                  "similarity_boost": base["similarity_boost"],
                  "speed": b.get("speed", g.get("speed", base["speed"]))}
            body = {"text": tts_text(b), "model_id": model, "language_code": language,
                    "seed": seed, "voice_settings": vs}
            # Contexto de los vecinos: mantiene la continuidad de entonación entre bloques.
            if i:
                body["previous_text"] = blocks[i - 1]["text"]
            if i + 1 < len(blocks):
                body["next_text"] = blocks[i + 1]["text"]
            try:
                audio = _post(f"/v1/text-to-speech/{voice['voice_id']}?output_format=mp3_44100_192", body, key)
            except RuntimeError as e:
                if "previous_text" in str(e) or "next_text" in str(e):
                    body.pop("previous_text", None); body.pop("next_text", None)
                    audio = _post(f"/v1/text-to-speech/{voice['voice_id']}?output_format=mp3_44100_192", body, key)
                else:
                    sys.exit(f"{b['id']}: {e}")
            raw.write_bytes(audio)
            _to_wav(raw, wav)
        if wav.exists():
            d = _dur(wav)
            total += d
            win = b.get("end", 0) - b.get("start", 0)
            flag = "—" if win <= 0 else ("OK" if d <= win else "LARGO")
            wps = len(b["text"].split()) / d if d else 0
            print(f"{flag:5} {b['id']}  {d:5.2f}s  ventana {win:5.2f}s  {wps:3.1f} pal/s  "
                  f"[{','.join(b.get('tags') or [])}] {b['text']}")
    print(f"total voz: {total:.2f}s")


# ───────────────────────────── sfx ─────────────────────────────

def cmd_sfx(args: list[str]) -> None:
    man = json.loads(Path(args[0]).read_text())
    out = Path(args[1]).resolve()
    ids = args[2:]
    out.mkdir(parents=True, exist_ok=True)
    (out / "raw").mkdir(exist_ok=True)
    key = _key()
    cat_path = out / "catalogo.json"
    cat = json.loads(cat_path.read_text()) if cat_path.exists() else {}
    for s in man["sfx"]:
        if ids and s["id"] not in ids:
            continue
        if not ids and (out / f"{s['id']}.wav").exists():
            continue
        body = {"text": s["prompt"], "duration_seconds": s["dur"], "prompt_influence": s.get("influence", 0.6),
                "model_id": man.get("model_id", MODELO_SFX)}
        if s.get("loop"):
            body["loop"] = True
        raw = out / "raw" / f"{s['id']}.mp3"
        raw.write_bytes(_post("/v1/sound-generation", body, key))
        _to_wav(raw, out / f"{s['id']}.wav", trim_tail=not s.get("loop"), gain_db=s.get("gain_db", 0), peak=-3.0)
        cat[s["id"]] = {"file": f"{s['id']}.wav", "dur": round(_dur(out / f"{s['id']}.wav"), 3),
                        "volume": s.get("volume", 0.4), "uso": s["uso"], "prompt": s["prompt"]}
        print(f"{s['id']:14} {cat[s['id']]['dur']:5.2f}s  {s['uso']}")
    cat_path.write_text(json.dumps(cat, ensure_ascii=False, indent=2))


# ───────────────────────────── música ─────────────────────────────

def cmd_musica(args: list[str]) -> None:
    out = Path(args[0]).resolve()
    opt = {args[i][2:]: args[i + 1] for i in range(1, len(args) - 1, 2)}
    out.mkdir(parents=True, exist_ok=True)
    body = {"prompt": opt["prompt"], "music_length_ms": int(opt["ms"]), "force_instrumental": True}
    if "model" in opt:
        body["model_id"] = opt["model"]
    f = out / f"{opt['id']}.mp3"
    f.write_bytes(_post("/v1/music", body, _key(), timeout=600))
    meta = {"id": opt["id"], "prompt": opt["prompt"], "bpm_pedido": int(opt.get("bpm", 0)) or None,
            "duracion": round(_dur(f), 3), "fuente": "ElevenLabs /v1/music, instrumental",
            "nota": "Medir el BPM real y el primer beat con `run.sh beats` antes de fijar la grilla."}
    (out / f"{opt['id']}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2))
    print(json.dumps(meta, ensure_ascii=False, indent=2))


def main() -> None:
    if len(sys.argv) < 3:
        sys.exit(__doc__)
    cmd, args = sys.argv[1], sys.argv[2:]
    {"voz": cmd_voz, "sfx": cmd_sfx, "musica": cmd_musica}.get(cmd, lambda a: sys.exit(__doc__))(args)


if __name__ == "__main__":
    main()
