"""Pedido que arma `eva-imagen` y marca configurable, sin red ni clave."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "skills/eva-imagen"))
import imagen  # noqa: E402


PLUGIN = Path(__file__).resolve().parents[1]


class Request(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.saved = {k: os.environ.pop(k, None) for k in ("EVA_MEDIA_MARCA", "XDG_CONFIG_HOME")}
        self.addCleanup(self.restore)
        os.environ["XDG_CONFIG_HOME"] = tmp.name

    def restore(self) -> None:
        for key, value in self.saved.items():
            os.environ.pop(key, None)
            if value is not None:
                os.environ[key] = value

    def run_media(self, *args: str, **env: str) -> subprocess.CompletedProcess:
        return subprocess.run([str(PLUGIN / "bin/eva-media"), *args], capture_output=True, text=True, check=False,
                              env={**os.environ, **env})

    def test_la_marca_reemplaza_la_linea_neutra(self) -> None:
        args = imagen.parse(["a cup", "--out", "x.png", "--estilo", "escena"])
        self.assertIn(imagen.BASE, imagen.build(args)[1]["prompt"])
        (self.dir / "eva-media").mkdir()
        (self.dir / "eva-media/marca.json").write_text(json.dumps(
            {"imagen": {"base": "BASE. ", "fondo": "FONDO. ", "estilos": {"escena": "ESCENA. "}}}))
        self.assertTrue(imagen.build(args)[1]["prompt"].startswith("BASE. ESCENA. FONDO. a cup"))

    def test_marca_init_instalar_y_errores(self) -> None:
        self.assertEqual(self.run_media("marca", "init").returncode, 0)
        own = self.dir / "otra.json"
        own.write_text('{"nombre": "Acme"}')
        self.assertIn("anterior en", self.run_media("marca", "instalar", str(own)).stdout)
        self.assertIn("Acme", self.run_media("marca").stdout)
        self.assertNotEqual(self.run_media("marca", EVA_MEDIA_MARCA="/no/existe.json").returncode, 0)

    def test_voz_sin_marca_se_detiene(self) -> None:
        (self.dir / "p/voz").mkdir(parents=True)
        (self.dir / "p/voz/guion.json").write_text('{"blocks": [{"id": "b01", "text": "Hola"}]}')
        done = self.run_media("voz", "voz", str(self.dir / "p"), ELEVENLABS_API_KEY="x")
        self.assertNotEqual(done.returncode, 0)
        self.assertIn("Falta la voz", done.stderr)

    def test_medidas_dentro_de_los_limites(self) -> None:
        for aspect in ("1:1", "2:3", "3:2", "3:4", "4:3", "4:5", "5:4", "9:16", "16:9", "21:9", "3:1", "1:3"):
            for size in imagen.PIXELS:
                w, h = map(int, imagen.dimensions(aspect, size).split("x"))
                a, b = map(int, aspect.split(":"))
                with self.subTest(aspect=aspect, size=size):
                    self.assertEqual((w % 16, h % 16, w * b), (0, 0, h * a))
                    self.assertLessEqual(max(w, h), imagen.MAX_EDGE)
                    self.assertTrue(imagen.MIN_PIXELS <= w * h <= imagen.MAX_PIXELS)

    def test_rechaza_proporciones_imposibles(self) -> None:
        for aspect in ("4:1", "0:1", "ancho", "1000:999"):
            with self.subTest(aspect=aspect), self.assertRaises(SystemExit):
                imagen.dimensions(aspect, "1K")

    def test_generacion_y_edicion(self) -> None:
        endpoint, body = imagen.build(imagen.parse(["a cup", "--out", "x.webp", "--transparente"]))
        self.assertEqual((endpoint, body["background"], body["output_format"]), ("generations", "transparent", "webp"))
        self.assertNotIn(imagen.FONDO, body["prompt"])
        self.assertIn("no text", body["prompt"])
        with tempfile.NamedTemporaryFile(suffix=".png") as ref:
            ref.write(b"x")
            ref.flush()
            endpoint, body = imagen.build(imagen.parse(["a cup", "--out", "x.png", "--ref", ref.name]))
        self.assertEqual(endpoint, "edits")
        self.assertTrue(body["images"][0]["image_url"].startswith("data:image/png;base64,"))

    def test_jpg_transparente_no_existe(self) -> None:
        with self.assertRaises(SystemExit):
            imagen.build(imagen.parse(["a cup", "--out", "x.jpg", "--transparente"]))


if __name__ == "__main__":
    unittest.main()
