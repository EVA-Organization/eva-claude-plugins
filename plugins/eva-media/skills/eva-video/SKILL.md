---
name: eva-video
description: Observa un video (mp4, mov, webm, mkv — grabaciones de pantalla, demos, bugs reportados por un cliente, reuniones de Meet/Zoom) extrayendo UN fotograma por segundo con ffmpeg en local y leyéndolos en orden, por lotes, con su marca `[hh:mm:ss]`. Marca los segundos visualmente idénticos al anterior para no gastar lectura en pantallas quietas, deja un `index.tsv` con segundo→archivo y escribe `observaciones.md` con lo visto en cada segundo. Úsala cuando pidan ver, revisar, analizar o describir un video, entender qué pasa en una grabación de pantalla, reproducir un bug a partir de un video, o sacar los pasos de una demo. Para lo que se DICE en el video, combinarla con `/eva-transcripcion`.
argument-hint: <ruta/al/video> [--start S] [--end S] [--width 1280] [--all] [--pregunta "qué buscar"]
allowed-tools: Bash, Read, Write
---

# eva-video — un fotograma por segundo, observado en orden

Claude no lee video: lee imágenes. Esta skill convierte el video en **un fotograma por segundo**
(`f_<segundo>.jpg`), y Claude los lee en orden y anota qué ve en cada uno. El video no sale de la
máquina: `ffmpeg` corre en local.

Lo que pasa **entre** dos segundos (una animación, un clic rápido, un toast que dura medio segundo)
puede no aparecer. Si algo importa y no se ve, se acota el tramo y se pide más densidad: ver
«Más de 1 fps en un tramo».

## Las trampas, primero

| Trampa | Qué pasa | Qué hacer |
|---|---|---|
| **El costo de leer imágenes** | Cada fotograma leído cuesta ~1.200 tokens a 1280×720 (ancho × alto ÷ 750). Un video de 10 min son 600 fotogramas: ≈ 740k tokens si se leen todos | Por defecto los lotes **omiten los repetidos** (pantalla quieta). Videos largos: preguntar qué se busca y acotar con `--start/--end`. El script se niega a pasar de `--max-frames` (1.800 = 30 min) sin `--force` |
| **Los repetidos no son "nada pasó"** | Con `--threshold 1.0` (diff medio 0–255 sobre una miniatura gris de 64×64), el parpadeo del cursor o un reloj que avanza **no** cuentan como cambio | Si lo que se busca es un detalle chico (un número que cambia, un badge), bajar el umbral a `0.3` o usar `--all` en ese tramo |
| **Texto ilegible** | A 1280 px de ancho una grabación de pantalla 4K pierde la letra chica | Re-extraer el tramo con `--width 1920` (o el ancho original) |
| **Nombre de archivo = segundo absoluto** | `f_000083.jpg` es el segundo 83 del video aunque se haya extraído con `--start 60`. Verificado con un `testsrc` (que dibuja el contador) | Citar siempre por la marca `[hh:mm:ss]` del índice |
| **Re-extraer pisa la observación** | `extract` se niega si el directorio ya tiene contenido | Para retomar: `batches <dir>`. Para rehacer: `--force` (borra el directorio, también `observaciones.md`) |
| **Datos personales** | Una grabación de un sistema o de un chat trae nombres, teléfonos y cédulas de clientes reales | Los fotogramas se quedan junto al video. **No commitearlos** en ningún repo ni subirlos a nada. En `observaciones.md`, no transcribir datos personales salvo que hagan falta para el objetivo |

## Cómo correrlo

```bash
"${CLAUDE_SKILL_DIR}/run.sh" extract "<ruta/al/video.mp4>"
```

| Opción | Default | Para qué |
|---|---|---|
| `--start S` / `--end S` | todo | Acotar a un tramo, en segundos |
| `--width N` | 1280 | Ancho máximo del fotograma (nunca se agranda) |
| `--threshold X` | 1.0 | Diff medio bajo el cual el segundo se marca repetido |
| `--batch N` | 10 | Fotogramas por lote de lectura |
| `--all` | no | Incluir los repetidos en los lotes |
| `-o DIR` | `<video>.frames/` | Directorio de salida |
| `--max-frames N` | 1800 | Tope de seguridad |

`uv` resuelve Pillow de forma efímera. `ffmpeg` y `ffprobe` vienen del sistema. Un video de 11 s a 1080p se extrae en 0,2 s: la extracción nunca es el cuello de
botella, la lectura sí.

### Qué produce

```
<video>.frames/
├── f_000000.jpg … f_NNNNNN.jpg   # un fotograma por segundo; el número es el segundo
├── index.tsv                     # sec, time, file, diff, same_as  (same_as = segundo del que es copia)
├── meta.json                     # origen, resolución, duración, parámetros, distintos/repetidos
└── observaciones.md              # lo escribe Claude al observar (fase 2)
```

Al terminar imprime los **lotes**, con la ruta de cada fotograma en orden. Para volver a verlos
(otra sesión, otro tamaño de lote, o con los repetidos):

```bash
"${CLAUDE_SKILL_DIR}/run.sh" batches "<video>.frames" [--batch 20] [--all]
```

## La observación (fase 2)

1. **Saber qué se busca.** Si el pedido no lo dice y el video pasa de ~3 min (más de 180
   fotogramas distintos), preguntar antes de leer: "¿qué buscas en el video?" o "¿algún tramo en
   particular?". Un bug reportado se suele resolver en 20 segundos de video, no en 10 minutos.
2. **Leer lote por lote, en orden.** Todos los `Read` de un lote van **en el mismo mensaje**, en
   paralelo. No saltar lotes: el contexto de lo que pasó antes es lo que da sentido al fotograma.
3. **Anotar después de cada lote** en `observaciones.md`. Primero una línea por segundo distinto,
   y después los repetidos agrupados en un rango:

   ```markdown
   # Observaciones — <video>
   **Objetivo:** <qué se buscaba>   ·   **Extraído:** 1 fps, 1280 px, 312 fotogramas (148 distintos)

   - **[00:00:00]** Login del sistema, campo email vacío.
   - **[00:00:01–00:00:04]** sin cambios.
   - **[00:00:05]** Live chat, conversación de "Juan P." abierta; el input muestra «Escribe…».
   - **[00:00:06]** ⚠️ Toast rojo arriba a la derecha: «Error al enviar (500)».
   ```

   - **Describir lo que se ve, no lo que se supone.** «El botón está gris» es un hecho; «el botón
     está deshabilitado porque falta permiso» es una hipótesis y se marca como tal.
   - Citar textual el texto en pantalla que importe (errores, URLs, valores), entre «».
   - Marcar con ⚠️ los segundos relevantes para el objetivo, para encontrarlos al resumir.
4. **Cerrar con un resumen** al usuario: qué pasa en el video, los momentos clave con su marca
   `[hh:mm:ss]`, y lo que **no** se pudo ver (tramos ilegibles o cambios entre segundos).

### Más de 1 fps en un tramo

Cuando lo importante pasa entre dos segundos (un menú que se abre y se cierra, un toast fugaz),
extraer solo ese tramo a mayor densidad, en un directorio aparte y **sin** el script, porque el
script nombra por segundo:

```bash
ffmpeg -hide_banner -loglevel error -ss 65 -to 68 -i "<video>" \
  -vf "fps=4,scale='min(1280,iw)':-2" -q:v 3 "<video>.frames/zoom_65s/z_%03d.jpg"
# z_001 = 65,00 s, z_002 = 65,25 s… (archivo n → 65 + (n-1)/4)
```

Hay que crear `zoom_65s/` antes de correr el comando. En `observaciones.md`, anotar que ese tramo
se vio a 4 fps.

## Con audio

Si el video tiene voz (una reunión, una demo narrada), lo que se dice lo saca
`/eva-transcripcion <video>`. Las dos salidas comparten las marcas `[hh:mm:ss]`, así que se pueden
cruzar: «en [00:03:12] dice "acá falla" y en pantalla aparece el toast de error».

## Estructura

```
eva-video/
├── SKILL.md      # este archivo
├── run.sh        # uv run efímero con Pillow
└── frames.py     # extract | batches: ffmpeg 1 fps, índice, detección de repetidos, lotes
```
