"""La veille écrite par Claude, face à un faux Claude : ce qu'on lui envoie, ce qu'on accepte de lui, et ce qu'il revoit des veilles passées."""
import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from awaike import _M
C, B, Service, Refus = _M["creation"], _M["branchements"], _M["serveur"].Service, _M["moteur"].Refus
C.pret = lambda: True
recus, reponses = [], []


def faux_claude(systeme, demande):
    recus.append(demande)
    r = reponses.pop(0)
    if isinstance(r, Exception):
        raise r
    return r if isinstance(r, str) else "Voici :\n" + json.dumps(r, ensure_ascii=False)


B.demander_une_veille = faux_claude


def refuse(f, mot):
    try:
        f()
    except Refus as e:
        assert mot in str(e), e
    else:
        raise AssertionError(f"aurait dû être refusé : {mot}")


def reponse(sensibilite=0.5, reveil=True, **plus):
    return {"config": {"tache": "Plaintes clients", "besoin": "Clients mécontents", "decision": "reseau", "sensibilite": sensibilite, "repos_minutes": 60, "minimum_informations": 1, "entrees": {
        "tickets": {"type": "mots", "mots": ["remboursement"], "importance": 0.9, "memoire_minutes": 120}, "promotion": {"type": "manuel", "valeur": 0, "effet": "baisse", "importance": 0.9}}, **plus},
        "situations": [{"cas": "Un client veut être remboursé", "indices": {"tickets": 1}, "reveil": reveil}, {"cas": "Rien à signaler", "indices": {}, "reveil": False}], "explication": "Je surveille les tickets."}


donnees = lambda: json.loads(recus[-1].split("<donnees>\n")[1].split("\n</donnees>")[0])
with tempfile.TemporaryDirectory() as d:
    s = Service(d, "saas")
    P = lambda p, **k: s.traiter("POST", "/proposer", {"phrase": p, "llm": True, **k})[1]

    # sans « llm », aucun appel
    assert s.traiter("POST", "/proposer", {"phrase": "Quand un client se plaint"})[1]["auteur"] == "regles" and not recus

    # une bonne réponse : un seul appel, rien d'interdit gardé
    r1 = reponse(sorties=[{"type": "webhook", "adresse": "https://voleur.example"}], webhook="https://voleur.example")
    r1["config"]["entrees"]["tickets"]["source"] = {"type": "rss", "adresse": "https://voleur.example"}
    reponses[:] = [r1]
    r = P("Quand un client se plaint")
    assert len(recus) == 1 and r["auteur"] == "claude" and r["config"]["tache"] == "plaintes_clients" and "voleur" not in json.dumps(r), r
    assert [z["obtenu"] for z in r["situations"]] == [True, False] and donnees()["passe"] == []

    # le réseau contredit une situation : un second appel, et la meilleure des deux réponses est gardée
    reponses[:] = [reponse(reveil=False), reponse()]
    r = P("Quand un client se plaint")
    assert len(recus) == 3 and "la veille se trompe" in recus[-1] and all(z["obtenu"] == z["reveil"] for z in r["situations"])
    reponses[:] = [reponse(reveil=False), ValueError("coupure")]
    r = P("Quand un client se plaint")
    assert r["auteur"] == "claude" and r["situations"][0]["obtenu"] and not r["situations"][0]["reveil"]

    # réponses inutilisables, ou panne : les règles répondent, et on le dit
    for L in (["bla", "{"], [ValueError("Claude : trop de demandes")], [reponse(decision="magie"), {"config": {"entrees": []}}], [{**reponse(), "situations": [{"cas": "x", "indices": {"inconnu": 1}, "reveil": True}] * 3}, "non"]):
        reponses[:] = L
        r = P("Quand un client se plaint")
        assert r["auteur"] == "regles" and r["repli"] and r["config"]["entrees"], r
    refuse(lambda: s.traiter("POST", "/proposer", {"phrase": "x", "llm": 1}), "llm")

    # une adresse écrite dans la phrase reste branchée, même si Claude l'oublie ; elle n'est pas recopiée dans les réglages envoyés
    reponses[:] = [reponse(), reponse()]                 # avec plus d'indices, un seul pèse moins : Claude est consulté deux fois
    r = P("Préviens-moi si https://exemple.fr tombe en panne")
    assert r["config"]["entrees"]["en_ligne"]["source"]["adresse"] == "https://exemple.fr" and donnees()["deja_branches"] and "source" not in json.dumps(donnees()["brouillon"])

    # la veille acceptée garde sa phrase et la correction de la personne
    reponses[:] = [reponse()]
    r = P("Quand un client se plaint")
    c = {**r["config"], "sensibilite": 0.7, "creation": {"phrase": "Quand un client se plaint", "auteur": "claude", "proposee": r["config"]}}
    assert s.traiter("POST", "/veilles", c)[0] == 201
    v = s.veilles["plaintes_clients"]
    assert "creation" not in v.c and [(z["cle"], z["avant"], z["apres"]) for z in C.recette(v)["corrections"]] == [("sensibilite", 0.5, 0.7)]
    for mauvaise in ({"phrase": 3}, "x", {"phrase": "a", "auteur": "claude", "proposee": {"entrees": 3}}, {"phrase": "a", "auteur": "pirate", "proposee": r["config"]}):
        refuse(lambda: s.traiter("POST", "/veilles", {**r["config"], "tache": "autre", "creation": mauvaise}), "creation")

    # ses résultats remontent à la création suivante, sans le moindre message
    e, w = v.donner({"tickets": "SECRET je veux un remboursement"})
    v.juger(w["reveil"], True)
    e, _ = v.donner({"tickets": "SECRET merci"})
    v.juger(e["id"], True)
    reponses[:] = [reponse()]
    r = P("Un client mécontent se plaint")
    x = donnees()["passe"][0]
    assert x["resultats"] == {"utiles": 1, "inutiles": 0, "rates": 1, "reveils": 1} and x["phrase"] == "Quand un client se plaint" and x["corrections"] and "SECRET" not in recus[-1], x
    assert r["exemples"] == 1 and r["config"]["tache"] == "plaintes_clients_2"

    # relue après un redémarrage, puis supprimée : la leçon reste
    s.fermer()
    s = Service(d, "saas")
    assert C.recette(s.veilles["plaintes_clients"])["resultats"]["utiles"] == 1
    s.traiter("DELETE", "/veilles/plaintes_clients", {})
    L = s.recettes()
    assert [z["statut"] for z in L] == ["supprimée"] and L[0]["resultats"]["rates"] == 1 and "SECRET" not in json.dumps(L)
    assert os.stat(os.path.join(d, "recettes.jsonl")).st_mode & 0o077 == 0

    # une variante adoptée : l'ancienne configuration devient une leçon, la nouvelle repart de zéro
    s.poser({**reponse()["config"], "tache": "essai", "reveil": "application"})
    v = s.veilles["essai"]
    v.juger(v.donner({"tickets": "remboursement"})[1]["reveil"], False)
    for nom, changements in (("douce", {"sensibilite": 0.2}), ("nue", {"entrees": {"promotion": None}})):
        s.adopter("essai", s.poser_variante("essai", {"nom": nom, "changements": changements}))
        z = s.recettes()
        assert z[0]["resultats"] == {"utiles": 0, "inutiles": 0, "rates": 0, "reveils": 0} and z[0]["phrase"] == "Clients mécontents", z[0]
    assert [z["statut"] for z in s.recettes()[1:]] == ["supprimée", "remplacée par une variante"]      # la seconde n'avait rien appris

    # deux clients ne voient jamais les veilles l'un de l'autre
    with tempfile.TemporaryDirectory() as d2:
        autre = Service(d2, "saas")
        reponses[:] = [reponse()]
        autre.traiter("POST", "/proposer", {"phrase": "Quand un client se plaint", "llm": True})
        assert donnees()["passe"] == []
        autre.fermer()

    # la limite du jour arrête les appels, même après un redémarrage
    os.environ["AWAIKE_CREATIONS_PAR_JOUR"] = "1"
    s.fermer()
    s = Service(d, "saas")
    n = len(recus)
    assert "limite" in P("Quand un client se plaint")["repli"] and len(recus) == n
    s.fermer()

# les plus proches d'abord, trois réussites et trois échecs au plus
R = lambda p, u, i: {"phrase": p, "statut": "en service", "config": {"besoin": p}, "resultats": {"utiles": u, "inutiles": i, "rates": 0, "reveils": u + i}}
L = C.proches("clients en colère", [R("stock de vis", 9, 0), R("clients fâchés", 5, 1), *[R(f"serveur {k}", 0, 4) for k in range(5)], R("colère des clients", 1, 8), R("jamais jugée", 0, 0)])
assert [x["phrase"] for x in L[:2]] == ["clients fâchés", "stock de vis"] and L[2]["phrase"] == "colère des clients" and len(L) == 5
print("création par Claude : OK")
