# Recomendador de música · MongoDB Atlas

Proyecto de Bases de Datos No Relacionales en la nube. Sistema de recomendación
("quien escuchó esto también escuchó…") con **MongoDB Atlas**: **31,399 documentos** en 4 colecciones,
validación de esquema, administración de roles y una aplicación web/API en Python que se conecta
y consume los datos de la nube.

## Requisitos
- **Python 3.11 o superior** (desarrollado con 3.13 y probado también con 3.12; `pymongo` 4.19 ya no soporta versiones anteriores)
- Cuenta de MongoDB Atlas con un clúster M0 (gratis) → ver `docs/ADMINISTRACION_ATLAS.md`

## Puesta en marcha
```bash
# 1. Entorno virtual e instalación (versiones exactas en requirements.txt)
python -m venv .venv
.venv\Scripts\activate            # Windows   (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt

# 2. Credenciales: copia .env.example a .env y completa los TRES usuarios de Atlas (admin, app y lectura)
#    y una API_KEY. La API no arranca sin MONGO_URI_APP ni con un usuario administrador.
copy .env.example .env            # Mac/Linux: cp .env.example .env

# 3. Comprobar conexión
python scripts/probar_conexion.py

# 4. Generar y cargar los datos (31,399 documentos). Pide confirmación porque BORRA y recrea
#    las colecciones; para automatizar usa:  python scripts/generar_datos.py --confirmar
python scripts/generar_datos.py

# 5. Validación de esquema y CRUD
python scripts/validacion.py
python scripts/demo_crud.py

# 6. Administración: verifica que cada usuario tenga exactamente los permisos previstos
#    (termina con error si algo no coincide)
python scripts/probar_roles.py

# 7. Aplicación web + API
python -m uvicorn app.main:app --reload
#   Web:  http://127.0.0.1:8000
#   API:  http://127.0.0.1:8000/docs
#   Para crear/editar/borrar en la web, escribe la API_KEY de tu .env en el campo "Clave de API".
```

### ¿Ya tenías la base cargada de una versión anterior?
No hace falta regenerar nada: `python scripts/migrar_integridad.py --solo-revisar` informa qué cambiaría y,
sin esa bandera, crea el índice único, repara copias desfasadas, inicializa el contador de IDs y aplica
los validadores. Es seguro repetirlo. (Para estrenar calificaciones con sentido sí hay que regenerar: paso 4.)

### Pruebas y evaluación
```bash
pip install -r requirements-dev.txt
pytest                            # pruebas automáticas (no necesitan Atlas)
python scripts/evaluar.py         # calidad del recomendador (prueba de retención)
```
**Prueba de la interfaz (opcional):** ejecuta la página en un DOM real contra la API (con datos en memoria) y verifica el
ciclo escuchar–calificar–recomendar, la paginación, el CRUD, el teclado y que un título malicioso no ejecute código.
Requiere [Node.js](https://nodejs.org) 18 o superior; `pytest` la omite si no está instalado:
```bash
cd tests/e2e && npm install && cd ../..
pytest tests/test_interfaz_e2e.py
```

## Estructura
| Ruta | Contenido |
|---|---|
| `app/config.py` | Conexión a Atlas desde `.env` (roles admin / app / lectura) |
| `app/main.py` | API REST (CRUD + recomendaciones) |
| `app/consultas.py` | Aggregation pipelines (recomendador, arranque en frío, estadísticas) |
| `app/esquemas.py` | Validación `$jsonSchema` y lista oficial de géneros |
| `app/seguridad.py` | Clave de API para las operaciones que modifican datos |
| `app/indices.py` · `app/ids.py` · `app/migracion.py` | Índices, contador atómico de IDs y pasos de la migración |
| `app/static/index.html` | Interfaz web que consume la API (escuchar y calificar, paginación, accesible, sin recursos externos) |
| `scripts/` | Conexión, carga automática, validación, CRUD, roles, migración y evaluación |
| `tests/` | Pruebas automáticas (integridad, recomendador, seguridad, documentación e interfaz) |
| `consultas/consultas.js` | Consultas para mongosh / Compass |
| `docs/` | Guía de administración de Atlas y reporte |

## Colecciones
| Colección | Documentos | Descripción |
|---|---|---|
| usuarios | 1,000 | perfil, ciudad, géneros favoritos |
| artistas | 72 | nombre, país, géneros |
| canciones | 327 | título, artista (desnormalizado), género, año |
| reproducciones | 30,000 | una por (usuario, canción): fecha y calificación 1–5 |
| contadores | 1 | siguiente ID de canciones (no cuenta como dato del proyecto) |

Total de datos: **31,399 documentos** (requisito: más de 10,000).

## Origen de los datos
- **Reales:** el catálogo de 72 artistas y 327 canciones (artistas, títulos y años de lanzamiento).
- **Sintéticos:** los 1,000 usuarios (nombres y correos generados con Faker), sus 30,000 reproducciones y calificaciones, creados con reglas y semilla fija (42), por lo que cada ejecución produce los mismos datos.
- Ninguna persona real aparece como usuaria. Nunca subas `.env` a GitHub ni lo incluyas al comprimir el proyecto.

## Entrega del proyecto
```bash
python scripts/empaquetar.py      # crea ../recomendador-musica-entrega.zip
```
Excluye `.env` y `.venv`, y **se niega a crear el zip** si detecta una URI con contraseña o una credencial de tu `.env`
en cualquier archivo. Si alguna vez compartiste tu `.env`, cambia esas contraseñas (ver `docs/ADMINISTRACION_ATLAS.md`, sección 6).

## Consultas en mongosh (opcional)
```bash
mongosh "mongodb+srv://musica-cluster.rx0ossn.mongodb.net/musica_recomendador" --username admin_proyecto consultas/consultas.js
```

## Integrantes
- _(Nombre completo — rol en el equipo)_
- _(Nombre completo — rol en el equipo)_
