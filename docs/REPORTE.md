# Reporte del proyecto: Recomendador de música con MongoDB Atlas

**Integrantes:** _(completar: nombres completos y rol de cada uno)_  
**Materia:** Bases de datos no relacionales en la nube  **Fecha:** _(completar)_

## 1. Bases de datos no relacionales en la nube
### Características y ventajas
Esquema flexible, escalabilidad horizontal, alta disponibilidad con réplicas, sin servidores propios que mantener, acceso desde cualquier lugar y respaldos/monitoreo integrados.

### Tipos de gestores
| Tipo | Funcionamiento | Ejemplo | Idóneo para |
|---|---|---|---|
| Orientada a **documentos** | Documentos JSON/BSON flexibles | **MongoDB** | Perfiles, catálogos, apps web |
| Orientada a **columnas** | Familias de columnas, escrituras masivas | Cassandra | Logs, series de tiempo |
| Orientada a **grafos** | Nodos y relaciones | Neo4j | Redes y recomendaciones muy conectadas |
| Orientada a **objetos** | Objetos del lenguaje de programación | db4o | Modelos de objetos complejos |

### Selección del gestor
Se eligió **MongoDB Atlas** (documentos): usuarios, canciones y reproducciones son documentos con listas internas (`generos_favoritos`), las recomendaciones se resuelven con aggregation pipelines y Atlas ofrece nivel gratuito en la nube. Un grafo sería más natural para recomendar, pero MongoDB sigue siendo viable (evidencia: consultas A y B).

**Implementación:** clúster M0 `musica-cluster` en AWS. *(Captura del clúster activo.)*

## 2. Creación de bases de datos en la nube
Base `musica_recomendador` con 4 colecciones de datos y una auxiliar (`contadores`), creadas por `scripts/generar_datos.py` (`create_collection` con validador) y sus índices con `create_index`.

| Colección | Documentos | Notas |
|---|---|---|
| `usuarios` | 1,000 | `generos_favoritos` es una lista dentro del documento |
| `artistas` | 72 | catálogo real |
| `canciones` | 327 | catálogo real; incluye el nombre del artista |
| `reproducciones` | 30,000 | una por (usuario, canción): fecha y calificación 1–5 |
| **Total de datos** | **31,399** | requisito: más de 10,000 |

- **Origen de los datos:** el catálogo de artistas y canciones es real; los usuarios (Faker) y sus reproducciones y calificaciones son sintéticos, generados con reglas y semilla fija para que cada ejecución sea idéntica.
- **Índices:** único compuesto `(usuario_id, cancion_id)` (impide reproducciones repetidas y acelera las búsquedas por usuario), `cancion_id`, `artista_id`, `genero` y `correo` (único).
- **Desnormalización:** el nombre del artista se copia en `canciones`, y `genero` y `artista_id` se copian en `reproducciones`, para evitar un `$lookup` en cada consulta. El costo es que las copias pueden quedar desfasadas: por eso `PUT /api/canciones/{id}` las actualiza y `scripts/migrar_integridad.py` puede repararlas.
- **IDs:** las canciones nuevas toman su ID de un contador atómico (`contadores`, operador `$inc`), porque calcular "máximo + 1" falla cuando dos altas ocurren a la vez.
- **Automatización:** los datos se generan con Faker y se cargan por lotes con `insert_many`; el script pide confirmación antes de borrar. *(Captura de la salida del script.)*

## 3. Manipulación de datos
- **Create:** `insert_one` / `POST /api/canciones`
- **Read:** `find`, filtros, agregaciones / `GET /api/canciones`, `/api/top-canciones`, `/api/recomendaciones/{id}`
- **Update:** `update_one` con `$set` / `PUT /api/canciones/{id}` (propaga género y artista a las reproducciones). Registrar una reproducción usa `update_one(..., upsert=True)`: si ya existía se actualiza la calificación.
- **Delete:** `delete_one`, `delete_many` / `DELETE /api/canciones/{id}` (borra primero sus reproducciones).
- **Validación de esquema** (`$jsonSchema`): tipos, rangos (año 1600–2100, calificación 1–5) y lista oficial de 15 géneros; se prueba con `scripts/validacion.py` *(captura de rechazos)*. La API valida además con Pydantic y devuelve 422 (datos inválidos) o 409 (clave duplicada) sin exponer detalles internos.
- Rendimiento: comparar `explain("executionStats")` con y sin índice (final de `consultas/consultas.js`).

## 4. Administración de bases de datos
Ver `docs/ADMINISTRACION_ATLAS.md`. Tres usuarios (admin, readWrite, read), lista de IP permitidas y prueba con `scripts/probar_roles.py`. *(Capturas de Database Access, Network Access y salida de probar_roles.)*

## 5. Conexión a la base de datos en la nube
La aplicación (FastAPI) se integra con Atlas mediante el driver oficial **PyMongo** y una cadena `mongodb+srv://` leída desde `.env` (`app/config.py`). La API se conecta con el usuario de rol `readWrite` (`MONGO_URI_APP`); el administrador solo se usa en los scripts de carga y migración. Esto **se hace cumplir**, no solo se documenta: cada rol lee su propia variable sin alternativa, y al arrancar la API consulta con qué roles está conectada (`connectionStatus`) y se niega a iniciar si tiene privilegios de administrador. `scripts/probar_roles.py` verifica el comportamiento real de los tres usuarios y falla si no coincide con lo esperado. *(Captura de la salida.)* Las operaciones que modifican datos exigen además una clave de API (`X-API-Key`); la consulta de usuarios no devuelve el correo.

## 6. Consumo de datos en la nube
API REST (`app/main.py`) y una interfaz web (`app/static/index.html`) que consume los endpoints con `fetch`. Documentación interactiva automática en `/docs`. *(Capturas de la web y de `/docs`.)*

La web no solo muestra datos: permite **probar el ciclo completo del recomendador**. En *Recomendaciones*, cada canción sugerida se puede «Escuchar» con una calificación de 1 a 5 (`POST /api/reproducciones`): el dato se guarda en Atlas y la lista se recalcula al instante, de modo que la canción escuchada desaparece y entran otras nuevas. Desde cualquier fila se puede saltar a *También escucharon*. En *Canciones (CRUD)* el artista se elige por nombre (`GET /api/artistas`) y el listado tiene paginación (`limite` y `saltar` en la API).

**Accesibilidad y seguridad de la interfaz:** pestañas con el patrón ARIA (`tablist`, `tab`, `tabpanel`) y manejo con flechas, Inicio y Fin; enlace para saltar al contenido; resultados y errores anunciados a lectores de pantalla; tablas con título y encabezados `scope`; respeto a `prefers-reduced-motion`; sin recursos externos (se eliminó Google Fonts). Todo texto que viene de la base se inserta escapado, y las acciones de las tablas usan atributos `data-*` con un solo manejador de eventos en lugar de JavaScript dentro del HTML generado. Una prueba automática ejecuta la página en un DOM real (jsdom) contra la API y verifica el ciclo escuchar–calificar–recomendar, la paginación, el CRUD, la navegación por teclado y que un título malicioso no ejecute código. *(Captura de la salida.)*

## 7. Dimensión socioafectiva
- **Razonamiento crítico, lógico y matemático:** el recomendador es un filtrado colaborativo: se buscan los 50 usuarios con más canciones en común y se puntúan las canciones que a ellos les gustaron (calificación ≥ 4) y el usuario aún no escucha; el puntaje es la suma de las canciones en común de cada vecino. Para saber si funciona se hizo una **prueba de retención** (`scripts/evaluar.py`): a cada usuario se le ocultan 6 de sus 30 canciones y se mide si el sistema recupera las que le gustaron.

  | Método (top-10) | Acierto (hit@10) | Recall@10 | Canciones distintas |
  |---|---|---|---|
  | Al azar | 13.4 % | 3.4 % | 327 |
  | Más populares | 22.9 % | 6.1 % | 19 |
  | **Recomendador colaborativo** | **89.4 %** | **58.4 %** | 265 |

  Hallazgos: (1) el recomendador supera por mucho a las líneas base; (2) usar las calificaciones como peso **no** mejoró el acierto de forma medible (las variantes probadas quedaron entre 89 % y 90 %), así que solo se conservó el filtro de "me gustó"; (3) para un usuario nuevo sin historial se pasó de una lista vacía a recomendar lo más gustado en sus géneros favoritos (de 0 % a 99.7 % de acierto). *Limitación:* los datos son sintéticos y se generan alrededor de los géneros favoritos, por lo que estas cifras son un techo optimista y sirven para comparar métodos entre sí, no para predecir el desempeño con usuarios reales.
- **Trabajo en equipo:** repartir roles (BD/Atlas, scripts, API y web, documentación) y registrar quién hizo qué. *(Completar.)*
- **Gestión de la información:** reportes de top canciones (con calificación promedio) y género por ciudad para apoyar decisiones; las cifras de este reporte se verifican con pruebas automáticas contra los datos generados.
- **Ética y responsabilidad:** el catálogo es público y los usuarios son sintéticos (no hay datos personales reales); credenciales fuera del código y del repositorio (`.env`), con un script de empaquetado que se niega a incluir secretos; mínimo privilegio con tres usuarios de base de datos y verificación al arrancar; la API no expone detalles internos de errores ni datos personales.

## 8. Conclusiones
*(Borrador: adáptalo con tus propias palabras y experiencias.)*
- El modelo de documentos encaja con este problema: las listas internas (`generos_favoritos`) y las agregaciones permitieron resolver el recomendador sin un motor aparte, aunque un grafo seguiría siendo más natural para relaciones muy conectadas.
- Desnormalizar ahorra consultas pero exige mantener las copias sincronizadas; se detectó un caso real (editar una canción dejaba géneros viejos en miles de reproducciones) y se corrigió con propagación, un script de reparación y pruebas.
- La validación en dos capas (Pydantic y `$jsonSchema`) más un índice único evitan datos incorrectos aunque se escriba directamente en la base.
- Medir importa: la intuición de que "usar calificaciones mejora las recomendaciones" no se sostuvo con los datos, y la mejora que sí se notó (arranque en frío) no era la esperada.
- Limitaciones: datos sintéticos, clúster gratuito M0 (512 MB) y una protección de la API sencilla (una clave para las escrituras, lecturas abiertas, sin usuarios finales ni límite de peticiones), adecuada para demostración y no para publicarla en internet.
- Mejoras posibles: autenticación en la API, búsqueda de texto con Atlas Search, y evaluar con usuarios reales.

## Evidencias por tomar (capturas)
| Qué | Cómo obtenerla |
|---|---|
| Clúster activo | Atlas → Database → Overview |
| Carga de datos | salida de `python scripts/generar_datos.py` |
| Rechazos de validación | salida de `python scripts/validacion.py` |
| Usuarios y accesos | Atlas → Database Access y Network Access |
| Permisos por rol | salida de `python scripts/probar_roles.py` |
| Aplicación | web en `http://127.0.0.1:8000` y documentación en `/docs` |
| Pruebas y calidad | salida de `pytest` y de `python scripts/evaluar.py` |
| Interfaz: ciclo escuchar–calificar | Recomendaciones → «Escuchar» en una fila → mensaje de confirmación y lista actualizada |
| Rendimiento con índice | `explain("executionStats")` al final de `consultas/consultas.js` |
