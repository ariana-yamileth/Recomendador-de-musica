"""Autenticación sencilla por clave de API para las operaciones que modifican datos."""
import os
import secrets

from fastapi import Header, HTTPException

LONGITUD_MINIMA = 16


def requiere_clave(x_api_key: str = Header(default="", alias="X-API-Key")):
    """Dependencia de FastAPI: exige el header X-API-Key igual a la variable API_KEY del .env.

    - Sin API_KEY configurada (o demasiado corta) las escrituras quedan DESHABILITADAS (503):
      mejor cerrado que abierto por descuido.
    - Con clave incorrecta o ausente responde 401. La comparación es de tiempo constante.
    """
    esperada = os.getenv("API_KEY", "")
    if len(esperada) < LONGITUD_MINIMA:
        raise HTTPException(503, "Escritura deshabilitada: define API_KEY (mínimo "
                                 f"{LONGITUD_MINIMA} caracteres) en el archivo .env")
    if not secrets.compare_digest(x_api_key.encode(), esperada.encode()):
        raise HTTPException(401, "Clave de API incorrecta o ausente")
