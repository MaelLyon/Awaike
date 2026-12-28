# Consignes pour Claude

- Répondre en français.
- Travailler uniquement sur `main` : ni branche, ni pull request. Faire `git pull` avant de pousser.
- Chaque push sur `main` lance les tests puis se déploie tout seul (`.github/workflows/deployer.yml`, `deploiement/tirer.sh`). Lancer les tests du README avant de pousser, et suivre le workflow jusqu'au bout.
- Ne pas pousser sur la branche `deploy` : c'est le workflow qui le fait. Pas de déploiement par SSH.
- Le VPS est limité en processeur et diffuse AI Arena : rien de lourd là-bas.
