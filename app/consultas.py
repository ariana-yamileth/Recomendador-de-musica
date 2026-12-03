"""Consultas del recomendador (aggregation pipelines). Cada función recibe la base `db`."""


def _datos_cancion():
    return [
        {"$lookup": {"from": "canciones", "localField": "_id",
                     "foreignField": "_id", "as": "c"}},
        {"$unwind": "$c"},
    ]


def tambien_escucharon(db, cancion_id, limite=10):
    """Quien escuchó la canción X también escuchó..."""
    oyentes = db.reproducciones.distinct("usuario_id", {"cancion_id": cancion_id})
    if not oyentes:
        return []
    pipeline = [
        {"$match": {"usuario_id": {"$in": oyentes}, "cancion_id": {"$ne": cancion_id}}},
        {"$group": {"_id": "$cancion_id", "oyentes": {"$addToSet": "$usuario_id"}}},
        {"$project": {"total": {"$size": "$oyentes"}}},
        {"$sort": {"total": -1, "_id": 1}},
        {"$limit": limite},
        *_datos_cancion(),
        {"$project": {"_id": 0, "cancion_id": "$_id", "titulo": "$c.titulo",
                      "artista": "$c.artista", "genero": "$c.genero", "total": 1}},
    ]
    return list(db.reproducciones.aggregate(pipeline))


UMBRAL_GUSTO = 4   # una calificación >= 4 significa "me gustó"


def _proyeccion_cancion(extra):
    return {"$project": {"_id": 0, "cancion_id": "$_id", "titulo": "$c.titulo",
                         "artista": "$c.artista", "genero": "$c.genero", **extra}}


def populares_en_generos(db, usuario_id, limite=10, excluir=()):
    """Arranque en frío: lo que más ha gustado (>= 4) dentro de los géneros favoritos del usuario.

    Si el usuario no existe o no tiene géneros favoritos, usa lo más gustado en todo el catálogo.
    """
    u = db.usuarios.find_one({"_id": usuario_id}, {"generos_favoritos": 1}) or {}
    filtro = {"calificacion": {"$gte": UMBRAL_GUSTO}}
    if u.get("generos_favoritos"):
        filtro["genero"] = {"$in": u["generos_favoritos"]}
    if excluir:
        filtro["cancion_id"] = {"$nin": list(excluir)}
    pipeline = [
        {"$match": filtro},
        {"$group": {"_id": "$cancion_id", "puntaje": {"$sum": 1}}},
        {"$sort": {"puntaje": -1, "_id": 1}},
        {"$limit": limite},
        *_datos_cancion(),
        _proyeccion_cancion({"puntaje": 1}),
    ]
    return list(db.reproducciones.aggregate(pipeline))


def recomendaciones(db, usuario_id, limite=10):
    """Filtrado colaborativo: canciones que escuchan usuarios parecidos a mí y yo aún no.

    - Los vecinos se eligen por canciones en común (se descarta a quien no comparte ninguna).
    - Solo se recomiendan canciones que a esos vecinos les GUSTARON (calificación >= 4);
      antes una canción calificada con 1 estrella contaba igual que una de 5.
    - Usuario sin historial (arranque en frío): populares en sus géneros favoritos.
    - Si los vecinos no alcanzan para `limite`, se completa con populares de sus géneros.
    Cada resultado indica en `motivo` de dónde viene.
    """
    mis = db.reproducciones.distinct("cancion_id", {"usuario_id": usuario_id})
    if not mis:
        res = populares_en_generos(db, usuario_id, limite)
        return [{**r, "motivo": "popular en tus géneros favoritos"} for r in res]
    pipeline = [
        {"$match": {"cancion_id": {"$in": mis}, "usuario_id": {"$ne": usuario_id}}},
        {"$group": {"_id": "$usuario_id", "en_comun": {"$sum": 1}}},
        {"$sort": {"en_comun": -1, "_id": 1}},
        {"$limit": 50},
        {"$lookup": {"from": "reproducciones", "localField": "_id",
                     "foreignField": "usuario_id", "as": "r"}},
        {"$unwind": "$r"},
        {"$match": {"r.cancion_id": {"$nin": mis}, "r.calificacion": {"$gte": UMBRAL_GUSTO}}},
        {"$group": {"_id": "$r.cancion_id", "puntaje": {"$sum": "$en_comun"}}},
        {"$sort": {"puntaje": -1, "_id": 1}},
        {"$limit": limite},
        *_datos_cancion(),
        _proyeccion_cancion({"puntaje": 1}),
    ]
    res = [{**r, "motivo": "usuarios con gustos parecidos"}
           for r in db.reproducciones.aggregate(pipeline)]
    if len(res) < limite:
        ya = set(mis) | {r["cancion_id"] for r in res}
        res += [{**r, "motivo": "popular en tus géneros favoritos"}
                for r in populares_en_generos(db, usuario_id, limite - len(res), excluir=ya)]
    return res


def artistas_relacionados(db, artista_id, limite=5):
    fans = db.reproducciones.distinct("usuario_id", {"artista_id": artista_id})
    if not fans:
        return []
    pipeline = [
        {"$match": {"usuario_id": {"$in": fans}, "artista_id": {"$ne": artista_id}}},
        {"$group": {"_id": "$artista_id", "fans": {"$addToSet": "$usuario_id"}}},
        {"$project": {"total": {"$size": "$fans"}}},
        {"$sort": {"total": -1, "_id": 1}},
        {"$limit": limite},
        {"$lookup": {"from": "artistas", "localField": "_id",
                     "foreignField": "_id", "as": "a"}},
        {"$unwind": "$a"},
        {"$project": {"_id": 0, "artista_id": "$_id", "artista": "$a.nombre", "total": 1}},
    ]
    return list(db.reproducciones.aggregate(pipeline))


def top_canciones(db, limite=10):
    pipeline = [
        {"$group": {"_id": "$cancion_id", "reproducciones": {"$sum": 1},
                    "promedio": {"$avg": "$calificacion"}}},
        {"$sort": {"reproducciones": -1, "_id": 1}},
        {"$limit": limite},
        *_datos_cancion(),
        {"$project": {"_id": 0, "cancion_id": "$_id", "titulo": "$c.titulo",
                      "artista": "$c.artista", "reproducciones": 1,
                      "promedio": {"$round": ["$promedio", 2]}}},
    ]
    return list(db.reproducciones.aggregate(pipeline))


def genero_por_ciudad(db):
    """Género más escuchado en cada ciudad.

    Se agrupa ANTES de hacer el $lookup: en vez de unir las ~30,000 reproducciones con
    `usuarios`, se une un resumen (usuario, género) de unos pocos miles de filas.
    """
    pipeline = [
        {"$group": {"_id": {"u": "$usuario_id", "g": "$genero"}, "n": {"$sum": 1}}},
        {"$project": {"_id": 0, "usuario_id": "$_id.u", "genero": "$_id.g", "n": 1}},
        {"$lookup": {"from": "usuarios", "localField": "usuario_id",
                     "foreignField": "_id", "as": "u"}},
        {"$unwind": "$u"},
        {"$group": {"_id": {"ciudad": "$u.ciudad", "genero": "$genero"}, "total": {"$sum": "$n"}}},
        # el género desempata alfabéticamente: el resultado es siempre el mismo
        {"$sort": {"_id.ciudad": 1, "total": -1, "_id.genero": 1}},
        {"$group": {"_id": "$_id.ciudad", "genero_top": {"$first": "$_id.genero"},
                    "total": {"$first": "$total"}}},
        {"$sort": {"_id": 1}},
        {"$project": {"_id": 0, "ciudad": "$_id", "genero_top": 1, "total": 1}},
    ]
    return list(db.reproducciones.aggregate(pipeline))
