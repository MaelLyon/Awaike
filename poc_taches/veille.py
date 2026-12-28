"""Moteur de veille : une configuration par tâche, un petit réseau par tâche.
flux -> entrées (0 = normal, 1 = alerte) -> réseau ou règle -> vérification (option) -> agent LLM ou workflow n8n."""
import os, copy, json, operator, re, unicodedata, datetime as dt, urllib.request, numpy as np, yaml
import texte
OPS={"==":operator.eq,"!=":operator.ne,"<":operator.lt,"<=":operator.le,">":operator.gt,">=":operator.ge}

def simple(t): return "".join(c for c in unicodedata.normalize("NFD",t.lower().replace("’","'")) if unicodedata.category(c)!="Mn")
def contient(t,mots):
    """un des mots ou expressions est présent ; « lent » trouve aussi « lente » et « lenteur » """
    t=simple(t); return any(re.search(r"(?<!\w)"+re.escape(simple(m)),t) for m in mots)
# ---------- configuration ----------
def charger(chemin):
    c=yaml.safe_load(open(chemin,encoding="utf8")); valider(c); return c
def valider(c):
    """Une configuration peut être écrite par un LLM : on refuse tout ce qui est ambigu, avec un message clair."""
    e=[]; E=c.get("entrees") or {}; nombre=lambda x:isinstance(x,(int,float)) and not isinstance(x,bool)
    for k in("tache","besoin"):
        if not c.get(k): e.append(f"« {k} » manque")
    if not E: e.append("aucune entrée")
    connus={"tache","besoin","entrees","minimum_informations","decision","sensibilite","couches","regle","verification","reveil","repos_minutes","webhook","fuseau","sorties","pause"}
    e+=[f"clé inconnue « {k} »" for k in c if k not in connus]
    for n,x in E.items():
        t=x.get("type")
        if t=="metrique":
            if not(nombre(x.get("normal")) and nombre(x.get("alerte")) and x["normal"]!=x["alerte"]): e.append(f"{n} : « normal » et « alerte » doivent être deux nombres différents")
        elif t=="texte":
            q=x.get("cherche"); q=[q] if isinstance(q,str) else q
            if not q or not all(isinstance(z,str) and z for z in q): e.append(f"{n} : « cherche » doit être une phrase ou une liste de phrases")
        elif t=="mots":
            q=x.get("mots")
            if not(isinstance(q,list) and 0<len(q)<=50 and all(isinstance(z,str) and 0<len(z.strip())<=100 for z in q)): e.append(f"{n} : « mots » doit être une liste de 1 à 50 mots ou expressions")
        elif t=="heure":
            try: [dt.time.fromisoformat(h) for h in x["plage"].split("-")][1]
            except Exception: e.append(f"{n} : « plage » doit ressembler à \"20:00-07:00\"")
        elif t=="manuel":
            if not(nombre(x.get("valeur")) and 0<=x["valeur"]<=1): e.append(f"{n} : « valeur » doit être entre 0 et 1")
        else: e.append(f"{n} : type « {t} » inconnu (metrique, mots, texte, heure ou manuel)")
        if x.get("effet","hausse") not in("hausse","baisse"): e.append(f"{n} : « effet » doit être hausse ou baisse")
        if c.get("decision")=="reseau" and not(nombre(x.get("importance")) and 0<x["importance"]<=1): e.append(f"{n} : « importance » doit être entre 0 et 1")
    if c.get("decision")=="reseau":
        if not(nombre(c.get("sensibilite")) and 0<=c["sensibilite"]<=1): e.append("« sensibilite » doit être entre 0 (déranger moins) et 1 (rater moins)")
        if c.get("couches","auto")!="auto":
            try: valider_taille(c["couches"])
            except ValueError as x: e.append(f"« couches » : {x}")
    elif c.get("decision")=="regle":
        r=c.get("regle") or {}
        if len(r)!=1 or next(iter(r)) not in("toutes","une"): e.append("« regle » doit contenir « toutes » ou « une »")
        else:
            for x in next(iter(r.values())):
                if x.get("entree") not in E: e.append(f"règle : « {x.get('entree')} » n'est pas une entrée déclarée")
                elif E[x["entree"]].get("type")!="metrique" and "pendant_minutes" in x: e.append(f"règle : « pendant_minutes » ne vaut que pour une métrique, pas pour « {x['entree']} »")
                if x.get("si") not in OPS or not nombre(x.get("valeur")): e.append("règle : « si » ou « valeur » incorrect")
    else: e.append("« decision » doit être reseau ou regle")
    if c.get("reveil") not in("agent_llm","workflow_n8n","application","webhook"): e.append("« reveil » doit être application, webhook, agent_llm ou workflow_n8n")
    if (c.get("reveil")=="webhook" or "webhook" in c) and not(isinstance(c.get("webhook"),str) and re.fullmatch(r"https?://[^\s]{1,2000}",c["webhook"])): e.append("« webhook » doit être une adresse http(s)")
    if c.get("verification") not in(True,False,"oui","non",None): e.append("« verification » doit être oui ou non")
    m=c.get("minimum_informations",1)
    if not isinstance(m,int) or not 0<=m<=sum(x.get("type") in("metrique","texte","mots") for x in E.values()): e.append("« minimum_informations » dépasse le nombre de métriques et de textes")
    if e: raise ValueError(f"Configuration « {c.get('tache')} » refusée :\n  - "+"\n  - ".join(e))

# ---------- réseau d'une tâche ----------
def halton(i,b):
    f=1.;x=0.
    while i: f/=b; x+=f*(i%b); i//=b
    return x
PREMIERS=(2,3,5,7,11,13,17,19,23,29,31,37)
class Reseau:
    """Entrées : les indices X, leur présence M, et les RÉGLAGES MANUELS (importance souhaitée de chaque indice, sensibilité).
    Les réglages ne sont jamais des poids. Les poids viennent :
      1. d'un pré-entraînement sur des milliers de situations et de réglages tirés au hasard : il apprend ce que veut dire un réglage ;
      2. des retours et des consignes du LLM, rejoués avec une partie du pré-entraînement pour que les réglages gardent leur sens."""
    GRILLE=((.15,.8),(.5,1.),(.85,1.2))     # sensibilités et variations d'importance vues pour chaque retour
    def __init__(s,cfg,couches=None):
        """couches : nombre de neurones de chaque couche cachée, ex. [16], [16, 8] ou [] (simple somme)"""
        s.n=len(cfg["entrees"]); s.signe=np.array([-1. if x.get("effet")=="baisse" else 1. for x in cfg["entrees"].values()]); c=cfg.get("couches","auto"); s.tailler(couches if couches is not None else DEPART if c=="auto" else c)
    def tailler(s,couches): s.couches=[int(c) for c in couches]; s.p0,s.rejeu=s._pre(); s.neuf()
    def neuf(s): s.p={k:v.copy() for k,v in s.p0.items()}
    def nb_poids(s): return sum(v.size for v in s.p0.values())
    def _tirage(s,g,N):
        X=np.where(g.random((N,s.n))<.45,0,g.random((N,s.n))); X[g.random((N,s.n))<.15]=1; M=(g.random((N,s.n))>.08).astype(float); A=g.uniform(.05,1,(N,s.n)); S=g.random(N)
        h=s.signe>0; W=M*A*h; r=(W*X).sum(1)/(W.sum(1)+1e-9)                                   # indices pondérés par l'importance souhaitée
        for j in np.flatnonzero(~h): r=r*(1-M[:,j]*X[:,j]*np.minimum(1,1.2*A[:,j]))             # ce qui freine (maintenance...)
        return X*M,M,A,S,1/(1+np.exp(-12*(r-(.6-.4*S))))                                        # plus sensible = seuil plus bas
    @staticmethod
    def entree(X,M,A,S): return np.concatenate([X*M,M,A,X*M*A,np.asarray(S,float)[:,None]],1)*2-1
    @staticmethod
    def _couches(p,Z):
        h=[Z]
        while f"U{len(h)-1}" in p: i=len(h)-1; h.append(np.tanh(h[i]@p[f"U{i}"]+p[f"u{i}"]))
        return h,1/(1+np.exp(-np.clip(h[-1]@p["V"]+p["v"],-30,30)))
    @staticmethod
    def _avant(p,Z): h,P=Reseau._couches(p,Z); return h[-1],P
    @staticmethod
    def _descente(p,Z,Y,q,pas,lr,lots=None):
        p={k:np.array(v,float) for k,v in p.items()}; m={k:0*v for k,v in p.items()}; w={k:0*v for k,v in p.items()}
        for i in range(1,pas+1):
            z,y,c=(Z,Y,q) if lots is None else lots(i); h,P=Reseau._couches(p,z); d=(P-y)*c; G=dict(V=h[-1].T@d,v=d.sum()); e=d[:,None]*p["V"]
            for l in range(len(h)-2,-1,-1):
                e=e*(1-h[l+1]**2); G[f"U{l}"]=h[l].T@e; G[f"u{l}"]=e.sum(0)
                if l: e=e@p[f"U{l}"].T
            a=lr*(1-(i-1)/pas)
            for k in p: m[k]=.9*m[k]+.1*G[k]; w[k]=.999*w[k]+.001*G[k]**2; p[k]=p[k]-a*(m[k]/(1-.9**i))/(np.sqrt(w[k]/(1-.999**i))+1e-8)
        return p
    def _pre(s):
        cle=(type(s).__name__,s.n,tuple(s.signe),tuple(s.couches))
        if cle not in PRE:
            g=np.random.default_rng(0); D=[4*s.n+1,*s.couches]; X,M,A,S,Y=s._tirage(g,40000); Z=s.entree(X,M,A,S); p={}
            for i in range(len(s.couches)): p[f"U{i}"]=g.normal(size=(D[i],D[i+1]))/np.sqrt(D[i]); p[f"u{i}"]=np.zeros(D[i+1])
            p["V"]=g.normal(size=D[-1])/np.sqrt(D[-1]); p["v"]=np.array(0.)
            def lots(i): z=g.integers(len(Y),size=512); return Z[z],Y[z],np.full(512,1/512)
            p=s._descente(p,None,None,None,5000,.02,lots); PRE[cle]=({k:np.round(v,5) for k,v in p.items()},[np.round(v,4) for v in s._tirage(np.random.default_rng(1),300)])
        return PRE[cle]
    def score(s,X,M,A,S): return float(s._avant(s.p,s.entree(X[None],M[None],np.asarray(A,float)[None],[S]))[1][0])     # réveil si > 0,5
    def apprendre(s,X,M,Y,A,consignes=(),pas=400,lr=.01,poids=None,socle=None):
        """X, M, Y : retours ; poids : confiance dans chacun (1 par défaut) ; socle : (X, M, Y, masse), réponses venues d'ailleurs ; A : importances souhaitées ; consignes : [(bornes [n,2], réveil)] venues du LLM.
        Repart toujours du pré-entraînement et relit tout : pas de dérive, résultat reproductible."""
        Xr,Mr,Ar,Sr,Yr=s.rejeu; Z=[s.entree(Xr,Mr,Ar,Sr)]; T=[Yr]; Q=[np.full(len(Yr),1/len(Yr))]; A=np.asarray(A,float); q=np.ones(len(Y)) if poids is None else np.asarray(poids,float); N=q.sum()
        def ajoute(X,M,Y,masse,q=1.):
            X,M,Y=(np.asarray(v,float) for v in(X,M,Y))
            for S,f in s.GRILLE:
                Z.append(s.entree(X,M,np.tile(np.clip(A*f,.05,1),(len(Y),1)),np.full(len(Y),S))); T.append(Y); Q.append(np.where(Y>0,S,1-S)*2*masse*q/(3*len(Y)))     # sensible = rater coûte plus cher
        if N: ajoute(X,M,Y,4*N/(N+30),q*len(Y)/N)
        if socle: ajoute(*socle)
        for b,rev in consignes:
            b=np.asarray(b,float); u=np.array([[halton(i,PREMIERS[j]) for j in range(s.n)] for i in range(1,25)]); ajoute(b[:,0]+u*(b[:,1]-b[:,0]),np.ones((24,s.n)),np.full(24,float(rev)),1.)
        s.p=s._descente(s.p0,np.concatenate(Z),np.concatenate(T),np.concatenate(Q),pas,lr)
    def influence(s,A,S):
        """part de chaque entrée dans l'avis du réseau : de combien l'avis bouge quand on l'enlève"""
        X,M,*_=s.rejeu; A=np.tile(np.asarray(A,float),(len(X),1)); S=np.full(len(X),S); f=lambda X:s._avant(s.p,s.entree(X,M,A,S))[1]; b=f(X); d=np.array([np.abs(b-f(X*(np.arange(s.n)!=j))).mean() for j in range(s.n)]); return d/d.sum()
PRE={}; DEPART=[16]
class Melange(Reseau):
    """Plusieurs réseaux de profondeurs différentes, un seul avis : la moyenne des leurs. Chacun apprend des mêmes réponses."""
    def __init__(s,cfg,tailles):
        s.reseaux=[Reseau(cfg,c) for c in tailles]; r=s.reseaux[0]; s.n,s.signe,s.rejeu=r.n,r.signe,r.rejeu
    couches=property(lambda s:s.reseaux[0].couches); p=property(lambda s:s.reseaux[0].p); p0=property(lambda s:s.reseaux[0].p0)
    def nb_poids(s): return sum(r.nb_poids() for r in s.reseaux)
    def neuf(s):
        for r in s.reseaux: r.neuf()
    def _avant(s,p,Z): return None,np.mean([Reseau._avant(r.p,Z)[1] for r in s.reseaux],0)     # p est ignoré : chaque réseau a ses poids
    def avis(s,*a): return [r.score(*a) for r in s.reseaux]
    def apprendre(s,*a,**k):
        for r in s.reseaux: r.apprendre(*a,**k)

# ---------- le LLM ajuste les poids par des consignes ----------
def valider_consigne(cfg,c):
    """Format attendu du LLM : {"quand": {"latence_azure": [0.4, 1], "tickets_support": [0, 0.2]}, "reveil": false, "raison": "..."}.
    Les entrées non citées peuvent prendre n'importe quelle valeur."""
    q=c.get("quand"); e=[]
    if not isinstance(q,dict) or not q: e.append("« quand » manque")
    else:
        for n,b in q.items():
            if n not in cfg["entrees"]: e.append(f"entrée inconnue « {n} »")
            elif not(isinstance(b,(list,tuple)) and len(b)==2 and all(isinstance(z,(int,float)) for z in b) and 0<=b[0]<=b[1]<=1): e.append(f"{n} : bornes entre 0 et 1 attendues")
    if not isinstance(c.get("reveil"),bool): e.append("« reveil » doit être vrai ou faux")
    if not c.get("raison"): e.append("« raison » manque")
    if e: raise ValueError("Consigne refusée : "+" ; ".join(e))
def llm_simule(tache,maxi=2):
    """Joue le LLM : regroupe les erreurs jugées par motif (indice fort ou faible) et propose une consigne pour les motifs sans contre-exemple."""
    G={}; b=tache.reseau
    for i,(vrai,_) in sorted(tache.retours.items()):
        l=tache.journal[i]; k="".join("1" if x>.3 else "0" for x in l["X"]); g=G.setdefault(k,[0,0,0]); g[int(vrai)]+=1
        g[2]+=((b.score(l["X"],l["M"],tache.importances,tache.sensibilite)>.5)!=vrai) if l["score"] is not None else 0
    out=[]
    for k,(non,oui,faux) in sorted(G.items(),key=lambda x:(-x[1][2],x[0])):
        if faux<2 or min(non,oui) or len(out)==maxi: continue
        q={n:([.3,1.] if c=="1" else [0.,.3]) for n,c in zip(tache.noms,k)}
        if q not in [c["quand"] for c in tache.consignes]: out.append(dict(quand=q,reveil=oui>0,raison=f"{faux} erreurs sur ce motif, et aucun contre-exemple parmi {non+oui} réponses"))
    return out

# ---------- le LLM choisit la taille du réseau ----------
CANDIDATS=([],[4],[8],[16],[32],[8,8],[16,16],[16,16,16])          # ce que propose le LLM simulé ; un vrai LLM peut proposer autre chose
def valider_taille(c):
    if not isinstance(c,list) or len(c)>8 or not all(isinstance(x,int) and not isinstance(x,bool) and 1<=x<=256 for x in c): raise ValueError("Taille refusée : une liste de 0 à 8 couches, de 1 à 256 neurones chacune, ex. [16, 8]")
def comparer_tailles(tache,candidats,plis=4,souffler=lambda:None):
    """L'outil de mesure du LLM : chaque taille est entraînée sur 3/4 des réponses et jugée sur le quart restant, à tour de rôle.
    -> [{couches, poids, erreur, ecart, marge}] (écart au meilleur et sa marge) ; l'erreur tient compte de la sensibilité (sensible = rater coûte plus cher)"""
    ids=sorted(tache.retours); J=[tache.journal[i] for i in ids]; X=np.array([l["X"] for l in J]); M=np.array([l["M"] for l in J]); Y=np.array([tache.retours[i][0] for i in ids],float); S=tache.sensibilite; A=tache.importances; W=np.array([Tache.POIDS[tache.retours[i][1]] for i in ids])
    pli=np.empty(len(Y),int)
    for v in(0,1): z=np.flatnonzero(Y==v); pli[z]=np.arange(len(z))%plis                     # autant de vrais besoins dans chaque quart
    q=np.where(Y>0,S,1-S)*W; q=q/max(q.sum(),1e-9); out=[]
    for c in candidats:
        valider_taille(c); r=Reseau(tache.c,c); e=np.empty(len(Y))
        for k in range(plis):
            souffler(); t=pli!=k; r.apprendre(X[t],M[t],Y[t],A,tache.bornes(),poids=W[t]); P=np.array([r.score(x,m,A,S) for x,m in zip(X[~t],M[~t])]); e[~t]=-np.log(np.clip(np.where(Y[~t]>0,P,1-P),1e-3,1))
        out.append(dict(couches=list(c),poids=r.nb_poids(),erreur=float((q*e).sum()),e=e))
    b=min(out,key=lambda x:x["erreur"])["e"]                                            # écart au meilleur, réponse par réponse
    for x in out: d=x.pop("e")-b; x["ecart"]=float((q*d).sum()); x["marge"]=float(np.sqrt((q**2*(d-x["ecart"])**2).sum()))
    return out
def llm_choisit_taille(tache,candidats=CANDIDATS):
    """Joue le LLM : il mesure, puis retient le plus petit réseau qui fait aussi bien que le meilleur, à la marge d'erreur près.
    Un vrai LLM répondrait dans le même format : {"couches": [16, 8], "raison": "..."}"""
    y=[v for v,_ in tache.retours.values()]
    if min(sum(y),len(y)-sum(y))<4: return dict(couches=tache.reseau.couches,raison=f"Pas assez de réponses pour comparer ({sum(y)} vrais besoins, {len(y)-sum(y)} fausses alertes ou cas calmes ; il en faut 4 de chaque).",essais=[])
    E=comparer_tailles(tache,candidats); b=min(E,key=lambda e:e["erreur"]); c=min((e for e in E if e["ecart"]<=e["marge"]),key=lambda e:e["poids"])
    return dict(couches=c["couches"],raison=f"Le plus petit réseau qui fait aussi bien que le meilleur ({b['couches']}), à la marge d'erreur près, sur {len(y)} réponses.",essais=E)

# ---------- réveil ----------
def agent_llm(dossier): print("      [agent LLM simulé] reçoit :",json.dumps(dossier,ensure_ascii=False))     # à remplacer par un vrai appel
def workflow_n8n(dossier):
    url=os.environ.get("VEILLE_N8N_URL"); corps=json.dumps(dossier,ensure_ascii=False)
    if not url: return print("      [n8n non configuré] serait envoyé :",corps)
    r=urllib.request.Request(url,corps.encode(),{"Content-Type":"application/json"}); print("      [n8n] réponse",urllib.request.urlopen(r,timeout=10).status)

class Tache:
    POIDS={"responsable":1.,"llm":.5}                        # l'avis d'un LLM compte moitié moins (docs/RECHERCHE.md)
    def socle_actuel(s): return None                        # réponses d'autres clients (awaike/socle.py)
    def __init__(s,cfg,dossier=None,actions=None):
        valider(cfg); s.c=cfg; s.noms=list(cfg["entrees"]); s.flux={n:[] for n in s.noms}; s.dernier=None; s.journal=[]; s.retours={}; s.consignes=[]
        s.importances=[x.get("importance",0) for x in cfg["entrees"].values()]; s.sensibilite=cfg.get("sensibilite",.5); s.recues=np.array([x["type"] in("metrique","texte","mots") for x in cfg["entrees"].values()])
        s.verif=cfg.get("verification") in(True,"oui"); s.actions=actions or dict(agent_llm=agent_llm,workflow_n8n=workflow_n8n)
        s.dossier=dossier; s.reseau=Reseau(cfg) if cfg["decision"]=="reseau" else None; s.version=0
        if dossier:
            os.makedirs(dossier,exist_ok=True); v=s.versions()
            if s.reseau and v: s.revenir(v[-1])
    def recevoir(s,t,entree,valeur):
        if entree in s.flux: s.flux[entree].append((t,valeur))
    def _garde(s,x):
        n=next(k for k,v in s.c["entrees"].items() if v is x); r=(s.c.get("regle") or {"":[]}); r=next(iter(r.values()))
        return max([x.get("memoire_minutes",x.get("fraicheur_minutes",60))]+[2*c.get("pendant_minutes",0)+60 for c in r if c["entree"]==n])
    def _heure(s,t): return t.time()
    def _mots(s,n,x,v): return float(contient(v,x["mots"]))       # -> niveau d'alerte d'un message
    def _ensemble(s,x,N): return max(N,default=0)
    def _sens(s,x,v): q=x["cherche"]; return texte.corrige(texte.niveau(v,(q,) if isinstance(q,str) else q,x.get("contraire",())),v,x.get("corrections"))
    def _metrique(s,x,f,l,t): return 1,np.clip((l[-1]-x["normal"])/(x["alerte"]-x["normal"]),0,1)       # -> présence, niveau d'alerte
    def lire(s,t,fin=False):
        """-> valeur de chaque entrée entre 0 et 1, et présence (1 = information reçue, 0 = on ne sait pas)"""
        X=np.zeros(len(s.noms)); M=np.zeros(len(s.noms))
        for i,(n,x) in enumerate(s.c["entrees"].items()):
            if x["type"]=="heure":
                a,b=(dt.time.fromisoformat(h) for h in x["plage"].split("-")); h=s._heure(t); M[i]=1; X[i]=(a<=h<b) if a<b else (h>=a or h<b); continue
            if x["type"]=="manuel": M[i]=1; X[i]=x["valeur"]; continue
            g=dt.timedelta(minutes=s._garde(x)); f=s.flux[n]
            while f and t-f[0][0]>g: f.pop(0)
            d=dt.timedelta(minutes=x.get("memoire_minutes",60) if x["type"] in("texte","mots") else x.get("fraicheur_minutes",60)); l=[v for u,v in f if t-u<=d]
            if x["type"]=="mots": M[i]=1; X[i]=s._ensemble(x,[s._mots(n,x,v) for v in l])
            elif x["type"]=="texte": M[i]=1; q=x["cherche"]; q=[q] if isinstance(q,str) else q; X[i]=max([max(texte.fin(v,z) for z in q) if fin else s._sens(x,v) for v in l],default=0)   # aucun message = rien à signaler
            elif l: M[i],X[i]=s._metrique(x,f,l,t)
        return X,M
    def _regle(s,t):
        (mode,cs),=s.c["regle"].items(); r=[]
        for c in cs:
            if s.c["entrees"][c["entree"]]["type"]!="metrique": r.append(s._condition(c,cs,mode,t)); continue
            f=s.flux[c["entree"]]; d=dt.timedelta(minutes=c.get("pendant_minutes",0)); ok=lambda v:OPS[c["si"]](v,c["valeur"]); k=len(f)
            while k and ok(f[k-1][1]): k-=1
            r.append(k<len(f) and t-f[k][0]>=d)              # vrai sans interruption depuis assez longtemps
        return (all if mode=="toutes" else any)(r)
    def _condition(s,c,cs,mode,t): return OPS[c["si"]](float(s.journal[len(s.journal)-1]["X"][s.noms.index(c["entree"])]),c["valeur"])       # hors métriques : le niveau, de 0 à 1
    def _avis(s,X,M): return s.reseau.score(X,M,s.importances,s.sensibilite)
    def regler(s,sensibilite=None,importances=None,valeurs=None):
        """Réglages manuels, à tout moment : ce sont des entrées, les poids ne bougent pas."""
        c=copy.deepcopy(s.c)
        if sensibilite is not None: c["sensibilite"]=sensibilite
        for k,d in(("importance",importances),("valeur",valeurs)):
            for n,x in (d or {}).items(): c["entrees"][n][k]=x
        valider(c); s.c=c; s.sensibilite=c.get("sensibilite",.5); s.importances=[x.get("importance",0) for x in c["entrees"].values()]
    def evaluer(s,t):
        X,M=s.lire(t); infos=int(M[s.recues].sum()); l=dict(id=len(s.journal),t=t,X=X,M=M,etat="dort",score=None); s.journal.append(l)
        if infos<s.c.get("minimum_informations",1): l["etat"]="pas assez d'informations"; return l
        if s.reseau: l["score"]=s._avis(X,M); ok=l["score"]>.5
        else: ok=s._regle(t)
        if not ok: return l
        if s.dernier and t-s.dernier<dt.timedelta(minutes=s.c.get("repos_minutes",60)): l["etat"]="déjà signalé"; return l
        if s.verif and s.reseau:
            Xf,_=s.lire(t,True); l["score_verifie"]=s._avis(Xf,M)
            if l["score_verifie"]<=.5: l["etat"]="rejeté à la vérification"; return l
        l["etat"]="réveil"; s.dernier=t
        s.actions[s.c["reveil"]](dict(tache=s.c["tache"],besoin=s.c["besoin"],quand=t.isoformat(),reveil=l["id"],
            indices={n:abs(round(float(x),2)) if m else "inconnu" for n,x,m in zip(s.noms,X,M)},derniers={n:[v for _,v in f[-3:]] for n,f in s.flux.items() if f})); return l
    # ---------- retours : par un responsable ou par le LLM ; le responsable l'emporte ----------
    def retour(s,id,vrai_besoin,auteur="responsable"):
        a=s.retours.get(id)
        if not(a and a[1]=="responsable" and auteur!="responsable"): s.retours[id]=(bool(vrai_besoin),auteur)
    def a_relire(s,n,g,depuis=0):
        """Cas ignorés à faire relire, seul moyen de découvrir des cas ratés : moitié les plus proches du réveil, moitié au hasard."""
        l=[x for x in s.journal[depuis:] if x["etat"] in("dort","rejeté à la vérification") and x["score"] is not None and x["id"] not in s.retours]
        l.sort(key=lambda x:-x["score"]); a=l[:10*n]; h=[a[i]["id"] for i in g.permutation(len(a))[:n//2]]; reste=[x["id"] for x in l if x["id"] not in h]
        return h+[int(i) for i in g.choice(reste,min(n-len(h),len(reste)),replace=False)]
    def bornes(s): return [([c["quand"].get(n,[0,1]) for n in s.noms],c["reveil"]) for c in s.consignes]
    def taille(s,couches):
        """Nouvelle taille : repart d'un pré-entraînement, puis réapprend tout ce qui a été dit. « couches » fixé dans la configuration l'emporte."""
        valider_taille(couches)
        if s.c.get("couches","auto")!="auto": raise ValueError("La taille est fixée dans la configuration ; mettre « couches: auto » pour laisser le LLM choisir")
        if list(couches)!=s.reseau.couches: s.reseau.tailler(couches); s.apprendre(minimum=1)
    def consigne(s,c): valider_consigne(s.c,c); s.consignes.append(c)
    def apprendre(s,minimum=10):
        if not s.reseau or (len(s.retours)<minimum and not s.consignes): return False      # rien, ou trop peu : on ne touche à rien
        J=[s.journal[i] for i in s.retours]; s.reseau.apprendre([l["X"] for l in J],[l["M"] for l in J],[v for v,_ in s.retours.values()],s.importances,s.bornes(),poids=[s.POIDS[a] for _,a in s.retours.values()],socle=s.socle_actuel()); s.version+=1
        if s.dossier: np.savez(f"{s.dossier}/{s.c['tache']}_v{s.version:03d}.npz",**s.reseau.p)
        return True
    def versions(s): return sorted(int(f[-7:-4]) for f in os.listdir(s.dossier) if f.startswith(s.c["tache"]+"_v"))
    def revenir(s,v):
        """version 0 = les poids du pré-entraînement"""
        if v:
            p=dict(np.load(f"{s.dossier}/{s.c['tache']}_v{v:03d}.npz")); c=[p[f"U{i}"].shape[1] for i in range(sum(k[0]=="U" for k in p))]
            if c!=s.reseau.couches: s.reseau.tailler(c)
            s.reseau.p=p
        else: s.reseau.neuf()
        s.version=v
