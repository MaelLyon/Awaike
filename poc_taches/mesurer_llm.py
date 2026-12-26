"""python mesurer_llm.py : que valent les consignes du LLM (simulé) quand il y a peu de retours ? Seuls les réveils sont jugés, pas les cas ignorés."""
import numpy as np, veille as v, simulation as sim, demo
if __name__=="__main__":
    cfg=v.charger("taches/incident_en_preparation.yaml"); muet=dict(agent_llm=lambda d:None); R={}
    for g in range(6):
        F=sim.flux(np.random.default_rng(g)); n=len(F[0])
        for jours in(5,10):
            t=v.Tache(cfg,actions=muet)
            for x in demo.derouler(t,F,0,jours*144):
                if x["etat"]=="réveil": t.retour(x["id"],F[4][x["pas"]])
            P={"sans rien":t.reseau.p}; t.apprendre(minimum=1); P["retours seuls"]=t.reseau.p; t.reseau.neuf()
            for c in v.llm_simule(t): t.consigne(c)
            t.apprendre(minimum=1); P["retours et LLM"]=t.reseau.p
            for k,p in P.items():
                u=v.Tache(cfg,actions=muet); u.reseau.p=p; b=demo.bilan(demo.derouler(u,F,n//2,n),F,n//2,n); R.setdefault((jours,k),[]).append([*b,len(t.retours),len(t.consignes)])
    for (j,k),x in R.items(): x=np.array(x); print(f"{j:2d} jours, {k:15s} {x[:,0].sum()}/{x[:,1].sum()} vus, {x[:,2].mean()/4:.1f} inutiles/semaine  (réponses {x[:,3].tolist()}, consignes {x[:,4].tolist()})")
