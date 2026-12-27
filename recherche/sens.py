"""Mesurer la colère et l'urgence d'un même message, sans LLM : quelle formule ?
Messages écrits pour l'occasion. « mise au point » a servi à choisir, « jugement » seulement à noter.
    python recherche/sens.py            python recherche/sens.py --juge"""
import os, sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from awaike import _M

texte, sens = _M["texte"], _M["sens"]

# message, colère, urgence
MISE_AU_POINT = [
    ("La presse hydraulique est arrêtée, venez tout de suite !", 0, 1), ("C'est une honte, troisième panne ce mois-ci, je suis furieux", 1, 0),
    ("Le convoyeur fait un petit bruit, rien de pressé", 0, 0), ("Pouvez-vous commander de l'huile pour la presse hydraulique ?", 0, 0),
    ("Merci beaucoup, tout remarche parfaitement", 0, 0), ("Fuite importante sur le compresseur, danger, intervention immédiate", 0, 1),
    ("J'en ai marre, personne ne répond jamais à mes messages", 1, 0), ("Bonjour, à quelle heure est la réunion de demain ?", 0, 0),
    ("Toute la ligne 2 est à l'arrêt, on perd de l'argent chaque minute", 0, 1), ("Vous vous moquez de moi, je veux être remboursé maintenant", 1, 1),
    ("Je suis très déçu de votre service, c'est la dernière fois", 1, 0), ("Le badge ne fonctionne plus, je suis bloqué dehors sous la pluie", 0, 1),
    ("La maintenance annuelle est prévue en mars", 0, 0), ("Quand vous aurez un moment, regardez l'éclairage du parking", 0, 0),
    ("Il y a de la fumée qui sort de l'armoire électrique", 0, 1), ("Franchement, vous êtes des incapables", 1, 0),
    ("Je souhaite changer mon adresse de livraison", 0, 0), ("Aucune urgence, mais le voyant du four reste allumé", 0, 0),
    ("Je ne suis pas en colère, je voudrais juste comprendre la facture", 0, 0), ("Un collègue est blessé à la main, appelez les secours", 0, 1),
]
JUGEMENT = [
    ("Le serveur de paiement est tombé, plus aucun client ne peut payer", 0, 1), ("Votre livreur a jeté mon colis par-dessus le portail, c'est scandaleux", 1, 0),
    ("Est-ce que le magasin est ouvert dimanche ?", 0, 0), ("Super accueil, l'équipe est adorable", 0, 0),
    ("L'eau monte dans la cave, il faut quelqu'un dans l'heure", 0, 1), ("Ça fait trois semaines que vous me baladez, ça suffit maintenant", 1, 0),
    ("La cadence de la machine 4 a légèrement baissé cette semaine", 0, 0), ("Merci de planifier une visite le mois prochain", 0, 0),
    ("Le frein d'urgence du chariot ne répond plus, on a tout stoppé", 0, 1), ("Je ne remettrai plus jamais les pieds chez vous", 1, 0),
    ("Odeur de gaz dans l'atelier, on évacue", 0, 1), ("Le rapport du trimestre est en pièce jointe", 0, 0),
    ("Vous m'avez menti sur les délais et je suis hors de moi", 1, 0), ("Pas pressé du tout : la poignée du placard est à resserrer", 0, 0),
    ("Mon vol part dans deux heures et ma réservation a disparu", 0, 1), ("Quel mépris pour vos clients, je vais porter plainte", 1, 0),
    ("Petite question : comment changer la langue du logiciel ?", 0, 0), ("Le problème d'hier est réglé, vous pouvez fermer le ticket", 0, 0),
    ("Répondez-moi immédiatement, c'est inadmissible de laisser les gens sans chauffage", 1, 1), ("La température de la cuve grimpe et l'alarme sonne", 0, 1),
    ("Je trouve la nouvelle version plus jolie", 0, 0), ("On n'arrive pas à redémarrer la chaîne et le camion attend", 0, 1),
    ("Encore une erreur sur ma facture, vous le faites exprès ?", 1, 0), ("Bravo, dépannage rapide et efficace", 0, 0),
]

# messages mêlés ou longs : c'est là qu'une seule mesure par message ne suffit pas
MISE_AU_POINT += [
    ("La presse hydraulique est à l'arrêt, c'est inadmissible, venez tout de suite !", 1, 1), ("Bonjour, tout va bien de notre côté. Par contre le tableau électrique brûle, appelez les pompiers.", 0, 1),
    ("Bonjour, je vous écris au sujet de ma commande du 3 mars. Je l'ai passée en ligne, avec le code promo. Depuis, plus rien, et votre silence est une honte. Merci de regarder.", 1, 0),
    ("Bonjour, voici le compte rendu de la visite. Les machines tournent, l'équipe est au complet. Nous avons aussi parlé du planning d'été et des congés.", 0, 0),
    ("Je suis furieux : la production est bloquée depuis ce matin et personne ne vient !", 1, 1), ("Merci pour hier. La pompe tourne bien, nous commanderons un joint le mois prochain.", 0, 0),
]
JUGEMENT += [
    ("C'est scandaleux, la chaudière fuit, il y a de l'eau partout, envoyez quelqu'un maintenant !", 1, 1), ("Bonjour, j'espère que vous allez bien. Petit point sur le chantier : les peintures sont finies. Attention, le plancher du deuxième menace de s'effondrer, il faut évacuer.", 0, 1),
    ("Bonjour, suite à notre appel, je vous confirme mon adresse. Le colis est arrivé ouvert. Franchement, on se fiche de nous, je suis écœuré. Cordialement.", 1, 0),
    ("Bonjour, pouvez-vous m'envoyer le catalogue ? Nous préparons le budget de l'an prochain. Je reste disponible par téléphone. Bonne journée.", 0, 0),
    ("Vous êtes nuls, mon site est hors ligne et je perds des ventes chaque minute, réagissez !", 1, 1), ("Le technicien est passé, tout est rentré dans l'ordre. Je vous enverrai les photos la semaine prochaine.", 0, 0),
]


def auc(s, y):
    s, y = np.array(s), np.array(y) > 0
    return float(np.mean([(a > b) + (a == b) / 2 for a in s[y] for b in s[~y]]))


def justes(s, y):
    return float(np.mean((np.array(s) > 0.5) == (np.array(y) > 0)))


def cos(m, L):
    return max((float(texte._vec(m) @ texte._vec(q)) for q in L), default=-1.0)


def main():
    D = JUGEMENT if "--juge" in sys.argv else MISE_AU_POINT
    simples = {"colere": ["Le client est en colère"], "urgence": ["C'est urgent, il faut intervenir immédiatement"]}
    V = {
        "une phrase": lambda m, k: np.clip((cos(m, simples[k]) - .15) / .35, 0, 1),
        "plusieurs phrases": lambda m, k: np.clip((cos(m, sens.TOUTES_PRETES[k]["cherche"]) - .15) / .35, 0, 1),
    }
    for pente in (8,):
        V["phrases et contraires"] = lambda m, k, a=pente: 1 / (1 + np.exp(-a * (cos(m, sens.TOUTES_PRETES[k]["cherche"]) - cos(m, sens.TOUTES_PRETES[k]["contraire"]))))
    V["une phrase et phrases banales"] = lambda m, k: 1 / (1 + np.exp(-8 * (cos(m, simples[k]) - cos(m, texte.BANALES))))
    V["phrases, contraires et phrases banales"] = lambda m, k: 1 / (1 + np.exp(-8 * (cos(m, sens.TOUTES_PRETES[k]["cherche"]) - cos(m, sens.TOUTES_PRETES[k]["contraire"] + texte.BANALES))))
    V["retenue : la même, par morceaux, seuil +0.12"] = lambda m, k: texte.niveau(m, sens.TOUTES_PRETES[k]["cherche"], sens.TOUTES_PRETES[k]["contraire"])
    N = lambda k: (sens.TOUTES_PRETES[k]["cherche"], sens.TOUTES_PRETES[k]["contraire"])
    base = lambda m, k: (lambda P, C: max(cos(m, P), -1) - cos(m, C + texte.BANALES))(*N(k))
    for d in (0, .04, .08, .12):
        V[f"par morceaux de 3 mots ou plus, seuil +{d}"] = lambda m, k, d=d: 1 / (1 + np.exp(-8 * (max(base(z, k) for z in texte.morceaux(m)) - d)))
    V["moyenne du message et de son meilleur morceau"] = lambda m, k: 1 / (1 + np.exp(-8 * (base(m, k) + max(base(z, k) for z in texte.morceaux(m))) / 2))
    if "--fin" in sys.argv:
        V["second modèle, une phrase"] = lambda m, k: texte.fin(m, simples[k][0])
    print(f"{len(D)} messages\n\n| Formule | Colère : justes, classement | Urgence : justes, classement |\n|---|---|---|")
    for nom, f in V.items():
        r = []
        for j, k in ((1, "colere"), (2, "urgence")):
            s, y = [f(x[0], k) for x in D], [x[j] for x in D]
            r.append(f"{justes(s, y):.0%}, {auc(s, y):.2f}")
        print(f"| {nom} | {r[0]} | {r[1]} |")
    if "--detail" in sys.argv:
        for x in D:
            print(f"{x[0][:70]:72}", *(f"{k} {V['retenue : la même, par morceaux, seuil +0.12'](x[0], k):.2f}/{x[j]}" for j, k in ((1, 'colere'), (2, 'urgence'))))
    # corrections : on corrige quatre erreurs parmi la moitié des messages, on note sur l'autre moitié
    g, R = np.random.default_rng(0), {k: [] for k in ("sans correction", "ajoutées aux phrases types", "retenue : ce message et ses voisins")}
    for _ in range(20):
        o = g.permutation(len(D))
        A, B = [D[i] for i in o[::2]], [D[i] for i in o[1::2]]
        for j, k in ((1, "colere"), (2, "urgence")):
            P, C = (list(sens.TOUTES_PRETES[k][z]) for z in ("cherche", "contraire"))
            F = [x for x in A if (texte.niveau(x[0], P, C) > .5) != (x[j] > 0)][:4]
            P2, C2, E = P + [x[0] for x in F if x[j]], C + [x[0] for x in F if not x[j]], {x[0]: x[j] > 0 for x in F}
            y = [x[j] for x in B]
            for nom, f in zip(R, (lambda m: texte.niveau(m, P, C), lambda m: texte.niveau(m, P2, C2), lambda m: texte.corrige(texte.niveau(m, P, C), m, E))):
                R[nom].append(justes([f(x[0]) for x in B], y))
            assert all((texte.corrige(texte.niveau(x[0], P, C), x[0], E) > .5) == (x[j] > 0) for x in F)
    print("\nCorrections de la personne, notées sur d'autres messages : " + ", ".join(f"{k} {np.mean(v):.0%}" for k, v in R.items()))


if __name__ == "__main__":
    main()
