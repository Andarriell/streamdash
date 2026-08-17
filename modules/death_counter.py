"""
Gestion du compteur de morts.
Stockage JSON interne + .txt pour overlay OBS.
"""

import json
import logging
import os

from config import DEATH_COUNT_FILE, DEATH_COUNT_STATE_FILE
from modules.file_lock import FileLock

logger = logging.getLogger(__name__)

_STATE_FILE = DEATH_COUNT_STATE_FILE


class DeathCounter:
    def __init__(self):
        self._lock = FileLock(_STATE_FILE)
        self.count = self._load()
        self._write_display()

    def _load(self) -> int:
        if os.path.exists(_STATE_FILE):
            try:
                with open(_STATE_FILE, "r") as f:
                    data = json.load(f)
                    return int(data.get("count", 0))
            except (json.JSONDecodeError, ValueError, OSError):
                logger.warning(f"⚠️ {_STATE_FILE} corrompu, compteur remis à 0.")
                return 0
        return 0

    def _save(self):
        try:
            with open(_STATE_FILE, "w") as f:
                json.dump({"count": self.count}, f)
        except OSError as e:
            logger.warning(f"⚠️ Impossible d'écrire {_STATE_FILE} : {e}")

    def _write_display(self):
        try:
            with open(DEATH_COUNT_FILE, "w") as f:
                f.write(str(self.count))
        except OSError as e:
            logger.warning(f"⚠️ Impossible d'écrire {DEATH_COUNT_FILE} : {e}")

    def increment(self) -> int:
        # Recharge depuis le disque sous verrou : le bot et le dashboard ont
        # chacun leur propre DeathCounter en mémoire, sans ça l'un écraserait
        # silencieusement les incréments faits par l'autre.
        with self._lock:
            self.count = self._load() + 1
            self._save()
        self._write_display()
        return self.count

    def decrement(self) -> int:
        with self._lock:
            self.count = max(0, self._load() - 1)
            self._save()
        self._write_display()
        return self.count

    def reset(self):
        with self._lock:
            self.count = 0
            self._save()
        self._write_display()
