"""
Aplica las mejoras de integridad a la base que YA tienes en Atlas (sin regenerar datos):

  1. Revisa reproducciones duplicadas (mismo usuario y canción).
  2. Crea el índice único (usuario_id, cancion_id) y los demás índices.
  3. Repara copias desfasadas de genero/artista_id en reproducciones.
  4. Inicializa el contador de IDs de canciones.
  5. Aplica los validadores $jsonSchema (con lista oficial de géneros) si los datos los cumplen.

Uso:
    python scripts/migrar_integridad.py                       # revisa y aplica; se detiene si hay duplicados
    python scripts/migrar_integridad.py --limpiar-duplicados  # conserva la más reciente de cada par
    python scripts/migrar_integridad.py --solo-revisar        # no modifica nada

Es seguro ejecutarlo varias veces. Requiere el usuario ADMIN (MONGO_URI).
"""
import argparse
import sys

import _ruta  # noqa: F401
from app import migracion
from app.config import get_db

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("--limpiar-duplicados", action="store_true",
                help="borra las reproducciones repetidas, conservando la más reciente")
ap.add_argument("--solo-revisar", action="store_true", help="solo informa, no modifica nada")
args = ap.parse_args()

db = get_db("admin")
print(f"Base: {db.name}\n")

# 1) Duplicados
dup = migracion.duplicados(db)
print(f"[1] Reproducciones duplicadas: {len(dup)} pares afectados")
if dup and not args.solo_revisar:
    if not args.limpiar_duplicados:
        print("    No se puede crear el índice único con duplicados. Revisa y vuelve a ejecutar con")
        print("    --limpiar-duplicados (se conserva la reproducción más reciente de cada par).")
        sys.exit(1)
    print(f"    Borradas: {migracion.limpiar_duplicados(db)}")

if args.solo_revisar:
    print("\nModo --solo-revisar: no se modificó nada.")
    sys.exit(0)

# 2) Índices
quitados = migracion.aplicar_indices(db)
print("[2] Índices creados/verificados" + (f"; eliminados por redundantes: {', '.join(quitados)}" if quitados else ""))

# 3) Copias desnormalizadas
print(f"[3] Reproducciones con genero/artista_id desfasados y corregidas: {migracion.sincronizar_desnormalizados(db)}")

# 4) Contador
print(f"[4] Contador de canciones en: {migracion.sembrar_contadores(db)}")

# 5) Validadores
print("[5] Validadores de esquema:")
for coleccion, estado in migracion.aplicar_validadores(db).items():
    print(f"      {coleccion:15} {estado}")
print("\nListo.")
