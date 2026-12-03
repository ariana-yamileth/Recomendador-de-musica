"""Validación de esquema ($jsonSchema): MongoDB rechaza documentos que no cumplan las reglas.

GENEROS es la lista oficial de géneros. Si quieres agregar uno nuevo, añádelo aquí y
vuelve a aplicar los validadores con `python scripts/migrar_integridad.py`.
"""

GENEROS = [
    "Balada", "Banda", "Clásica", "Cumbia", "Electrónica", "Hip hop", "Indie", "Jazz",
    "Metal", "Pop", "R&B", "Reggaeton", "Regional mexicano", "Rock", "Salsa",
]

_GENERO = {"bsonType": "string", "enum": GENEROS}
_ENTERO = ["int", "long"]

VALIDADORES = {
    "usuarios": {"$jsonSchema": {
        "bsonType": "object",
        "required": ["nombre", "correo", "edad", "ciudad"],
        "properties": {
            "nombre": {"bsonType": "string"},
            "correo": {"bsonType": "string"},
            "edad": {"bsonType": "int", "minimum": 10, "maximum": 120},
            "ciudad": {"bsonType": "string"},
            "generos_favoritos": {"bsonType": "array", "items": _GENERO},
        }}},
    "artistas": {"$jsonSchema": {
        "bsonType": "object",
        "required": ["nombre", "generos", "pais"],
        "properties": {
            "nombre": {"bsonType": "string"},
            "generos": {"bsonType": "array", "minItems": 1, "items": _GENERO},
            "pais": {"bsonType": "string"},
            "oyentes_mensuales": {"bsonType": _ENTERO, "minimum": 0},
        }}},
    "canciones": {"$jsonSchema": {
        "bsonType": "object",
        "required": ["titulo", "artista_id", "genero", "anio"],
        "properties": {
            "titulo": {"bsonType": "string"},
            "artista_id": {"bsonType": _ENTERO},
            "genero": _GENERO,
            "duracion_seg": {"bsonType": "int", "minimum": 30},
            "anio": {"bsonType": "int", "minimum": 1600, "maximum": 2100},
        }}},
    "reproducciones": {"$jsonSchema": {
        "bsonType": "object",
        "required": ["usuario_id", "cancion_id", "calificacion", "fecha"],
        "properties": {
            "usuario_id": {"bsonType": _ENTERO},
            "cancion_id": {"bsonType": _ENTERO},
            "artista_id": {"bsonType": _ENTERO},
            "genero": _GENERO,
            "calificacion": {"bsonType": "int", "minimum": 1, "maximum": 5,
                             "description": "entero entre 1 y 5"},
            "fecha": {"bsonType": "date"},
        }}},
}
