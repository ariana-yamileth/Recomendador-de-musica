"""Pruebas de las correcciones de integridad (sección 2). Cada una falla con el código anterior."""
import pytest
from pymongo.errors import DuplicateKeyError

from app.esquemas import GENEROS, VALIDADORES
from app.indices import crear_indices
from tests.conftest import nueva_cancion
from tests.validador import cumple


# ---- A) Copias desnormalizadas ----
def test_put_propaga_genero_y_artista_a_las_reproducciones(cliente, db):
    r = cliente.put("/api/canciones/1", json=nueva_cancion(titulo="Uno", genero="Jazz", artista_id=2))
    assert r.status_code == 200
    reps = list(db.reproducciones.find({"cancion_id": 1}))
    assert len(reps) == 2
    assert all(x["genero"] == "Jazz" and x["artista_id"] == 2 for x in reps)
    # y no toca las reproducciones de otras canciones
    assert db.reproducciones.find_one({"cancion_id": 2})["genero"] == "Rock"


# ---- B) Reproducciones duplicadas ----
def test_reproduccion_repetida_actualiza_en_vez_de_duplicar(cliente, db):
    cuerpo = {"usuario_id": 3, "cancion_id": 3, "calificacion": 2}
    a = cliente.post("/api/reproducciones", json=cuerpo)
    b = cliente.post("/api/reproducciones", json={**cuerpo, "calificacion": 5})
    assert (a.status_code, a.json()["creada"]) == (201, True)
    assert (b.status_code, b.json()["creada"]) == (200, False)
    docs = list(db.reproducciones.find({"usuario_id": 3, "cancion_id": 3}))
    assert len(docs) == 1 and docs[0]["calificacion"] == 5
    assert docs[0]["genero"] == "Pop"   # copia desnormalizada correcta en el alta


def test_indice_unico_bloquea_duplicados_directos_en_la_bd(db):
    from app import migracion
    migracion.limpiar_duplicados(db)
    crear_indices(db)
    with pytest.raises(DuplicateKeyError):
        db.reproducciones.insert_one({"usuario_id": 1, "cancion_id": 1, "calificacion": 1, "fecha": None})


# ---- C) IDs ----
def test_contador_arranca_desde_el_maximo_existente(cliente, db):
    assert db.contadores.count_documents({}) == 0
    assert cliente.post("/api/canciones", json=nueva_cancion()).json()["_id"] == 4


def test_id_no_se_reutiliza_al_borrar_la_ultima_cancion(cliente):
    nuevo = cliente.post("/api/canciones", json=nueva_cancion()).json()["_id"]
    assert cliente.delete(f"/api/canciones/{nuevo}").status_code == 200
    otro = cliente.post("/api/canciones", json=nueva_cancion()).json()["_id"]
    assert otro == nuevo + 1          # con max+1 se habría devuelto el mismo ID


def test_ids_consecutivos_y_sin_repetirse(cliente):
    ids = [cliente.post("/api/canciones", json=nueva_cancion()).json()["_id"] for _ in range(25)]
    assert ids == list(range(4, 29))


def test_choque_de_id_responde_409_sin_filtrar_detalles(cliente, db):
    db.contadores.insert_one({"_id": "canciones", "seq": 0})   # contador atrasado a propósito
    r = cliente.post("/api/canciones", json=nueva_cancion())
    assert r.status_code == 409
    assert "E11000" not in r.text and "canciones" not in r.text


# ---- D) Géneros ----
def test_genero_inventado_se_rechaza_y_el_valido_se_acepta(cliente):
    malo = cliente.post("/api/canciones", json=nueva_cancion(genero="GeneroInventado123"))
    assert malo.status_code == 422
    assert "Género no válido" in malo.text
    assert cliente.post("/api/canciones", json=nueva_cancion(genero="Jazz")).status_code == 201


def test_endpoint_de_generos_devuelve_la_lista_oficial(cliente):
    assert cliente.get("/api/generos").json() == sorted(GENEROS)


# ---- Borrado ----
def test_borrar_elimina_reproducciones_y_cancion(cliente, db):
    r = cliente.delete("/api/canciones/1")
    assert r.json() == {"eliminada": 1, "reproducciones_eliminadas": 2}
    assert db.canciones.count_documents({"_id": 1}) == 0
    assert db.reproducciones.count_documents({"cancion_id": 1}) == 0


def test_borrar_cancion_inexistente_no_toca_nada(cliente, db):
    antes = db.reproducciones.count_documents({})
    assert cliente.delete("/api/canciones/999").status_code == 404
    assert db.reproducciones.count_documents({}) == antes


# ---- Esquema vs. datos generados ----
@pytest.mark.parametrize("coleccion,indice", [("artistas", 0), ("canciones", 1), ("usuarios", 2), ("reproducciones", 3)])
def test_los_datos_generados_cumplen_el_esquema(datos_generados, coleccion, indice):
    for doc in datos_generados[indice]:
        assert cumple(doc, VALIDADORES[coleccion]) == [], doc


def test_el_validador_detecta_documentos_malos():
    """Evita que la prueba anterior sea vacía: el intérprete sí rechaza lo inválido."""
    cancion = {"titulo": "x", "artista_id": 1, "genero": "Rock", "duracion_seg": 200, "anio": 2000}
    assert cumple(cancion, VALIDADORES["canciones"]) == []
    assert cumple({**cancion, "genero": "Inventado"}, VALIDADORES["canciones"])
    assert cumple({k: v for k, v in cancion.items() if k != "titulo"}, VALIDADORES["canciones"])
    assert cumple({"nombre": "a", "generos": [], "pais": "x"}, VALIDADORES["artistas"])   # minItems


def test_la_carga_no_genera_pares_usuario_cancion_repetidos(datos_generados):
    pares = [(r["usuario_id"], r["cancion_id"]) for r in datos_generados[3]]
    assert len(pares) == len(set(pares)) == 30000


def test_endpoint_de_artistas_devuelve_id_y_nombre_en_orden_alfabetico(cliente):
    r = cliente.get("/api/artistas")
    assert r.status_code == 200
    assert r.json() == [{"_id": 2, "nombre": "Artista Dos"}, {"_id": 1, "nombre": "Artista Uno"}]
