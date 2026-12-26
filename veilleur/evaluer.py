"""Test principal : situations ET signaux jamais vus à l'entraînement, contre des règles simples."""
import numpy as np, json, sys, veille as v, simulateur as sim
def series(g,cfgs,noms,n,poids=None,a=.15,**kw):
    D={c:[] for c in cfgs};Rg={c:[] for c in cfgs}
    for _ in range(n):
        for f in sim.entreprise(g,cfgs,noms,**kw):
            t=np.array([e["t"] for e in f]); S=v.scorer(f,list(cfgs.values()),poids)
            for j,(n_,c) in enumerate(cfgs.items()):
                y=sim.verite(f,c)[0]; D[n_].append((t,S[:,j],y)); Rg[n_].append((t,v.scorer_regles(f,c,a),y))
    return D,Rg
plat=lambda D:[x for l in D.values() for x in l]
if __name__=="__main__":
    poids=None
    g=np.random.default_rng(10); V=sim.VALIDATION
    calib={f"v{i}":sim.config_hasard(np.random.default_rng(50+i),V) for i in range(8)}
    # conversion métrique -> similarité des règles, choisie sur les situations de validation
    best=None
    for a in(.08,.12,.16,.22):
        D,Rg=series(np.random.default_rng(10),calib,V,2,poids,a); s=v.seuil_pour(plat(Rg),.9); f=v.bilan(plat(Rg),s)[2]
        if best is None or f<best[0]: best=(f,a,s)
    a,sr=best[1:]; sd=v.seuil_pour(plat(D),.9)
    neuf=sim.lire_configs(); D,Rg=series(np.random.default_rng(20),neuf,list(sim.corpus.INEDITS)+V,5,poids,a)
    mois=5*3
    res={"seuil_detecteur":float(sd),"seuil_regles":float(sr),"a":a}
    print("Seuils réglés sur d'autres situations (cible 90 % de cas vus), appliqués tels quels aux inédites :")
    for nom,X,s in(("détecteur",D,sd),("règles",Rg,sr)):
        b=v.bilan(plat(X),s); res[nom]=b; print(f"  {nom:10s} cas vus {b[0]}/{b[1]} = {b[0]/b[1]:.0%}   réveils inutiles/mois/entreprise {b[2]/mois:.1f}")
    print("À nombre de cas vus égal (seuil ajusté sur les inédites) :")
    for r in(.7,.8,.9,.95):
        l=[v.bilan(plat(X),v.seuil_pour(plat(X),r))[2]/mois for X in(D,Rg)]; res[f"r{r}"]=l
        print(f"  {r:.0%} de cas vus : détecteur {l[0]:.0f} réveils inutiles/mois, règles {l[1]:.0f}")
    res["par"]={}
    for n in neuf: b=v.bilan(D[n],sd); c=v.bilan(Rg[n],sr); res["par"][n]=(b,c); print(f"  {n:18s} détecteur {b[0]}/{b[1]} vus, {b[2]/mois:.1f} inutiles/mois | règles {c[0]}/{c[1]}, {c[2]/mois:.1f}")
    json.dump(res,open(f"resultats/eval_{v.NOM}.json","w"),ensure_ascii=False,default=float)
