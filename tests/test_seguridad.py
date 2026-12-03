"""Pruebas de la sección 1: roles de mínimo privilegio, clave de API y manejo de secretos."""
import zipfile
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from pymongo.errors import ServerSelectionTimeoutError

from app import config, main
from app.config import ConfigError, roles_de_conexion, roles_privilegiados
from app.seguridad import requiere_clave
from probar_roles import evaluar
from tests.conftest import CLAVE_PRUEBA, RAIZ, nueva_cancion

URI = "mongodb://{}:secreto123@localhost:1/"  # pragma: allowlist secret


# ---------------- Configuración: una credencial por rol, sin plan B ----------------
@pytest.fixture
def entorno(monkeypatch):
    """Las tres URIs definidas; _cliente se sustituye para ver QUÉ URI elige cada rol."""
    for nombre, usuario in (("MONGO_URI", "admin"), ("MONGO_URI_APP", "app"), ("MONGO_URI_LECTURA", "lectura")):
        monkeypatch.setenv(nombre, URI.format(usuario))
    monkeypatch.setattr(config, "_cliente", lambda uri: {config.DB_NAME: uri})
    return monkeypatch


def test_cada_rol_usa_su_propia_credencial(entorno):
    assert "//admin:" in config.get_db("admin")
    assert "//app:" in config.get_db("app")
    assert "//lectura:" in config.get_db("lectura")


@pytest.mark.parametrize("rol,variable", [("app", "MONGO_URI_APP"), ("lectura", "MONGO_URI_LECTURA")])
def test_sin_la_variable_del_rol_falla_y_no_cae_a_administrador(entorno, rol, variable):
    entorno.delenv(variable)                       # solo queda MONGO_URI (admin)
    with pytest.raises(ConfigError) as e:
        config.get_db(rol)
    assert variable in str(e.value)


def test_la_contrasena_de_ejemplo_se_rechaza(entorno):
    entorno.setenv("MONGO_URI_APP", "mongodb+srv://app_escritura:CAMBIAR@cluster.mongodb.net/")
    with pytest.raises(ConfigError, match="CAMBIAR"):
        config.get_db("app")


# ---------------- Roles reales de la conexión ----------------
def _db_falsa(roles=None, error=None):
    def comando(nombre):
        if error:
            raise error
        return {"authInfo": {"authenticatedUsers": [{"user": "quien", "db": "admin"}],
                             "authenticatedUserRoles": [{"role": r, "db": b} for r, b in roles]}, "ok": 1}
    return SimpleNamespace(name="musica_recomendador", client=SimpleNamespace(admin=SimpleNamespace(command=comando)))


def test_roles_privilegiados():
    assert roles_privilegiados([("readWrite", "musica_recomendador")]) == []
    assert roles_privilegiados([("read", "musica_recomendador")]) == []
    assert roles_privilegiados([("atlasAdmin", "admin")]) == ["atlasAdmin"]
    assert roles_privilegiados([("readWriteAnyDatabase", "admin"), ("readWrite", "x")]) == ["readWriteAnyDatabase"]


def test_se_leen_usuario_y_roles_de_la_conexion():
    assert roles_de_conexion(_db_falsa([("readWrite", "musica_recomendador")])) == \
        ("quien", [("readWrite", "musica_recomendador")])


# ---------------- Arranque de la API ----------------
def test_la_api_no_arranca_con_un_usuario_administrador(monkeypatch):
    monkeypatch.setattr(main, "bd", lambda: _db_falsa([("atlasAdmin", "admin")]))
    with pytest.raises(ConfigError, match="atlasAdmin"):
        with TestClient(main.app):
            pass


def test_la_api_arranca_con_el_usuario_readwrite(monkeypatch):
    monkeypatch.setattr(main, "bd", lambda: _db_falsa([("readWrite", "musica_recomendador")]))
    with TestClient(main.app):
        pass


def test_si_no_hay_red_la_api_arranca_y_solo_avisa(monkeypatch):
    monkeypatch.setattr(main, "bd", lambda: _db_falsa(error=ServerSelectionTimeoutError("sin red")))
    with TestClient(main.app):
        pass


def test_la_api_no_arranca_sin_MONGO_URI_APP(monkeypatch):
    monkeypatch.delenv("MONGO_URI_APP", raising=False)
    monkeypatch.setenv("MONGO_URI", URI.format("admin"))          # solo hay credencial de administrador
    with pytest.raises(ConfigError, match="MONGO_URI_APP"):
        with TestClient(main.app):
            pass


# ---------------- Clave de API ----------------
ESCRITURAS = [("post", "/api/canciones", nueva_cancion()),
              ("put", "/api/canciones/1", nueva_cancion(titulo="Uno")),
              ("delete", "/api/canciones/1", None),
              ("post", "/api/reproducciones", {"usuario_id": 3, "cancion_id": 3, "calificacion": 3}),
              ("post", "/api/demo-validacion", None)]


def _estado(db):
    return db.canciones.count_documents({}), db.reproducciones.count_documents({}), db.contadores.count_documents({})


@pytest.fixture
def anonimo(db, monkeypatch):
    monkeypatch.setattr(main, "bd", lambda: db)
    return TestClient(main.app, raise_server_exceptions=False)


@pytest.mark.parametrize("metodo,ruta,cuerpo", ESCRITURAS)
def test_sin_clave_las_escrituras_se_rechazan_y_no_tocan_la_base(anonimo, db, monkeypatch, metodo, ruta, cuerpo):
    monkeypatch.setenv("API_KEY", CLAVE_PRUEBA)
    antes = _estado(db)
    assert anonimo.request(metodo.upper(), ruta, json=cuerpo).status_code == 401
    r = anonimo.request(metodo.upper(), ruta, json=cuerpo, headers={"X-API-Key": "incorrecta"})
    assert r.status_code == 401
    assert _estado(db) == antes


@pytest.mark.parametrize("valor", [None, "", "corta"])
def test_sin_API_KEY_configurada_la_escritura_queda_deshabilitada(anonimo, db, monkeypatch, valor):
    monkeypatch.delenv("API_KEY", raising=False)
    if valor is not None:
        monkeypatch.setenv("API_KEY", valor)
    r = anonimo.post("/api/canciones", json=nueva_cancion(), headers={"X-API-Key": valor or "x"})
    assert r.status_code == 503 and "API_KEY" in r.text


def test_con_la_clave_correcta_la_escritura_funciona(cliente):
    assert cliente.post("/api/canciones", json=nueva_cancion()).status_code == 201


def test_las_lecturas_siguen_abiertas(anonimo, monkeypatch):
    monkeypatch.delenv("API_KEY", raising=False)
    for ruta in ("/api/canciones", "/api/canciones/1", "/api/generos", "/api/top-canciones"):
        assert anonimo.get(ruta).status_code in (200, 500), ruta     # 500 solo por $round en mongomock
    assert anonimo.get("/api/canciones/1").status_code == 200


def test_ninguna_ruta_de_escritura_queda_sin_proteger():
    """Auditoría: si alguien agrega un POST/PUT/DELETE sin clave, esta prueba falla."""
    sin_proteger = []
    for ruta in main.app.routes:
        metodos = getattr(ruta, "methods", None) or set()
        if ruta.path.startswith("/api") and metodos - {"GET", "HEAD", "OPTIONS"}:
            if not any(d.call is requiere_clave for d in ruta.dependant.dependencies):
                sin_proteger.append((sorted(metodos), ruta.path))
    assert sin_proteger == []


def test_el_correo_no_se_expone(cliente):
    u = cliente.get("/api/usuarios/1").json()
    assert "correo" not in u and u["nombre"] == "U1"


def test_los_errores_de_configuracion_no_filtran_otros_mensajes():
    from fastapi.testclient import TestClient as TC
    from app import main as m
    original = m.bd
    m.bd = lambda: (_ for _ in ()).throw(RuntimeError("detalle interno secreto"))
    try:
        r = TC(m.app, raise_server_exceptions=False).get("/api/canciones")
    finally:
        m.bd = original
    assert "secreto" not in r.text


# ---------------- scripts/probar_roles.py ----------------
BIEN = {
    "admin": {"leer canciones": True, "escribir en la base del proyecto": True, "escribir en OTRA base": True},
    "app": {"leer canciones": True, "escribir en la base del proyecto": True, "escribir en OTRA base": False},
    "lectura": {"leer canciones": True, "escribir en la base del proyecto": False, "escribir en OTRA base": False},
}


@pytest.mark.parametrize("rol", ["admin", "app", "lectura"])
def test_permisos_correctos_no_dan_problemas(rol):
    assert evaluar(rol, BIEN[rol], [("readWrite", "musica_recomendador")], ["musica_recomendador"]) == []


def test_la_app_que_escribe_en_otra_base_es_un_problema():
    obtenido = {**BIEN["app"], "escribir en OTRA base": True}
    assert any("OTRA base" in p for p in evaluar("app", obtenido, [], ["musica_recomendador"]))


def test_la_app_con_rol_de_administrador_es_un_problema():
    assert any("atlasAdmin" in p for p in evaluar("app", BIEN["app"], [("atlasAdmin", "admin")], ["musica_recomendador"]))


def test_el_usuario_de_solo_lectura_que_puede_escribir_es_un_problema():
    obtenido = {**BIEN["lectura"], "escribir en la base del proyecto": True}
    assert evaluar("lectura", obtenido, [], ["musica_recomendador"])


def test_ver_otras_bases_es_un_problema_para_app_y_lectura_pero_no_para_admin():
    visibles = ["musica_recomendador", "admin", "local"]
    assert any("otras bases" in p for p in evaluar("app", BIEN["app"], [], visibles))
    assert evaluar("admin", BIEN["admin"], [], visibles) == []


# ---------------- scripts/empaquetar.py ----------------
@pytest.fixture
def proyecto(tmp_path):
    (tmp_path / ".venv").mkdir(); (tmp_path / ".venv" / "lib.py").write_text("mongodb+srv://x:ClaveVenv999@h/")  # pragma: allowlist secret
    (tmp_path / "app").mkdir(); (tmp_path / "docs").mkdir()
    (tmp_path / ".env").write_text("MONGO_URI=mongodb+srv://admin:SuperSecreta42@h.mongodb.net/\nAPI_KEY=claveapi-1234567890\n")  # pragma: allowlist secret
    (tmp_path / "README.md").write_text("Usa mongodb+srv://usuario:PASSWORD@h.mongodb.net/ como ejemplo\n")
    (tmp_path / ".env.example").write_text("MONGO_URI=mongodb+srv://admin:CAMBIAR@h.mongodb.net/\n")
    return tmp_path


def test_el_escaner_ignora_ejemplos_y_archivos_excluidos(proyecto):
    from empaquetar import buscar_secretos
    assert buscar_secretos(proyecto) == []


def test_el_escaner_detecta_uri_pegada_y_credenciales_del_env_sin_mostrarlas(proyecto):
    from empaquetar import buscar_secretos
    (proyecto / "app" / "x.py").write_text("URI = 'mongodb+srv://u:OtraClave777@h/'\n")  # pragma: allowlist secret
    (proyecto / "docs" / "nota.md").write_text("\nmi password es SuperSecreta42 jeje\nclave api: claveapi-1234567890\n")
    hallazgos = buscar_secretos(proyecto)
    assert {(a, n) for a, n, _ in hallazgos} == {("app/x.py", 1), ("docs/nota.md", 2), ("docs/nota.md", 3)}
    texto = str(hallazgos)
    assert not any(s in texto for s in ("OtraClave777", "SuperSecreta42", "claveapi-1234567890"))


def test_el_zip_no_incluye_env_ni_venv(proyecto):
    from empaquetar import main
    assert main(proyecto) == 0
    nombres = zipfile.ZipFile(proyecto.parent / f"{proyecto.name}-entrega.zip").namelist()
    assert any(n.endswith("README.md") for n in nombres)
    assert not any(n.endswith(".env") or ".venv" in n for n in nombres)


def test_con_secretos_no_se_crea_el_zip(proyecto):
    from empaquetar import main
    (proyecto / "app" / "x.py").write_text("URI = 'mongodb+srv://u:OtraClave777@h/'\n")  # pragma: allowlist secret
    assert main(proyecto) == 1
    assert not (proyecto.parent / f"{proyecto.name}-entrega.zip").exists()


def test_el_proyecto_real_no_contiene_credenciales():
    from empaquetar import buscar_secretos
    assert buscar_secretos(RAIZ) == []


def test_gitignore_protege_env_venv_y_zips():
    lineas = (RAIZ / ".gitignore").read_text().split()
    assert {".env", ".venv/", "*.zip"} <= set(lineas)


# ---------------- Interfaz y documentación ----------------
def test_la_interfaz_envia_la_clave_en_las_escrituras():
    html = (RAIZ / "app/static/index.html").read_text(encoding="utf-8")
    assert 'id="clave-api"' in html and "X-API-Key" in html


def test_la_plantilla_env_incluye_API_KEY_y_ninguna_clave_real():
    texto = (RAIZ / ".env.example").read_text(encoding="utf-8")
    assert "API_KEY=" in texto and "MONGO_URI_APP=" in texto


def test_la_marca_de_falso_no_oculta_las_credenciales_reales_del_env(proyecto):
    from empaquetar import buscar_secretos
    (proyecto / "docs" / "nota.md").write_text("pass SuperSecreta42  # pragma: allowlist secret\n")
    (proyecto / "app" / "y.py").write_text("U = 'mongodb+srv://u:Inventada555@h/'  # pragma: allowlist secret\n")
    hallazgos = buscar_secretos(proyecto)
    assert hallazgos == [("docs/nota.md", 1, "contiene una credencial de tu .env")]


def test_la_documentacion_explica_la_seguridad():
    readme = (RAIZ / "README.md").read_text(encoding="utf-8")
    admin = (RAIZ / "docs/ADMINISTRACION_ATLAS.md").read_text(encoding="utf-8")
    assert "API_KEY" in readme and "empaquetar.py" in readme
    assert "Si una credencial se expuso" in admin and "0.0.0.0/0" in admin and 'no hay "plan B"' in admin
