"""API REST del recomendador. Se conecta a MongoDB Atlas y expone los datos (consumo de datos)."""
import logging
import re
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from pymongo.errors import DuplicateKeyError, OperationFailure, PyMongoError, WriteError

from . import consultas
from .config import ConfigError, get_db, roles_de_conexion, roles_privilegiados
from .esquemas import GENEROS
from .ids import siguiente_id
from .seguridad import requiere_clave

log = logging.getLogger("uvicorn.error")


def bd():
    """Base de datos con el usuario de la aplicación (rol readWrite, NUNCA el administrador)."""
    return get_db("app")


def verificar_rol_api():
    """Al arrancar: la API no debe correr con privilegios de administrador.

    Si falta MONGO_URI_APP, get_db lanza ConfigError y la API no arranca (mensaje claro).
    Si no hay red para verificar, solo se avisa en el log.
    """
    db = bd()
    try:
        usuario, roles = roles_de_conexion(db)
    except PyMongoError as e:
        log.warning("No se pudieron verificar los roles de la conexión: %s", e)
        return
    exceso = roles_privilegiados(roles)
    if exceso:
        raise ConfigError(
            f"MONGO_URI_APP usa un usuario con privilegios de administrador ({', '.join(exceso)}). "
            "La API debe usar un usuario con rol readWrite solo sobre la base del proyecto "
            "(ver docs/ADMINISTRACION_ATLAS.md).")
    log.info("API conectada como '%s' con roles %s", usuario, roles)


@asynccontextmanager
async def ciclo_de_vida(_app):
    verificar_rol_api()
    yield


app = FastAPI(title="Recomendador de música", version="1.2", lifespan=ciclo_de_vida)
STATIC = Path(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=STATIC), name="static")


# ---------------- Manejo de errores (seguridad / validación) ----------------
# Regla: al cliente le llega un mensaje genérico; el detalle técnico solo va al log.
@app.exception_handler(DuplicateKeyError)
async def error_duplicado(request, exc):
    log.warning("Clave duplicada: %s", exc)
    return JSONResponse(status_code=409, content={
        "detalle": "Ya existe un registro con esos datos. Intenta de nuevo."})


@app.exception_handler(OperationFailure)
async def error_operacion(request, exc):
    if exc.code == 13:  # Unauthorized
        return JSONResponse(status_code=403, content={
            "detalle": "El usuario de base de datos no tiene permiso para esta operación."})
    if exc.code == 121:  # Document failed validation
        return JSONResponse(status_code=422, content={
            "detalle": "Documento rechazado por la validación de esquema de MongoDB."})
    log.error("Error de MongoDB (código %s): %s", exc.code, exc)
    return JSONResponse(status_code=500, content={
        "detalle": "Error inesperado en la base de datos."})


@app.exception_handler(PyMongoError)
async def error_mongo(request, exc):
    return JSONResponse(status_code=503, content={
        "detalle": "No se pudo conectar con MongoDB Atlas. Revisa .env y Network Access."})


@app.exception_handler(ConfigError)
async def error_config(request, exc):
    return JSONResponse(status_code=500, content={"detalle": str(exc)})


# ---------------- Modelos de entrada ----------------
class CancionIn(BaseModel):
    titulo: str = Field(min_length=1, max_length=120)
    artista_id: int
    genero: str
    duracion_seg: int = Field(ge=30, le=3600)
    anio: int = Field(ge=1600, le=2100)

    @field_validator("genero")
    @classmethod
    def genero_valido(cls, v):
        if v not in GENEROS:
            raise ValueError("Género no válido. Opciones: " + ", ".join(GENEROS))
        return v


class ReproduccionIn(BaseModel):
    usuario_id: int
    cancion_id: int
    calificacion: int = Field(ge=1, le=5)


# ---------------- Páginas y estado ----------------
@app.get("/", include_in_schema=False)
def inicio():
    return FileResponse(STATIC / "index.html")


@app.get("/api/salud")
def salud():
    db = bd()
    db.client.admin.command("ping")
    return {"estado": "conectado", "base": db.name,
            "documentos": {c: db[c].estimated_document_count()
                           for c in ["usuarios", "artistas", "canciones", "reproducciones"]}}


@app.get("/api/generos")
def generos():
    return sorted(GENEROS)


@app.get("/api/artistas")
def listar_artistas():
    """Artistas (id y nombre) ordenados alfabéticamente, para los selectores de la interfaz."""
    return list(bd().artistas.find({}, {"nombre": 1}).sort("nombre", 1))


# ---------------- CRUD de canciones ----------------
@app.get("/api/canciones")
def listar_canciones(q: str = "", genero: str = "", anio_min: int = 0,
                     limite: int = Query(20, ge=1, le=100), saltar: int = Query(0, ge=0)):
    filtro = {}
    if q:
        filtro["titulo"] = {"$regex": re.escape(q), "$options": "i"}
    if genero:
        filtro["genero"] = genero
    if anio_min:
        filtro["anio"] = {"$gte": anio_min}
    col = bd().canciones
    return {"total": col.count_documents(filtro),
            "items": list(col.find(filtro).sort("_id", 1).skip(saltar).limit(limite))}


@app.get("/api/canciones/{cancion_id}")
def obtener_cancion(cancion_id: int):
    c = bd().canciones.find_one({"_id": cancion_id})
    if not c:
        raise HTTPException(404, "La canción no existe")
    return c


@app.post("/api/canciones", status_code=201, dependencies=[Depends(requiere_clave)])
def crear_cancion(c: CancionIn):
    db = bd()
    artista = db.artistas.find_one({"_id": c.artista_id})
    if not artista:
        raise HTTPException(404, "El artista no existe")
    # ID desde un contador atómico (antes: max+1, con condición de carrera)
    doc = {"_id": siguiente_id(db, "canciones"), **c.model_dump(), "artista": artista["nombre"]}
    db.canciones.insert_one(doc)
    return doc


@app.put("/api/canciones/{cancion_id}", dependencies=[Depends(requiere_clave)])
def actualizar_cancion(cancion_id: int, c: CancionIn):
    db = bd()
    artista = db.artistas.find_one({"_id": c.artista_id})
    if not artista:
        raise HTTPException(404, "El artista no existe")
    r = db.canciones.update_one({"_id": cancion_id},
                                {"$set": {**c.model_dump(), "artista": artista["nombre"]}})
    if r.matched_count == 0:
        raise HTTPException(404, "La canción no existe")
    # `reproducciones` guarda copias de genero y artista_id (desnormalización): se mantienen
    # sincronizadas. Si esto fallara a medias, `scripts/migrar_integridad.py` lo repara.
    db.reproducciones.update_many({"cancion_id": cancion_id},
                                  {"$set": {"genero": c.genero, "artista_id": c.artista_id}})
    return db.canciones.find_one({"_id": cancion_id})


@app.delete("/api/canciones/{cancion_id}", dependencies=[Depends(requiere_clave)])
def borrar_cancion(cancion_id: int):
    db = bd()
    if not db.canciones.find_one({"_id": cancion_id}, {"_id": 1}):
        raise HTTPException(404, "La canción no existe")
    # Primero los hijos, luego la canción: si algo falla a medias queda una canción sin
    # reproducciones (inofensivo) y no reproducciones huérfanas.
    borradas = db.reproducciones.delete_many({"cancion_id": cancion_id}).deleted_count
    db.canciones.delete_one({"_id": cancion_id})
    return {"eliminada": cancion_id, "reproducciones_eliminadas": borradas}


# ---------------- Reproducciones y usuarios ----------------
@app.post("/api/reproducciones", status_code=201, dependencies=[Depends(requiere_clave)])
def registrar_reproduccion(r: ReproduccionIn, response: Response):
    """Registra (o actualiza) la reproducción de un usuario para una canción.

    Hay como máximo UNA por (usuario, canción): si ya existía se actualizan la calificación
    y la fecha (HTTP 200); si es nueva se crea (HTTP 201).
    """
    db = bd()
    cancion = db.canciones.find_one({"_id": r.cancion_id})
    if not cancion:
        raise HTTPException(404, "La canción no existe")
    if not db.usuarios.find_one({"_id": r.usuario_id}, {"_id": 1}):
        raise HTTPException(404, "El usuario no existe")
    ahora = datetime.now(timezone.utc)
    res = db.reproducciones.update_one(
        {"usuario_id": r.usuario_id, "cancion_id": r.cancion_id},
        {"$set": {"calificacion": r.calificacion, "fecha": ahora},
         "$setOnInsert": {"artista_id": cancion["artista_id"], "genero": cancion["genero"]}},
        upsert=True)
    creada = res.upserted_id is not None
    if not creada:
        response.status_code = 200
    return {**r.model_dump(), "artista_id": cancion["artista_id"], "genero": cancion["genero"],
            "fecha": ahora, "creada": creada}


@app.get("/api/usuarios/{usuario_id}")
def obtener_usuario(usuario_id: int):
    u = bd().usuarios.find_one({"_id": usuario_id}, {"correo": 0})   # el correo no se expone
    if not u:
        raise HTTPException(404, "El usuario no existe")
    return u


# ---------------- Recomendaciones y estadísticas ----------------
@app.get("/api/top-canciones")
def top(limite: int = Query(10, ge=1, le=50)):
    return consultas.top_canciones(bd(), limite)


@app.get("/api/recomendaciones/{usuario_id}")
def recomendar(usuario_id: int, limite: int = Query(10, ge=1, le=50)):
    db = bd()
    if not db.usuarios.find_one({"_id": usuario_id}, {"_id": 1}):
        raise HTTPException(404, "El usuario no existe")
    return consultas.recomendaciones(db, usuario_id, limite)


@app.get("/api/tambien-escucharon/{cancion_id}")
def tambien(cancion_id: int, limite: int = Query(10, ge=1, le=50)):
    return consultas.tambien_escucharon(bd(), cancion_id, limite)


@app.get("/api/artistas-relacionados/{artista_id}")
def relacionados(artista_id: int, limite: int = Query(5, ge=1, le=20)):
    return consultas.artistas_relacionados(bd(), artista_id, limite)


@app.get("/api/genero-por-ciudad")
def genero_ciudad():
    return consultas.genero_por_ciudad(bd())


# ---------------- Demostración de validación de esquema ----------------
@app.post("/api/demo-validacion", dependencies=[Depends(requiere_clave)])
def demo_validacion():
    """Intenta insertar documentos inválidos: MongoDB debe rechazarlos."""
    db = bd()
    pruebas = [
        ("Canción con año 1500 (mínimo 1600)", db.canciones,
         {"_id": 9999991, "titulo": "Prueba", "artista_id": 1, "genero": "Rock",
          "duracion_seg": 200, "anio": 1500}),
        ("Canción sin título (campo obligatorio)", db.canciones,
         {"_id": 9999992, "artista_id": 1, "genero": "Rock", "duracion_seg": 200, "anio": 2024}),
        ("Canción con género inventado (no está en la lista oficial)", db.canciones,
         {"_id": 9999993, "titulo": "Prueba", "artista_id": 1, "genero": "GeneroInventado",
          "duracion_seg": 200, "anio": 2024}),
        ("Reproducción con calificación 9 (máximo 5)", db.reproducciones,
         {"usuario_id": 1, "cancion_id": 1, "calificacion": 9, "fecha": datetime.now(timezone.utc)}),
    ]
    resultado = []
    for nombre, col, doc in pruebas:
        try:
            r = col.insert_one(doc)
            col.delete_one({"_id": r.inserted_id})
            resultado.append({"prueba": nombre, "rechazado": False, "codigo": None})
        except WriteError as e:
            resultado.append({"prueba": nombre, "rechazado": e.code == 121, "codigo": e.code})
    return {"pruebas": resultado}
