"""python mesurer_taille.py [graine] : le LLM (simulé) qui choisit la taille du réseau fait-il mieux qu'une taille fixe ?"""
import sys, json, veille as v, demo
if __name__=="__main__":
    cfg=v.charger("taches/incident_en_preparation.yaml")
    for g in map(int,sys.argv[1:] or range(6)):
        (_,a),_=demo.experience(g,cfg,False); (_,b),t=demo.experience(g,cfg,False,taille=True)
        print(f"tirage {g} : fixe [16] {a[0]}/{a[1]} vus, {a[2]} inutiles | choisie {t.reseau.couches} {b[0]}/{b[1]} vus, {b[2]} inutiles | "+" ".join(f"{e['couches']}:{e['erreur']:.3f}" for e in v.llm_choisit_taille(t)["essais"]),flush=True)
