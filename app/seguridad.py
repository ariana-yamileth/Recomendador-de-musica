"""Las operaciones que modifican datos ya no exigen clave de API."""


def requiere_clave():
    """Dependencia de FastAPI que ya no valida nada (se conserva para no tocar las rutas)."""
    return None