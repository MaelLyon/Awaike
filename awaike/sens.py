"""Mesures de sens prêtes à l'emploi : des phrases types, et leur contraire. La personne peut les corriger avec de vrais messages."""

TOUTES_PRETES = {
    "colere": {"nom": "Colère", "cherche": [
        "Je suis furieux, c'est inadmissible", "C'est une honte, vous vous moquez de moi", "J'en ai marre, ça suffit", "Je suis très déçu et mécontent", "Vous êtes des incapables", "C'est scandaleux, je vais porter plainte"],
        "contraire": [
        "Merci beaucoup, je suis très content", "Bonjour, pouvez-vous me renseigner ?", "Voici les informations demandées", "La machine est en panne", "Il y a une fuite, c'est dangereux", "Rien de grave, tout va bien", "Je ne suis pas fâché, je voudrais comprendre"]},
    "urgence": {"nom": "Urgence", "cherche": [
        "C'est urgent, il faut intervenir immédiatement", "Tout est arrêté, on ne peut plus travailler", "Danger, il y a un risque pour les personnes", "Venez tout de suite, chaque minute compte", "Le système est tombé, plus rien ne fonctionne", "Je suis bloqué, j'ai besoin d'aide maintenant"],
        "contraire": [
        "Rien de pressé, quand vous aurez le temps", "Ce sera pour le mois prochain", "Bonjour, j'ai une question", "Merci, le problème est réglé", "Voici le rapport en pièce jointe", "Petit défaut sans gravité", "Je suis mécontent de votre service"]},
    "satisfaction": {"nom": "Satisfaction", "cherche": [
        "Merci beaucoup, je suis très content", "Excellent service, bravo à l'équipe", "Tout fonctionne parfaitement, merci", "Je vous recommande vivement"],
        "contraire": [
        "Je suis furieux, c'est inadmissible", "Ça ne marche toujours pas", "Bonjour, j'ai une question", "Voici les informations demandées", "Il y a un problème"]},
    "depart": {"nom": "Envie de partir", "cherche": [
        "Je veux résilier mon abonnement", "Je vais aller chez un concurrent", "Fermez mon compte", "C'est la dernière fois que j'achète chez vous"],
        "contraire": [
        "Je souhaite renouveler mon abonnement", "Bonjour, j'ai une question sur mon compte", "Merci, je suis satisfait", "Où est ma commande ?", "Il y a un problème technique"]},
}
