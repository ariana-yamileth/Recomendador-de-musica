"""
Administración: comprueba que cada usuario de base de datos tiene EXACTAMENTE los permisos previstos.

  administrador (MONGO_URI)         -> lee, escribe y también puede escribir en otras bases
  aplicación    (MONGO_URI_APP)     -> lee y escribe SOLO en musica_recomendador, sin roles de admin
  solo lectura  (MONGO_URI_LECTURA) -> solo lee; escribir debe ser RECHAZADO

Termina con código 1 si algo no coincide (una variable sin configurar también cuenta como fallo:
antes se omitía en silencio y así pasaba desapercibido que la API usaba al administrador).

    python scripts/probar_roles.py
"""
import sys

import _ruta  # noqa: F401
from pymongo.errors import PyMongoError

from app.config import (DB_NAME, VARIABLES, ConfigError, db_desde_variable,
                        roles_de_conexion, roles_privilegiados)

ETIQUETAS = {"admin": "administrador", "app": "aplicación (readWrite)", "lectura": "solo lectura (read)"}
# acción -> ¿debe estar permitida?
ESPERADO = {
    "admin":   {"leer canciones": True, "escribir en la base del proyecto": True, "escribir en OTRA base": True},
    "app":     {"leer canciones": True, "escribir en la base del proyecto": True, "escribir en OTRA base": False},
    "lectura": {"leer canciones": True, "escribir en la base del proyecto": False, "escribir en OTRA base": False},
}


def evaluar(rol, resultados, roles, bases_visibles):
    """Compara lo observado con lo esperado. Devuelve la lista de problemas (vacía = todo bien)."""
    problemas = []
    for accion, debe in ESPERADO[rol].items():
        if resultados.get(accion) != debe:
            problemas.append(f"'{accion}': se esperaba {'PERMITIDO' if debe else 'RECHAZADO'} "
                             f"y fue {'PERMITIDO' if resultados.get(accion) else 'RECHAZADO'}")
    if rol != "admin":
        exceso = roles_privilegiados(roles)
        if exceso:
            problemas.append(f"tiene roles de administrador: {', '.join(exceso)}")
        ajenas = sorted(set(bases_visibles or []) - {DB_NAME})
        if ajenas:
            problemas.append(f"puede ver otras bases de datos: {', '.join(ajenas)}")
    return problemas


def _intenta(fn):
    try:
        fn()
        return True
    except PyMongoError:
        return False


def _escribir(coleccion):
    coleccion.insert_one({"x": 1})
    coleccion.delete_many({})
    coleccion.drop()


def probar(rol):
    variable = VARIABLES[rol]
    print(f"\n=== {ETIQUETAS[rol]}  [{variable}] ===")
    try:
        db = db_desde_variable(variable)
    except ConfigError as e:
        print(f"  FALLO: {e}")
        return False
    if db is None:
        print("  FALLO: variable no configurada en .env")
        return False
    try:
        usuario, roles = roles_de_conexion(db)
        resultados = {
            "leer canciones": _intenta(lambda: db.canciones.count_documents({})),
            "escribir en la base del proyecto": _intenta(lambda: _escribir(db["_prueba_permisos"])),
            "escribir en OTRA base": _intenta(lambda: _escribir(db.client["_prueba_permisos_ajena"]["x"])),
        }
        try:
            bases = db.client.list_database_names()
        except PyMongoError:
            bases = []
    except PyMongoError as e:
        print(f"  FALLO: no se pudo conectar ({type(e).__name__}). Revisa usuario, contraseña y Network Access.")
        return False
    print(f"  conectado como: {usuario} | roles: {', '.join(f'{r}@{b}' for r, b in roles) or '(ninguno)'}")
    for accion, ok in resultados.items():
        print(f"  {accion:34} {'PERMITIDO' if ok else 'RECHAZADO'}")
    print(f"  bases que puede ver: {', '.join(bases) or '(ninguna)'}")
    problemas = evaluar(rol, resultados, roles, bases)
    for p in problemas:
        print(f"  ✘ {p}")
    if not problemas:
        print("  ✔ permisos correctos")
    return not problemas


def main():
    estados = [probar(rol) for rol in ("admin", "app", "lectura")]
    print("\n" + ("TODO CORRECTO: los tres usuarios tienen los permisos previstos." if all(estados)
                  else "HAY PROBLEMAS: corrige los usuarios en Atlas o el .env (ver docs/ADMINISTRACION_ATLAS.md)."))
    return 0 if all(estados) else 1


if __name__ == "__main__":
    sys.exit(main())
