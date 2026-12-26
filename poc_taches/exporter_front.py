"""python exporter_front.py [graine] [jours] : écrit front/donnees.json (flux simulé lu par la page) et front/controle.json (résultats Python, pour les tests)"""
import sys, glob, json, datetime as dt, numpy as np, veille as v
from monde import Monde
from connecteurs import Sources
g=int(sys.argv[1]) if len(sys.argv)>1 else 0; J=int(sys.argv[2]) if len(sys.argv)>2 else 42
m=Monde(g,J); src=Sources(m,m.debut); N=J*144; pas=lambda t:round((t-m.debut)/dt.timedelta(minutes=10)); muet=dict(agent_llm=lambda d:None,workflow_n8n=lambda d:None)
T=[v.Tache(v.charger(f),actions=muet) for f in sorted(glob.glob("taches/*.yaml"))]
vrai=dict(incident_en_preparation=m.incidents,serveur_injoignable=[(a+dt.timedelta(minutes=20),b) for a,b in m.coupures if b-a>dt.timedelta(minutes=20)],client_a_risque=m.client_fache)
D={x.c["tache"]:dict(X=[],F=[],R=[]) for x in T}; valeurs={n:[None]*N for n in src.c}; textes=[]; pannes={n:[] for n in src.c}
for i in range(N):
    t=m.debut+dt.timedelta(minutes=10*i)
    for n,a,val in src.lire(t):
        if isinstance(val,str): textes.append([i,n,val])
        else: valeurs[n][i]=round(val,1)
        for x in T: x.recevoir(a,n,val)
    for n in src.panne: pannes[n].append(i)
    for x in T:
        d=D[x.c["tache"]]; x.evaluer(t); X,M=x.lire(t); d["X"].append([int(round(a*1000)) if b else -1 for a,b in zip(X,M)])
        if x.reseau: d["F"].append([int(round(a*1000)) for a in x.lire(t,True)[0]])
        else: d["R"].append(int(x._regle(t)))
out=[dict(genre="flux",debut=m.debut.isoformat(),pas=N,textes=textes)]
for n,c in src.c.items():
    # valeurs : seulement les changements [pas, valeur]
    s=[];p=None
    for i,z in enumerate(valeurs[n]):
        if z is not None and z!=p: s.append([i,z]); p=z
    out.append(dict(genre="source",nom=n,connecteur=c["connecteur"],minutes=c["toutes_les_minutes"],valeurs=s,panne=[min(pannes[n]),max(pannes[n])] if pannes[n] else None))
ctl={}
def js(p): n=sum(k[0]=='U' for k in p); return dict(U=[p[f'U{i}'].tolist() for i in range(n)],u=[p[f'u{i}'].tolist() for i in range(n)],V=p['V'].tolist(),v=float(p['v']))
for x in T:
    d=D[x.c["tache"]]; r=x.reseau; col=lambda k:[list(c) for c in zip(*d[k])]
    F=col("F"); X=col("X"); types=[e["type"] for e in x.c["entrees"].values()]
    out.append(dict(genre="tache",config=x.c,X=X,fin=[F[j] if F and types[j]=="texte" else None for j in range(len(X))],regle=[i for i,z in enumerate(d["R"]) if z],vrai=[[pas(a),min(pas(b),N)] for a,b in vrai[x.c["tache"]]],
        p0=r and js(r.p0),rejeu=r and [z.tolist() for z in r.rejeu]))
    c=ctl[x.c["tache"]]=dict(reveils=[l["id"] for l in x.journal if l["etat"]=="réveil"],etats={e:sum(l["etat"]==e for l in x.journal) for e in {l["etat"] for l in x.journal}})
    if r:                                                # même jeu de retours des deux côtés
        ids=c["reveils"]+list(range(5,N,97)); y=[any(a<=i<=b for a,b in out[-1]["vrai"]) for i in ids]
        for i,z in zip(ids,y): x.retour(i,z)
        c["llm"]=v.llm_simule(x); x.consigne({"quand":{x.noms[0]:[.3,1]},"reveil":False,"raison":"test"}); x.apprendre(); c.update(ids=ids,y=[int(z) for z in y],V=r.p["V"].tolist(),influence=r.influence(x.importances,x.sensibilite).tolist(),scores=[x._avis(x.journal[i]["X"],x.journal[i]["M"]) for i in ids])
        c['tailles']=[]                                  # la page doit aussi savoir entraîner d'autres tailles
        for k in ([],[4],[8,6],[5,5,5]): x.taille(k) if k!=x.reseau.couches else None; q=x.reseau; c['tailles'].append(dict(couches=k,p0=js(q.p0),scores=[x._avis(x.journal[i]['X'],x.journal[i]['M']) for i in ids]))
open("front/donnees.json","w",encoding="utf8").write("[\n"+",\n".join(json.dumps(o,ensure_ascii=False,separators=(",",":")) for o in out)+"\n]\n"); json.dump(ctl,open("front/controle.json","w"),ensure_ascii=False)
print({k:(len(c["reveils"]),c.get("influence")) for k,c in ctl.items()})
