"""
Evalúa la calidad del recomendador con una prueba de retención (hold-out):
a cada usuario se le OCULTAN 6 de sus 30 canciones, se recomienda con las 24 restantes y se
mide si recupera lo oculto que le gustó (calificación >= 4). Sin conectarse a Atlas.

Uso:
    python scripts/evaluar.py [--semilla 7] [--ocultar 6]

Métricas (top-10):
  hit@10        % de usuarios a los que se les acertó al menos una canción oculta que les gustó
  recall@10     % de las canciones ocultas que les gustaron y que se lograron recuperar
  precision@10  % de las 10 recomendaciones que eran aciertos
  distintas     canciones diferentes recomendadas en total (diversidad del catálogo)

`recomendar_python` es una réplica de app/consultas.py::recomendaciones; la prueba
tests/test_evaluacion.py verifica que dan exactamente el mismo resultado que el pipeline real.
"""
import argparse
import random
from collections import Counter, defaultdict

import _ruta  # noqa: F401
from generar_datos import construir_datos

UMBRAL_GUSTO = 4


def recomendar_python(historial, usuario, k=10, n_vecinos=50):
    """Réplica del pipeline de recomendaciones. `historial` = {usuario: {cancion: calificacion}}."""
    mis = historial[usuario]
    por_cancion = defaultdict(set)
    for u, d in historial.items():
        for s in d:
            por_cancion[s].add(u)
    en_comun = Counter()
    for s in mis:
        for v in por_cancion[s]:
            if v != usuario:
                en_comun[v] += 1
    vecinos = sorted(en_comun.items(), key=lambda x: (-x[1], x[0]))[:n_vecinos]
    puntaje = Counter()
    for v, w in vecinos:
        for s, cal in historial[v].items():
            if s not in mis and cal >= UMBRAL_GUSTO:
                puntaje[s] += w
    return [s for s, _ in sorted(puntaje.items(), key=lambda x: (-x[1], x[0]))[:k]]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--semilla", type=int, default=7)
    ap.add_argument("--ocultar", type=int, default=6, help="canciones ocultas por usuario")
    args = ap.parse_args()

    _, canciones, usuarios, reproducciones = construir_datos()
    genero = {c["_id"]: c["genero"] for c in canciones}
    favoritos = {u["_id"]: set(u["generos_favoritos"]) for u in usuarios}

    rnd = random.Random(args.semilla)
    completo = defaultdict(dict)
    for r in reproducciones:
        completo[r["usuario_id"]][r["cancion_id"]] = r["calificacion"]
    entrenamiento, oculto = {}, {}
    for u, d in completo.items():
        items = sorted(d.items())
        rnd.shuffle(items)
        oculto[u] = dict(items[:args.ocultar])
        entrenamiento[u] = dict(items[args.ocultar:])
    relevantes = {u: {s for s, c in d.items() if c >= UMBRAL_GUSTO} for u, d in oculto.items()}

    gustos = Counter(s for d in entrenamiento.values() for s, c in d.items() if c >= UMBRAL_GUSTO)

    def populares(u, k=10):
        return [s for s, _ in sorted(gustos.items(), key=lambda x: (-x[1], x[0])) if s not in entrenamiento[u]][:k]

    def al_azar(u, k=10):
        return random.Random(u).sample([c for c in genero if c not in entrenamiento[u]], k)

    metodos = [("Al azar", al_azar),
               ("Más populares (sin personalizar)", populares),
               ("Recomendador (colaborativo)", lambda u: recomendar_python(entrenamiento, u))]
    print(f"Prueba de retención: {len(entrenamiento)} usuarios, se ocultan {args.ocultar} canciones c/u\n")
    print(f"{'Método':36}{'hit@10':>8}{'recall@10':>11}{'precision@10':>14}{'distintas':>11}")
    for nombre, f in metodos:
        n = hits = 0
        rec = prec = 0.0
        distintas = set()
        for u in sorted(entrenamiento):
            rel = relevantes[u]
            if not rel:
                continue
            r = f(u)
            h = len(set(r) & rel)
            n += 1
            hits += h > 0
            rec += h / len(rel)
            prec += h / 10
            distintas |= set(r)
        print(f"{nombre:36}{hits/n:>8.1%}{rec/n:>11.1%}{prec/n:>14.1%}{len(distintas):>11}")

    # Arranque en frío: usuario sin historial; solo se conocen sus géneros favoritos.
    gusto_total = {u: {s for s, c in d.items() if c >= UMBRAL_GUSTO} for u, d in completo.items()}
    pop_global = Counter(s for d in completo.values() for s, c in d.items() if c >= UMBRAL_GUSTO)
    pop_genero = defaultdict(Counter)
    for d in completo.values():
        for s, c in d.items():
            if c >= UMBRAL_GUSTO:
                pop_genero[genero[s]][s] += 1

    def frio_global(u, k=10):
        return [s for s, _ in sorted(pop_global.items(), key=lambda x: (-x[1], x[0]))[:k]]

    def frio_generos(u, k=10):
        c = Counter()
        for g in favoritos[u]:
            c.update(pop_genero[g])
        return [s for s, _ in sorted(c.items(), key=lambda x: (-x[1], x[0]))[:k]]

    print("\nArranque en frío (usuario nuevo, sin historial)")
    print(f"{'Método':36}{'hit@10':>8}{'precision@10':>14}")
    for nombre, f in [("Lista vacía (antes)", lambda u: []),
                      ("Más populares globales", frio_global),
                      ("Populares en sus géneros favoritos", frio_generos)]:
        hits = prec = 0
        for u in completo:
            h = len(set(f(u)) & gusto_total[u])
            hits += h > 0
            prec += h / 10
        print(f"{nombre:36}{hits/len(completo):>8.1%}{prec/len(completo):>14.1%}")
    print("\nNota: los datos son sintéticos y se generan alrededor de los géneros favoritos,"
          "\npor lo que estas cifras son un techo optimista; sirven para comparar métodos entre sí.")


if __name__ == "__main__":
    main()
