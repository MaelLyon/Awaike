"""Flux fictifs. La vérité est une règle : « k signaux différents de la situation, pour la même
entité (client, équipe...), en moins de W jours ». Le détecteur, lui, ne voit que textes et chiffres."""
import numpy as np, corpus
from detecteur import S
from vecteurs import vectoriser, DIM
TOUS={**corpus.ENTRAINEMENT,**corpus.INEDITS}
VALIDATION=["locaux","maladie","concurrence","budget_depasse","innovation","document_manquant"]
APPRIS=[s for s in corpus.ENTRAINEMENT if s not in VALIDATION]
MET=list(corpus.METRIQUES)
def config(signaux,k,W):
    """signaux : noms de signaux textuels, ou ('metrique', +1/-1)"""
    sig=np.zeros((S,3,DIM),np.float32); em=np.zeros(S,np.float32); mq=np.zeros(S,np.float32)
    for j,s in enumerate(signaux):
        mq[j]=1
        if isinstance(s,tuple): em[j]=1
        else:
            t=TOUS[s]; sig[j]=[vectoriser(x) for x in [t["description"]]+t["exemples"]]
    return dict(sig=sig,est_m=em,masque=mq,k=np.float32(k),W=np.float32(W),signaux=list(signaux))
def evenement(g,s,lot=slice(None)):
    """s : nom de signal, tuple métrique, 'neutre' ou ('benin',nom)"""
    if s=="neutre": return dict(texte=str(g.choice(corpus.NEUTRES)),vrai=None)
    if isinstance(s,tuple) and s[0]=="benin": return dict(texte=str(g.choice(TOUS[s[1]]["benins"])),vrai=None)
    if isinstance(s,tuple): return dict(metrique=s[0],z=float(s[1]*g.uniform(2.2,5)),vrai=s)
    return dict(texte=str(g.choice(TOUS[s]["phrases"][lot])),vrai=s)
def bruit(g,noms,exclus=()):
    u=g.random()
    if u<.45: return evenement(g,"neutre")
    if u<.70: return dict(metrique=str(g.choice(MET)),z=float(np.clip(g.normal(),-2,2)),vrai=None)
    if u<.78:
        b=[n for n in noms if "benins" in TOUS[n]]
        if b: return evenement(g,("benin",str(g.choice(b))))
    c=[n for n in noms if n not in exclus]
    return evenement(g,str(g.choice(c))) if u<.95 else evenement(g,(str(g.choice(MET)),int(g.choice([-1,1]))))
def encoder(evts,cfg):
    """liste d'événements d'une même entité -> tableaux pour le détecteur"""
    T=len(evts); vec=np.zeros((T,DIM),np.float32); em=np.zeros(T,np.float32); corr=np.zeros((T,S),np.float32)
    t=np.array([e["t"] for e in evts]); dt=np.diff(t,prepend=t[0]).astype(np.float32)
    for i,e in enumerate(evts):
        if "texte" in e: vec[i]=vectoriser(e["texte"])
        else:
            em[i]=1
            for j,s in enumerate(cfg["signaux"]):
                if isinstance(s,tuple) and s[0]==e["metrique"]: corr[i,j]=e["z"]*s[1]
    return dict(vec=vec,est_m=em,corr=corr,dt=dt)
def verite(evts,cfg):
    T=len(evts); act=np.zeros((T,S),np.float32); der=np.full(S,-1e9)
    for i,e in enumerate(evts):
        for j,s in enumerate(cfg["signaux"]):
            if e["vrai"]==s: der[j]=e["t"]
        act[i]=(e["t"]-der<=cfg["W"])
    return (act.sum(1)>=cfg["k"]).astype(np.float32),act
def config_hasard(g,noms):
    n=int(g.integers(2,5)); nm=int(g.integers(0,min(n,3)))
    s=[str(x) for x in g.choice(noms,n-nm,replace=False)]+[(str(m),int(g.choice([-1,1]))) for m in g.choice(MET,nm,replace=False)]
    return config([s[i] for i in g.permutation(n)],int(g.integers(2,n+1)),float(np.exp(g.uniform(np.log(2),np.log(21)))))
def sequence(g,cfg,noms,T):
    W=cfg["W"]; n=len(cfg["signaux"]); ecart=np.exp(g.uniform(np.log(.08),np.log(1.)))
    ps=min(.6,g.uniform(.3,1.6)*n*ecart/W); t=0.; ev=[]
    for _ in range(T):
        t+=g.exponential(ecart)
        e=evenement(g,cfg["signaux"][g.integers(n)]) if g.random()<ps else bruit(g,noms)
        e["t"]=t; ev.append(e)
    return ev

def lire_configs(chemin="configs_inedites.yaml"):
    import yaml
    out={}
    for n,c in yaml.safe_load(open(chemin,encoding="utf8")).items():
        sg=[(x["metrique"],-1 if x["sens"]=="baisse" else 1) if isinstance(x,dict) else x for x in c["signaux"]]
        out[n]=config(sg,c["signaux_requis"],c["memoire_jours"]); out[n]["besoin"]=c["besoin"]
    return out
def entreprise(g,cfgs,noms,jours=90,entites=40,par_jour=5,cas=7,lot=slice(None)):
    """Un flux complet : bavardage, fausses pistes, cas réels (cas par situation) et cas incomplets (2 fois plus)."""
    flux=[[] for _ in range(entites)]
    for f in flux:
        for t in np.sort(g.uniform(0,jours,g.poisson(par_jour*jours))):
            # au quotidien, 3 % seulement des événements sont des signaux isolés de n'importe quel type
            u=g.random()
            if u<.62: e=evenement(g,"neutre")
            elif u<.96: e=dict(metrique=str(g.choice(MET)),z=float(np.clip(g.normal(),-2,2)),vrai=None)
            elif u<.97: e=bruit(g,[n for n in noms if "benins" in TOUS[n]]) if g.random()<.5 else evenement(g,("benin",str(g.choice([n for n in noms if "benins" in TOUS[n]]))))
            else: e=evenement(g,str(g.choice(noms)),lot)
            e["t"]=float(t); f.append(e)
    for c in cfgs.values():
        n=len(c["signaux"]); k=int(c["k"])
        for i in range(3*cas):
            q=int(g.integers(k,n+1)) if i<cas else k-1
            d=g.uniform(0,jours-c["W"]); f=flux[g.integers(entites)]
            for j in g.choice(n,q,replace=False):
                e=evenement(g,c["signaux"][j],lot); e["t"]=float(d+g.uniform(0,.8*c["W"])); f.append(e)
    return [sorted(f,key=lambda e:e["t"]) for f in flux]
