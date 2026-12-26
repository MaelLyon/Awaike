"""Montre un cas « client à risque » événement par événement."""
import numpy as np, json, veille as v, simulateur as sim
cfgs=sim.lire_configs(); c=cfgs["client_a_risque"]; seuil=json.load(open(f"resultats/eval_{v.NOM}.json"))["seuil_detecteur"]
T=lambda x:dict(texte=x,vrai=None); M=lambda m,z:dict(metrique=m,z=z,vrai=None)
F=[(0.1,T("Merci pour votre retour")),(0.9,M("visites",.4)),(1.2,T("Je trouve cette situation lamentable")),(1.8,T("On déjeune ensemble demain")),(2.4,M("commandes",-.6)),(3.1,T("L'expédition est repoussée à la semaine prochaine")),(3.6,T("Voici la liste des participants")),(4.3,M("absences",.9)),(5.0,M("commandes",-3.4)),(5.4,T("Bien reçu, je regarde"))]
ev=[{**e,"t":t} for t,e in F]; s=v.scorer(ev,[c])[:,0]; t=np.array([x[0] for x in F]); r=set(v.reveils(t,s,seuil,1.))
out=[]
for i,(x,p) in enumerate(zip(ev,1/(1+np.exp(-s)))):
    l=x.get("texte") or f"[{sim.corpus.METRIQUES[x['metrique']]} : écart {x['z']:+.1f}]"
    print(f"jour {x['t']:.1f}  score {p:5.1%}  {'>>> RÉVEIL ' if i in r else '            '}{l}"); out.append(dict(t=x["t"],p=float(p),l=l,r=i in r))
json.dump(dict(seuil=float(1/(1+np.exp(-seuil))),evts=out),open(f"resultats/demo{'_'+v.ETIQUETTE if v.ETIQUETTE else ''}.json","w"),ensure_ascii=False)
print(f"seuil {1/(1+np.exp(-seuil)):.1%}")
