"""Conexión a MongoDB Atlas. Las credenciales vienen del archivo .env (nunca en el código)."""
import os
from functools import lru_cache

from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

DB_NAME = os.getenv("DB_NAME", "musica_recomendador")

# Cada rol usa SU variable. No hay "plan B": antes, si faltaba MONGO_URI_APP la API usaba en
# silencio la credencial de administrador y el principio de mínimo privilegio no se cumplía.
VARIABLES = {
    "admin": "MONGO_URI",
    "app": "MONGO_URI_APP",
    "lectura": "MONGO_URI_LECTURA",
}

# Roles que NUNCA debe tener la credencial de la API (ni la de solo lectura)
ROLES_PRIVILEGIADOS = {
    "atlasAdmin", "root", "dbOwner", "dbAdmin", "userAdmin", "clusterAdmin",
    "readWriteAnyDatabase", "readAnyDatabase", "dbAdminAnyDatabase", "userAdminAnyDatabase",
}


class ConfigError(RuntimeError):
    """Problema de configuración: su mensaje es seguro de mostrar al usuario."""


@lru_cache(maxsize=None)
def _cliente(uri):
    return MongoClient(uri, serverSelectionTimeoutMS=8000)


def _uri(variable):
    """Lee una URI del entorno; None si no existe. Rechaza la contraseña de ejemplo."""
    uri = os.getenv(variable)
    if not uri:
        return None
    if ":CAMBIAR@" in uri:
        raise ConfigError(f"{variable} en .env todavía tiene la contraseña de ejemplo (CAMBIAR): "
                          "escribe la contraseña real del usuario de Atlas.")
    return uri


def db_desde_variable(nombre):
    """Devuelve la base usando la variable del .env indicada, o None si no está definida."""
    uri = _uri(nombre)
    return _cliente(uri)[DB_NAME] if uri else None


def get_db(rol="app"):
    variable = VARIABLES[rol]
    db = db_desde_variable(variable)
    if db is None:
        raise ConfigError(
            f"Falta {variable} en el archivo .env (usuario de Atlas para el rol '{rol}'). "
            "Se exige una credencial por rol a propósito, para no usar privilegios de más. "
            "Ver docs/ADMINISTRACION_ATLAS.md.")
    return db


def roles_de_conexion(db):
    """Usuario y roles con los que está autenticada la conexión (comando connectionStatus)."""
    info = db.client.admin.command("connectionStatus")["authInfo"]
    usuarios = [u["user"] for u in info.get("authenticatedUsers", [])]
    roles = [(r["role"], r["db"]) for r in info.get("authenticatedUserRoles", [])]
    return (usuarios[0] if usuarios else None), roles


def roles_privilegiados(roles):
    """De una lista [(rol, base)], los que sobrepasan lo que necesita la aplicación."""
    return sorted({r for r, _ in roles if r in ROLES_PRIVILEGIADOS})
