---
name: setup
description: Prepara una computadora para usar eva-media — programas, claves de OpenAI y ElevenLabs, y la marca propia (colores, estilo visual y voz). Úsala al instalar el plugin, cuando falte una clave o un programa, o para definir o cambiar la marca.
argument-hint: "[marca]"
allowed-tools: Bash, Read, Write, Edit
---

# setup — eva-media listo para usar

Comprueba cada paso y sigue con lo que falte. Instala solo lo de las skills que la persona vaya a usar. Los
comandos con `sudo` los corre ella, con `!` delante. Con `marca`, ve directo al paso 3.

## 1. Programas

| Programa | Para | Linux (Debian/Ubuntu) | macOS |
|---|---|---|---|
| `python3` ≥ 3.10 | todas | `sudo apt install python3` | `brew install python` |
| `ffmpeg` | `eva-voz`, `eva-video`, `eva-transcripcion` | `sudo apt install ffmpeg` | `brew install ffmpeg` |
| `uv` | `eva-video`, `eva-transcripcion` y verificar la voz | `curl -LsSf https://astral.sh/uv/install.sh \| sh` | igual |

`eva-video` y `eva-transcripcion` trabajan en local y no necesitan claves.

## 2. Claves

Cada quien usa las suyas, y paga su consumo. **Nunca pidas una clave por el chat.**

| Skill | Clave | Dónde se crea |
|---|---|---|
| `eva-imagen` | `eva/openai/api-key` | <https://platform.openai.com/api-keys> |
| `eva-voz` | `eva/elevenlabs/api-key` | <https://elevenlabs.io/app/settings/api-keys> (Text to Speech, Sound Effects y Music) |

Con [agent-secrets](https://github.com/EVA-Organization/agent-secrets), que las guarda en el llavero del sistema:

```bash
command -v secret || { git clone https://github.com/EVA-Organization/agent-secrets ~/.local/share/agent-secrets && ~/.local/share/agent-secrets/install.sh; }
secret check eva/openai/api-key || secret set eva/openai/api-key --why "GPT Image. platform.openai.com › API keys"
```

Antes de instalar agent-secrets, dile que también agrega sus reglas de uso a `~/.claude/CLAUDE.md`, y espera su visto
bueno. `secret set` abre un diálogo donde la persona pega el valor. Si ya la tiene con otro nombre, exporta
`EVA_MEDIA_OPENAI_SECRET` o `EVA_MEDIA_ELEVENLABS_SECRET`. Sin agent-secrets, sirven `OPENAI_API_KEY` y
`ELEVENLABS_API_KEY` en el entorno.

## 3. Marca

```bash
eva-media marca         # cuál se usa hoy
eva-media marca init    # crea ~/.config/eva-media/marca.json
```

Pregunta colores, estilo y voz, y edita ese archivo:

- **`imagen.base` y `imagen.fondo`**: en inglés, con los colores en hexadecimal y su nombre.
- **`imagen.estilos`**: opcional; reemplaza el texto de `ilustracion`, `3d`, `producto` o `escena`.
- **`voz.voice`**: nombre y `voice_id` de una voz agregada a «My Voices» en esa cuenta de ElevenLabs.

Si ya hay una marca hecha: `eva-media marca instalar <archivo>`. Para trabajar con varias, `EVA_MEDIA_MARCA=<archivo>`.

## 4. Verificar

```bash
eva-media imagen "a ceramic cup" --out prueba.png --dry-run    # no gasta
```

Ofrece una imagen en `--quality low` o un efecto (`eva-media voz sfx base <dir> click`) como prueba real: gasta
centavos de su cuenta, así que espera su visto bueno. Reporta qué quedó listo y qué falta.
