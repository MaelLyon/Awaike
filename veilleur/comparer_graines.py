"""Détecteur contre règles sur plusieurs graines : même protocole qu'evaluer.py, mais plusieurs poids
et plusieurs tirages des flux. Le tirage 0 reproduit exactement evaluer.py.
  python comparer_graines.py <tirage> <sortie.json> <poids1.npz> [poids2.npz ...]"""
import numpy as np, json, sys, os, veille as v, simulateur as sim, detecteur as det
RAPPELS=(.7,.8,.9,.95)
def scorer_lot(flux,cfgs,poids):
    """Comme veille.scorer, mais avance toutes les entités d'une entreprise en même temps."""
    E=len(flux); C=len(cfgs); n=[len(f) for f in flux]; T=max(n); c=v.empiler(cfgs)
    vec=np.zeros((T,E,1,sim.DIM),np.float32); em=np.zeros((T,E,C),np.float32); dt=em.copy(); corr=np.zeros((T,E,C,det.S),np.float32)
    for i,f in enumerate(flux):
        enc=[sim.encoder(f,x) for x in cfgs]; vec[:n[i],i,0]=enc[0]["vec"]; em[:n[i],i]=enc[0]["est_m"][:,None]; dt[:n[i],i]=enc[0]["dt"][:,None]
        corr[:n[i],i]=np.stack([e["corr"] for e in enc],1)
    c={k:np.broadcast_to(x,(E,)+x.shape) for k,x in c.items()}; vec=np.broadcast_to(vec,(T,E,C,sim.DIM)); out=[]
    for p in poids:
        h=np.zeros((E,C,det.S,det.H),np.float32); s=np.empty((T,E,C))
        for i in range(T): h,s[i],_=det.pas(np,p,h,dict(vec=vec[i],est_m=em[i],corr=corr[i],dt=dt[i]),c)
        out.append([s[:n[j],j] for j in range(E)])
    return out
def series(g,cfgs,noms,n,poids,As):
    """-> une liste de séries par détecteur, et une par valeur de a pour les règles : {config: [(t,s,y)]}"""
    D=[{c:[] for c in cfgs} for _ in poids]; R=[{c:[] for c in cfgs} for _ in As]
    for _ in range(n):
        flux=sim.entreprise(g,cfgs,noms); S=scorer_lot(flux,list(cfgs.values()),poids)
        for i,f in enumerate(flux):
            t=np.array([e["t"] for e in f])
            for j,(nom,c) in enumerate(cfgs.items()):
                y=sim.verite(f,c)[0]
                for d,s in zip(D,S): d[nom].append((t,s[i][:,j],y))
                for r,a in zip(R,As): r[nom].append((t,v.scorer_regles(f,c,a),y))
    return D,R
plat=lambda D:[x for l in D.values() for x in l]
def bilan(series,seuil,m): return v.bilan(series,seuil,m)
def seuils(series,rappels):
    """veille.seuil_pour pour plusieurs rappels en un seul balayage. Attention : comme seuil_pour, renvoie
    la médiane des scores si la cible n'est jamais atteinte ; voir « atteint » dans les résultats."""
    lo,hi=np.quantile(np.concatenate([s for _,s,_ in series]),[.5,1]); m=v.marge(series); best={r:lo for r in rappels}
    prep=[(t.tolist(),s,s.tolist(),y>0,v.episodes(t,y)) for t,s,y in series]; tot=sum(len(p[4]) for p in prep)
    for x in np.linspace(lo,hi,250):
        vus=0
        for t,s,sl,y,ep in prep:
            if not ep: continue
            der=-1e9; niv=0; r=[]
            for i in np.flatnonzero(s>x).tolist():
                if t[i]-der>=3. or sl[i]>niv+m: r.append(i); der=t[i]; niv=sl[i]
            vus+=sum(any(a<=i<=b for i in r) for a,b in ep)
        for q in rappels:
            if vus/tot>=q: best[q]=x
    return best
def mesurer(cal,D,mois):
    s=seuils(plat(cal),[.9])[.9]; X=plat(D); m=v.marge(X); vus,tot,faux=v.bilan(X,s,m); q=seuils(X,RAPPELS); eg={str(r):v.bilan(X,q[r],m) for r in RAPPELS}; bas=v.bilan(X,float(np.quantile(np.concatenate([s for _,s,_ in X]),.5)),m)
    return dict(seuil=float(s),transfere=[vus,tot,faux/mois],egal={r:b[2]/mois for r,b in eg.items()},atteint={r:b[0]/b[1] for r,b in eg.items()},plancher=[bas[0]/bas[1],bas[2]/mois],
                par={n:[*(b:=v.bilan(l,s))[:2],b[2]/mois] for n,l in D.items()})
if __name__=="__main__":
    k=int(sys.argv[1]); noms=sys.argv[3:]; poids=[dict(np.load(f)) for f in noms]; V=sim.VALIDATION; As=(.08,.12,.16,.22)
    calib={f"v{i}":sim.config_hasard(np.random.default_rng(50+i+1000*k),V) for i in range(8)}
    cD,cR=series(np.random.default_rng(10+1000*k),calib,V,2,poids,As)
    f=[v.bilan(plat(r),seuils(plat(r),[.9])[.9])[2] for r in cR]; ia=int(np.argmin(f))
    neuf=sim.lire_configs(); D,R=series(np.random.default_rng(20+1000*k),neuf,list(sim.corpus.INEDITS)+V,5,poids,(As[ia],)); mois=15
    res=dict(tirage=k,a=As[ia],regles=mesurer(cR[ia],R[0],mois),detecteurs={os.path.basename(n)[:-4]:mesurer(c,d,mois) for n,c,d in zip(noms,cD,D)})
    json.dump(res,open(sys.argv[2],"w"),indent=1)
    for n,r in [("règles",res["regles"]),*res["detecteurs"].items()]:
        a,b,c=r["transfere"]; print(f"tirage {k} {n:14s} transféré {a/b:.0%} vus, {c:7.1f} inutiles/mois | à rappel égal "+" ".join(f"{q}:{x:.0f}" for q,x in r["egal"].items()))
