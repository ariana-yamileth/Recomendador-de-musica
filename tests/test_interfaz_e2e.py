"""Prueba de la interfaz en un DOM real (jsdom) contra la API real con datos en memoria.

Es OPCIONAL: necesita Node 18+ y `npm install` dentro de tests/e2e (se omite si no están).
"""
import importlib.util
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

E2E = Path(__file__).parent / "e2e"
CLAVE = "clave-e2e-0123456789"

pytestmark = pytest.mark.skipif(
    not shutil.which("node") or not (E2E / "node_modules" / "jsdom").exists() or not importlib.util.find_spec("uvicorn"),
    reason="requiere Node, 'npm install' en tests/e2e y uvicorn (prueba opcional de interfaz)")


def _puerto_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def test_la_interfaz_funciona_de_extremo_a_extremo():
    puerto = _puerto_libre()
    servidor = subprocess.Popen([sys.executable, str(E2E / "servidor_demo.py"), str(puerto), CLAVE],
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    try:
        for _ in range(200):                       # espera a que arranque (genera los datos en memoria)
            if servidor.poll() is not None:
                pytest.fail("el servidor de demostración terminó:\n" + servidor.stdout.read())
            try:
                socket.create_connection(("127.0.0.1", puerto), timeout=0.2).close()
                break
            except OSError:
                time.sleep(0.1)
        else:
            pytest.fail("el servidor de demostración no arrancó")
        r = subprocess.run(["node", "ui.mjs", f"http://127.0.0.1:{puerto}", CLAVE], cwd=E2E,
                           capture_output=True, text=True, timeout=240)
        assert r.returncode == 0, r.stdout + r.stderr
    finally:
        servidor.terminate()
        servidor.wait(timeout=10)
