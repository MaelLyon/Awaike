"""POC : un réseau de neurones veille et décide quand réveiller un agent LLM. Deux voies, au choix :
  direct   : veille -> agent LLM
  verifie  : veille -> réseau plus petit, qui vérifie que le besoin est réel -> agent LLM
Lancer :
  python poc.py direct | verifie     # déroule un cas, événement par événement (ou variable VEILLEUR_VOIE)
  python poc.py entrainer            # réentraîne le vérificateur et règle les seuils (environ 2 minutes)"""
import os
os.environ.setdefault("VEILLEUR_ENCODEUR","intfloat/multilingual-e5-small"); os.environ.setdefault("VEILLEUR_FORCE","0")
import sys, json, numpy as np, simulateur as sim, veille as v, detecteur as det
from vecteurs import vectoriser
from comparer_graines import scorer_lot
S=sim.S; REPOS=3.; CIBLE=.8          # silence après un appel (jours) ; part des cas à voir

# ---------- réseau 2 : le vérificateur ----------
# Les vecteurs confondent « déçu » et « satisfait ». Le vérificateur relit donc les phrases en mémoire avec un modèle
# local d'inférence textuelle (« cette phrase implique-t-elle ce signal ? »), puis un tout petit réseau conclut.
NLI="MoritzLaurer/mDeBERTa-v3-base-mnli-xnli"; CACHE="modeles/nli_cache.json"      # le cache ne contient que les phrases fictives
_nli={}; _m=None
def implique(paires):
    """[(phrase, description du signal)] -> remplit _nli avec la probabilité d'implication"""
    global _m
    p=[x for x in dict.fromkeys(paires) if x not in _nli]
    if p and _m is None:
        import torch; from transformers import AutoTokenizer, AutoModelForSequenceClassification as A
        m=A.from_pretrained(NLI).eval(); _m=(AutoTokenizer.from_pretrained(NLI),m,[i for i,l in m.config.id2label.items() if l.lower().startswith("entail")][0],torch)
    p.sort(key=lambda x:len(x[0]))
    for i in range(0,len(p),32):
        l=p[i:i+32]; tk,m,ie,torch=_m
        with torch.no_grad(): z=m(**tk([a for a,_ in l],[b+"." for _,b in l],return_tensors="pt",padding=True)).logits.softmax(-1)[:,ie]
        _nli.update(zip(l,z.tolist()))
def precalculer():
    """toutes les phrases fictives x tous les signaux d'apprentissage et de validation (une fois, environ 2 minutes)"""
    if os.path.exists(CACHE): _nli.update({tuple(k.split("\t")):x for k,x in json.load(open(CACHE,encoding="utf8")).items()})
    E=sim.corpus.ENTRAINEMENT; tx=[p for x in E.values() for p in x["phrases"]+x.get("benins",[])]+sim.corpus.NEUTRES
    n=len(_nli); implique([(t,x["description"]) for x in E.values() for t in tx])
    if len(_nli)>n: json.dump({"\t".join(k):round(x,4) for k,x in _nli.items()},open(CACHE,"w",encoding="utf8"),ensure_ascii=False)
FOND={n:np.array([vectoriser(x) for x in [sim.TOUS[n]["description"]]+sim.TOUS[n]["exemples"]]) for n in sim.APPRIS}
def preuves(evts,cfg,ou=None):
    """-> [T,S,5] : est_metrique, similarité, avance sur les autres thèmes, écart de la métrique, implication.
    ou : ne calculer que ces événements (ceux où la veille se réveille)"""
    e=sim.encoder(evts,cfg); t=np.array([x["t"] for x in evts]); n=len(cfg["signaux"]); out=np.zeros((len(evts),S,5),np.float32)
    fond=np.concatenate([x for k,x in FOND.items() if k not in cfg["signaux"]])
    cos=np.einsum("td,sjd->tsj",e["vec"],cfg["sig"][:n]).max(-1); av=cos-(e["vec"]@fond.T).max(1)[:,None]; tx=e["est_m"]==0; d=0
    for i in range(len(t)):
        while t[i]-t[d]>cfg["W"]: d+=1
        if ou is not None and i not in ou: continue
        z=np.arange(d,i+1); zt=z[tx[z]]; txt=list({evts[u]["texte"] for u in zt})
        for j in range(n):
            if cfg["est_m"][j]: out[i,j]=(1,0,0,max(e["corr"][z,j].max(),0)/3,0)
            elif len(zt): b=zt[(cos[zt,j]+av[zt,j]).argmax()]; h=sim.TOUS[cfg["signaux"][j]]["description"]; implique([(x,h) for x in txt]); out[i,j]=(0,cos[b,j],av[b,j],0,max(_nli[x,h] for x in txt))
    return out
def init(g):
    n=lambda a,b:(g.normal(size=(a,b))/np.sqrt(a)).astype(np.float32); z=lambda b:np.zeros(b,np.float32)
    return dict(A=n(5,8),a=z(8),B=n(8,1),b=z(1),C=n(5,6),c=z(6),D=n(6,1),d=z(1))
def verifier(xp,p,x,masque,k,veille):
    """x [N,S,5], masque [N,S], k [N], veille [N] : score du réseau 1 -> (score « le besoin est réel » [N], score de chaque signal [N,S])"""
    s=(xp.tanh(x@p["A"]+p["a"])@p["B"]+p["b"])[...,0]; q=1/(1+xp.exp(-s))*masque
    tri=-xp.sort(-q,axis=-1); ki=(k-1).astype(int)[:,None]; kieme=xp.take_along_axis(tri,ki,axis=-1)[:,0]
    m=xp.stack([kieme,q.sum(-1)-k,k/4,masque.sum(-1)/4,veille/5],-1); return (xp.tanh(m@p["C"]+p["c"])@p["D"]+p["d"])[...,0],s

# ---------- données : pour chaque (entité, situation) les deux scores et la vérité ----------
def series(g,cfgs,noms,n,poids,ver=None,**kw):
    out=[]
    for _ in range(n):
        flux=sim.entreprise(g,cfgs,noms,**kw); s=scorer_lot(flux,list(cfgs.values()),[poids])[0]
        for i,f in enumerate(flux):
            t=np.array([e["t"] for e in f])
            for j,(nom,c) in enumerate(cfgs.items()):
                y,act=sim.verite(f,c); x=preuves(f,c); T=len(f); mk=np.repeat(c["masque"][None],T,0); k=np.full(T,c["k"])
                o=dict(nom=nom,t=t,s=s[i][:,j],y=y,ep=v.episodes(t,y),x=x,act=act,mk=mk,k=k)
                if ver is not None: o["q"]=verifier(np,ver,x,mk,k,s[i][:,j])[0]
                out.append(o)
    return out

# ---------- aiguillage ----------
def decider(o,voie,r):
    """-> pour chaque événement : faut-il appeler l'agent ?"""
    if voie=="direct": return o["s"]>r["direct"]
    return (o["s"]>r["doute"])&(o["q"]>r["verifie"])     # la veille laisse passer large, le vérificateur trie
def appels(t,ok):
    r=[];der=-1e9
    for i in np.flatnonzero(ok):
        if t[i]-der>=REPOS: r.append(int(i));der=t[i]
    return r
def bilan(D,voie,r):
    """-> part des cas vus, appels inutiles"""
    vus=tot=faux=0
    for o in D:
        l=appels(o["t"],decider(o,voie,r)); tot+=len(o["ep"]); faux+=sum(o["y"][i]==0 for i in l)
        vus+=sum(any(x<=i<=z for i in l) for x,z in o["ep"])
    return vus/tot,faux
def regler(D,voie,r,cible):
    """plus haut seuil qui voit encore `cible` des cas, None si aucun"""
    x=np.concatenate([o["s" if voie=="direct" else "q"] for o in D])
    for z in np.quantile(x,1-np.geomspace(.0005,.9,60)):
        if bilan(D,voie,{**r,voie:z})[0]>=cible: return float(z)

# ---------- agent LLM : à remplacer par un vrai appel ----------
def appeler_agent(besoin,evts,voie):
    print(f"      [agent simulé, voie {voie}] « {besoin} » ; {len(evts)} événements transmis à relire")

def configs(g,noms,n): return {f"c{i}":sim.config_hasard(g,noms) for i in range(n)}
POIDS="modeles/graines/e5_3000_g0.npz"
def entrainer(graine=0,sortie="modeles/poc"):
    import jax, jax.numpy as jnp, optax
    precalculer(); print("implication prête",flush=True)
    p1=dict(np.load(POIDS)); g=np.random.default_rng(1000+graine); D=[]
    for _ in range(10): D+=series(g,configs(g,sim.APPRIS,8),sim.APPRIS,1,p1,entites=20)
    # n'apprend que sur ce que la veille lui enverrait : les événements au-dessus d'un seuil très bas
    bas=np.quantile(np.concatenate([o["s"] for o in D]),.6); c=lambda k:np.concatenate([o[k][o["s"]>bas] for o in D]).astype(np.float32)
    X,Y,A,M,K,R=c("x"),c("y"),c("act"),c("mk"),c("k"),c("s"); print(len(Y),"exemples,",f"{Y.mean():.0%} réels")
    p=init(g); N=3000; opt=optax.adam(optax.cosine_decay_schedule(1e-2,N)); o=opt.init(p); L=optax.sigmoid_binary_cross_entropy
    def perte(p,x,y,a,m,k,r): s,q=verifier(jnp,p,x,m,k,r); return L(s,y).mean()+(L(q,a)*m).sum()/m.sum()
    @jax.jit
    def maj(p,o,*b): l,gr=jax.value_and_grad(perte)(p,*b); u,o=opt.update(gr,o); return optax.apply_updates(p,u),o,l
    for i in range(N): z=g.integers(len(Y),size=1024); p,o,l=maj(p,o,X[z],Y[z],A[z],M[z],K[z],R[z])
    p={k:np.asarray(x) for k,x in p.items()}; np.savez(sortie+".npz",**p)
    # seuils réglés sur d'autres signaux (validation)
    h=np.random.default_rng(2000+graine); V=[]
    for _ in range(3): V+=series(h,configs(h,sim.VALIDATION,8),sim.VALIDATION,1,p1,p)
    # réveil large pour la voie vérifiée : la plus haute part de cas que la veille sait atteindre
    r={"doute":next(z for c in(.92,.9,.88,.86,.84,.82,CIBLE) if (z:=regler(V,"direct",{},c)) is not None)}
    for m in ("direct","verifie"):
        r[m]=regler(V,m,r,CIBLE)
        if r[m] is None: sys.exit(f"Voie {m} : impossible de voir {CIBLE:.0%} des cas.")
        a=bilan(V,m,r); print(f"réglage voie {m} : {a[0]:.0%} des cas vus, {a[1]/9:.0f} appels inutiles/mois (données fictives, sert au réglage, pas un test)")
    json.dump(r,open(sortie+".json","w"),indent=1)
    print("veille",det.nb_parametres(p1),"paramètres ; vérificateur",det.nb_parametres(p),"\nseuils",r,flush=True)
    return p1,p,r
def charger(f="modeles/poc"): return dict(np.load(POIDS)),dict(np.load(f+".npz")),json.load(open(f+".json"))
def demo(voie):
    p1,p,r=charger(); cfg=sim.lire_configs()["client_a_risque"]
    T=lambda x:dict(texte=x,vrai=None); M=lambda m,z:dict(metrique=m,z=z,vrai=None)
    print("Voie :",voie,"| besoin :",cfg["besoin"]); print(f"seuil de réveil {1/(1+np.exp(-r['direct' if voie=='direct' else 'doute'])):.1%}"+("" if voie=="direct" else f", seuil du vérificateur {1/(1+np.exp(-r['verifie'])):.1%}"))
    derouler("vrai besoin : client mécontent, retard, commandes en baisse",[(.1,T("Merci pour votre retour")),(1.2,T("Je trouve cette situation lamentable")),(1.8,T("On déjeune ensemble demain")),(3.1,T("L'expédition est repoussée à la semaine prochaine")),(3.6,M("commandes",-.6)),(5.,M("commandes",-3.4)),(5.4,T("Bien reçu, je regarde"))],cfg,voie,p1,p,r)
    derouler("faux besoin : client satisfait, livraison en avance, commandes en baisse",[(.1,T("Merci pour votre retour")),(1.2,T("Nous sommes très satisfaits de votre service")),(1.8,T("On déjeune ensemble demain")),(3.1,T("La livraison est arrivée en avance")),(3.6,M("commandes",-.6)),(5.,M("commandes",-3.4)),(5.4,T("Bien reçu, je regarde"))],cfg,voie,p1,p,r)
def derouler(titre,F,cfg,voie,p1,p,r):
    ev=[{**e,"t":t} for t,e in F]; n=len(ev); s=v.scorer(ev,[cfg],p1)[:,0]; reveil=s>r["direct" if voie=="direct" else "doute"]
    q=np.full(n,-9.) if voie=="direct" else verifier(np,p,preuves(ev,cfg,set(np.flatnonzero(reveil))),np.repeat(cfg["masque"][None],n,0),np.full(n,cfg["k"]),s)[0]
    ok=decider(dict(s=s,q=q),voie,r); ap=appels([e["t"] for e in ev],ok); P=lambda x:1/(1+np.exp(-x))
    print("\n--",titre)
    for i,e in enumerate(ev):
        etat="dort" if not reveil[i] else "réveil, rejeté" if not ok[i] else "AGENT APPELÉ" if i in ap else "déjà signalé"
        txt=e.get("texte") or f"[{e['metrique']} : écart {e['z']:+.1f}]"; ver="" if voie=="direct" else f"vérif. {P(q[i]):5.1%}  " if reveil[i] else " "*14
        print(f"jour {e['t']:.1f}  veille {P(s[i]):5.1%}  {ver}{etat:15s} {txt}")
        if i in ap: appeler_agent(cfg["besoin"],[x for x in ev[:i+1] if e["t"]-x["t"]<=cfg["W"]],voie)
if __name__=="__main__":
    c=sys.argv[1] if len(sys.argv)>1 else os.environ.get("VEILLEUR_VOIE","verifie")
    if c=="entrainer": entrainer()
    elif c in ("direct","verifie"): demo(c)
    else: sys.exit(__doc__)
