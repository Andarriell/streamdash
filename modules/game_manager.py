"""
Gestion des données de jeu.
- Lit le jeu en cours depuis l'API Twitch
- Charge le JSON correspondant
- Fournit des helpers pour lire/sauvegarder la progression
"""

import asyncio
import json
import logging
import os
import aiohttp

from modules.file_lock import FileLock

logger = logging.getLogger(__name__)

API_TIMEOUT = aiohttp.ClientTimeout(total=10)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")
GAMES_DIR = os.path.join(DATA_DIR, "games")
MAPPING_FILE = os.path.join(DATA_DIR, "game_mapping.json")


def load_mapping() -> dict:
    with open(MAPPING_FILE, "r", encoding="utf-8") as f:
        return json.load(f)


def save_mapping_entry(twitch_name: str, filename: str):
    """Ajoute/écrase une entrée dans game_mapping.json. À appeler sous
    mapping_lock() : relit le fichier sous verrou pour ne pas écraser une
    entrée ajoutée entre-temps (import Steam de plusieurs jeux d'affilée)."""
    mapping = load_mapping()
    mapping[twitch_name] = filename
    with open(MAPPING_FILE, "w", encoding="utf-8") as f:
        json.dump(mapping, f, ensure_ascii=False, indent=4)


def mapping_lock() -> FileLock:
    """Verrou dédié à game_mapping.json, séparé des verrous par fichier de jeu."""
    return FileLock(MAPPING_FILE)


def load_game(filename: str) -> dict | None:
    path = os.path.join(GAMES_DIR, filename)
    if not os.path.exists(path):
        return None
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def save_game(filename: str, data: dict):
    path = os.path.join(GAMES_DIR, filename)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)


def game_lock(filename: str) -> FileLock:
    """Verrou à tenir pendant tout le cycle lecture-modification-écriture
    d'un fichier de jeu, pour éviter que le bot et le dashboard s'écrasent
    mutuellement s'ils modifient le même jeu en même temps."""
    return FileLock(os.path.join(GAMES_DIR, filename))


async def get_current_game(client_id: str, token: str, channel: str) -> tuple[str | None, dict | None, str | None]:
    """
    Interroge l'API Twitch pour connaître le jeu en cours sur la chaîne.
    Retourne (nom_du_jeu, données_json, nom_fichier) ou (None, None, None) si non trouvé.
    """
    # Nettoyage du token (enlève "oauth:" si présent)
    clean_token = token.replace("oauth:", "")

    headers = {
        "Client-ID": client_id,
        "Authorization": f"Bearer {clean_token}"
    }

    mapping = load_mapping()

    try:
        async with aiohttp.ClientSession(timeout=API_TIMEOUT) as session:
            # Récupère l'ID du channel d'abord
            url_user = f"https://api.twitch.tv/helix/users?login={channel.lower()}"
            async with session.get(url_user, headers=headers) as resp:
                if resp.status != 200:
                    logger.warning(f"⚠️ Erreur API Twitch (users): {resp.status}")
                    return None, None, None
                user_data = await resp.json()
                if not user_data.get("data"):
                    return None, None, None
                user_id = user_data["data"][0]["id"]

            # Récupère le stream en cours
            url_stream = f"https://api.twitch.tv/helix/channels?broadcaster_id={user_id}"
            async with session.get(url_stream, headers=headers) as resp:
                if resp.status != 200:
                    logger.warning(f"⚠️ Erreur API Twitch (channels): {resp.status}")
                    return None, None, None
                stream_data = await resp.json()
                if not stream_data.get("data"):
                    return None, None, None

                game_name = stream_data["data"][0].get("game_name", "")
                logger.info(f"🎮 Jeu détecté sur Twitch : {game_name}")

                filename = mapping.get(game_name)
                if not filename:
                    return game_name, None, None

                game_data = load_game(filename)
                return game_name, game_data, filename

    except (aiohttp.ClientError, asyncio.TimeoutError) as e:
        logger.warning(f"⚠️ Erreur réseau lors de la lecture du jeu Twitch : {e}", exc_info=True)
        return None, None, None
