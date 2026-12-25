"""Mide el tempo real y la grilla de beats de una pista: B(k) = offset + periodo·k (segundos)."""
import sys
import librosa
import numpy as np

y, sr = librosa.load(sys.argv[1], sr=22050, mono=True)
tempo, beats = librosa.beat.beat_track(y=y, sr=sr, units="time")
tempo = float(np.atleast_1d(tempo)[0])
period = 60.0 / tempo
# Ajuste lineal de los beats detectados: offset robusto aunque falten algunos.
k = np.round((beats - beats[0]) / period)
slope, icpt = np.polyfit(k, beats, 1)
off = icpt % slope
print(f"tempo {60/slope:.2f} BPM · periodo {slope:.4f}s · primer beat {off:.4f}s · beats detectados {len(beats)}")
print(f"B(k) = {off:.4f} + {slope:.4f}·k")
