"""python debat/test_cas.py : chaque réponse devient un test, rejoué avec la configuration en service, les variantes et ce que propose un LLM."""
import copy, datetime as dt, json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from awaike import _M
V, B, K, CR = (_M[k] for k in ("veilles", "branchements", "cas", "creation"))
CFG = {"tache": "site", "besoin": "Un incident", "minimum_informations": 1, "decision": "reseau", "sensibilite": 0.5, "reveil": "application", "repos_minutes": 0, "entrees": {
    "latence": {"type": "metrique", "normal": 100, "alerte": 700, "importance": 0.9, "fraicheur_minutes": 30}, "tickets": {"type": "mots", "mots": ["lent"], "importance": 0.6, "memoire_minutes": 60},
    "maintenance": {"type": "manuel", "valeur": 0, "effet": "baisse", "importance": 0.9}}}
T0 = V.MAINTENANT() - dt.timedelta(days=3)
H = lambda h: T0 + dt.timedelta(hours=h)

with tempfile.TemporaryDirectory() as d:
    s = _M["serveur"].Service(d)
    s.poser(copy.deepcopy(CFG))
    v = s.veilles["site"]
    GET = lambda: s.traiter("GET", "/veilles/site/cas", {})[1]
    assert GET() == {"configs": [{"id": "service", "nom": "En service", "reussis": 0, "total": 0, "rates": 0, "inutiles": 0}], "cas": []}

    fort = v.donner({"latence": 700}, H(0))[1]["reveil"]
    v.donner({"tickets": "SECRET le site est lent"}, H(5))
    milieu = v.donner({"latence": 300}, H(5) + dt.timedelta(minutes=10))[0]["id"]
    calme = v.donner({"latence": 100}, H(10))[0]["id"]
    v.juger(fort, True)
    v.juger(calme, False)
    v.juger(milieu, True)
    v.juger(v.donner({"latence": 690}, H(20))[1]["reveil"], False, "llm")      # l'avis d'un LLM n'est pas un cas
    r = GET()
    Z = {z["id"]: z for z in r["cas"]}
    assert set(Z) == {fort, milieu, calme} and r["configs"][0]["total"] == 3
    assert Z[fort]["obtenus"]["service"] is True and Z[calme]["obtenus"]["service"] is False and Z[fort]["attendu"] is True and "700" in Z[fort]["raisons"][0]
    l = v.journal[milieu]
    assert abs(Z[milieu]["score"] - l["score"]) < 0.002 and abs(Z[milieu]["niveaux"]["latence"] - 1 / 3) < 0.01, (Z[milieu], l)      # rejoué à partir des données brutes : le même avis

    # une variante dont le seuil change relit la vraie valeur, pas l'ancien niveau
    id = s.poser_variante("site", {"nom": "Seuil bas", "changements": {"entrees": {"latence": {"alerte": 300}}}})
    r = GET()
    Z = {z["id"]: z for z in r["cas"]}
    assert [k["id"] for k in r["configs"]] == ["service", id] and Z[milieu]["obtenus"][id] is True and Z[calme]["obtenus"][id] is False
    avant = Z[milieu]["obtenus"]["service"]
    x = s.atelier_llm("site")
    assert x["variantes"][0]["cas"] == {"reussis": 3, "total": 3, "rates": 0, "inutiles": 0} and x["cas"]["total"] == 3 and "SECRET" not in json.dumps(x["cas"])
    if not avant:
        assert x["cas"]["detail"][0]["attendu"] == "réveiller" and x["cas"]["detail"][0]["obtenu"] == "laisser dormir"      # les erreurs d'abord

    # une variante d'une autre forme, sans l'un des indices
    c = _M["variantes"].sans_branchements(v.c)
    del c["entrees"]["tickets"]
    autre = s.poser_variante("site", {"nom": "Sans tickets", "config": c})
    Z = {z["id"]: z for z in GET()["cas"]}
    assert Z[fort]["obtenus"][autre] is True and "tickets" not in K.essayer(c, K.lister(v)[:1], lambda k: [k], None, None, lambda c: V.Veille(c, essai=True))[0]["niveaux"]
    s.retirer_variante("site", autre)

    # le calcul n'est refait que si quelque chose change, et une réponse corrigée change le cas
    assert s._essayer_cas("site") is s._essayer_cas("site")
    v.juger(calme, True)
    assert next(z for z in GET()["cas"] if z["id"] == calme)["attendu"] is True
    v.juger(calme, False)

    # le cas survit à un redémarrage, même quand les données reçues ont été effacées
    attendu = GET()
    v.garder_donnees()
    os.remove(v._f("recu.jsonl"))
    s.fermer()
    s = _M["serveur"].Service(d)
    v = s.veilles["site"]
    assert not v.recu and GET() == attendu

    # un interrupteur garde la position du moment ; une règle fixe se teste aussi
    v.basculer({"maintenance": 1})
    n = v.donner({"latence": 650}, H(30))[0]["id"]
    v.juger(n, False)
    v.basculer({"maintenance": 0})
    z = next(z for z in GET()["cas"] if z["id"] == n)
    assert z["niveaux"]["maintenance"] == 1, z
    regle = s.poser_variante("site", {"nom": "Règle", "config": {**{k: x for k, x in _M["variantes"].sans_branchements(v.c).items() if k != "sensibilite"}, "decision": "regle", "regle": {"toutes": [{"entree": "latence", "si": ">", "valeur": 400}]},
                                                                  "entrees": {k: {a: b for a, b in x.items() if a != "importance"} for k, x in _M["variantes"].sans_branchements(v.c)["entrees"].items()}}})
    Z = {z["id"]: z for z in GET()["cas"]}
    assert Z[fort]["obtenus"][regle] is True and Z[milieu]["obtenus"][regle] is False and Z[n]["obtenus"][regle] is True
    # adoptée, elle change de forme : les cas la suivent
    s.adopter("site", regle)
    v = s.veilles["site"]
    Z = GET()
    assert Z["configs"][0]["total"] == 4 and any(z["obtenus"]["service"] != z["attendu"] for z in Z["cas"])
    s.fermer()
print("cas rejoués : OK")

# ----- ce que l'IA en voit -----
s = _M["serveur"].Service()
s.poser({**copy.deepcopy(CFG)})
v = s.veilles["site"]
faux = v.donner({"latence": 700, "tickets": "SECRET lent"}, H(0))[1]["reveil"]
v.juger(faux, False)
e = CR.recette(v)["erreurs"]
assert e == [{"niveaux": {"latence": 1.0, "tickets": 1.0, "maintenance": 0.0}, "attendu": "laisser dormir"}], e
vu = []
avant, B.demander_des_variantes = B.demander_des_variantes, lambda faits, demande, n: vu.append(faits) or [{"nom": "Plus calme", "changements": {"sensibilite": 0.05, "entrees": {"latence": {"alerte": 5000}, "tickets": {"importance": 0.05}}}}]
r = s.demander_variantes("site")
B.demander_des_variantes = avant
assert vu[0]["cas"]["inutiles"] == 1 and vu[0]["cas"]["detail"][0]["obtenu"] == "réveiller" and r["cas"]["service"]["reussis"] == 0 and r["cas"][r["variantes"][0]]["reussis"] == 1, r
s.fermer()
# une habitude ne se relit pas dans les dernières données : son niveau du moment est repris, et sans lui on ne conclut pas
c = copy.deepcopy(CFG)
c["entrees"]["visites"] = {"type": "metrique", "mesure": "inhabituel", "importance": 0.8}
z = {"id": 1, "t": H(0), "attendu": True, "recu": [[-60, {"latence": 100.0, "visites": 9.0}]], "niveaux": {"visites": [1.0, 1]}}
fab = lambda c: V.Veille(c, essai=True)
assert K.essayer(c, [z], lambda k: [k], None, None, fab)[0]["niveaux"]["visites"] == 1
assert K.essayer(c, [{**z, "niveaux": {}}], lambda k: [k], None, None, fab)[0]["obtenu"] is None
assert K.compter([z], [{"obtenu": None}]) == {"reussis": 0, "total": 0, "rates": 0, "inutiles": 0}
print("cas et IA : OK")
