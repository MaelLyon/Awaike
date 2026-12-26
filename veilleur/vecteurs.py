"""Vectorisation locale : moyenne pondérée de vecteurs de mots français (spaCy fr_core_news_md).
Volontairement rudimentaire : l'ordre des mots et la négation sont en grande partie perdus."""
import re, functools, os, sys, glob
import numpy as np
from spacy.vocab import Vocab
from spacy.vectors import Vectors
VIDES=set("le la les un une des de du d l et à a au aux en est ce c qu que qui il elle on je nous vous me m se s son sa ses y dans pour par sur avec mon ma mes notre nos votre vos leur leurs ils elles tu t été être".split())
def _table():
    d=os.environ.get("VEILLEUR_VECTEURS")
    if not d:
        import fr_core_news_md
        d=glob.glob(os.path.join(os.path.dirname(fr_core_news_md.__file__),"*","vocab"))[0]
    v=Vocab(); v.from_disk(d); return v
_v=None
ENCODEUR=os.environ.get("VEILLEUR_ENCODEUR")   # ex. un modèle sentence-transformers multilingue
# Les modèles e5 attendent « query: » devant chaque texte pour une comparaison symétrique (voir leur fiche).
PREFIXE=os.environ.get("VEILLEUR_PREFIXE","query: " if ENCODEUR and "e5" in ENCODEUR.lower() else "")
_st=None
@functools.lru_cache(100000)
def _brut(texte):
    global _v,_st
    if ENCODEUR:
        if _st is None:
            from sentence_transformers import SentenceTransformer; _st=SentenceTransformer(ENCODEUR,device="cpu")
        return _st.encode(PREFIXE+texte,normalize_embeddings=True).astype(np.float32)
    if _v is None: _v=_table()
    out=np.zeros(300,np.float32)
    for m in re.findall(r"[a-zà-ÿœ]+(?:-[a-zà-ÿœ]+)*",texte.lower().replace("’","'")):
        if m in _v.strings and _v.has_vector(m):
            x=_v.get_vector(m); n=np.linalg.norm(x)
            if n>0: out+=x/n*(0.2 if m in VIDES else 1.)
    return out/(np.linalg.norm(out)+1e-6)
_moy=None
@functools.lru_cache(100000)
def vectoriser(texte):
    global _moy
    if _moy is None:            # centrage sur les seuls textes d'entraînement
        import corpus
        _moy=np.mean([_brut(p) for s in corpus.ENTRAINEMENT.values() for p in s["phrases"]]+[_brut(p) for p in corpus.NEUTRES],0)
    x=_brut(texte)-_moy
    x=x/(np.linalg.norm(x)+1e-6)
    if FORCE: x=_idealiser(texte,x)
    return x
FORCE=float(os.environ.get("VEILLEUR_FORCE","0"))   # 0 = vecteurs réels ; plus haut = encodeur simulé meilleur
# distingue poids et résultats d'un vrai encodeur de ceux de l'encodeur simulé
ETIQUETTE=(re.sub(r"[^\w.-]+","_",ENCODEUR.rstrip("/").split("/")[-1])+(f"_{FORCE:g}" if FORCE else "")) if ENCODEUR else None
_theme=None
def _idealiser(texte,x):
    """EXPÉRIENCE DE CONTRÔLE, pas une vraie vectorisation : on ajoute à la main une direction commune
    aux textes de même sens, pour estimer ce que donnerait un très bon encodeur de phrases."""
    global _theme
    if _theme is None:
        import corpus; _theme={}
        for i,(n,s) in enumerate({**corpus.ENTRAINEMENT,**corpus.INEDITS}.items()):
            for p in [s["description"]]+s["exemples"]+s["phrases"]: _theme[p]=i
    if texte not in _theme: return x
    d=np.random.default_rng(1000+_theme[texte]).normal(size=len(x)).astype(np.float32)
    import zlib; u=.4+.6*np.random.default_rng(zlib.crc32(texte.encode())).random()   # qualité inégale selon les textes
    x=x+FORCE*u*d/np.linalg.norm(d); return x/np.linalg.norm(x)
DIM=len(vectoriser("bonjour"))
