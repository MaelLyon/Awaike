"""python demo.py            : deux tâches sur le même flux, puis l'effet des retours sur les poids
   python demo.py mesurer    : mesure sur 6 tirages, selon la sensibilité, avec et sans LLM"""
import sys, copy, datetime as dt, numpy as np, veille as v, simulation as sim
def derouler(tache,F,a,b):
    T,ping,lat,tk,y,_=F; d=len(tache.journal)
    for i in range(a,b):
        tache.recevoir(T[i],"ping_serveur",ping[i]); tache.recevoir(T[i],"latence_azure",lat[i])
        for x in tk[i]: tache.recevoir(T[i],"tickets_support",x)
        tache.evaluer(T[i])["pas"]=i
    return tache.journal[d:]
def bilan(j,F,a,b):
    l=[x["pas"] for x in j if x["etat"]=="réveil"]; inc=[(p,q) for p,q in F[5] if p>=a and q<=b]
    return sum(any(p<=i<q for i in l) for p,q in inc),len(inc),sum(not F[4][i] for i in l)
def experience(graine,cfg,llm=True,sensibilites=(None,),taille=False):
    """semaines 1-4 : retours (et consignes du LLM) chaque semaine ; semaines 5-8 : poids figés, avant puis après, sur le même flux"""
    muet=dict(agent_llm=lambda d:None,workflow_n8n=lambda d:None); F=sim.flux(np.random.default_rng(graine)); n=len(F[0]); g=np.random.default_rng(graine+100); t=v.Tache(cfg,actions=muet)
    for s in range(4):
        d=len(t.journal); j=derouler(t,F,s*1008,(s+1)*1008)
        for x in j:
            if x["etat"]=="réveil": t.retour(x["id"],F[4][x["pas"]])
        for i in t.a_relire(20,g,d): t.retour(i,F[4][t.journal[i]["pas"]],"llm")
        for c in v.llm_simule(t) if llm else []: t.consigne(c)      # le LLM explique les erreurs, puis on entraîne
        t.apprendre()
        if taille and s in(1,3): t.taille(v.llm_choisit_taille(t)["couches"])
    r=[]
    for p in(None,t.reseau.p):
        for s in sensibilites:
            u=v.Tache(cfg,actions=muet); u.regler(sensibilite=s)
            if p: u.reseau.tailler(t.reseau.couches); u.reseau.p=p
            r.append(bilan(derouler(u,F,n//2,n),F,n//2,n))
    return r,t
if __name__=="__main__":
    cfg=v.charger("taches/incident_en_preparation.yaml")
    if "mesurer" in sys.argv:
        S=(.2,.5,.8)
        for llm in(False,True):
            R=np.array([experience(g,cfg,llm,S)[0] for g in range(6)])
            for k,nom in enumerate(("pré-entraînement seul","après retours"+(" et LLM" if llm else ""))):
                if llm and not k: continue
                for q,x in enumerate(S): a=R[:,k*3+q]; print(f"{nom:24s} sensibilité {x} : {a[:,0].sum()}/{a[:,1].sum()} incidents vus, {a[:,2].mean()/4:.1f} réveils inutiles/semaine {a[:,2].tolist()}")
        sys.exit()
    print("=== 1. Deux tâches écoutent le même flux ===")
    A,B=v.Tache(cfg),v.Tache(v.charger("taches/serveur_injoignable.yaml")); t0=dt.datetime(2026,3,2,14)
    for m,p,l,tk in[(0,1,110,None),(10,1,120,"Le problème de lenteur est réglé, merci"),(20,1,430,None),(30,1,520,"Impossible de se connecter à l'application"),(40,0,700,"Tout rame au bureau"),(50,0,790,None),(60,0,800,None),(70,None,None,None),(110,None,None,None)]:
        t=t0+dt.timedelta(minutes=m); print(f"{t:%H:%M} ping {p} latence {l} {tk or ''}")
        for x in(A,B):
            if p is not None: x.recevoir(t,"ping_serveur",p); x.recevoir(t,"latence_azure",l)
            if tk: x.recevoir(t,"tickets_support",tk)
            r=x.evaluer(t); print(f"   {x.c['tache']:24s} {r['etat']}"+(f" (score {r['score']:.0%}"+(f", vérifié {r['score_verifie']:.0%}" if "score_verifie" in r else "")+")" if r["score"] is not None else ""))
    print("\n=== 2. Les réglages sont des entrées, les poids s'entraînent ==="); (a,b),t=experience(0,cfg); q=v.Reseau(cfg)
    for n,x,y in zip(t.noms,q.influence(t.importances,t.sensibilite),t.reseau.influence(t.importances,t.sensibilite)): print(f"   {n:16s} influence {x:4.0%} -> {y:4.0%}")
    for c in t.consignes: print("   consigne du LLM simulé :",c["quand"],"-> réveil" if c["reveil"] else "-> pas de réveil",f"({c['raison']})")
    for nom,r in(("avant",a),("après",b)): print(f"   {nom} : {r[0]}/{r[1]} incidents vus, {r[2]} réveils inutiles en 4 semaines")
