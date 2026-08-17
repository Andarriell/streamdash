"""
Import Steam : récupère la bibliothèque du streamer et les succès d'un jeu
donné pour générer automatiquement une fiche (mêmes modules 'checklist' /
'objectifs' que les fiches existantes, rien de spécifique à Steam côté
rendu — voir modules/run_formatter.py et dashboard.html).
"""

import logging

import requests

logger = logging.getLogger(__name__)

API_TIMEOUT = 10
BASE_URL = "https://api.steampowered.com"


class SteamAPIError(Exception):
    """Erreur réseau ou réponse inattendue de l'API Steam."""


def get_owned_games(api_key: str, steam_id: str) -> list[dict]:
    """Retourne les jeux possédés, triés par temps de jeu décroissant
    (les plus joués — donc les plus probables candidats au stream — en premier)."""
    url = f"{BASE_URL}/IPlayerService/GetOwnedGames/v0001/"
    params = {
        "key": api_key,
        "steamid": steam_id,
        "format": "json",
        "include_appinfo": 1,
        "include_played_free_games": 1,
    }
    try:
        resp = requests.get(url, params=params, timeout=API_TIMEOUT)
        resp.raise_for_status()
    except requests.RequestException as e:
        logger.warning(f"⚠️ Erreur réseau lors de la lecture de la bibliothèque Steam : {e}")
        raise SteamAPIError("Impossible de contacter l'API Steam.") from e

    games = resp.json().get("response", {}).get("games", [])
    games.sort(key=lambda g: g.get("playtime_forever", 0), reverse=True)
    return [
        {
            "appid": g["appid"],
            "name": g.get("name", f"App {g['appid']}"),
            "playtime_forever": g.get("playtime_forever", 0),
        }
        for g in games
    ]


def build_checklist_items(schema: list[dict], player_achievements: dict) -> list[dict]:
    """Fusionne le schéma d'un jeu (noms/descriptions) et l'état du joueur
    (déverrouillé ou non) en items de checklist. Fonction pure, testable sans
    réseau — même logique que compute_steam_progress() dans run_formatter.py."""
    items = []
    for entry in schema:
        apiname = entry.get("name")
        achieved = bool(player_achievements.get(apiname, 0))
        items.append({
            "name": entry.get("displayName", apiname),
            "desc": entry.get("description", ""),
            "done": achieved,
        })
    return items


def get_game_achievements(api_key: str, steam_id: str, appid: int) -> list[dict] | None:
    """Retourne la liste de succès d'un jeu au format checklist, ou None si le
    jeu n'a pas de succès Steam (schéma vide/absent)."""
    schema_url = f"{BASE_URL}/ISteamUserStats/GetSchemaForGame/v2/"
    try:
        resp = requests.get(
            schema_url,
            # l=french : demande les noms/descriptions traduits si le jeu les
            # fournit ; Steam retombe sur l'anglais tout seul sinon (pas de
            # traduction maison à faire côté bot).
            params={"key": api_key, "appid": appid, "format": "json", "l": "french"},
            timeout=API_TIMEOUT,
        )
        resp.raise_for_status()
    except requests.RequestException as e:
        logger.warning(f"⚠️ Erreur réseau lors de la lecture du schéma Steam (appid {appid}) : {e}")
        raise SteamAPIError("Impossible de contacter l'API Steam.") from e

    schema = (
        resp.json()
        .get("game", {})
        .get("availableGameStats", {})
        .get("achievements", [])
    )
    if not schema:
        return None

    achiev_url = f"{BASE_URL}/ISteamUserStats/GetPlayerAchievements/v0001/"
    try:
        resp = requests.get(
            achiev_url,
            params={"key": api_key, "steamid": steam_id, "appid": appid, "format": "json"},
            timeout=API_TIMEOUT,
        )
    except requests.RequestException as e:
        logger.warning(f"⚠️ Erreur réseau lors de la lecture des succès Steam (appid {appid}) : {e}")
        raise SteamAPIError("Impossible de contacter l'API Steam.") from e

    # Steam renvoie un 403 (pas d'erreur réseau) quand le jeu n'est pas
    # possédé sur ce compte ou que le profil est privé pour ce jeu précis —
    # message distinct pour ne pas laisser croire à un problème de connexion.
    if resp.status_code == 403:
        logger.warning(f"⚠️ Accès refusé par Steam pour l'appid {appid} (403).")
        raise SteamAPIError("Accès refusé par Steam — le jeu n'est probablement pas possédé sur ce compte, ou le profil est privé pour ce jeu.")
    resp.raise_for_status()

    playerstats = resp.json().get("playerstats", {})
    if not playerstats.get("success"):
        error = playerstats.get("error", "profil Steam privé ou jeu jamais lancé")
        logger.warning(f"⚠️ Succès Steam indisponibles pour l'appid {appid} : {error}")
        raise SteamAPIError(f"Succès indisponibles : {error}")

    player_achievements = {
        a["apiname"]: a.get("achieved", 0)
        for a in playerstats.get("achievements", [])
    }
    return build_checklist_items(schema, player_achievements)
