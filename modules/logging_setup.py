"""
Configuration centralisée du logging (console + fichier tournant).
Remplace les print() disséminés dans le code : garde une sortie console
lisible en live tout en gardant un historique persistant sur disque pour
déboguer après coup, quand personne n'était devant l'écran au moment du bug.
"""

import logging
import os
from logging.handlers import RotatingFileHandler

_configured = False


def setup_logging(base_dir: str, level: int = logging.INFO):
    global _configured
    if _configured:
        return
    _configured = True

    logs_dir = os.path.join(base_dir, "logs")
    os.makedirs(logs_dir, exist_ok=True)

    root = logging.getLogger()
    root.setLevel(level)

    console = logging.StreamHandler()
    console.setFormatter(logging.Formatter("%(asctime)s %(message)s", datefmt="%H:%M:%S"))
    root.addHandler(console)

    file_handler = RotatingFileHandler(
        os.path.join(logs_dir, "streambot.log"),
        maxBytes=1_000_000,
        backupCount=3,
        encoding="utf-8",
    )
    file_handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s"))
    root.addHandler(file_handler)
