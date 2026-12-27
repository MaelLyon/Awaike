"""Lecture locale des textes : rapide (vecteurs) pour la veille, plus fine (inférence textuelle) pour la vérification."""
import collections, functools, re, threading, numpy as np
VECTEURS="intfloat/multilingual-e5-small"; INFERENCE="MoritzLaurer/mDeBERTa-v3-base-mnli-xnli"
PENTE=8; SEUIL=.12
BANALES=["Bonjour, bonne journée à tous","La réunion est déplacée à quinze heures","Merci pour votre retour","Voici le compte rendu","Je vous rappelle cet après-midi",
 "Le rapport est dans le dossier partagé","Bon anniversaire Julie","La facture a été envoyée","Nous cherchons un nouveau comptable","La livraison est arrivée ce matin",
 "Je serai en congés la semaine prochaine","Le client a signé le contrat"]     # recentrage : les vecteurs e5 sont tous très proches sans cela
@functools.cache
def _e5():
    from sentence_transformers import SentenceTransformer; m=SentenceTransformer(VECTEURS,device="cpu")
    f=lambda L:m.encode(["query: "+x for x in L],normalize_embeddings=True); return f,f(BANALES).mean(0)
CACHE=collections.OrderedDict(); VERROU=threading.Lock()
def precharger(L):
    """Calcule d'un coup les vecteurs qui manquent : bien plus rapide qu'un par un, et possible hors du verrou du service."""
    f,moy=_e5(); L=[x for x in dict.fromkeys(L) if x not in CACHE]
    if not L: return
    V=f(L)-moy; V/=np.linalg.norm(V,axis=1,keepdims=True)
    with VERROU:
        CACHE.update(zip(L,V))
        while len(CACHE)>8000: CACHE.popitem(last=False)
def _vec(x):
    v=CACHE.get(x)
    if v is None: precharger([x]); v=CACHE[x]
    return v
def morceaux(t):
    """Le message entier, puis ses phrases : un long mail poli peut cacher une seule phrase urgente."""
    L=[z.strip() for z in re.split(r"[.!?;:\n]+|,\s",t)]; return [t]+[z for z in dict.fromkeys(L) if len(z.split())>=3 and z!=t][:24]
@functools.lru_cache(20000)
def rapide(texte,cherche): return float(np.clip((_vec(texte)@_vec(cherche)-.15)/.35,0,1))
def corrige(niveau,texte,corrections):
    """Une correction de la personne vaut pour ce message et ceux qui lui ressemblent beaucoup, pas au-delà : la généraliser dégrade la mesure."""
    if not corrections: return niveau
    v=_vec(texte); r,oui=max((float(v@_vec(m)),bool(o)) for m,o in corrections.items()); p=float(np.clip((r-.7)/.15,0,1)); return (1-p)*niveau+p*oui
def niveau(texte,cherche,contraire=()):
    """0 à 1 : le message ressemble-t-il plus aux phrases cherchées qu'à leur contraire et à des phrases banales ? Sans contraire : simple ressemblance."""
    if not contraire: return max(rapide(texte,q) for q in cherche)
    return _niveau(texte,tuple(cherche),tuple(contraire))
@functools.lru_cache(20000)
def _niveau(texte,cherche,contraire):
    L=morceaux(texte); P,N=(np.array([_vec(q) for q in Q]) for Q in(cherche,[*contraire,*BANALES])); V=np.array([_vec(z) for z in L])
    return float(1/(1+np.exp(-PENTE*(((V@P.T).max(1)-(V@N.T).max(1)).max()-SEUIL))))      # réglages choisis dans recherche/sens.py
@functools.cache
def _nli():
    import torch; from transformers import AutoTokenizer, AutoModelForSequenceClassification as A
    m=A.from_pretrained(INFERENCE).eval(); return torch,AutoTokenizer.from_pretrained(INFERENCE),m,[i for i,l in m.config.id2label.items() if l.lower().startswith("entail")][0]
@functools.lru_cache(5000)
def fin(texte,cherche):
    torch,tk,m,ie=_nli()
    with torch.no_grad(): return float(m(**tk(texte,cherche+".",return_tensors="pt",truncation=True)).logits.softmax(-1)[0,ie])
