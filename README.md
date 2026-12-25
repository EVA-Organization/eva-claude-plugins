# eva-claude-plugins

Plugins públicos de Claude Code de [EVA](https://eva-agent.com).

## eva-media

| Skill | Qué hace | Necesita |
|---|---|---|
| `/eva-media:eva-imagen` | Imágenes con GPT Image: ilustración, 3D, producto, escena; cualquier formato, referencias y fondo transparente | Clave de OpenAI |
| `/eva-media:eva-voz` | Voz en off dirigida por escena, efectos y música; verificación con Whisper | Clave de ElevenLabs |
| `/eva-media:eva-video` | Lee un video: un fotograma por segundo, en orden | Nada, corre en local |
| `/eva-media:eva-transcripcion` | Transcribe y revisa una grabación | Nada, corre en local |
| `/eva-media:setup` | Programas, claves y tu marca | — |

Usas tus propias cuentas y tu propia marca. Las claves viven en el llavero de tu sistema.

## Instalar

```bash
claude plugin marketplace add EVA-Organization/eva-claude-plugins
claude plugin install eva-media@eva-public
```

Después, en una sesión nueva de Claude Code: `/eva-media:setup`.

Probado en Linux. macOS debería funcionar, pero todavía no se ha probado.

## Desarrollo

```bash
python3 scripts/check.py        # secretos, rutas de una máquina, datos internos
python3 plugins/eva-media/tests/test_eva_media.py
python3 scripts/validate.py     # claude plugin validate --strict
```

## Licencia

[MIT](LICENSE) para el código. El nombre y el logo de EVA no están incluidos en esa licencia.
