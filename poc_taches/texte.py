"""Lecture locale des textes : rapide (vecteurs) pour la veille, plus fine (inférence textuelle) pour la vérification."""
import functools, numpy as np
VECTEURS="intfloat/multilingual-e5-small"; INFERENCE="MoritzLaurer/mDeBERTa-v3-base-mnli-xnli"
BANALES=["Bonjour, bonne journée à tous","La réunion est déplacée à quinze heures","Merci pour votre retour","Voici le compte rendu","Je vous rappelle cet après-midi",
 "Le rapport est dans le dossier partagé","Bon anniversaire Julie","La facture a été envoyée","Nous cherchons un nouveau comptable","La livraison est arrivée ce matin",
 "Je serai en congés la semaine prochaine","Le client a signé le contrat"]     # recentrage : les vecteurs e5 sont tous très proches sans cela
@functools.cache
def _e5():
    from sentence_transformers import SentenceTransformer; m=SentenceTransformer(VECTEURS,device="cpu")
    f=lambda x:m.encode("query: "+x,normalize_embeddings=True); return f,np.mean([f(x) for x in BANALES],0)
@functools.cache
def _vec(x): f,moy=_e5(); v=f(x)-moy; return v/np.linalg.norm(v)
@functools.cache
def rapide(texte,cherche): return float(np.clip((_vec(texte)@_vec(cherche)-.15)/.35,0,1))
@functools.cache
def _nli():
    import torch; from transformers import AutoTokenizer, AutoModelForSequenceClassification as A
    m=A.from_pretrained(INFERENCE).eval(); return torch,AutoTokenizer.from_pretrained(INFERENCE),m,[i for i,l in m.config.id2label.items() if l.lower().startswith("entail")][0]
@functools.cache
def fin(texte,cherche):
    torch,tk,m,ie=_nli()
    with torch.no_grad(): return float(m(**tk(texte,cherche+".",return_tensors="pt",truncation=True)).logits.softmax(-1)[0,ie])
