"""Exécution légère (numpy seul) : détecteur en flux, règles de référence, réveils et bilan."""
import numpy as np, time
import detecteur as det, simulateur as sim
import os
from vecteurs import FORCE,ETIQUETTE
NOM=ETIQUETTE or str(FORCE)      # suffixe des fichiers de résultats
CHEMIN=os.path.join(os.path.dirname(os.path.abspath(__file__)),"modeles",f"encodeur_{ETIQUETTE}.npz" if ETIQUETTE else f"encodeur_{FORCE:g}.npz" if FORCE in(0,.6,.8,1.4) else f"encodeur_{FORCE}.npz")
POIDS=dict(np.load(CHEMIN)) if os.path.exists(CHEMIN) else None
def empiler(cfgs): return {k:np.stack([c[k] for c in cfgs]) for k in("sig","est_m","masque","k","W")}
def scorer(evts,cfgs,poids=None):
    """Lit les événements un par un, pour toutes les configurations à la fois. -> scores [T,C]"""
    p=poids or POIDS; C=len(cfgs); c=empiler(cfgs); h=np.zeros((C,det.S,det.H),np.float32); out=[]
    enc=[sim.encoder(evts,x) for x in cfgs]; corr=np.stack([e["corr"] for e in enc],1); e0=enc[0]
    for i in range(len(evts)):
        e=dict(vec=np.broadcast_to(e0["vec"][i],(C,sim.DIM)),est_m=np.full(C,e0["est_m"][i]),corr=corr[i],dt=np.full(C,e0["dt"][i]))
        h,s,_=det.pas(np,p,h,e,c); out.append(s)
    return np.array(out)
def scorer_regles(evts,cfg,a):
    """Référence : « k signaux dont la similarité dépasse un seuil, en moins de W jours ». Le score est la
    k-ième meilleure similarité encore en mémoire ; a convertit l'écart d'une métrique en similarité."""
    e=sim.encoder(evts,cfg); t=np.array([x["t"] for x in evts]); n=len(cfg["signaux"]); k=int(cfg["k"])
    cos=np.einsum("td,sjd->tsj",e["vec"],cfg["sig"][:n]).max(-1)*(1-cfg["est_m"][:n])+a*e["corr"][:,:n]
    out=np.empty(len(t)); d=0
    for i in range(len(t)):
        while t[i]-t[d]>cfg["W"]: d+=1
        out[i]=np.sort(cos[d:i+1].max(0))[-k]
    return out
def marge(series):
    """Ce qu'on appelle un nouvel indice net : 10 % de l'étendue habituelle des scores."""
    x=np.concatenate([s for _,s,_ in series]); return .1*float(np.quantile(x,.999)-np.quantile(x,.5))
def reveils(t,s,seuil,m,repos=3.):
    """Réveil si le score dépasse le seuil. Puis silence pendant `repos` jours, sauf nouvel indice net."""
    r=[];der=-1e9;niveau=0
    for i in np.flatnonzero(s>seuil):
        if t[i]-der>=repos or s[i]>niveau+m: r.append(int(i));der=t[i];niveau=s[i]
    return r
def episodes(t,y,trou=1.):
    out=[]
    for i in np.flatnonzero(y):
        if out and t[i]-t[out[-1][1]]<=trou: out[-1][1]=i
        else: out.append([i,i])
    return out
def bilan(series,seuil,m=None):
    """series : liste de (t,score,verite) -> (cas vus, cas totaux, réveils inutiles)"""
    vus=tot=faux=0; m=marge(series) if m is None else m
    for t,s,y in series:
        r=reveils(t,s,seuil,m); ep=episodes(t,y); tot+=len(ep); faux+=sum(1 for i in r if not y[i])
        vus+=sum(any(a<=i<=b for i in r) for a,b in ep)
    return vus,tot,faux
def seuil_pour(series,rappel):
    lo,hi=np.quantile(np.concatenate([s for _,s,_ in series]),[.5,1]); best=lo; m=marge(series)
    for x in np.linspace(lo,hi,250):
        v,n,_=bilan(series,x,m)
        if v/n>=rappel: best=x
    return best
