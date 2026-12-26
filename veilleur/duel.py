"""Amélioration continue : ancienne config, nouvelle config et éclaireur très large, en parallèle.
Période 1 (90 j) : l'ancienne tourne, puis on rejoue l'historique pour proposer un nouveau réglage.
Période 2 (90 j) : les deux tournent ensemble, on compare, et on ne remplace que si le gain est net.
Les phrases de la période 2 sont différentes de celles de la période 1."""
import numpy as np, json, sys, veille as v, simulateur as sim
from juge import JugeSimule, JugeConfirme
OUBLI,INUTILE=20,1
def releve(series,seuil,m,juge,cle):
    """réveils par entité : [(t, verdict du LLM)]"""
    return [[(t[i],juge((cle,e,i),y[i])) for i in v.reveils(t,s,seuil,m)] for e,(t,s,y) in enumerate(series)]
def cas_connus(*rel):
    """cas utiles repérés par au moins un des détecteurs, par entité"""
    out=[]
    for ents in zip(*rel):
        c=[]
        for t in sorted(t for r in ents for t,u in r if u):
            if c and t-c[-1][1]<=3: c[-1][1]=t
            else: c.append([t,t])
        out.append(c)
    return out
def cout(rel,cas):
    """coût par entité, tel que le système peut le mesurer lui-même"""
    return np.array([OUBLI*sum(not any(u and a-1e-9<=t<=b+1e-9 for t,u in r) for a,b in c)+INUTILE*sum(not u for _,u in r) for r,c in zip(rel,cas)],float)
def duel(graine,seuil0,large_depart=False,erreur=.05,confirme=False):
    g=np.random.default_rng(graine); cfgs=sim.lire_configs(); noms=list(sim.corpus.INEDITS)+sim.VALIDATION; juge=(JugeConfirme if confirme else JugeSimule)(erreur,graine); L=[]
    per=[]
    for lot in(slice(0,4),slice(4,7)):
        F=sim.entreprise(g,cfgs,noms,lot=lot); X=[v.scorer(f,list(cfgs.values())) for f in F]
        per.append([[(np.array([e["t"] for e in f]),x[:,j],sim.verite(f,c)[0]) for f,x in zip(F,X)] for j,c in enumerate(cfgs.values())])
    depart=seuil0
    for j,n in enumerate(cfgs):
        seuil0=depart
        A,B=per[0][j],per[1][j]; m=v.marge(A); x=np.concatenate([s for _,s,_ in A])
        if large_depart: seuil0=float(np.quantile(x,.70))   # départ volontairement trop large
        large=float(np.quantile(x,.96))                                       # éclaireur : 4 % des événements
        ecl=releve(A,min(large,seuil0),m,juge,(n,1)); cas=cas_connus(ecl,releve(A,seuil0,m,juge,(n,1)))
        cand=np.unique(np.quantile(x,1-np.geomspace(.04,.0005,50)))
        tab=[cout(releve(A,q,m,juge,(n,1)),cas).sum() for q in cand]; neuf=float(cand[int(np.argmin(tab))])
        ra,rb,re=[releve(B,q,m,juge,(n,2)) for q in(seuil0,neuf,min(large,seuil0,neuf))]
        c2=cas_connus(ra,rb,re); d=cout(ra,c2)-cout(rb,c2); h=np.random.default_rng(0)
        conf=float(np.mean([d[h.integers(len(d),size=len(d))].sum()>0 for _ in range(2000)]))
        va,vb=v.bilan(B,seuil0,m),v.bilan(B,neuf,m); K=lambda b:OUBLI*(b[1]-b[0])+INUTILE*b[2]
        L.append(dict(situation=n,ancien=seuil0,nouveau=neuf,confiance=conf,promu=conf>=.9,vrai_ancien=va,vrai_nouveau=vb,cout_ancien=K(va),cout_nouveau=K(vb)))
    return L,sum(len(s[0]) for s in per[1][0])
if __name__=="__main__":
    s0=json.load(open(f"resultats/eval_{v.NOM}.json"))["seuil_detecteur"]; T=[]; nb=0; G=int(sys.argv[1]) if len(sys.argv)>1 else 6; LARGE="large" in sys.argv; ERR=0. if "juge_parfait" in sys.argv else .05; CONF="confirme" in sys.argv
    for k in range(G):
        l,n=duel(100+k,s0,LARGE,ERR,CONF); T+=l; nb+=n
    som=lambda c,f=lambda x:True:np.sum([x[c] for x in T if f(x)],0)
    final=[x["vrai_nouveau"] if x["promu"] else x["vrai_ancien"] for x in T]; a=som("vrai_ancien"); b=np.sum(final,0)
    pr=[x for x in T if x["promu"]]; bon=sum(x["cout_nouveau"]<x["cout_ancien"] for x in pr)
    print(f"{G} entreprises x 5 situations, période 2 (90 jours, phrases nouvelles), mesuré sur la vérité :")
    print(f"  ancienne config seule : {a[0]}/{a[1]} cas vus, {a[2]/G/3:.0f} réveils inutiles/mois/entreprise")
    print(f"  après le duel         : {b[0]}/{b[1]} cas vus, {b[2]/G/3:.0f} réveils inutiles/mois/entreprise")
    print(f"  {len(pr)}/{len(T)} nouvelles configs adoptées, dont {bon} réellement meilleures ; coût {som('cout_ancien')} -> {sum(x['cout_nouveau'] if x['promu'] else x['cout_ancien'] for x in T)}")
    json.dump(dict(entreprises=G,evenements=nb,ancien=a,apres=b,promus=len(pr),bons=bon,total=len(T),detail=T),open(f"resultats/duel_{'large_' if LARGE else ''}{'parfait_' if not ERR else ''}{'confirme_' if CONF else ''}{v.NOM}.json","w"),ensure_ascii=False,default=lambda o:o.tolist())
