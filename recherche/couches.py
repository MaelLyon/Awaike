"""python recherche/couches.py [périodes] : une couche, plusieurs, ou un mélange de réseaux ? Sur les données fictives de la démonstration.
Trois semaines par période ; la même simulation pour tous, et des réponses toujours justes. ± : intervalle à 95 % de l'écart avec le réseau habituel."""
import copy, os, sys
os.environ.setdefault("OMP_NUM_THREADS", "1")
from concurrent.futures import ProcessPoolExecutor

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from awaike import _M

V, veille, simulation = _M["veilles"], _M["veille"], _M["simulation"]
RESEAUX = {"16 (habituel)": [[16]], "8 puis 8": [[8, 8]], "16 puis 16": [[16, 16]], "16 puis 16 puis 16": [[16, 16, 16]], "32 puis 16 puis 8": [[32, 16, 8]],
           "mélange : 16, 8-8 et 16-16-16": V.DEMO_COUCHES, "mélange d'une couche : 8, 16 et 32": [[8], [16], [32]]}


def periode(a):
    nom, graine = a
    v = V.Veille(copy.deepcopy(V.DEMO), essai=True)
    v.reseau = veille.Melange(v.c, RESEAUX[nom])
    T, ping, lat, tk, y, vrais = simulation.flux(np.random.default_rng(graine), 3)
    R = []
    for i, t in enumerate(T):                               # comme Veilles._demonstration
        for x in tk[i][:-1]:
            v.recevoir(t, "tickets", x)
        l, r = v.donner({"ping": float(ping[i]), "latence": round(float(lat[i])), **({"tickets": tk[i][-1]} if tk[i] else {})}, t)
        if r:
            R.append(i)
            v.juger(l["id"], bool(y[i]))
        elif i % 144 == 143:
            for x in v.a_relire_un_peu()[:1]:
                v.juger(x["id"], bool(y[x["id"]]))
    return sum(any(a <= i < b for i in R) for a, b in vrais) / len(vrais), sum(not y[i] for i in R)


if __name__ == "__main__":
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 60
    with ProcessPoolExecutor() as e:
        L = np.array(list(e.map(periode, [(n, g) for n in RESEAUX for g in range(1000, 1000 + N)], chunksize=5))).reshape(len(RESEAUX), N, 2)
    marge = lambda d: 1.96 * d.std(ddof=1) / N ** 0.5
    print(f"{N} périodes de trois semaines")
    for n, x in zip(RESEAUX, L):
        d = x - L[0]
        print(f"{n:38s} vus {x[:, 0].mean():4.0%} (écart {100 * d[:, 0].mean():+.1f} ± {100 * marge(d[:, 0]):.1f} points)   inutiles {x[:, 1].mean():4.1f} (écart {d[:, 1].mean():+.1f} ± {marge(d[:, 1]):.1f})")
