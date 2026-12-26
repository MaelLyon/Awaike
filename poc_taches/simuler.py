"""python simuler.py [graine] [jours] [pause] : toutes les tâches écoutent les fausses sources, en accéléré
(un pas = 10 minutes ; pause = secondes d'attente entre deux pas, 0 par défaut)."""
import sys, glob, time, datetime as dt, veille as v
from monde import Monde
from connecteurs import Sources
def tourner(graine=0,jours=14,pause=0,dire=print):
    m=Monde(graine,jours); src=Sources(m,m.debut); recus=[]; act=lambda voie:lambda d:recus.append((voie,d))
    T=[v.Tache(v.charger(f),actions=dict(agent_llm=act("agent LLM"),workflow_n8n=act("workflow n8n"))) for f in sorted(glob.glob("taches/*.yaml"))]
    for x in T:
        for n,c in x.c["entrees"].items():
            if c["type"]!="heure" and n not in src.c: sys.exit(f"Tâche {x.c['tache']} : aucune source pour « {n} ».")
    vrai=dict(incident_en_preparation=m.incidents,serveur_injoignable=[(a+dt.timedelta(minutes=20),b) for a,b in m.coupures if b-a>dt.timedelta(minutes=20)],client_a_risque=m.client_fache)
    t=m.debut; avant=set(); reveils={x.c["tache"]:[] for x in T}; muet={x.c["tache"]:0 for x in T}
    while t<m.fin:
        for n,a,val in src.lire(t):
            for x in T: x.recevoir(a,n,val)
        for n in set(src.panne)-avant: dire(f"{t:%a %d %H:%M}  !! source {n} en panne ({src.panne[n][1]})")
        for n in avant-set(src.panne): dire(f"{t:%a %d %H:%M}  !! source {n} rétablie")
        avant=set(src.panne)
        for x in T:
            r=x.evaluer(t); nom=x.c["tache"]; muet[nom]+=r["etat"].startswith("pas assez")
            if r["etat"]=="réveil":
                voie,d=recus[-1]; ok=any(a<=t<=b for a,b in vrai[nom]); reveils[nom].append((t,ok))
                dire(f"{t:%a %d %H:%M}  {nom} -> {voie} [{'justifié' if ok else 'inutile'}]  "+", ".join(f"{k} {i}" for k,i in d["indices"].items()))
        if pause: time.sleep(pause)
        t+=dt.timedelta(minutes=10)
    return {n:(sum(any(a<=q<=b for q,_ in reveils[n]) for a,b in l),len(l),sum(not ok for _,ok in reveils[n]),muet[n]) for n,l in vrai.items()}
if __name__=="__main__":
    a=[float(x) for x in sys.argv[1:]]; r=tourner(int(a[0]) if a else 0,int(a[1]) if len(a)>1 else 14,a[2] if len(a)>2 else 0)
    print("\nBilan (le scénario fictif connaît la vérité) :")
    for n,(vu,tot,f,mu) in r.items(): print(f"  {n:24s} {vu}/{tot} cas vus, {f} réveils inutiles, {mu*10} minutes sans assez d'informations")
