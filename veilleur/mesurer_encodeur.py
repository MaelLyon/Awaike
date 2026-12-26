"""Qualité d'un encodeur : pour chaque phrase d'un signal inédit, le signal configuré le plus proche est-il le bon ?"""
import numpy as np, simulateur as s
from vecteurs import vectoriser as v
grp=list(s.corpus.INEDITS)
D={n:np.array([v(x) for x in [s.TOUS[n]["description"]]+s.TOUS[n]["exemples"]]) for n in grp}
ok=[max(grp,key=lambda m:(D[m]@v(p)).max())==n for n in grp for p in s.TOUS[n]["phrases"]]
print(f"{np.mean(ok):.0%} des phrases rattachées au bon signal (hasard : 10 %)")
