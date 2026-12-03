"""Mini-intérprete del subconjunto de $jsonSchema que usa el proyecto.

MongoDB real no está disponible en las pruebas; esto permite comprobar offline que los
documentos cumplen (o violan) los esquemas de app/esquemas.py. No sustituye probar en Atlas.
"""
import datetime


def tipo_bson(v):
    if isinstance(v, bool):
        return "bool"
    if isinstance(v, int):
        return "int" if -2**31 <= v < 2**31 else "long"
    if isinstance(v, float):
        return "double"
    if isinstance(v, str):
        return "string"
    if isinstance(v, list):
        return "array"
    if isinstance(v, dict):
        return "object"
    if isinstance(v, datetime.datetime):
        return "date"
    return "otro"


def errores(valor, esquema, ruta="$"):
    out = []
    tipos = esquema.get("bsonType")
    if tipos is not None:
        tipos = [tipos] if isinstance(tipos, str) else tipos
        if tipo_bson(valor) not in tipos:
            return [f"{ruta}: tipo {tipo_bson(valor)} no está en {tipos}"]
    if "enum" in esquema and valor not in esquema["enum"]:
        out.append(f"{ruta}: {valor!r} no está en la lista permitida")
    if isinstance(valor, (int, float)) and not isinstance(valor, bool):
        if "minimum" in esquema and valor < esquema["minimum"]:
            out.append(f"{ruta}: {valor} < mínimo {esquema['minimum']}")
        if "maximum" in esquema and valor > esquema["maximum"]:
            out.append(f"{ruta}: {valor} > máximo {esquema['maximum']}")
    if isinstance(valor, list):
        if "minItems" in esquema and len(valor) < esquema["minItems"]:
            out.append(f"{ruta}: menos de {esquema['minItems']} elementos")
        if "items" in esquema:
            for i, x in enumerate(valor):
                out += errores(x, esquema["items"], f"{ruta}[{i}]")
    if isinstance(valor, dict):
        for campo in esquema.get("required", []):
            if campo not in valor:
                out.append(f"{ruta}: falta el campo obligatorio '{campo}'")
        for campo, sub in esquema.get("properties", {}).items():
            if campo in valor:
                out += errores(valor[campo], sub, f"{ruta}.{campo}")
    return out


def cumple(doc, validador):
    return errores(doc, validador["$jsonSchema"])
