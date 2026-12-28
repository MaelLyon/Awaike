"""python recherche/leviers.py questions|llm|taille|socle [périodes] : ce que chaque levier apporte, sur les quatre métiers FICTIFS de banc.py.
Deux à quatre minutes par levier sur quatre cœurs. Écarts avec la première ligne, à 95 %. Résultats : docs/RECHERCHE.md."""
import copy,sys,os,datetime as dt
os.environ["OMP_NUM_THREADS"]="1"
ICI=os.path.dirname(os.path.abspath(__file__)); sys.path[:0]=[os.path.dirname(ICI),ICI]
import numpy as np, banc as B
from concurrent.futures import ProcessPoolExecutor
V,T=B.V,B._M["veille"]
def taille(v,regle):
    import collections
    C=[[],[4],[8],[16],[32],[8,8]]
    E=T.comparer_tailles(v,C); return regle(v,E)
def petit(v,E): return min((e for e in E if e["ecart"]<=e["marge"]),key=lambda e:e["poids"])["couches"]
def net(v,E):
    c=next(e for e in E if e["couches"]==v.reseau.couches); b=min(E,key=lambda e:e["erreur"])
    return b["couches"] if c["ecart"]>2*c["marge"] and b is not c else v.reseau.couches
def jouer(a):
    metier,graine,k=a
    g=np.random.default_rng([graine,list(B.METIERS).index(metier)]); cfg,D,y,vrais=B.METIERS[metier](g)
    v=V.Veille(B.nombre(B.prevoir(cfg),2),essai=True); T.Tache.POIDS={"responsable":1.,"llm":k.get("poids",.5)}
    S=k.get("socle")
    if S:
        X,M,Y=S[metier]
        def s_():
            n=len(v.retours)
            if k.get("garde") and n>=6 and garde(v,X,M,Y): return None
            return (X,M,Y,k["masse"]*k["demi"]/(n+k["demi"]))
        v.socle_actuel=s_; v.reseau.apprendre([],[],[],v.importances,socle=s_())
    h=np.random.default_rng(graine+999); W=[]; chg=[]; m=len(D)//2; suivant=40
    dit=lambda id,vrai:h.random()<k.get("rep",.7) and v.juger(id,bool(vrai)^bool(h.random()<.05))
    for i,(t,d) in enumerate(zip(B.PAS(len(D)),D)):
        for n,L in d.items():
            for z in L[:-1]: v.recevoir(t,n,z)
        l,r=v.donner({n:L[-1] for n,L in d.items() if L},t)
        if r:
            W.append(i)
            if k.get("llm"): v.juger(l["id"],bool(y[i])^bool(h.random()<k["llm"]),"llm")
            dit(l["id"],y[i])
        elif i%144==143:
            L=v.a_relire_un_peu()
            for z in L[:k.get("questions",1)]: dit(z["id"],y[z["id"]])
        if k.get("taille") and len(v.retours)>=suivant:
            suivant*=2; oui,non=v._comptes()
            if min(oui,non)>=8:
                c=taille(v,k["taille"]); chg.append(c)
                if c!=v.reseau.couches: v.taille(c)
    if k.get("rendre"): return [v.journal[i]["X"] for i in v.retours],[v.journal[i]["M"] for i in v.retours],[u for u,_ in v.retours.values()]
    def note(a,b):
        w=[i for i in W if a<=i<b]; q=[z for z in vrais if a<=z[0]<b]
        return [len(q),sum(any(x<=i<z for i in w) for x,z in q),sum(not y[i] for i in w)]
    s=7*144
    return note(m,len(D))+note(0,2*s),chg
def garde(v,X,M,Y):
    ids=list(v.retours); Xo=np.array([v.journal[i]["X"] for i in ids]); Mo=np.array([v.journal[i]["M"] for i in ids]); yo=np.array([v.retours[i][0] for i in ids]); A=np.tile(v.importances,(len(ids),1)); S=np.full(len(ids),v.sensibilite)
    r=T.Reseau(v.c,[16]); w=np.where(yo,v.sensibilite,1-v.sensibilite); w=w/w.sum()
    e=lambda p:float(-(w*np.log(np.clip(np.where(yo,q:=r._avant(p,r.entree(Xo,Mo,A,S))[1],1-q),1e-3,1))).sum())
    a=e(r.p0); r.apprendre([],[],[],v.importances,socle=(X,M,Y,3)); return e(r.p)>a
def tableau(C,G,metiers=list(B.METIERS)):
    J=[(m,g,c) for c in C.values() for g in G for m in metiers]
    with ProcessPoolExecutor(4) as e: R=list(e.map(jouer,J,chunksize=2))
    n=len(metiers); X=np.array([r[0] for r in R],float).reshape(len(C),len(G),n,6)
    for i,(nom,x) in enumerate(zip(C,X)):
        z=x.sum(1); f=lambda d:f"{d.mean():+.2f}±{1.96*d.std(ddof=1)/len(G)**.5:.2f}"
        dv=lambda k:100*(z[:,k+1]/z[:,k]-X[0].sum(1)[:,k+1]/X[0].sum(1)[:,k])
        print(f"{nom:28s} FIN vus {z[:,1].sum()/z[:,0].sum():.1%} ({f(dv(0))}) inut {z[:,2].mean():.1f} ({f(z[:,2]-X[0].sum(1)[:,2])}) | 2 PREM.SEM vus {z[:,4].sum()/z[:,3].sum():.1%} ({f(dv(3))}) inut {z[:,5].mean():.1f} ({f(z[:,5]-X[0].sum(1)[:,5])})",flush=True)
    return R
def socle(n):
    G=range(400,400+n); M=list(B.METIERS)
    with ProcessPoolExecutor(4) as e: R=dict(zip([(m,g) for m in M for g in range(600,603)],e.map(jouer,[(m,g,{"rendre":1}) for m in M for g in range(600,603)])))
    def pool(m,faux=False):
        X=[];Mm=[];Y=[]
        for g in range(600,603):
            a,b,c=R[m,g]; idx=np.linspace(0,len(c)-1,min(50,len(c))).astype(int)
            for i in idx: X.append(a[i]);Mm.append(b[i]);Y.append(bool(c[i]) if not faux else not c[i])
        return X,Mm,Y
    bon={m:pool(m) for m in M}; mal={m:pool(m,True) for m in M}
    tableau({"seul":{},
     "3 autres, masse 3":{"socle":bon,"masse":3,"demi":20},"3 autres, 3, gardé":{"socle":bon,"masse":3,"demi":20,"garde":1},"3 autres, masse 1":{"socle":bon,"masse":1,"demi":20},
     "contraire, masse 3":{"socle":mal,"masse":3,"demi":20},"contraire, 3, gardé":{"socle":mal,"masse":3,"demi":20,"garde":1}},G)

if __name__=="__main__":
    n=int(sys.argv[2]) if len(sys.argv)>2 else 8
    G=range(300,300+n); q=sys.argv[1]
    if q=="socle": socle(n)
    if q=="questions": tableau({"1/jour":{}, "0":{"questions":0},"2/jour":{"questions":2}},G)
    if q=="llm": tableau({"30% réponses":{"rep":.3},"llm 15% faux p.5":{"rep":.3,"llm":.15,"poids":.5},"llm 15% p1":{"rep":.3,"llm":.15,"poids":1.},"llm 30% faux p.5":{"rep":.3,"llm":.3,"poids":.5},"llm 30% p.25":{"rep":.3,"llm":.3,"poids":.25}},G)
    if q=="taille":
        R=tableau({"16":{}, "plus petit":{"taille":petit},"gain net":{"taille":net}},G)
        import collections; n=len(G)*4; print(collections.Counter(str(r[1]) for r in R[n:2*n]).most_common(8)); print(collections.Counter(str(r[1]) for r in R[2*n:]).most_common(8))
