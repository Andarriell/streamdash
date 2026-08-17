# streamdash

Dashboard + bot Twitch pour suivre en direct la progression de tes jeux
**Steam** en stream (morts, boss, étapes de l'histoire, succès, timer) et
tenir une feuille de route de ton stream (carrière, jeux prévus, historique
des runs terminés) — sans taper de commandes à la main. Le streamer pilote
tout depuis le dashboard ; les commandes chat sont réparties clairement entre
ce que le broadcaster/les mods peuvent modifier et ce que les viewers peuvent
simplement consulter (voir [Commandes chat](#commandes-chat)).

Construit avec [twitchio](https://github.com/PythonistaGuild/TwitchIO) et
[Flask](https://flask.palletsprojects.com/).

## Fonctionnalités

- **Suivi de progression orienté Steam** : import direct de ta bibliothèque
  Steam pour générer une fiche par jeu avec ses succès pré-remplis (noms et
  descriptions traduits en français quand disponible, état de déverrouillage
  réel) — plus besoin de tout retaper à la main.
- **Feuille de route du stream** : carrière (stats globales), roadmap (jeux
  prévus) et legacy (historique des runs terminés), consultables par les
  viewers en chat et éditables depuis le dashboard.
- **Dashboard web** : panel pour piloter tout ça en direct pendant le stream
  (compteur de morts, objectifs, étapes de progression, succès Steam,
  carrière, roadmap, legacy), protégé par HTTP Basic Auth, avec
  auto-actualisation pour rester synchronisé avec les commandes tapées dans
  le chat.
- **Bot Twitch** : commandes chat réparties entre lecture seule (tous les
  viewers) et modification (broadcaster/mods uniquement) — détail ci-dessous.
- **Fiches de jeu génériques** : chaque jeu suivi est un fichier JSON dans
  `data/games/` avec un mapping nom-de-catégorie-Twitch → fichier. Le schéma
  est le même pour tous les jeux (compteurs, checklist de succès, liste
  d'étapes, sous-objectifs) — aucun code spécifique à écrire pour ajouter un
  nouveau jeu, importé de Steam ou non.

## Commandes chat

Séparation stricte entre ce que n'importe quel viewer peut consulter et ce
que seuls le broadcaster et les mods peuvent modifier.

**Viewers (lecture seule)**

| Commande | Effet |
|---|---|
| `!run` | Progression complète du jeu en cours |
| `!objectif` | Avancement des sous-objectifs |
| `!boss` | Boss en cours (jeux avec compteur de boss) |
| `!step` | Étape en cours (jeux avec progression par étapes) |
| `!succes` | Succès Steam du jeu en cours |
| `!progress` | Progression complète (compteurs multiples) |
| `!carriere` | Stats globales de carrière |
| `!legacy` | Historique des runs terminés |
| `!roadmap` | Jeux prévus |

**Broadcaster / mods uniquement**

| Commande | Effet |
|---|---|
| `!death` | Incrémente le compteur de morts |
| `!deathreset` | Remet le compteur de morts à zéro |
| `!norage` | Ajoute du temps au timer (viewers aussi) |
| `!timerreset` | Remet le timer à zéro |
| `!addboss` | Incrémente le compteur de boss |
| `!addsuccess` / `!addartefact` / `!addlife` / `!addwrath` | Compteurs de collectibles |
| `!finishrun <type> <sessions> <date_debut>` | Enregistre le run en cours dans le legacy |

## Installation

```bash
git clone <url-du-repo>
cd streambot
pip install -r requirements.txt
cp .env.example .env
```

Remplis `.env` :

- `TWITCH_TOKEN` / `TWITCH_CLIENT_ID` / `TWITCH_NICK` / `TWITCH_CHANNEL` —
  identifiants du bot (token OAuth généré avec le bon scope de chat, et le
  Client ID de l'application sous laquelle le token a été émis — Twitch
  exige que les deux correspondent exactement pour l'API Helix).
- `DASHBOARD_USERNAME` / `DASHBOARD_PASSWORD` — identifiants HTTP Basic Auth
  du dashboard (obligatoires pour le lancer, même en local).
- `STEAM_API_KEY` / `STEAM_ID` — optionnels, uniquement pour l'import Steam
  (clé sur [steamcommunity.com/dev/apikey](https://steamcommunity.com/dev/apikey),
  SteamID64 du compte).

## Lancement

```bash
python bot.py              # bot Twitch
python dashboard/app.py    # dashboard web, http://localhost:5000
```

Les deux tournent en parallèle et peuvent tous les deux lire/modifier les
mêmes fichiers de données (verrouillage par fichier pour éviter les
écrasements concurrents).

## Fiches de jeu

`data/games/*.json` et `data/game_mapping.json` ne sont **pas fournis** dans
ce dépôt (données de progression personnelles, gitignorées par design) —
seul `data/game_mapping.json` sert d'exemple de format. Pour ajouter un jeu :

- soit créer le fichier à la main dans `data/games/` en suivant le schéma
  utilisé par les modules existants (`death`, `timer`, `collectibles`,
  `steps`, `checklist`, `objectifs`) et l'ajouter au mapping ;
- soit l'importer depuis Steam directement depuis l'onglet dédié du
  dashboard.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest
```

## Licence

[MIT](LICENSE)
