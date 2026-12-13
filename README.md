# BOT-RNFA — journal des prises de parole Mumble

> **Version 1.0.0** — **Auteur : FRS077 Romuald** — créé le 13/12/2026
> Projet du réseau **RNFA** — <https://rnfa.fr>
> Contact : fra485@orange.fr — GitHub : <https://github.com/FRS077>
>
> © 2026 FRS077 Romuald. Diffusé sous licence MIT (voir `LICENSE`) :
> réutilisation libre **à condition de conserver cette mention d'auteur**.

## 1. À quoi ça sert

BOT-RNFA est un **client Mumble automatique, sans micro**. Il se connecte au serveur
Mumble (celui de la passerelle SvxLink), écoute le salon et écrit dans un fichier :

- **qui arrive** et **qui part** ;
- **qui parle**, quand, et **pendant combien de temps** ;
- qui **change de salon**.

Exemple de log (`/var/log/mumble-server/mumble_talk.log`) :

```
2026-12-13 13:15:43 BOT     connecté à 127.0.0.1:64738
2026-12-13 13:15:43 ARRIVE  RNFA-GW              [RNFA Server]
2026-12-13 13:15:43 ARRIVE  N0CALL               [RNFA Server]
2026-12-13 13:16:02 PARLE   N0CALL               [RNFA Server]
2026-12-13 13:16:09 SILENCE N0CALL               [RNFA Server] durée 6.8 s
2026-12-13 13:16:12 PARLE   RNFA-GW              [RNFA Server]
2026-12-13 13:16:40 SILENCE RNFA-GW              [RNFA Server] durée 27.5 s
2026-12-13 13:20:11 PART    N0CALL
```

| Mot-clé   | Signification                                   |
|-----------|-------------------------------------------------|
| `BOT`     | État du bot (connexion, déconnexion)            |
| `ARRIVE`  | Un utilisateur se connecte (ou était déjà là)   |
| `PARLE`   | Début d'une prise de parole                     |
| `SILENCE` | Fin de la prise de parole, avec la durée        |
| `SALON`   | Un utilisateur change de salon                  |
| `PART`    | Un utilisateur se déconnecte                    |

Le fichier change chaque jour à minuit (`mumble_talk.log.2026-12-12`, …).
Les 30 derniers jours sont conservés. Le bot se reconnecte tout seul si Mumble
redémarre.

> Les indicatifs utilisés dans cette notice (`N0CALL`…) sont **fictifs**,
> donnés uniquement à titre d'exemple.

> **Important — la passerelle radio.** Tout ce qui vient de la radio passe par
> **RNFA-GW** : dans le log, on verra `PARLE RNFA-GW`, pas l'indicatif de l'OM
> qui émet. Seuls les utilisateurs connectés directement à Mumble apparaissent
> sous leur propre nom.

---

## 2. Contenu du zip

| Fichier                  | Rôle                                                |
|--------------------------|-----------------------------------------------------|
| `mumble_talk_logger.py`  | Le programme du bot                                 |
| `bot-rnfa.service`       | Le service systemd (démarrage automatique)          |
| `install.sh`             | Installation automatique (tout en une commande)     |
| `env.exemple`            | Modèle du fichier contenant le mot de passe         |
| `README.md`              | Cette notice                                        |
| `CHANGELOG.md`           | Historique des versions                             |
| `LICENSE`                | Licence et droits d'auteur                          |
| `.gitignore`             | Empêche d'envoyer mot de passe et clé sur GitHub    |

---

## 3. Installation rapide (automatique)

Sur le VPS (Debian 13), dans le dossier où le zip a été décompressé :

```bash
unzip Bot_Mumble_Rnfa.zip
cd Bot_Mumble_Rnfa
chmod +x install.sh
sudo ./install.sh
```

Le script installe les paquets, crée l'environnement Python, **génère le certificat**,
**demande le mot de passe Mumble**, installe et démarre le service `bot-rnfa`.
Il peut être relancé sans risque : il conserve le certificat et le mot de passe existants.

---

## 4. Installation manuelle (pas à pas)

Tout est installé dans `/opt/mumble_talk_logger`.

### 4.1 Paquets et script

```bash
sudo apt install python3-venv libopus0 openssl
sudo mkdir -p /opt/mumble_talk_logger
sudo cp mumble_talk_logger.py /opt/mumble_talk_logger/
sudo python3 -m venv /opt/mumble_talk_logger/venv
sudo /opt/mumble_talk_logger/venv/bin/pip install --no-deps pymumble
sudo /opt/mumble_talk_logger/venv/bin/pip install opuslib protobuf
sudo chmod -R o+rX /opt/mumble_talk_logger
```

Le message pip `pymumble requires protobuf==3.12.2` est **normal et sans
conséquence** : le script contourne cette incompatibilité (ainsi que la disparition
de `ssl.wrap_socket` dans Python 3.12+).

### 4.2 Le certificat

**Pourquoi ?** Le serveur Mumble RNFA exige un certificat pour chaque client
(sans lui : erreur `A certificate is required to connect to this server`).
Un certificat auto-signé suffit.

```bash
cd /opt/mumble_talk_logger
sudo openssl req -x509 -newkey rsa:2048 -nodes -days 3650 \
  -subj "/CN=BotMumble" -keyout botmumble.key -out botmumble.crt
sudo chown mumble-server:mumble-server botmumble.key botmumble.crt
sudo chmod 600 botmumble.key
```

- `botmumble.crt` = le certificat (public), `botmumble.key` = la clé privée.
- Valable 10 ans (`-days 3650`).
- **Garder ces deux fichiers** : pour Mumble, le certificat *est* l'identité du bot.
  Un nouveau certificat = un nouvel utilisateur (le nom peut alors être refusé si
  BOT-RNFA a été enregistré sur le serveur).

### 4.3 Le mot de passe

Le mot de passe du serveur (`serverpassword` dans `mumble-server.ini`) est rangé
dans un fichier lisible uniquement par le service :

```bash
echo 'MUMBLE_PASSWORD=le_mot_de_passe' | sudo tee /opt/mumble_talk_logger/env
sudo chown mumble-server:mumble-server /opt/mumble_talk_logger/env
sudo chmod 600 /opt/mumble_talk_logger/env
```

Mettre le mot de passe entre **apostrophes simples** `'…'` (surtout s'il contient
`*`, `$`, `!`…). Si ce fichier manque, le service refuse de démarrer
(`failed because of unavailable resources`).

### 4.4 Test manuel

```bash
sudo -u mumble-server env MUMBLE_PASSWORD='le_mot_de_passe' \
  /opt/mumble_talk_logger/venv/bin/python /opt/mumble_talk_logger/mumble_talk_logger.py \
  --host 127.0.0.1 --user BOT-RNFA \
  --certfile /opt/mumble_talk_logger/botmumble.crt \
  --keyfile /opt/mumble_talk_logger/botmumble.key \
  --log /var/log/mumble-server/mumble_talk.log
```

On doit voir `BOT connecté à 127.0.0.1:64738` puis la liste des présents.
`Ctrl+C` pour arrêter.

### 4.5 Le service (démarrage automatique)

```bash
sudo cp bot-rnfa.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable --now bot-rnfa
systemctl status bot-rnfa        # doit afficher : active (running)
```

---

## 5. Utilisation au quotidien

| Action                     | Commande                                              |
|----------------------------|-------------------------------------------------------|
| État du bot                | `systemctl status bot-rnfa`                           |
| Suivre le log en direct    | `tail -f /var/log/mumble-server/mumble_talk.log`      |
| Redémarrer                 | `sudo systemctl restart bot-rnfa`                     |
| Arrêter                    | `sudo systemctl stop bot-rnfa`                        |
| Désactiver au démarrage    | `sudo systemctl disable bot-rnfa`                     |
| Voir les erreurs           | `journalctl -u bot-rnfa -n 30`                        |
| Chercher un indicatif      | `grep N0CALL /var/log/mumble-server/mumble_talk.log*` |

Après toute modification du fichier `.service` :
`sudo systemctl daemon-reload && sudo systemctl restart bot-rnfa`

---

## 6. Options du bot

Elles se mettent sur la ligne `ExecStart` du service.

| Option            | Défaut              | Rôle                                                        |
|-------------------|---------------------|-------------------------------------------------------------|
| `--host`          | `127.0.0.1`         | Adresse du serveur Mumble                                   |
| `--port`          | `64738`             | Port du serveur Mumble                                      |
| `--user`          | `BOT-RNFA`          | Nom du bot dans Mumble (sans espace ni accent)              |
| `--password`      | (vide)              | Mot de passe — préférer le fichier `env`                    |
| `--channel`       | (salon racine)      | Salon à écouter, ex. `--channel "RNFA Server"`              |
| `--certfile`      | —                   | Certificat du bot                                           |
| `--keyfile`       | —                   | Clé privée du bot                                           |
| `--log`           | `mumble_talk.log`   | Fichier de log                                              |
| `--silence`       | `0.6`               | Secondes sans son avant de noter `SILENCE`                  |

Si les prises de parole sont trop découpées, augmenter `--silence` à `1.0` ou `1.5`.

---

## 7. À savoir

- **Le bot n'entend que son salon** (et les salons liés). C'est une règle de Mumble.
  Actuellement il est dans le salon racine **[RNFA Server]**, avec RNFA-GW.
- **Il apparaît dans la liste des utilisateurs** et sur le dashboard
  `mumble_users.php` sous le nom BOT-RNFA. Il est muet et ne parle jamais.
- **logrotate** : vérifier `cat /etc/logrotate.d/mumble-server`. S'il vise
  `/var/log/mumble-server/*.log`, remplacer par `mumble-server.log` pour ne pas
  interférer avec la rotation faite par le bot.
- Le **timeout** de `mumble-server.ini` (30 s par défaut) n'a rien à voir avec la
  durée de parole : c'est le délai sans « ping » avant qu'un client planté soit retiré.
- **Anti-bavard** : Mumble n'en a pas. SvxReflector en a un dans
  `/etc/svxlink/svxreflector.conf`, section `[GLOBAL]` :
  `SQL_TIMEOUT=180` (durée max en s) et `SQL_TIMEOUT_BLOCKTIME=60` (blocage en s).
  Attention : le réflecteur voit RNFA-GW comme **une seule station**.

---

## 8. Dépannage

| Message / symptôme                                            | Cause et solution                                                       |
|---------------------------------------------------------------|-------------------------------------------------------------------------|
| `A certificate is required to connect to this server`         | Certificat absent : voir §4.2 et ajouter `--certfile` / `--keyfile`     |
| `failed because of unavailable resources`                     | Fichier `/opt/mumble_talk_logger/env` manquant : voir §4.3              |
| `Wrong certificate or password` / connexion rejetée           | Mot de passe incorrect dans `env`, ou nom déjà enregistré par un autre  |
| `Permission denied` sur le log                                | `sudo chown mumble-server:mumble-server /var/log/mumble-server`         |
| `pymumble requires protobuf==3.12.2` à l'installation         | Normal, à ignorer                                                       |
| `cp: … are the same file`                                     | Le script était déjà dans le bon dossier, à ignorer                     |
| Le bot est connecté mais aucun `PARLE`                        | Le bot n'est pas dans le même salon que ceux qui parlent (`--channel`)  |
| BOT-RNFA n'apparaît pas dans Mumble                           | `journalctl -u bot-rnfa -n 30` pour voir l'erreur                       |

---

## 9. Publication sur GitHub

Le fichier `.gitignore` empêche d'envoyer sur GitHub les fichiers **secrets** :
`env` (mot de passe), `*.key` (clé privée du bot), `*.crt` et le dossier `venv/`.
Ne jamais publier ces fichiers. Chaque utilisateur crée les siens avec `install.sh`.

---

## 10. Version

Connaître la version installée :
```bash
/opt/mumble_talk_logger/venv/bin/python /opt/mumble_talk_logger/mumble_talk_logger.py --version
```
La version est aussi écrite dans le log à chaque démarrage du bot.
L'historique des changements est dans `CHANGELOG.md`.

---

## Auteur

**FRS077 Romuald** — réseau RNFA — <https://rnfa.fr>
Contact : fra485@orange.fr — <https://github.com/FRS077>

© 2026 FRS077 Romuald — Licence MIT.
