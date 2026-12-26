"""Corpus fictif. Chaque signal : description et 2 exemples (visibles dans la configuration),
puis des phrases d'événements (jamais montrées à la configuration)."""
def _lire(t):
    d={}
    for bloc in t.strip().split("\n\n"):
        l=[x.strip() for x in bloc.split("\n")]
        d[l[0]]={"description":l[1],"exemples":l[2].split(" | "),"phrases":l[3].split(" | ")}
        if len(l)>4: d[l[0]]["benins"]=l[4].split(" | ")
    return d

ENTRAINEMENT=_lire("""
facture_impayee
Une facture reste impayée malgré les relances
La facture n'est toujours pas réglée | Aucun paiement reçu après relance
Toujours pas de virement pour la facture de mars | On attend le règlement depuis soixante jours | Troisième relance envoyée, aucun paiement | Le solde dû n'a pas été versé | Leur comptable ne répond plus au sujet du paiement | Il manque encore l'argent de la dernière facture | L'échéance de paiement est dépassée
La facture a bien été réglée ce matin | Paiement reçu, merci

panne_informatique
Un serveur ou un système informatique est en panne
Le serveur ne répond plus | Le réseau est coupé
Impossible de se connecter au serveur depuis ce matin | Le site est tombé cette nuit | Plus d'accès internet au bureau | La base de données est inaccessible | Tous les ordinateurs sont bloqués | Le service est hors ligne | La messagerie ne fonctionne plus
Le serveur est de nouveau en ligne | Mise à jour informatique terminée sans souci

bug_logiciel
Un bug ou une erreur dans le logiciel est signalé
L'application affiche une erreur | Le logiciel plante à l'ouverture
Le bouton de validation ne marche pas | L'écran reste blanc après la mise à jour | Les calculs du module sont faux | L'application se ferme toute seule | Un message d'erreur apparaît à chaque clic | Le formulaire perd les données saisies | La nouvelle version contient un défaut d'affichage
Le bug est corrigé dans la nouvelle version

demande_conges
Un salarié demande des congés
Je souhaite poser des vacances | Demande de congés pour août
Puis-je prendre ma semaine en juillet | Je pose trois jours la semaine prochaine | Je voudrais des vacances à Noël | Merci de valider mes congés | Je serai en repos vendredi si vous êtes d'accord | Je demande deux semaines cet été | Est-ce possible de prendre mon lundi

recrutement
Un recrutement est en cours ou un candidat est reçu
Entretien avec un candidat | Nous cherchons un nouveau développeur
Le candidat passe un entretien demain | On a reçu dix CV pour le poste | L'offre d'emploi est publiée | La candidate a accepté le poste | Il faut recruter un commercial | Deuxième entretien prévu avec la candidate | Nous embauchons un comptable

accident_travail
Un accident ou une blessure au travail
Un collègue s'est blessé | Accident dans l'atelier
Il est tombé de l'échelle ce matin | Les pompiers sont venus à l'entrepôt | Elle s'est coupé la main sur la machine | Un ouvrier a été transporté à l'hôpital | Chute dans l'escalier du dépôt | Brûlure légère en cuisine | Le magasinier s'est fait mal au dos

controle_fiscal
L'administration annonce un contrôle ou un audit
Contrôle fiscal annoncé | Un audit des comptes est prévu
L'inspecteur des impôts passera lundi | L'administration demande nos déclarations | Les auditeurs veulent voir les comptes | Nous avons reçu un avis de vérification | L'URSSAF va examiner nos cotisations | Le fisc réclame des justificatifs | L'audit annuel commence bientôt
L'audit est terminé, aucune remarque

demande_remboursement
Un client demande un remboursement
Je veux être remboursé | Demande de remboursement
Merci de me rendre mon argent | Je réclame le remboursement intégral | Quand vais-je récupérer la somme versée | Annulez la commande et remboursez moi | J'attends mon avoir depuis un mois | Pouvez-vous rembourser les frais | Je demande la restitution de l'acompte
Le remboursement a bien été effectué

produit_defectueux
Un produit livré est cassé ou défectueux
L'article est arrivé cassé | Le produit ne fonctionne pas
La machine reçue est tombée en panne tout de suite | Une pièce est fendue | L'appareil fait un bruit anormal | Deux articles sont abîmés dans le carton | La batterie ne tient pas la charge | Le tissu s'est déchiré au premier usage | La vis était tordue à la réception
Le nouvel appareil fonctionne parfaitement

concurrence
Un concurrent est mentionné ou approche nos clients
Un concurrent propose la même offre | Ils comparent avec un concurrent
Notre rival vient de baisser ses prix | Un autre prestataire les a contactés | La concurrence lance un produit similaire | Ils ont reçu une proposition d'une société rivale | Le leader du marché attaque notre secteur | Une entreprise concurrente ouvre à côté | Ils hésitent avec un autre fabricant

presse_negative
Un article ou des avis négatifs dans les médias
Article critique dans la presse | Mauvais avis publiés en ligne
Le journal parle de nous en mal | Polémique sur les réseaux sociaux | Un reportage dénonce nos pratiques | Un avis très négatif a été publié | Une vidéo se moque de la marque | Les commentaires sur internet sont mauvais | Une radio évoque le scandale
Bel article élogieux dans le journal

budget_depasse
Un projet dépasse son budget
Le budget du projet est dépassé | Les coûts explosent
On a déjà dépensé plus que prévu | Les frais du chantier augmentent trop | Il manque vingt mille euros pour finir | La dépense dépasse l'enveloppe | Le devis initial est largement franchi | Le coût final sera le double | Il ne reste plus rien dans l'enveloppe
Le projet reste dans le budget prévu

conflit_interne
Une dispute ou une tension entre collègues
Conflit entre deux collègues | Tension dans l'équipe
Ils se sont disputés en réunion | Elle refuse de travailler avec lui | Le ton est monté entre les deux services | Ils ne se parlent plus | Une altercation a eu lieu au bureau | Il accuse sa collègue de mentir | L'ambiance entre eux est exécrable
Ils se sont réconciliés

nouvelle_loi
Une nouvelle loi ou réglementation nous concerne
Nouvelle réglementation à appliquer | La loi change
Le décret entre en vigueur en janvier | Il faut se mettre en conformité avec la norme | Le parlement a voté un texte sur notre secteur | La directive européenne impose un étiquetage | Les règles juridiques évoluent | Une obligation légale supplémentaire arrive | La norme de sécurité a été modifiée

erreur_commande
Une commande contient une erreur
Mauvais article dans la commande | Erreur de quantité
J'ai reçu dix boîtes au lieu de cent | Ce n'est pas la bonne couleur | La référence envoyée est fausse | Il y a une erreur sur le bon de commande | On m'a envoyé le colis d'un autre client | Le modèle ne correspond pas | La taille est incorrecte

vehicule_panne
Un véhicule de l'entreprise est en panne
Le camion est en panne | La voiture est au garage
La camionnette ne démarre plus | Pneu crevé sur la route | Le moteur du camion chauffe | La voiture de service est chez le garagiste | Le chauffeur est bloqué avec la fourgonnette | Les freins du véhicule sont usés | Il faut remorquer le camion

locaux
Un problème dans les locaux ou le bâtiment
Le chauffage est cassé | Fuite d'eau dans les bureaux
Il fait froid dans les bureaux | L'ascenseur est bloqué | De l'eau coule du plafond | Les toilettes sont bouchées | La lumière du couloir ne marche plus | La porte du parking ne ferme pas | La climatisation fait un bruit terrible

formation
Une formation est demandée ou organisée
Formation prévue pour l'équipe | Je voudrais suivre un cours
Un stage de sécurité est organisé jeudi | Elle veut apprendre l'anglais | Session de formation pour les nouveaux | Le formateur vient mardi | Je m'inscris au cours de comptabilité | L'atelier pédagogique dure deux jours | Un tutoriel est disponible pour les débutants

renouvellement_contrat
Un contrat arrive à échéance
Le contrat se termine bientôt | Il faut renouveler le contrat
Le bail expire en juin | L'accord prend fin le mois prochain | La convention doit être signée à nouveau | L'abonnement arrive à son terme | On doit renégocier le contrat avant décembre | La signature du nouvel accord est attendue | La licence expire dans dix jours

changement_contact
Notre interlocuteur change
Nouveau responsable chez le client | Mon remplaçant prend le relais
Je quitte mes fonctions, voici mon successeur | Le directeur a été remplacé | Votre nouvel interlocuteur sera Paul | La responsable des achats a changé | Un nouveau président a été nommé | Désormais, écrivez à ma collègue | Notre ancien contact est parti à la retraite

salon
Un salon ou un événement professionnel
Le salon professionnel approche | Conférence la semaine prochaine
Notre stand à la foire est réservé | Le congrès a lieu à Lyon | Inscription à la conférence confirmée | Une soirée de gala est prévue | L'exposition ouvre samedi | On est invités au festival du design | Le séminaire se tient à Nice

voyage
Un déplacement professionnel
Billets de train réservés | Voyage à Londres
Mon avion décolle à huit heures | L'hôtel à Berlin est réservé | Je prends le train pour Marseille | Le vol a été annulé | Je pars en mission en Espagne | Il faut un visa pour le Japon | Le taxi vient à six heures

document_manquant
Un document obligatoire manque au dossier
Il manque un document | Le dossier est incomplet
Je n'ai pas reçu l'attestation | Le certificat n'est pas joint | Merci d'envoyer la pièce justificative | Le formulaire signé est absent | Il me faut une copie du passeport | L'annexe est introuvable | Le rapport n'est pas dans le dossier
Le dossier est complet

maladie
Un salarié est malade
Je suis malade aujourd'hui | Arrêt maladie
J'ai de la fièvre, je reste au lit | Le médecin m'a arrêté une semaine | Elle a la grippe | Je vais chez le docteur cet après-midi | Il est hospitalisé | Je suis souffrant ce matin | Mal à la gorge, je ne viendrai pas
Je suis guéri, je reviens demain

demande_technique
Une question technique sur l'utilisation du produit
Comment utiliser cette fonction | Question sur le réglage
Où se trouve le menu des paramètres | Comment changer la langue | Peut-on exporter le tableau | Quelle est la procédure d'installation | Je ne comprends pas la notice | Comment régler la température | Existe-t-il un mode silencieux

innovation
Une idée de nouveau produit est proposée
Idée de nouveau produit | On pourrait lancer une gamme
J'ai imaginé un modèle pliable | Le prototype est prêt | Et si on créait une version pour enfants | Le laboratoire propose une nouvelle recette | Voici un croquis du futur objet | On teste un matériau inédit | Un brevet pourrait être déposé
""")

INEDITS=_lire("""
mecontentement
Un client exprime son mécontentement
Je suis très déçu | Votre service est inacceptable
Franchement, on attendait mieux de votre part | C'est la dernière fois que je vous fais confiance | Nous ne sommes pas satisfaits du tout | Je trouve cette situation lamentable | Votre silence commence à nous agacer | Nous regrettons d'avoir signé avec vous | Je suis en colère et j'exige des explications
Nous sommes très satisfaits de votre service | Je ne suis pas déçu du tout, bravo

retard_livraison
Une livraison est en retard
La livraison a du retard | Le colis n'est pas arrivé
Le transporteur annonce trois jours de plus | Toujours rien reçu, le camion devait passer lundi | L'expédition est repoussée à la semaine prochaine | On ne pourra pas livrer à temps | Le chargement est bloqué à la douane | Les palettes arriveront plus tard que prévu | Délai de livraison non respecté
La livraison est arrivée en avance | Plus aucun retard sur les colis

surcharge
Une personne ou une équipe a trop de travail
Je suis débordé | L'équipe a trop de travail
Je n'arrive plus à suivre le rythme | On finit à vingt-deux heures tous les soirs | Je ne peux pas prendre un dossier de plus | On est trois pour faire le travail de six | Encore un week-end passé à travailler | Je suis épuisée, les tâches s'accumulent | Impossible de tout finir cette semaine
La charge de travail est redevenue normale

envie_depart
Un salarié envisage de quitter l'entreprise
Je pense à démissionner | Il cherche un autre emploi
Je ne me vois plus ici dans un an | Elle a mis à jour son CV | On m'a proposé un poste ailleurs | Je réfléchis à partir | Quel est mon préavis exactement | Il a posé des questions sur la rupture conventionnelle | J'ai besoin de changer d'air professionnellement
Je suis heureux de rester dans l'équipe

acces_suspect
Une connexion ou un accès suspect
Connexion inhabituelle à un compte | Accès non autorisé
Quelqu'un s'est identifié avec mon compte cette nuit | Tentative de connexion depuis l'étranger | Mon mot de passe a été changé sans moi | Un utilisateur inconnu a ouvert les fichiers | Plusieurs essais de code refusés à trois heures du matin | Session ouverte depuis un pays inconnu | Des droits administrateur ont été ajoutés sans demande
Vérification faite, la connexion était bien la mienne

hameconnage
Un message frauduleux ou une tentative d'arnaque
Mail frauduleux reçu | Tentative d'arnaque
J'ai cliqué sur un lien bizarre | Un faux message de la banque circule | On me demande mes identifiants par courriel | Le patron m'aurait écrit pour acheter des cartes cadeaux | Cette pièce jointe semble piégée | Un inconnu se fait passer pour le support | Quelqu'un imite notre adresse pour réclamer un virement
Fausse alerte, le message venait bien de la banque

projet_expansion
Un client veut s'agrandir ou lancer un grand projet
Le client ouvre de nouveaux sites | Ils lancent un grand projet
Nous allons ouvrir deux boutiques au printemps | Notre effectif va doubler cette année | On démarre un chantier important en septembre | Nous nous installons aussi en Belgique | La direction a validé un gros investissement | On rachète une société voisine | Le nouveau site sera trois fois plus grand
Nous abandonnons le projet d'agrandissement

demande_tarif
Un client demande un devis ou un prix
Pouvez-vous m'envoyer un devis | Quels sont vos tarifs
Combien coûterait la version complète | Quel serait le prix pour deux cents unités | Avez-vous une remise pour les grosses quantités | Je voudrais une proposition chiffrée | Merci de nous faire une offre | Votre catalogue indique-t-il les montants | Une estimation serait utile avant jeudi

fournisseur_defaillant
Un fournisseur a des difficultés
Le fournisseur est en difficulté | Le fournisseur ne répond plus
Leur usine est fermée pour un mois | Notre sous-traitant est en redressement judiciaire | Le grossiste a annulé notre bon | Grève chez le fabricant | Le producteur ne garantit plus rien | L'atelier partenaire a brûlé | Notre fournisseur habituel arrête son activité
Le fournisseur a repris une production normale

rupture_matiere
Une matière ou une pièce devient introuvable
Pénurie de matière première | Pièce en rupture de stock
On ne trouve plus d'acier nulle part | Plus un seul carton disponible | Les composants sont introuvables avant l'été | Le bois manque chez tout le monde | Il ne reste que deux bobines | Cette référence n'est plus fabriquée | On va manquer de vis dès mardi
Le stock de pièces est de nouveau plein
""")

NEUTRES="""Bonjour, bonne journée à tous | La réunion est déplacée à quinze heures | Merci pour votre retour | Voici le compte rendu | On déjeune ensemble demain | Le café est prêt | Je vous rappelle cet après-midi | Peux-tu relire ma présentation | Bon anniversaire Julie | La photo de groupe est en ligne | Je confirme notre rendez-vous de mardi | Les chiffres sont dans le tableau | Merci de fermer la porte en partant | Bien reçu, je regarde | Le gâteau est dans la cuisine | Qui a pris mon parapluie | Parfait, on fait comme ça | Je mets à jour le calendrier | Bonne année à toute l'équipe | On se voit à midi | Voici la liste des participants | J'ai ajouté mes commentaires | Le match commence à vingt heures | Je suis en ligne si besoin | Bienvenue à notre stagiaire | Le parking sera repeint dimanche | Merci à tous pour ce beau trimestre | Pense à ranger la salle | La newsletter part demain | Tout est en ordre de notre côté | Je t'envoie le lien | Le nouveau logo est superbe | Quelqu'un a une agrafeuse | Rappel : photo officielle lundi | C'est noté, merci | On garde la même organisation""".split(" | ")

# métrique -> libellé
METRIQUES={"commandes":"Commandes","absences":"Absences","connexions":"Connexions refusées","visites":"Visites du site",
 "stock":"Niveau de stock","chiffre":"Chiffre d'affaires","tickets":"Tickets ouverts","retours":"Retours produits","energie":"Consommation d'énergie","delai":"Délai de réponse"}
