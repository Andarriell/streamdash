"""
Verrou inter-processus basé sur un fichier .lock.
Sert à sérialiser les accès concurrents entre le bot et le dashboard
quand ils lisent-modifient-écrivent le même fichier (JSON de jeu, compteur de morts).
"""

import logging
import os
import time

logger = logging.getLogger(__name__)


class FileLock:
    def __init__(self, target_path: str, timeout: float = 5, poll_interval: float = 0.05, stale_after: float = 15):
        self._lock_path = target_path + ".lock"
        self._timeout = timeout
        self._poll_interval = poll_interval
        self._stale_after = stale_after
        self._fd = None

    def __enter__(self):
        deadline = time.monotonic() + self._timeout
        while True:
            try:
                self._fd = os.open(self._lock_path, os.O_CREAT | os.O_EXCL | os.O_RDWR)
                return self
            except FileExistsError:
                self._reclaim_if_stale()
                if time.monotonic() > deadline:
                    raise TimeoutError(f"Verrou occupé sur {self._lock_path}")
                time.sleep(self._poll_interval)

    def _reclaim_if_stale(self):
        """Supprime le verrou s'il est plus vieux que stale_after : un process qui
        tient un verrou aussi longtemps a forcément crashé (lecture/écriture JSON
        = quelques ms), donc on le considère abandonné plutôt que de rester bloqué
        indéfiniment."""
        try:
            age = time.time() - os.path.getmtime(self._lock_path)
        except OSError:
            return  # déjà supprimé par un autre process entre-temps
        if age > self._stale_after:
            logger.warning(f"⚠️ Verrou périmé sur {self._lock_path} (âgé de {age:.0f}s) — récupération.")
            try:
                os.remove(self._lock_path)
            except OSError:
                pass  # un autre process l'a déjà récupéré

    def __exit__(self, exc_type, exc, tb):
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None
        try:
            os.remove(self._lock_path)
        except OSError:
            pass
