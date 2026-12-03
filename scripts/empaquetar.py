"""
Crea el .zip de entrega SIN secretos ni archivos pesados.

  - Excluye .env, .venv, __pycache__, .git, etc.
  - Revisa que ningún archivo incluido contenga una URI de MongoDB con contraseña real ni
    las contraseñas/claves que haya en tu .env (por si alguien las pegó en un documento).
  - Si encuentra algo, NO crea el zip y te dice en qué archivo y línea (sin mostrar el secreto).

    python scripts/empaquetar.py
"""
import re
import sys
import zipfile
from pathlib import Path

DIRS_EXCLUIDOS = {".venv", "venv", "__pycache__", ".pytest_cache", ".git", "node_modules", ".idea", ".vscode"}
NOMBRES_EXCLUIDOS = {".env"}
SUFIJOS_EXCLUIDOS = {".pyc", ".zip"}
PATRON_URI = re.compile(r"mongodb(?:\+srv)?://([^:/\s]+):([^@\s]+)@")
EJEMPLOS = {"CAMBIAR", "PASSWORD", "CONTRASEÑA", "TU_PASSWORD", "<password>", "<db_password>"}
LONGITUD_MIN_SECRETO = 6
MARCA_FALSO = "pragma: allowlist secret"   # para contraseñas falsas a propósito (p. ej. en pruebas)


def archivos_a_empaquetar(raiz):
    for ruta in sorted(Path(raiz).rglob("*")):
        rel = ruta.relative_to(raiz)
        if (ruta.is_file() and not set(rel.parts) & DIRS_EXCLUIDOS and ruta.name not in NOMBRES_EXCLUIDOS
                and ruta.suffix not in SUFIJOS_EXCLUIDOS):
            yield ruta


def secretos_del_env(raiz):
    """Contraseñas de las URIs y API_KEY que haya en el .env local (para buscarlas en el resto)."""
    env = Path(raiz) / ".env"
    if not env.exists():
        return set()
    texto = env.read_text(encoding="utf-8", errors="ignore")
    secretos = {m.group(2) for m in PATRON_URI.finditer(texto)}
    secretos |= {m.group(1).strip() for m in re.finditer(r"^API_KEY=(.+)$", texto, re.M)}
    return {s for s in secretos if len(s) >= LONGITUD_MIN_SECRETO and s not in EJEMPLOS}


def buscar_secretos(raiz):
    """[(archivo, nº de línea, motivo)] de lo que parezca una credencial. Nunca incluye el valor."""
    conocidos = secretos_del_env(raiz)
    hallazgos = []
    for ruta in archivos_a_empaquetar(raiz):
        try:
            lineas = ruta.read_text(encoding="utf-8").splitlines()
        except (UnicodeDecodeError, OSError):
            continue   # binario
        rel = ruta.relative_to(raiz).as_posix()
        for n, linea in enumerate(lineas, start=1):
            for m in PATRON_URI.finditer(linea):
                if m.group(2) not in EJEMPLOS and MARCA_FALSO not in linea:
                    hallazgos.append((rel, n, "URI de MongoDB con contraseña"))
            if any(s in linea for s in conocidos):
                hallazgos.append((rel, n, "contiene una credencial de tu .env"))
    return hallazgos


def main(raiz=None):
    raiz = Path(raiz) if raiz else Path(__file__).resolve().parents[1]
    hallazgos = buscar_secretos(raiz)
    if hallazgos:
        print("NO se creó el zip: se encontraron posibles credenciales:")
        for archivo, linea, motivo in hallazgos:
            print(f"  {archivo}:{linea}  ({motivo})")
        print("Quítalas (y cambia esa contraseña en Atlas si ya salió de tu equipo) y vuelve a ejecutar.")
        return 1
    destino = raiz.parent / f"{raiz.name}-entrega.zip"
    destino.unlink(missing_ok=True)
    with zipfile.ZipFile(destino, "w", zipfile.ZIP_DEFLATED) as z:
        archivos = list(archivos_a_empaquetar(raiz))
        for ruta in archivos:
            z.write(ruta, Path(raiz.name) / ruta.relative_to(raiz))
    print(f"Creado: {destino}  ({len(archivos)} archivos, {destino.stat().st_size / 1024:.0f} KB)")
    print("Excluido: .env, .venv, __pycache__, .git y otros archivos locales.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
