"""python recherche/garde.py [variante de banc.py] : lancé avant chaque mise en prod. Une version qui ferait nettement reculer la qualité des réveils n'est pas déployée.
Quatre métiers FICTIFS, toujours les mêmes périodes et les mêmes réponses : le même code donne les mêmes chiffres. Les deux côtés comptent, besoins vus et réveils inutiles."""
import multiprocessing as mp, os, sys, time

import banc

GRAINES = range(3)
# métier : besoins vus au moins (part), réveils inutiles au plus (par période). Mesuré le 28/12/2026 : voir docs/RECHERCHE.md. Marge volontaire : c'est un garde-fou, pas un classement.
LIMITES = {"incident": (0.85, 12), "clients": (0.65, 8), "trafic": (0.7, 12), "reserve": (0.85, 9), "incident_discret": (0.7, 18), "reserve_bruyante": (0.85, 15)}

if __name__ == "__main__":
    variante = sys.argv[1] if len(sys.argv) > 1 else "+ deux messages"
    t, mal = time.time(), []
    with mp.get_context("fork").Pool(min(4, os.cpu_count())) as p:
        R = p.map(banc._un, [(m, g, variante) for m in banc.TOUS for g in GRAINES], chunksize=1)
    for m in banc.TOUS:
        z = [r for a, _, r in R if a == m]
        if any(isinstance(r, str) for r in z):
            sys.exit(f"{m} : {z}")
        z = sum(z)
        vus, inutiles = z[1] / z[0], z[2] / len(GRAINES)
        mini, maxi = LIMITES[m]
        ok = vus >= mini and inutiles <= maxi
        mal += [] if ok else [m]
        print(f"{'ok   ' if ok else 'RECUL'} {m:10s} besoins vus {vus:.0%} (au moins {mini:.0%}), réveils inutiles {inutiles:.1f} (au plus {maxi})")
    print(f"{time.time() - t:.0f} s")
    sys.exit(f"Recul sur {', '.join(mal)} : la version n'est pas déployée." if mal else 0)
