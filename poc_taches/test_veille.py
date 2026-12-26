"""python test_veille.py : vérifications rapides, sans modèle de langue"""
import copy, datetime as dt, json, os, tempfile, threading, http.server, numpy as np, veille as v
v.texte.rapide=lambda t,q:float("panne" in t); v.texte.fin=lambda t,q:float("grave" in t)
C=v.charger("taches/incident_en_preparation.yaml"); R=v.charger("taches/serveur_injoignable.yaml"); t0=dt.datetime(2026,3,2,14); mn=lambda m:t0+dt.timedelta(minutes=m)
def refuse(**k):
    c=copy.deepcopy(C); c.update(k)
    try: v.valider(c)
    except ValueError: return True
assert refuse(sensibilite=2) and refuse(reveil="autre") and refuse(minimum_informations=9) and refuse(seuill=1) and refuse(entrees={"x":{"type":"metrique","normal":1,"alerte":1,"importance":.5}})
# les réglages sont des entrées : ils changent l'avis tout de suite, sans toucher aux poids
T=v.Tache(C); p=copy.deepcopy(T.reseau.p); x=np.array([0,.9,.8,0,0.]); m=np.ones(5); a0=T._avis(x,m)
T.regler(sensibilite=1); assert T._avis(x,m)>a0+.1; T.regler(sensibilite=.5,importances={"latence_azure":.1,"tickets_support":.1}); assert T._avis(x,m)<a0-.2
T.regler(importances={"latence_azure":.6,"tickets_support":.7}); assert abs(T._avis(x,m)-a0)<1e-9; T.regler(valeurs={"maintenance":1}); assert T.lire(t0)[0][4]==1 and T._avis(*T.lire(t0))<.1
assert all((T.reseau.p[k]==p[k]).all() for k in p)
# apprentissage par retours ; les réglages gardent leur sens ensuite
r=v.Reseau(C); g=np.random.default_rng(0); X=g.random((80,5)); X[:,4]=0; Y=(X[:,1]>.5)&(X[:,2]>.5); A=[.9,.6,.7,.3,.9]; r.apprendre(X,np.ones((80,5)),Y,A); P=np.array([r.score(q,m,A,.5) for q in X]); assert ((P>.5)==Y).mean()>.85
assert np.mean([r.score(q,m,A,.9)-r.score(q,m,A,.1) for q in X])>.1
# consignes du LLM : format contrôlé, effet sur les poids
def refus(c):
    try: v.valider_consigne(C,c)
    except ValueError: return True
assert refus({"quand":{"inconnu":[0,1]},"reveil":True,"raison":"x"}) and refus({"quand":{"heure":[1,0]},"reveil":True,"raison":"x"}) and refus({"quand":{"heure":[0,1]},"reveil":"non","raison":"x"})
T=v.Tache(C); q=np.array([1,.9,0,1,0.]); avant=T._avis(q,m); T.consigne({"quand":{"ping_serveur":[.3,1],"latence_azure":[.3,1],"tickets_support":[0,.3],"heure":[.3,1],"maintenance":[0,.3]},"reveil":False,"raison":"sauvegarde de nuit"}); assert T.apprendre() and avant>.5 and T._avis(q,m)<.3,(avant,T._avis(q,m))
# taille du réseau : libre, contrôlée, conservée dans les versions, ou imposée par la configuration
assert refuse(couches=[0]) and refuse(couches="grand") and not refuse(couches=[16,8]) and not refuse(couches=[])
d=tempfile.mkdtemp(); T=v.Tache(C,d,dict(agent_llm=lambda d:None)); assert T.reseau.couches==[16]
for i in range(40): T.recevoir(t0+dt.timedelta(minutes=10*i),"ping_serveur",i%2); T.recevoir(t0+dt.timedelta(minutes=10*i),"latence_azure",100+700*(i//2%2)); T.evaluer(t0+dt.timedelta(minutes=10*i))
assert not v.llm_choisit_taille(T)["essais"]
for i in range(40): T.retour(i,bool(i%2 and i//2%2))
q=v.llm_choisit_taille(T,([],[4],[6,5])); assert len(q["essais"])==3 and q["couches"] in([],[4],[6,5])
T.taille([6,5]); a0=T._avis(np.array([1,1,0,0,0.]),m); T2=v.Tache(C,d); assert T2.reseau.couches==[6,5] and abs(T2._avis(np.array([1,1,0,0,0.]),m)-a0)<1e-9
c=copy.deepcopy(C); c["couches"]=[8]; T=v.Tache(c); assert T.reseau.couches==[8]
try: T.taille([4]); assert False
except ValueError: pass
# minimum d'informations, vérification, repos
recu=[]; A=dict(agent_llm=recu.append); T=v.Tache(C,actions=A); assert T.evaluer(t0)["etat"]=="pas assez d'informations"
def pousse(T,m,p,l,x=None):
    T.recevoir(mn(m),"ping_serveur",p); T.recevoir(mn(m),"latence_azure",l)
    if x: T.recevoir(mn(m),"tickets_support",x)
    return T.evaluer(mn(m))["etat"]
assert pousse(T,0,1,800,"panne")=="rejeté à la vérification" and pousse(T,10,1,800,"panne grave")=="réveil" and pousse(T,20,1,800)=="déjà signalé" and len(recu)==1
c=copy.deepcopy(C); c["verification"]=False; assert pousse(v.Tache(c,actions=A),0,1,800,"panne")=="réveil"
# règle : 20 minutes sans interruption
B=v.Tache(R,actions=dict(workflow_n8n=lambda d:None)); e=[]
for m,p in((0,0),(10,1),(20,0),(30,0),(40,0)): B.recevoir(mn(m),"ping_serveur",p); e.append(B.evaluer(mn(m))["etat"])
assert e==["dort"]*4+["réveil"],e
# retours : le responsable l'emporte ; versions et retour en arrière
d=tempfile.mkdtemp(); T=v.Tache(C,d,A); [pousse(T,10*i,i%2,100+700*(i%2)) for i in range(30)]
T.retour(0,True); T.retour(0,False,"llm"); assert T.retours[0]==(True,"responsable") and not T.apprendre()
for i in range(30): T.retour(i,i%3==0)
assert T.apprendre(); w1=T.reseau.p["V"].copy(); assert v.Tache(C,d,A).version==1; T.revenir(0); assert np.allclose(T.reseau.p["V"],T.reseau.p0["V"]); T.revenir(1); assert np.allclose(T.reseau.p["V"],w1)
# envoi réel vers un webhook local
class H(http.server.BaseHTTPRequestHandler):
    def do_POST(s): recu.append(json.loads(s.rfile.read(int(s.headers["Content-Length"])))); s.send_response(200); s.end_headers()
    def log_message(s,*a): pass
h=http.server.HTTPServer(("127.0.0.1",0),H); threading.Thread(target=h.serve_forever,daemon=True).start(); os.environ["VEILLE_N8N_URL"]=f"http://127.0.0.1:{h.server_port}"; os.environ["no_proxy"]="127.0.0.1"
v.workflow_n8n({"tache":"é"}); assert recu[-1]=={"tache":"é"}; print("tout est bon")
# fausses sources : traduction, filtre par client, panne sans perte
from monde import Monde; from connecteurs import Sources
m=Monde(1); S=Sources(m,m.debut); t=m.debut; lus=[]; p=set()
while t<m.fin: lus+=S.lire(t); p|=set(S.panne); t+=dt.timedelta(minutes=10)
der=t-dt.timedelta(minutes=10); assert p=={"latence_azure"} and not S.panne
assert sum(n=="tickets_support" for n,_,_ in lus)==sum(a<=der for a,_ in m.tickets)
assert sorted(x for n,_,x in lus if n=="mails_client")==sorted(x for a,d,x in m.mails if "dupont" in d and a<=S.lu["mails_client"])
assert all(20<x<1000 for n,_,x in lus if n=="latence_azure") and {x for n,_,x in lus if n=="ping_serveur"}=={0,1}; print("sources : tout est bon")
