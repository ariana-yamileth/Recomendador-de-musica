"""La réplica en Python de scripts/evaluar.py debe dar EXACTAMENTE lo mismo que el pipeline real."""
from collections import defaultdict

import mongomock

from app import consultas
from evaluar import recomendar_python


def test_la_replica_coincide_con_el_pipeline_real(datos_generados):
    _, canciones, _, reproducciones = datos_generados
    pocos = [r for r in reproducciones if r["usuario_id"] <= 200]      # subconjunto: el simulador es lento
    db = mongomock.MongoClient().musica
    db.canciones.insert_many([dict(c) for c in canciones])
    db.reproducciones.insert_many([dict(r) for r in pocos])
    historial = defaultdict(dict)
    for r in pocos:
        historial[r["usuario_id"]][r["cancion_id"]] = r["calificacion"]
    for u in (1, 57, 200):
        real = [x["cancion_id"] for x in consultas.recomendaciones(db, u, 10)
                if x["motivo"] == "usuarios con gustos parecidos"]
        assert real == recomendar_python(historial, u)[:len(real)] and len(real) == 10
