# Administración en MongoDB Atlas (usuarios, roles y niveles de acceso)

> Los nombres de menús de Atlas pueden variar un poco según el idioma y la versión.
> Ruta general: menú izquierdo → **Seguridad → Acceso a bases de datos y redes**.

## 1. Usuarios de base de datos (control de permisos)

Crea **tres** usuarios. Pestaña **Usuarios de bases de datos → Agregar nuevo usuario de base de datos**,
método *Contraseña* (usa contraseñas solo con letras y números para evitar problemas en la URI).

| Usuario | Privilegios en Atlas | Para qué se usa | Variable en `.env` |
|---|---|---|---|
| `admin_proyecto` | Rol integrado **Atlas admin** | Cargar datos, crear colecciones, índices | `MONGO_URI` |
| `app_escritura` | Privilegios específicos: rol **readWrite**, base `musica_recomendador` | La API (CRUD y recomendaciones) | `MONGO_URI_APP` |
| `app_lectura` | Privilegios específicos: rol **read**, base `musica_recomendador` | Reportes y consultas sin riesgo de modificar | `MONGO_URI_LECTURA` |

En *Privilegios de base de datos* usa **Agregar privilegios específicos** (no el rol "cualquier base de datos"):
selecciona el rol `readWrite` o `read` y escribe `musica_recomendador` como base de datos.
Opcional: en *Restringir acceso a recursos específicos* limita cada usuario a tu clúster.

> Principio de **mínimo privilegio**: cada componente solo recibe el acceso que necesita.
>
> **Cada rol usa su propia variable y no hay "plan B"**: si falta `MONGO_URI_APP`, la API **no arranca** y lo
> dice con un mensaje claro (antes usaba en silencio la credencial de administrador). Además, al arrancar la
> API consulta con qué roles está conectada y **se niega a iniciar** si el usuario tiene privilegios de
> administrador (`atlasAdmin`, `readWriteAnyDatabase`, etc.).

> **Usuario por defecto de Atlas:** al crear el clúster, Atlas te crea un usuario (con nombre parecido a
> `tunombre_db_user`) con rol *Atlas admin*. Si lo usas, estás trabajando como administrador en todo. Úsalo solo
> como `admin_proyecto` o, mejor, crea los tres usuarios de la tabla y **elimina el usuario por defecto**.

## 2. Acceso de red (Network Access / IP Access List)

Pestaña **Acceso a la red → Agregar dirección IP**: agrega tu IP actual. Evita `0.0.0.0/0`.
Si cambias de red (casa, escuela), agrega la nueva IP.

## 3. Cadenas de conexión

Para cada usuario, la URI es la misma con distinto usuario y contraseña:
`mongodb+srv://USUARIO:PASSWORD@musica-cluster.rx0ossn.mongodb.net/?retryWrites=true&w=majority`
Cópialas en tu `.env` (plantilla en `.env.example`). Además define `API_KEY`, la clave que exige la API
para crear, editar o borrar datos (mínimo 16 caracteres):
```bash
python -c "import secrets; print(secrets.token_urlsafe(24))"
```

## 4. Verificar que los permisos funcionan

```bash
python scripts/probar_roles.py
```
El script muestra con qué usuario y roles está conectada cada credencial, prueba las acciones y compara con lo
esperado. **Termina con error (código 1)** si algo no coincide, incluida una variable sin configurar. Resultado
esperado en Atlas (esto es evidencia para el reporte):

| Acción | administrador | aplicación | solo lectura |
|---|---|---|---|
| Leer canciones | PERMITIDO | PERMITIDO | PERMITIDO |
| Escribir en la base del proyecto | PERMITIDO | PERMITIDO | **RECHAZADO** (código 13) |
| Escribir en OTRA base | PERMITIDO | **RECHAZADO** | **RECHAZADO** |
| Roles de administrador | los tiene | **no debe tenerlos** | **no debe tenerlos** |
| Bases que puede ver | todas | solo `musica_recomendador` | solo `musica_recomendador` |

## 5. Otras medidas de seguridad aplicadas
- Credenciales en `.env`, excluido de Git con `.gitignore`.
- Validación de esquema (`$jsonSchema`) que rechaza datos inválidos (`python scripts/validacion.py`).
- La API devuelve 403 si el rol no tiene permiso, 422 si el documento no pasa la validación y 409 si hay una clave duplicada, siempre con mensajes genéricos (el detalle técnico solo va al log).
- **Clave de API** (`X-API-Key`) obligatoria en toda operación que modifica datos (crear, editar, borrar, registrar reproducciones). Sin `API_KEY` configurada, la escritura queda deshabilitada. Las consultas de lectura son abiertas. Una prueba automática verifica que ninguna ruta de escritura quede sin proteger.
- La consulta de usuarios no devuelve el correo (dato personal).
- Conexión cifrada (TLS) por defecto con `mongodb+srv://`.
- **Entrega segura:** `python scripts/empaquetar.py` crea el .zip sin `.env` ni `.venv` y se niega a crearlo si encuentra una URI con contraseña o cualquier credencial de tu `.env` pegada en algún archivo.

> Limitaciones conocidas: la clave de API es una protección sencilla (no hay usuarios finales, sesiones ni
> límite de peticiones contra fuerza bruta). Para publicar la API en internet haría falta autenticación real,
> HTTPS y *rate limiting*.

## 6. Si una credencial se expuso (rotación)
Si compartiste un `.env`, o un .zip/captura/repositorio que lo incluía, **trata esa contraseña como comprometida**:
1. Atlas → *Database Access* → junto al usuario → **Edit** → **Edit Password** → pon una nueva y actualiza tu `.env`.
2. Revisa *Network Access*: no debe existir `0.0.0.0/0` (acceso desde cualquier lugar); deja solo tu IP.
3. Revisa *Activity Feed* (alertas y actividad) por conexiones que no reconozcas.
4. Si el usuario expuesto era el de por defecto de Atlas, elimínalo cuando los tres usuarios del proyecto funcionen.
5. Si llegó a un repositorio Git, cambiar la contraseña es lo que cuenta: borrar el archivo del historial no basta.
