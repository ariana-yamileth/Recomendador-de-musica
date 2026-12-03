"""Pruebas de la sección 4: documentación fiel a los datos, reproducibilidad y entrega."""
import hashlib
import re
import subprocess
import sys
from pathlib import Path

import mongomock
import pytest

RAIZ = Path(__file__).resolve().parents[1]
LEER = lambda ruta: (RAIZ / ruta).read_text(encoding="utf-8")


# ---- La documentación debe decir lo mismo que los datos ----
def test_las_cifras_de_los_documentos_coinciden_con_los_datos(datos_generados):
    artistas, canciones, usuarios, reproducciones = datos_generados
    total = len(artistas) + len(canciones) + len(usuarios) + len(reproducciones)
    readme, reporte = LEER("README.md"), LEER("docs/REPORTE.md")
    for nombre, texto in (("README", readme), ("REPORTE", reporte)):
        assert f"{total:,}" in texto, f"{nombre} no menciona el total real ({total:,})"
    assert f"| artistas | {len(artistas)} |" in readme and f"| canciones | {len(canciones)} |" in readme
    assert f"| `artistas` | {len(artistas)} |" in reporte and f"| `canciones` | {len(canciones)} |" in reporte
    assert f"| usuarios | {len(usuarios):,} |" in readme and f"| reproducciones | {len(reproducciones):,} |" in readme


@pytest.mark.parametrize("obsoleto", ["32,000", "32,100", "| artistas | 100 |", "| canciones | 1,000 |",
                                      "100 % ficticios", "Todos los datos son ficticios", "Python 3.9"])
def test_no_quedan_afirmaciones_obsoletas(obsoleto):
    for ruta in ("README.md", "docs/REPORTE.md"):
        assert obsoleto not in LEER(ruta), f"{ruta} todavía contiene: {obsoleto}"


def test_la_interfaz_no_tiene_rangos_escritos_a_mano():
    html = LEER("app/static/index.html")
    assert "(1 a 1000)" not in html and "(1 a 100)" not in html
    assert all(f'id="rango-{x}"' in html for x in ("usuarios", "canciones"))
    assert '<select id="c-art">' in html and '<select id="art-id">' in html   # artistas por nombre, no por número


def test_los_textos_de_la_demo_coinciden_con_el_esquema():
    from app.esquemas import VALIDADORES
    minimo = VALIDADORES["canciones"]["$jsonSchema"]["properties"]["anio"]["minimum"]
    assert f"(mínimo {minimo})" in LEER("app/main.py")
    assert "generar_datos_reales" not in LEER("scripts/generar_datos.py")


# ---- Dependencias ----
@pytest.mark.parametrize("archivo", ["requirements.txt", "requirements-dev.txt"])
def test_las_dependencias_estan_fijadas(archivo):
    lineas = [l.strip() for l in LEER(archivo).splitlines() if l.strip() and not l.startswith(("#", "-r"))]
    assert lineas and all(re.fullmatch(r"[A-Za-z0-9_.-]+==[0-9][0-9A-Za-z.]*", l) for l in lineas), lineas


# ---- Reproducibilidad ----
def test_no_se_usa_la_hora_local_sin_zona_horaria():
    for ruta in list((RAIZ / "app").glob("*.py")) + list((RAIZ / "scripts").glob("*.py")):
        assert "datetime.now()" not in ruta.read_text(encoding="utf-8"), ruta.name


def test_los_datos_generados_son_identicos_entre_ejecuciones():
    """Mismos datos aunque cambie el proceso (y el hash aleatorio de Python)."""
    codigo = (f"import sys, hashlib; sys.path[:0] = [{str(RAIZ / 'scripts')!r}, {str(RAIZ)!r}]\n"
              "from generar_datos import construir_datos\n"
              "print(hashlib.sha256(repr(construir_datos()).encode()).hexdigest())")
    huellas = {subprocess.run([sys.executable, "-c", codigo], capture_output=True, text=True,
                              env={"PYTHONHASHSEED": semilla, "PATH": ""}, check=True).stdout.strip()
               for semilla in ("1", "2")}
    assert len(huellas) == 1


# ---- Confirmación antes de borrar ----
@pytest.fixture
def base_con_datos(monkeypatch):
    import generar_datos
    db = mongomock.MongoClient().musica_recomendador
    db.canciones.insert_one({"_id": 1, "titulo": "NO BORRAR"})
    # mongomock no admite crear colecciones con validador: se ignora ese argumento en la prueba
    crear = db.create_collection
    db.create_collection = lambda nombre, **opciones: crear(nombre)
    monkeypatch.setattr(generar_datos, "get_db", lambda rol: db)
    return generar_datos, db


def test_sin_confirmar_no_se_borra_nada(base_con_datos, monkeypatch):
    generar_datos, db = base_con_datos
    monkeypatch.setattr("builtins.input", lambda _: "otra cosa")
    with pytest.raises(SystemExit):
        generar_datos.main([])
    assert db.canciones.find_one({"_id": 1})["titulo"] == "NO BORRAR"


def test_ejecucion_no_interactiva_sin_bandera_aborta(base_con_datos, monkeypatch):
    generar_datos, db = base_con_datos
    def sin_entrada(_): raise EOFError
    monkeypatch.setattr("builtins.input", sin_entrada)
    with pytest.raises(SystemExit) as e:
        generar_datos.main([])
    assert "--confirmar" in str(e.value) and db.canciones.count_documents({}) == 1


def test_con_confirmacion_recrea_las_colecciones_y_siembra_el_contador(base_con_datos, monkeypatch):
    generar_datos, db = base_con_datos
    monkeypatch.setattr(generar_datos, "construir_datos", lambda: (
        [{"_id": 1, "nombre": "A", "generos": ["Rock"], "pais": "MX", "oyentes_mensuales": 1}],
        [{"_id": 7, "titulo": "T", "artista_id": 1, "artista": "A", "genero": "Rock", "duracion_seg": 200, "anio": 2000}],
        [{"_id": 1, "nombre": "U", "correo": "u@x.com", "edad": 20, "ciudad": "Puebla", "generos_favoritos": ["Rock"]}],
        [{"usuario_id": 1, "cancion_id": 7, "artista_id": 1, "genero": "Rock", "calificacion": 5, "fecha": None}]))
    monkeypatch.setattr("builtins.input", lambda _: "musica_recomendador")   # escribe el nombre de la base
    generar_datos.main([])
    assert db.canciones.find_one({"_id": 1}) is None          # lo anterior se borró
    assert db.contadores.find_one({"_id": "canciones"})["seq"] == 7
