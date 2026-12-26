"""Résume resultats/graines/*.json : python resumer_graines.py e5 750"""
import json, glob, sys, numpy as np
enc,pas=sys.argv[1:3]; R=[json.load(open(f)) for f in sorted(glob.glob(f"resultats/graines/{enc}_t*.json"))]
noms=[n for n in R[0]["detecteurs"] if f"_{pas}_" in n]; K=len(R)
f=lambda x:f"{np.mean(x):6.0f} ± {np.std(x,ddof=1):4.0f}"
print(f"{enc}, {pas} pas : {len(noms)} entraînements x {K} tirages (± = écart-type entre tirages, détecteur moyenné sur ses graines)")
for q in("0.7","0.8","0.9","0.95"):
    d=np.array([[r["detecteurs"][n]["egal"][q] for n in noms] for r in R]); g=np.array([r["regles"]["egal"][q] for r in R]); e=d.mean(1)-g
    ad=np.array([[r["detecteurs"][n]["atteint"][q] for n in noms] for r in R]); ar=np.array([r["regles"]["atteint"][q] for r in R]); t=float(q)
    print(f"  cible {t:.0%} : réellement atteinte par le détecteur {(ad>=t).sum()}/{ad.size} fois (moyenne {ad.mean():.1%}), par les règles {(ar>=t).sum()}/{K} (moyenne {ar.mean():.1%})")
    print(f"  {float(q):.0%} vus : détecteur {f(d.mean(1))} (étendue par entraînement {d.mean(0).min():.0f}-{d.mean(0).max():.0f}) | règles {f(g)} | écart {e.mean():+.0f} ± {e.std(ddof=1)/K**.5:.0f} (err. type) | détecteur meilleur dans {(d<g[:,None]).sum()}/{d.size} cas, {(e<0).sum()}/{K} tirages")
def tr(x): a=np.array(x,float).reshape(-1,3); return f"{(a[:,0]/a[:,1]).mean():.1%} vus (de {(a[:,0]/a[:,1]).min():.0%} à {(a[:,0]/a[:,1]).max():.0%}), {a[:,2].mean():.0f} inutiles/mois (de {a[:,2].min():.0f} à {a[:,2].max():.0f})"
print("  seuil transféré : détecteur",tr([r["detecteurs"][n]["transfere"] for r in R for n in noms])); print("                    règles   ",tr([r["regles"]["transfere"] for r in R]))
for s in R[0]["regles"]["par"]:
    print(f"    {s:18s} détecteur {tr([r['detecteurs'][n]['par'][s] for r in R for n in noms])}\n    {'':18s} règles    {tr([r['regles']['par'][s] for r in R])}")
