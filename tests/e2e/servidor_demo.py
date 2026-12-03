"""Servidor de demostración para la prueba de interfaz: la API REAL de FastAPI con datos en memoria
(mongomock), sin tocar Atlas.   Uso: python servidor_demo.py PUERTO CLAVE_API"""
import os
import sys
from collections import defaultdict
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(RAIZ / "scripts"), str(RAIZ)]

import mongomock  # noqa: E402
import uvicorn  # noqa: E402
from generar_datos import construir_datos  # noqa: E402

from app import consultas, main  # noqa: E402


def crear_base(n_usuarios=150):
    """Catálogo completo y los primeros `n_usuarios` usuarios (el simulador es lento con 30,000 filas)."""
    db = mongomock.MongoClient().musica_recomendador
    artistas, canciones, usuarios, reproducciones = construir_datos()
    db.artistas.insert_many(artistas)
    db.canciones.insert_many(canciones)
    db.usuarios.insert_many([u for u in usuarios if u["_id"] <= n_usuarios])
    db.reproducciones.insert_many([r for r in reproducciones if r["usuario_id"] <= n_usuarios])
    db.contadores.insert_one({"_id": "canciones", "seq": max(c["_id"] for c in canciones)})
    return db


def top_canciones_simple(db, limite=10):
    """mongomock no soporta $round (Atlas sí): versión equivalente solo para esta demostración."""
    acum = defaultdict(list)
    for r in db.reproducciones.find():
        acum[r["cancion_id"]].append(r["calificacion"])
    filas = sorted(acum.items(), key=lambda x: (-len(x[1]), x[0]))[:limite]
    por_id = {c["_id"]: c for c in db.canciones.find()}
    return [{"cancion_id": i, "titulo": por_id[i]["titulo"], "artista": por_id[i]["artista"],
             "reproducciones": len(v), "promedio": round(sum(v) / len(v), 2)} for i, v in filas]


if __name__ == "__main__":
    puerto, clave = int(sys.argv[1]), sys.argv[2]
    db = crear_base()
    os.environ["API_KEY"] = clave
    main.bd = lambda: db
    main.verificar_rol_api = lambda: None          # mongomock no tiene connectionStatus
    consultas.top_canciones = top_canciones_simple
    uvicorn.run(main.app, host="127.0.0.1", port=puerto, log_level="warning")
