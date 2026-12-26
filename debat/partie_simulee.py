"""python debat/partie_simulee.py [graine] : un débat entre faux joueurs, sans LLM ni réseau.
python debat/partie_simulee.py mesurer : les réveils inutiles baissent-ils quand le réseau apprend ?"""
import os, sys, time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import moteur

JOUEURS = [("Léa", 0.75), ("Marc", 0.5), ("Inès", 0.5), ("Paul", 0.25), ("Zoé", 0.6), ("Hugo", 0.4), ("Nora", 0.5), ("Karim", 0.35)]
PHRASES = {"accuse": "{}, je te trouve louche depuis hier.", "question": "{}, tu as fait quoi cette nuit ?", "defend": "Moi je fais confiance à {}.", "mentionne": "On n'a pas beaucoup entendu {}."}


def parler(d, g, noms):
    """Faux LLM : passe si on l'a seulement cité, sinon réagit à quelqu'un. (Le vrai LLM fera mieux, et décidera lui-même de passer.)"""
    X = d["_X"]
    if max(X["accuse"], X["votes"], X["sujet"], X["information"], X["silence"]) < 0.5 and X["interpelle"] < 0.7:
        return None
    ton = g.choice(["accuse", "question", "defend", "mentionne"], p=[0.25, 0.25, 0.15, 0.35])
    cible = str(g.choice([n for n in noms if n != d["joueur"]]))
    return {"texte": PHRASES[ton].format(cible), "vise": {cible: str(ton)}}


def debat(cerveau, graine, montrer=False):
    g = np.random.default_rng(graine)
    noms = [n for n, _ in JOUEURS]
    p = moteur.Partie(cerveau, [{"nom": n, "sensibilite": s} for n, s in JOUEURS], {"max_paroles": 30}, graine=graine)
    t = 0.0
    for _ in range(4):
        a, b = g.choice(noms, 2, replace=False)
        p.evenement({"type": "interet", "joueur": str(a), "pour": str(b), "force": 0.9, "quand": t})
    d = p.evenement({"type": "phase", "phase": "debat", "duree": 300, "quand": t})
    parles, passes = [], 0
    while d["decision"] in ("parler", "attendre"):
        if d["decision"] == "attendre":
            t += d["relancer_dans"]
            d = p.evenement({"type": "tic", "quand": t})
            continue
        t += 4
        m = parler({**d, "_X": dict(zip(moteur.NOMS, p.decisions[d["id"]][0]))}, g, noms)
        if montrer:
            print(f"{t:4.0f} s  {d['joueur']:6s} ({d['envie']:.0%}, {' ; '.join(d['raisons'])})\n        " + (m["texte"] if m else "— passe —"))
        if m:
            parles.append(d["joueur"])
            d = p.evenement({"type": "message", "auteur": d["joueur"], "quand": t, **m})
        else:
            passes += 1
            d = p.evenement({"type": "passe", "joueur": d["joueur"], "quand": t})
    return parles, passes, d["raison"], t


def demo(service, vitesse=1.0, parties=None):
    """Des parties fictives en boucle dans le service, pour voir le tableau de bord vivre. « vitesse » : accélération du temps."""
    g, faites = np.random.default_rng(), 0
    while parties is None or faites < parties:
        faites += 1
        vivants = [n for n, _ in JOUEURS]
        id = service.traiter("POST", "/parties", {"joueurs": [{"nom": n, "sensibilite": s} for n, s in JOUEURS], "reglages": {"max_paroles": 16, "silence_secondes": max(0.1, 8 / vitesse), "cloture_secondes": max(0.2, 16 / vitesse)}})[1]["partie"]
        envoyer = lambda **e: service.traiter("POST", f"/parties/{id}/evenements", e)[1]
        loups = [str(x) for x in g.choice(vivants, 2, replace=False)]
        for _ in range(3):
            envoyer(type="phase", phase="autre")
            victime = str(g.choice([n for n in vivants if n not in loups]))
            if loups[0] in vivants:
                envoyer(type="message", auteur=loups[0], texte=f"On élimine {victime} cette nuit.", visible_par=loups)
            time.sleep(2 / vitesse)
            envoyer(type="elimination", joueur=victime)
            vivants.remove(victime)
            for a in vivants[:3]:
                envoyer(type="interet", joueur=a, pour=str(g.choice([n for n in vivants if n != a])), force=0.8)
            d = envoyer(type="phase", phase="debat", duree=max(1, 90 / vitesse))
            while d["decision"] in ("parler", "attendre"):
                if d["decision"] == "attendre":
                    time.sleep(d["relancer_dans"] / vitesse)
                    d = envoyer(type="tic")
                    continue
                time.sleep(2.5 / vitesse)
                with service.verrou:
                    X = dict(zip(moteur.NOMS, service.parties[id].decisions[d["id"]][0]))
                m = parler({**d, "_X": X}, g, vivants)
                if m and g.random() < 0.3 and d["joueur"] in vivants:
                    envoyer(type="vote", auteur=d["joueur"], cible=next(iter(m["vise"])))
                d = envoyer(type="message", auteur=d["joueur"], **m) if m else envoyer(type="passe", joueur=d["joueur"])
        service.traiter("DELETE", f"/parties/{id}", {})


if __name__ == "__main__":
    if sys.argv[1:] == ["mesurer"]:
        c = moteur.Cerveau()
        for nom in ("avant", "après"):
            R = [debat(c, 1000 + i) for i in range(30)]          # mêmes débats de contrôle, jamais vus à l'entraînement
            a, b = sum(len(r[0]) for r in R), sum(r[1] for r in R)
            print(f"{nom} : {a} prises de parole, {b} réveils inutiles ({b / (a + b):.0%} des appels), {a / 30:.0f} messages par débat")
            if nom == "avant":
                c.retours.clear()
                for i in range(15):
                    debat(c, i)
                print("entraînement :", c.apprendre())
    else:
        parles, passes, fin, t = debat(moteur.Cerveau(), int((sys.argv[1:] or [0])[0]), True)
        n = len(parles) + passes
        print(f"\nFin à {t:.0f} s : {fin}. {len(parles)} prises de parole, {passes} « passe ».")
        print("Paroles :", ", ".join(f"{x} {parles.count(x)}" for x, _ in JOUEURS))
        print(f"Appels au LLM : {n}. En demandant à chacun des {len(JOUEURS)} joueurs après chaque message : {len(parles) * len(JOUEURS)}.")
