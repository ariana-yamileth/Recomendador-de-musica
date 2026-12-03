"""Pasos de la migración de integridad (ver scripts/migrar_integridad.py).

Cada función recibe `db` y es segura de repetir (idempotente).
"""
from .esquemas import VALIDADORES
from .indices import REDUNDANTES, crear_indices


def duplicados(db):
    """Grupos de reproducciones repetidas (mismo usuario y canción), la más reciente primero."""
    return list(db.reproducciones.aggregate([
        {"$sort": {"fecha": -1}},
        {"$group": {"_id": {"u": "$usuario_id", "c": "$cancion_id"},
                    "ids": {"$push": "$_id"}, "n": {"$sum": 1}}},
        {"$match": {"n": {"$gt": 1}}},
    ]))


def limpiar_duplicados(db):
    """Conserva la reproducción más reciente de cada par y borra las demás."""
    borradas = 0
    for g in duplicados(db):
        borradas += db.reproducciones.delete_many({"_id": {"$in": g["ids"][1:]}}).deleted_count
    return borradas


def aplicar_indices(db):
    crear_indices(db)
    quitados = []
    for coleccion, nombres in REDUNDANTES.items():
        existentes = db[coleccion].index_information()
        for nombre in nombres:
            if nombre in existentes:
                db[coleccion].drop_index(nombre)
                quitados.append(f"{coleccion}.{nombre}")
    return quitados


def sincronizar_desnormalizados(db):
    """Copia genero y artista_id desde `canciones` a sus reproducciones (repara desfases)."""
    corregidas = 0
    for c in db.canciones.find({}, {"genero": 1, "artista_id": 1}):
        r = db.reproducciones.update_many(
            {"cancion_id": c["_id"],
             "$or": [{"genero": {"$ne": c["genero"]}}, {"artista_id": {"$ne": c["artista_id"]}}]},
            {"$set": {"genero": c["genero"], "artista_id": c["artista_id"]}})
        corregidas += r.modified_count
    return corregidas


def sembrar_contadores(db):
    """Deja el contador de canciones en el mayor _id existente (nunca lo hace retroceder)."""
    ultimo = db.canciones.find_one(sort=[("_id", -1)], projection={"_id": 1})
    db.contadores.update_one({"_id": "canciones"},
                             {"$max": {"seq": ultimo["_id"] if ultimo else 0}}, upsert=True)
    return db.contadores.find_one({"_id": "canciones"})["seq"]


def aplicar_validadores(db):
    """Aplica los $jsonSchema con collMod, solo si los datos actuales ya los cumplen.

    Devuelve {coleccion: "aplicado" | "omitido (N documentos no cumplen)"}.
    """
    existentes = set(db.list_collection_names())
    resultado = {}
    for nombre, validador in VALIDADORES.items():
        if nombre not in existentes:
            db.create_collection(nombre, validator=validador,
                                 validationLevel="strict", validationAction="error")
            resultado[nombre] = "creada con validador"
            continue
        incumplen = db[nombre].count_documents({"$nor": [validador]})
        if incumplen:
            resultado[nombre] = f"omitido ({incumplen} documentos no cumplen; corrígelos primero)"
            continue
        db.command("collMod", nombre, validator=validador,
                   validationLevel="strict", validationAction="error")
        resultado[nombre] = "aplicado"
    return resultado
