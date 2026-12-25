---
name: eva-voz
description: Genera el audio de un video con ElevenLabs — voz en off dirigida escena por escena con etiquetas de emoción, efectos de sonido (clics, pops, whooshes, timbre, notificaciones, cierre de logo) y cama musical — y lo verifica con Whisper local (que no lea las etiquetas ni cambie palabras), con tiempos por palabra para sincronizar escenas y la grilla de beats de la música. Úsala cuando un video lleve voz, sonido o música, o cuando pidan «generar la voz», «la locución», «el guion de voz», «los sonidos» o «la música».
argument-hint: "<proyecto o guion>"
allowed-tools: Bash, Read, Write, Edit
---

# eva-voz — voz, efectos y música con ElevenLabs

```
guion por escena ──► voz dirigida ──► verificar (Whisper) ──► palabras.json ──► tiempos de escena
```

`run.sh` toma la clave de `$ELEVENLABS_API_KEY` o del llavero (`eva/elevenlabs/api-key`). Nunca la veas ni la
escribas. Si falta: `/eva-media:setup`.

## Las trampas, primero

| Trampa | Qué pasa | Qué hacer |
|---|---|---|
| **Siglas y marcas en mayúsculas** | Pueden salir deletreadas | En el texto de voz se escriben como se pronuncian; en pantalla va la grafía correcta |
| **Voz plana** | Todos los bloques con la misma energía suenan a lectura | Dirección por escena: `direccion` en el guion y `tags` por bloque |
| **Etiquetas leídas en voz alta** | Pasa si la etiqueta es rara o va pegada a una palabra | Usar las de la tabla de abajo. `verificar` lo detecta |
| **Sinalefa mal oída** | «Suena en el…» sale «Suenen el» | Si `verificar` marca REV: escucharlo primero; si suena mal, otra `--seed` o reescribir |
| **Bloques largos** | Más de ~6 s ata la escena y no se puede re-temporizar | Una idea por bloque (2–6 s) |
| **Huecos entre bloques** | Más de ~0,3 s de silencio baja la energía | Encadenar con 0,15–0,3 s; la pausa larga, solo antes del remate |
| **SFX muy bajos** | Algunos llegan a −40 dB y el recorte de silencio se los come | El script normaliza a −3 dBFS **antes** de recortar. No quitarlo |
| **Subir `speed` para acelerar** | En `eleven_v4`, 1,08 y 1,15 dieron la misma duración | La chispa sale de las etiquetas, los «¡!» y los huecos cortos |
| **BPM pedido ≠ BPM real** | Se pidió 124 y salió 123,09 | Medir con `beats` y usar esa grilla |

## La voz

Sale de `voice` en el guion o, si no está, de `voz` en tu `marca.json` (`eva-media marca`). Sin ninguna de las
dos, el script se detiene. Cambiar la voz de una marca es decisión de la persona: no improvises.

**Una voz de la Voice Library se agrega a «My Voices»** de la cuenta cuya clave usas antes de generar. Revisa ahí
su licencia y su aviso de retiro.

## Dirección por escena

Etiquetas probadas en español con `eleven_v4`:

| Momento | Tags | Cómo suena |
|---|---|---|
| Hook, pregunta que engancha | `curious` | intriga, sube al final |
| Lanzamiento, reveal | `excited` | sonrisa, energía alta |
| Producto en acción | `confident` | segura, ágil |
| Un giro o un «¿y si…?» | `playful` | ligera |
| Cierre de una idea | `warm` | cálida, baja un poco |
| Resultado o beneficio | `cheerful` | alegre |
| Seguridad, privacidad | `confident` o `calm` | firme, pausada |
| CTA final | `excited` | alta, con orgullo |

Una emoción por bloque, y alterna la energía entre escenas. Los «…» producen una pausa corta.

## Paso 1 — Guion

`<proyecto>/voz/guion.json`:

```json
{
  "direccion": {"s1 hook": "intriga que sube y remata con chispa"},
  "blocks": [
    {"id": "b01", "escena": "s1 hook", "tags": ["curious"], "text": "Tus clientes ya no solo escriben…"},
    {"id": "b02", "escena": "s1 hook", "tags": ["excited"], "text": "¡También te llaman!"}
  ]
}
```

Opcionales: `voice`, `model_id`, `language_code`, `stability` y `speed`; los dos últimos también por bloque.
`start`/`end`, en segundos absolutos, se agregan **después** de medir. Frases cortas, en segunda persona, y
cifras solo si son reales.

## Paso 2 — Generar y verificar

```bash
R="${CLAUDE_SKILL_DIR}/run.sh"
$R voz .                 # genera los que faltan
$R voz . b04 --seed 11   # regenera uno
$R verificar .           # Whisper local, en CPU
```

- `voz` deja el crudo en `voz/raw/<id>.mp3` y el recortado en `assets/voz/<id>.wav` (48 kHz mono).
- `verificar` marca REV por debajo de 0,85 de parecido y escribe **`voz/palabras.json`**: el tiempo de cada palabra
  desde el inicio del bloque. Escucha un REV antes de tocarlo: Whisper `small` también se equivoca.
- Al rehacer una voz, mueve la anterior a `voz/v<N>/` en vez de pisarla.

## Paso 3 — Fijar los tiempos

1. `$R beats <cama>.mp3` → `B(k) = offset + periodo·k`.
2. Encadena los bloques y pon cada corte de escena en el beat que sigue al último bloque de la escena.
3. Escribe `start`/`end` en el guion. Ritmo: 2,8–3,4 palabras/s; el remate puede bajar a ~2,3.

## Efectos y música

```bash
$R sfx base <dir>                  # librería incluida: 15 efectos
$R sfx base <dir> click ding       # solo esos
$R sfx <manifiesto.json> <dir>     # los tuyos, con el formato de sfx-base.json
$R musica <dir> --id cama --bpm 124 --ms 60000 --prompt "… instrumental, leaving room for a voice-over"
```

Ids incluidos: `click`, `tap`, `pop`, `whoosh`, `whoosh-in`, `ding`, `notif`, `ring`, `ring-short`, `hangup`,
`typing`, `counter`, `riser`, `logo-hit`, `voice-wave`. `catalogo.json` guarda duración, volumen sugerido y uso.

Cada generación consume créditos de la cuenta: genera la librería una vez y reutilízala.
