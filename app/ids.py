"""Generador de IDs enteros seguro ante concurrencia.

Antes: `max(_id) + 1`. Dos altas simultáneas leían el mismo máximo y chocaban; además,
al borrar la última canción su ID se reutilizaba. Ahora cada colección tiene un
contador en la colección `contadores`, que se incrementa de forma atómica con `$inc`.
"""
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError


def siguiente_id(db, nombre):
    """Devuelve el siguiente ID libre de la colección `nombre`."""
    for _ in range(2):
        doc = db.contadores.find_one_and_update(
            {"_id": nombre}, {"$inc": {"seq": 1}}, return_document=ReturnDocument.AFTER)
        if doc:
            return doc["seq"]
        # Primer uso: arrancar el contador desde el mayor _id que ya exista.
        ultimo = db[nombre].find_one(sort=[("_id", -1)], projection={"_id": 1})
        try:
            db.contadores.update_one({"_id": nombre},
                                     {"$max": {"seq": ultimo["_id"] if ultimo else 0}},
                                     upsert=True)
        except DuplicateKeyError:   # otro proceso lo inicializó al mismo tiempo: está bien
            pass
    raise RuntimeError(f"No se pudo inicializar el contador de '{nombre}'")
