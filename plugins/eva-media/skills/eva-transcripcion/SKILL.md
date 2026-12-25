---
name: eva-transcripcion
description: Transcribe la grabación de una reunión (mp4, m4a, wav, webm de Meet/Zoom/Teams) con faster-whisper `large-v3` en LOCAL — GPU NVIDIA o CPU —, sin mandar el audio a ningún servicio. Deja la salida cruda intacta en `.segments.jsonl`, marca las alucinaciones de Whisper (loops de repetición, silencio transcrito) y produce un `.md` revisado con marcas `[hh:mm:ss]`, correcciones de léxico del dominio documentadas y tramos poco fiables señalados. Úsala cuando pidan transcribir una reunión, una llamada o un video, sacar el texto de una grabación.
argument-hint: <ruta/al/video-o-audio> [--vocab "Nombre1, Nombre2, términos"] [--device auto|cuda|cpu] [--model large-v3]
allowed-tools: Bash, Read, Write, Edit
---

# eva-transcripcion — grabación → transcripción revisada, en local

El audio de una reunión suele ser información confidencial. **No sale de la
máquina**: el modelo corre local con `faster-whisper`. La skill tiene dos fases, y la segunda
no es opcional.

1. **Transcribir**, con el script. Da la salida cruda y la lista de tramos sospechosos.
2. **Revisar**: leer la transcripción entera, corregir el léxico del dominio, eliminar las
   alucinaciones y re-renderizar. Una transcripción sin revisar trae errores como «cactus» por
   «capturas», «en caso Hando» por «casos handoff» y loops inventados. Si el resumen se escribe sobre
   eso, los hereda.

## Las trampas, primero

| Trampa | Qué pasa | Qué hacer |
|---|---|---|
| **La GPU no inicializa después de suspender el equipo** | `RuntimeError: CUDA failed with error unknown error`. `nvidia_uvm` queda roto tras suspender | El script cae solo a CPU. Para recuperar la GPU: `sudo rmmod nvidia_uvm && sudo modprobe nvidia_uvm` en **una terminal propia**; `! sudo …` no sirve, porque no tiene TTY para la contraseña. Si `rmmod` responde *in use*, reiniciar |
| **El sandbox de Claude Code no deja ver la GPU** | `CUDA-capable device(s) is/are busy or unavailable` | Correr `run.sh` con el sandbox deshabilitado |
| **`libcublas.so.12 is not found`** | Con `uv run --with`, las ruedas de NVIDIA viven en un overlay que `site-packages` no lista | Resuelto en el script: busca las librerías por el módulo `nvidia.cublas` y se re-ejecuta con `LD_LIBRARY_PATH` (dlopen solo lo lee al arrancar el proceso) |
| **Alucinaciones de Whisper** | Repite una frase en loop sobre tramos confusos: *«se le brindó, o se le brindó, o se le brindó…»* | El script las lista como `repetición ×N`. Se eliminan con `drop` y se declara en el `.md` qué tramo quedó sin transcribir |
| **La elisión del español** | *el·agente* sale como «la gente» o «la agencia» | Revisar cada ocurrencia en contexto. **Nunca** un reemplazo global a ciegas: «la gente» también existe |
| **Sin diarización** | El modelo no distingue quién habla | Atribuir por contexto en el resumen, no en la transcripción. Si no hay forma de saberlo, no inventar |
| **Nombres propios** | Salen con variantes (Denys/Dennis, Johnny/Joni) o mal oídos (*abril* por *Gabriel*) | Pasarlos en `--vocab` **antes** de transcribir. Es el `initial_prompt` del modelo y mejora el reconocimiento |

## Cómo correrlo

```bash
"${CLAUDE_SKILL_DIR}/run.sh" transcribe \
  "<ruta/al/video.mp4>" \
  --vocab "Acme, handoff, cartera, Nombre Apellido" \
  --title "Reunión de seguimiento (28-09-2026)"
```

- `uv` resuelve todo de forma efímera: `faster-whisper` y las ruedas `nvidia-cublas-cu12` y
  `nvidia-cudnn-cu12`. No hace falta tener el CUDA toolkit instalado.
- Los modelos quedan en `~/.cache/huggingface/hub`. La primera corrida baja ~3 GB.
- `-o <ruta/base>` cambia dónde se escriben las salidas. Por defecto van junto al video, con el
  mismo nombre.
- La salida cruda **no se pisa**: si ya existe el `.jsonl`, el script se niega a sobrescribirlo.
  Para corregir se usa `render`; para rehacer la transcripción, `--force`.
- `--device auto` (default) intenta la GPU y cae a CPU si falla.

**Tiempos de referencia** (RTX 4060 8 GB, 24 núcleos):

| Dispositivo | Audio | Tiempo | Fecha |
|---|---|---|---|
| GPU `cuda float16` | 8 min 55 s | **34 s** (≈ 16× tiempo real) | 2026-09-30 |
| CPU `int8`, 20 hilos | 8 min 55 s | 195 s (≈ 2,7× tiempo real) | 2026-09-29 |

Para una reunión de una hora: ~4 min en GPU y ~22 min en CPU. En CPU conviene lanzarlo en segundo
plano (`run_in_background`).

### Qué produce

| Archivo | Qué es | ¿Se edita? |
|---|---|---|
| `<base>.segments.jsonl` | Un segmento por línea: `start`, `end`, `text`, `avg_logprob`, `no_speech_prob` | **Nunca.** Es la evidencia de lo que dijo el modelo |
| `<base>.meta.json` | Archivo de origen, duración, modelo, dispositivo, fecha, tiempo de cómputo | No |
| `<base>.md` | Cabecera con metadatos + bloques `**[hh:mm:ss]** texto` cada ~80 s | Se regenera con `render`; no se edita a mano |

Al terminar, el script imprime los **tramos a revisar**, con el `start` exacto de cada uno para
usarlo en `drop`:

```
2 tramo(s) a revisar:
  [00:02:07] start=127.46  repetición ×3 (probable alucinación): Hay una parte que sí me sale…
```

## La revisión (fase 2)

1. **Leer el `.md` completo.** No alcanza con mirar los tramos marcados: el detector solo encuentra
   loops y baja confianza, no palabras mal oídas.
2. **Armar `fixes.json`** junto al `.jsonl`:

   ```json
   {
     "title": "Reunión de seguimiento (28-09-2026)",
     "replace": [
       ["en caso Hando", "casos handoff"],
       ["me cambié de REC", "me cambié de red"],
       ["cactus", "capturas"]
     ],
     "drop": [127.46],
     "notes": "`en caso Hando`→`casos handoff`, `cactus`→`capturas`. Se eliminó el segmento alucinado de [00:02:07]: el tramo 00:02:07–00:02:41 queda sin transcribir.",
     "unreliable": "`[00:07:52]` «lo han dado manualmente» (probablemente «lo han pagado»)."
   }
   ```

   - `replace` se aplica **en orden** y por subcadena exacta. Conviene que cada patrón sea lo
     bastante largo para no pegarle a otra cosa: `"me cambié de REC"`, no `"REC"`.
   - `notes` va al recuadro de correcciones del `.md`. Hay que listar **cada** clase de corrección,
     para que quien cite la transcripción sepa qué se tocó.
   - `unreliable` son los tramos que no se pudieron resolver. Se marcan en vez de adivinar.
3. **Re-renderizar:**

   ```bash
   "${CLAUDE_SKILL_DIR}/run.sh" render \
     "<base>.segments.jsonl" --fixes "<base>.fixes.json"
   ```

4. **Verificar**: `Read` del `.md` final. La cabecera tiene que declarar las correcciones y los
   tramos poco fiables, y el recuento de sustituciones tiene que coincidir con lo esperado.

### Qué NO se corrige

- Muletillas, repeticiones naturales y frases mal construidas: es habla, no un texto editado.
- Datos que suenan raros pero se dijeron. Si alguien leyó una tabla en voz alta, los números se
  quedan.
- Lo que no se entiende: va a `unreliable`, no se reescribe con lo que «seguramente» dijo.

## Dónde dejar los archivos

- **Por defecto, junto al video** (típicamente `~/Downloads/`).
- **No commitear la transcripción ni el audio** en ningún repo sin que la persona lo pida: tiene
  datos personales de terceros.

## Estructura

```
eva-transcripcion/
├── SKILL.md         # este archivo
├── run.sh           # uv run efímero: faster-whisper + ruedas cuBLAS/cuDNN
└── transcribe.py    # subcomandos transcribe | render, detector de tramos sospechosos
```
