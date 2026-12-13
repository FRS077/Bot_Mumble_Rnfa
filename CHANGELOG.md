# Historique des versions — BOT-Mumble-RNFA

Auteur : FRS077 Romuald — https://rnfa.fr — fra485@orange.fr

Numérotation : `MAJEURE.MINEURE.CORRECTIF`
- **CORRECTIF** (1.0.1) : correction d'un bug
- **MINEURE** (1.1.0) : nouvelle fonction, compatible avec l'existant
- **MAJEURE** (2.0.0) : changement important (options ou format du log modifiés)

## [1.0.0] — 13/12/2026
Première version.
- Connexion au serveur Mumble avec certificat client et mot de passe
- Journal des arrivées, départs, changements de salon et prises de parole (avec durée)
- Rotation quotidienne du log, 30 jours conservés
- Reconnexion automatique
- Compatibilité Python 3.12+ / Debian 13
- Service systemd `bot-rnfa` et installation automatique `install.sh`
