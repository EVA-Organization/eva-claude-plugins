---
name: eva-imagen
description: Genera imágenes con GPT Image (OpenAI) y la línea visual de tu marca — ilustraciones, renders 3D, mockups de producto, escenas de negocios y objetos recortados con fondo transparente — en cualquier proporción, a partir de un prompt y de imágenes de referencia. Úsala cuando pidan crear o generar una imagen, un visual, un fondo, un objeto o una ilustración para un video, un post, un correo o una presentación, o la variante de una imagen para otro formato.
argument-hint: "<qué se tiene que ver> [formato]"
allowed-tools: Bash, Read
---

# eva-imagen

```bash
I="${CLAUDE_SKILL_DIR}/run.sh"
$I "<prompt en inglés>" --out assets/visual.png --aspect 4:5 --estilo ilustracion
$I "…" --out assets/visual-16x9.png --aspect 16:9 --ref assets/visual.png     # el mismo, otro formato
$I "…" --out assets/objeto.png --aspect 1:1 --estilo 3d --transparente        # objeto recortado
$I "…" --out x.png --dry-run                                                  # ver el pedido sin gastar
```

La clave sale de `$OPENAI_API_KEY` o del llavero (`eva/openai/api-key`). Si falta: `/eva-media:setup`.
La línea visual sale de `imagen` en tu `marca.json` (`eva-media marca`); sin ella se usa una neutra.

## Reglas

1. **La imagen no lleva texto ni logo.** Los pone la plantilla o la composición: un logo nunca se
   dibuja con IA. El script ya lo pide en cada prompt.
2. **Un visual por formato.** Recortar un 9:16 a 16:9 deja al sujeto fuera. Genera uno, y los demás con
   `--ref` a ese y «same scene, only the framing changes».
3. **Prompt concreto:** sujeto, acción, encuadre y dónde va el espacio vacío para el texto. La paleta, la
   luz y lo que hay que evitar ya van incluidos; con `--estilo libre` no se agrega la línea visual.
4. **Borrador en `--quality low`,** final en `high`. Pasa de tres variantes solo si la persona lo pide.
5. **Míralo antes de entregarlo** con Read: letras inventadas, manos, pantallas ilegibles, sujeto cortado.
6. **Personas reales:** no uses su foto como referencia para cambiarles la cara, el cuerpo o ponerlas donde no
   estuvieron. Una escena con gente inventada no se presenta como un cliente real.

| `--estilo` | Para |
|---|---|
| `ilustracion` | Conceptos, blog, correos |
| `3d` | Objetos e iconos; combina con `--transparente` |
| `producto` | Teléfono con chat y tarjetas abstractas. Si se tiene que leer la interfaz, usa una captura real |
| `escena` | Foto de un negocio pequeño |
| `libre` | Todo lo demás |

**Costo de salida** a 1024×1024, según OpenAI el 2026-12-25: `low` US$ 0,025 · `medium` US$ 0,043 ·
`high` US$ 0,053. Las referencias se cobran aparte. Cada corrida imprime lo que gastó en salida.

**Modelo:** `gpt-image-2.6-flare`, rápido y realista. Para más detalle,
`--model gpt-image-2.6-sunburst`, que tarda unas tres veces más.

Cada imagen deja su `.prompt.txt` al lado: va a git junto con ella.
