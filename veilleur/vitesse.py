"""Temps par événement, un par un, sur un seul cœur : vectorisation comprise."""
import os
for k in("OMP_NUM_THREADS","OPENBLAS_NUM_THREADS"): os.environ[k]="1"
import numpy as np, time, veille as v, simulateur as sim, vecteurs
g=np.random.default_rng(3); c=list(sim.lire_configs().values()); f=sim.entreprise(g,sim.lire_configs(),list(sim.corpus.INEDITS)+sim.VALIDATION,entites=1,par_jour=40)[0]
vecteurs._brut.cache_clear(); vecteurs.vectoriser.cache_clear(); tx=[e["texte"] for e in f if "texte" in e]; u=list(dict.fromkeys(tx))
t=time.perf_counter(); [vecteurs.vectoriser(x) for x in u]; a=(time.perf_counter()-t)/len(u)*1e3
t=time.perf_counter(); v.scorer(f,c); b=(time.perf_counter()-t)/len(f)*1e3
print(f"vectorisation {a:.2f} ms par texte ; détecteur {b:.2f} ms par événement pour {len(c)} situations ; {v.det.nb_parametres(v.POIDS)} paramètres")
