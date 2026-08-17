"""
Configuration centralisée du bot.
Charge les credentials depuis le fichier .env.
"""

import logging
import os
import sys
from dotenv import load_dotenv

from modules.logging_setup import setup_logging

# La console Windows utilise cp1252 par défaut, qui ne sait pas encoder
# les emojis utilisés dans les logs du bot -> on force UTF-8 avant le
# moindre log, sinon ça plante avec UnicodeEncodeError.
if sys.stdout.encoding is None or sys.stdout.encoding.lower() != "utf-8":
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

# --- Fichiers générés pour OBS ---
# Chemins absolus (ancrés sur le dossier du projet) pour ne pas dépendre
# du répertoire de travail depuis lequel le bot est lancé.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
TIMER_FILE = os.path.join(BASE_DIR, "timer.txt")
TIMER_STATE_FILE = os.path.join(BASE_DIR, "timer_state.txt")
DEATH_COUNT_FILE = os.path.join(BASE_DIR, "death_count.txt")
DEATH_COUNT_STATE_FILE = os.path.join(BASE_DIR, "death_count_state.json")

setup_logging(BASE_DIR)
logger = logging.getLogger(__name__)

load_dotenv()

TWITCH_TOKEN = os.getenv("TWITCH_TOKEN")
TWITCH_NICK = os.getenv("TWITCH_NICK")
TWITCH_CHANNEL = os.getenv("TWITCH_CHANNEL")
TWITCH_CLIENT_ID = os.getenv("TWITCH_CLIENT_ID")

_missing = [
    name
    for name, value in [
        ("TWITCH_TOKEN", TWITCH_TOKEN),
        ("TWITCH_NICK", TWITCH_NICK),
        ("TWITCH_CHANNEL", TWITCH_CHANNEL),
        ("TWITCH_CLIENT_ID", TWITCH_CLIENT_ID),
    ]
    if not value
]

if _missing:
    logger.error("❌ Configuration incomplète. Variables manquantes dans le fichier .env :")
    for name in _missing:
        logger.error(f"   - {name}")
    logger.error("👉 Copie .env.example en .env et remplis les valeurs.")
    sys.exit(1)

# --- Paramètres ---
NORAGE_BONUS_SECONDS = 600  # 10 minutes ajoutées par !norage
DASHBOARD_PORT = 5000        # Port du panel web

# Identifiants du dashboard (HTTP Basic Auth). Optionnels ici : seul
# dashboard/app.py en a besoin et vérifie leur présence à son démarrage,
# pour ne pas bloquer le lancement du bot si elles sont absentes.
DASHBOARD_USERNAME = os.getenv("DASHBOARD_USERNAME")
DASHBOARD_PASSWORD = os.getenv("DASHBOARD_PASSWORD")

# Import Steam (optionnel — seules les routes /api/steam/* du dashboard en
# ont besoin, ne bloque ni le bot ni le lancement du dashboard si absent).
STEAM_API_KEY = os.getenv("STEAM_API_KEY")
STEAM_ID = os.getenv("STEAM_ID")
