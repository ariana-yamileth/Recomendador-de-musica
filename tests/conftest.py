import sys
from datetime import datetime
from pathlib import Path

import mongomock
import pytest

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ))
sys.path.insert(0, str(RAIZ / "scripts"))   # para importar generar_datos


@pytest.fixture(scope="session")
def datos_generados():
    from generar_datos import construir_datos
    return construir_datos()


@pytest.fixture
def db():
    """Base en memoria con un conjunto pequeño y conocido."""
    d = mongomock.MongoClient().musica
    d.artistas.insert_many([
        {"_id": 1, "nombre": "Artista Uno", "generos": ["Rock"], "pais": "México", "oyentes_mensuales": 1000},
        {"_id": 2, "nombre": "Artista Dos", "generos": ["Pop"], "pais": "México", "oyentes_mensuales": 2000},
    ])
    d.canciones.insert_many([
        {"_id": 1, "titulo": "Uno", "artista_id": 1, "artista": "Artista Uno", "genero": "Rock", "duracion_seg": 200, "anio": 2000},
        {"_id": 2, "titulo": "Dos", "artista_id": 1, "artista": "Artista Uno", "genero": "Rock", "duracion_seg": 200, "anio": 2001},
        {"_id": 3, "titulo": "Tres", "artista_id": 2, "artista": "Artista Dos", "genero": "Pop", "duracion_seg": 200, "anio": 2002},
    ])
    d.usuarios.insert_many([{"_id": i, "nombre": f"U{i}", "correo": f"u{i}@x.com", "edad": 20,
                             "ciudad": "Puebla", "generos_favoritos": ["Rock"]} for i in (1, 2, 3)])
    d.reproducciones.insert_many([
        {"usuario_id": 1, "cancion_id": 1, "artista_id": 1, "genero": "Rock", "calificacion": 4, "fecha": datetime(2026, 1, 1)},
        {"usuario_id": 1, "cancion_id": 2, "artista_id": 1, "genero": "Rock", "calificacion": 5, "fecha": datetime(2026, 1, 2)},
        {"usuario_id": 2, "cancion_id": 1, "artista_id": 1, "genero": "Rock", "calificacion": 3, "fecha": datetime(2026, 1, 3)},
    ])
    return d


CLAVE_PRUEBA = "clave-de-prueba-0123456789"


@pytest.fixture
def cliente(db, monkeypatch):
    """Cliente de la API que ya envía la clave de API (las escrituras la exigen)."""
    from fastapi.testclient import TestClient
    from app import main
    monkeypatch.setattr(main, "bd", lambda: db)
    monkeypatch.setenv("API_KEY", CLAVE_PRUEBA)
    return TestClient(main.app, raise_server_exceptions=False, headers={"X-API-Key": CLAVE_PRUEBA})


def nueva_cancion(**cambios):
    base = {"titulo": "Nueva", "artista_id": 1, "genero": "Rock", "duracion_seg": 200, "anio": 2024}
    return {**base, **cambios}
