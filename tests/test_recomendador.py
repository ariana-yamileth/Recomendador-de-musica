"""Pruebas de la sección 3: recomendador, arranque en frío, género por ciudad y calificaciones."""
import statistics

import mongomock
import pytest

from app import consultas


def _rep(u, c, cal, genero):
    return {"usuario_id": u, "cancion_id": c, "artista_id": 1, "genero": genero, "calificacion": cal}


@pytest.fixture
def mini():
    """Escenario controlado. Usuario 1 escuchó las canciones 1 y 2 (Rock)."""
    d = mongomock.MongoClient().musica
    generos = {1: "Rock", 2: "Rock", 3: "Pop", 4: "Rock", 5: "Rock", 6: "Pop"}
    d.canciones.insert_many([{"_id": i, "titulo": f"C{i}", "artista_id": 1, "artista": "A", "genero": g,
                              "duracion_seg": 200, "anio": 2000} for i, g in generos.items()])
    d.usuarios.insert_many([
        {"_id": 1, "nombre": "Objetivo", "correo": "1@x", "edad": 20, "ciudad": "Puebla", "generos_favoritos": ["Rock", "Pop"]},
        {"_id": 2, "nombre": "Vecino fuerte", "correo": "2@x", "edad": 20, "ciudad": "Puebla", "generos_favoritos": ["Rock"]},
        {"_id": 3, "nombre": "Vecino débil", "correo": "3@x", "edad": 20, "ciudad": "CDMX", "generos_favoritos": ["Rock"]},
        {"_id": 4, "nombre": "Pop", "correo": "4@x", "edad": 20, "ciudad": "CDMX", "generos_favoritos": ["Pop"]},
        {"_id": 5, "nombre": "Nuevo", "correo": "5@x", "edad": 20, "ciudad": "Puebla", "generos_favoritos": ["Rock"]},
    ])
    d.reproducciones.insert_many([
        _rep(1, 1, 5, "Rock"), _rep(1, 2, 5, "Rock"),
        _rep(2, 1, 5, "Rock"), _rep(2, 2, 4, "Rock"), _rep(2, 4, 5, "Rock"), _rep(2, 5, 2, "Rock"),  # 5: la calificó MAL
        _rep(3, 1, 4, "Rock"), _rep(3, 5, 5, "Rock"),
        _rep(4, 3, 5, "Pop"), _rep(4, 6, 4, "Pop"),
    ])
    return d


def test_las_canciones_mal_calificadas_por_los_vecinos_no_suman_puntos(mini):
    rec = {r["cancion_id"]: r for r in consultas.recomendaciones(mini, 1, 10)}
    assert rec[4]["puntaje"] == 2          # vecino 2 (2 en común) la calificó con 5
    # Canción 5: vecino 2 la calificó con 2 (no cuenta); solo suma el vecino 3 (1 en común).
    # Con el código anterior el puntaje habría sido 3.
    assert rec[5]["puntaje"] == 1


def test_relleno_con_populares_de_sus_generos_sin_repetir_ni_incluir_lo_escuchado(mini):
    res = consultas.recomendaciones(mini, 1, 10)
    assert [r["cancion_id"] for r in res] == [4, 5, 3, 6]
    assert [r["motivo"] for r in res] == ["usuarios con gustos parecidos"] * 2 + ["popular en tus géneros favoritos"] * 2


def test_arranque_en_frio_usa_los_generos_favoritos(mini):
    res = consultas.recomendaciones(mini, 5, 10)        # usuario 5 no ha escuchado nada
    assert [(r["cancion_id"], r["puntaje"]) for r in res] == [(1, 3), (2, 2), (4, 1), (5, 1)]
    assert {r["genero"] for r in res} == {"Rock"} and {r["motivo"] for r in res} == {"popular en tus géneros favoritos"}


def test_arranque_en_frio_con_usuario_desconocido_no_falla(mini):
    assert len(consultas.recomendaciones(mini, 999, 3)) == 3


def test_genero_por_ciudad_desempata_siempre_igual(mini):
    """Comprueba el resultado esperado, pero OJO: mongomock devuelve los grupos ya ordenados, así
    que esta prueba NO detecta si se quita el desempate. En MongoDB real el orden de $group no
    está garantizado, por eso consultas.py ordena explícitamente por género."""
    mini.reproducciones.delete_many({})
    # Puebla: usuario 1 escucha 1 Rock y 1 Pop -> empate; debe ganar el primero alfabéticamente ("Pop")
    mini.reproducciones.insert_many([_rep(1, 1, 5, "Rock"), _rep(1, 3, 5, "Pop")])
    assert consultas.genero_por_ciudad(mini) == [{"ciudad": "Puebla", "genero_top": "Pop", "total": 1}]


# ---- API ----
@pytest.fixture
def cliente_mini(mini, monkeypatch):
    from fastapi.testclient import TestClient
    from app import main
    monkeypatch.setattr(main, "bd", lambda: mini)
    return TestClient(main.app, raise_server_exceptions=False)


def test_api_recomendaciones_404_si_el_usuario_no_existe(cliente_mini):
    assert cliente_mini.get("/api/recomendaciones/999").status_code == 404


def test_api_recomendaciones_de_usuario_nuevo_ya_no_devuelve_lista_vacia(cliente_mini):
    r = cliente_mini.get("/api/recomendaciones/5")
    assert r.status_code == 200 and len(r.json()) == 4


# ---- Datos generados ----
def test_las_calificaciones_generadas_reflejan_el_gusto(datos_generados):
    _, _, usuarios, reproducciones = datos_generados
    fav = {u["_id"]: set(u["generos_favoritos"]) for u in usuarios}
    en = [r["calificacion"] for r in reproducciones if r["genero"] in fav[r["usuario_id"]]]
    fuera = [r["calificacion"] for r in reproducciones if r["genero"] not in fav[r["usuario_id"]]]
    assert statistics.mean(en) - statistics.mean(fuera) > 1.0       # antes: ~0.01 (ruido)
    cuenta = {k: sum(1 for r in reproducciones if r["calificacion"] == k) / len(reproducciones) for k in range(1, 6)}
    assert max(cuenta.values()) - min(cuenta.values()) > 0.2        # ya no es uniforme (antes ~0.006)
