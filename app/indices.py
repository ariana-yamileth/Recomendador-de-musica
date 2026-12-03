"""Índices del proyecto (un solo lugar, usado por la carga de datos y por la migración).

Se usan los nombres por defecto de MongoDB (p. ej. `cancion_id_1`) a propósito: así
`create_index` no choca con los índices que ya existan en tu clúster de Atlas.
"""
from pymongo import ASCENDING

INDICES = {
    "reproducciones": [
        # Único: un usuario solo puede tener UNA reproducción/calificación por canción.
        # Al empezar por usuario_id también cubre las búsquedas por usuario.
        ([("usuario_id", ASCENDING), ("cancion_id", ASCENDING)], {"unique": True}),
        ([("cancion_id", ASCENDING)], {}),
        ([("artista_id", ASCENDING)], {}),
    ],
    "canciones": [([("genero", ASCENDING)], {})],
    "usuarios": [([("correo", ASCENDING)], {"unique": True})],
}

# Índices que quedan cubiertos por otro y ya no hacen falta
REDUNDANTES = {"reproducciones": ["usuario_id_1"]}


def crear_indices(db):
    for coleccion, lista in INDICES.items():
        for claves, opciones in lista:
            db[coleccion].create_index(claves, **opciones)
