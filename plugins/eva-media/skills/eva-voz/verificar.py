"""Transcribe cada bloque de voz con faster-whisper (local, CPU) y lo compara con el guion.
Atrapa etiquetas leídas en voz alta ("excited", "pausa"), siglas deletreadas y palabras cambiadas.
Escribe voz/palabras.json: tiempo de cada palabra RELATIVO al inicio del bloque (para sincronizar escenas)."""
import difflib, json, re, sys, unicodedata
from pathlib import Path
from faster_whisper import WhisperModel

proj = Path(sys.argv[1]).resolve()
g = json.loads((proj / "voz" / "guion.json").read_text())
m = WhisperModel("small", device="cpu", compute_type="int8")

def norm(s):
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9ñ ]+", " ", s).split()

bad = 0
words = {}
for b in g["blocks"]:
    wav = proj / "assets" / "voz" / f"{b['id']}.wav"
    if not wav.exists():
        continue
    segs = list(m.transcribe(str(wav), language=g.get("language_code", "es"), beam_size=5, word_timestamps=True)[0])
    heard = " ".join(s.text.strip() for s in segs)
    words[b["id"]] = [[w.word.strip(), round(w.start, 2)] for s in segs for w in s.words]
    r = difflib.SequenceMatcher(None, norm(b["text"]), norm(heard)).ratio()
    flag = "OK " if r >= 0.85 else "REV"
    bad += r < 0.85
    print(f"{flag} {b['id']} {r:.2f}  oído: {heard}")
(proj / "voz" / "palabras.json").write_text(json.dumps(words, ensure_ascii=False))
print(f"{bad} bloque(s) a revisar (ratio < 0,85): escuchar y, si hace falta, cambiar ortografía o --seed")
