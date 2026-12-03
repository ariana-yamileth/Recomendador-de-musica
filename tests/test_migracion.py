"""Pruebas de la migración para bases ya existentes en Atlas (aplicar_validadores no se
puede probar sin un MongoDB real: usa collMod y $jsonSchema)."""
from datetime import datetime

from app import migracion


def _duplicar(db):
    db.reproducciones.insert_one({"usuario_id": 1, "cancion_id": 1, "artista_id": 1, "genero": "Rock",
                                  "calificacion": 1, "fecha": datetime(2020, 1, 1)})   # la más antigua


def test_detecta_y_limpia_duplicados_conservando_la_mas_reciente(db):
    _duplicar(db)
    assert len(migracion.duplicados(db)) == 1
    assert migracion.limpiar_duplicados(db) == 1
    quedan = list(db.reproducciones.find({"usuario_id": 1, "cancion_id": 1}))
    assert len(quedan) == 1 and quedan[0]["calificacion"] == 4   # la de 2026, no la de 2020
    assert migracion.duplicados(db) == []


def test_indices_unicos_y_se_quita_el_redundante(db):
    db.reproducciones.create_index("usuario_id")          # el índice viejo
    assert "usuario_id_1" in db.reproducciones.index_information()
    assert migracion.aplicar_indices(db) == ["reproducciones.usuario_id_1"]
    info = db.reproducciones.index_information()
    assert "usuario_id_1" not in info
    assert any(v.get("unique") and v["key"] == [("usuario_id", 1), ("cancion_id", 1)] for v in info.values())
    assert migracion.aplicar_indices(db) == []             # repetirlo no cambia nada


def test_sincroniza_copias_desfasadas_y_es_idempotente(db):
    db.canciones.update_one({"_id": 1}, {"$set": {"genero": "Jazz", "artista_id": 2}})   # desfase
    assert migracion.sincronizar_desnormalizados(db) == 2
    assert all(r["genero"] == "Jazz" and r["artista_id"] == 2 for r in db.reproducciones.find({"cancion_id": 1}))
    assert migracion.sincronizar_desnormalizados(db) == 0


def test_contador_se_siembra_y_nunca_retrocede(db):
    assert migracion.sembrar_contadores(db) == 3
    db.contadores.update_one({"_id": "canciones"}, {"$set": {"seq": 100}})
    assert migracion.sembrar_contadores(db) == 100
