"""
Gestion du timer (compte à rebours affiché pour OBS).
Version async : tourne dans la boucle d'événements du bot.
"""

import asyncio
import logging
import os

from config import TIMER_FILE, TIMER_STATE_FILE

logger = logging.getLogger(__name__)


class TimerManager:
    def __init__(self):
        self.remaining_seconds = 0
        self._task: asyncio.Task | None = None
        self._load_state()

    def _load_state(self):
        if os.path.exists(TIMER_STATE_FILE):
            try:
                with open(TIMER_STATE_FILE, "r") as f:
                    self.remaining_seconds = int(f.read().strip())
            except (ValueError, OSError):
                self.remaining_seconds = 0

    def _save_state(self):
        try:
            with open(TIMER_STATE_FILE, "w") as f:
                f.write(str(self.remaining_seconds))
        except OSError as e:
            logger.warning(f"⚠️ Impossible d'écrire {TIMER_STATE_FILE} : {e}")

    def _write_display(self):
        minutes, seconds = divmod(max(self.remaining_seconds, 0), 60)
        try:
            with open(TIMER_FILE, "w") as f:
                f.write(f"{minutes:02d}:{seconds:02d}")
        except OSError as e:
            logger.warning(f"⚠️ Impossible d'écrire {TIMER_FILE} : {e}")

    @property
    def is_running(self) -> bool:
        return self._task is not None and not self._task.done()

    def add_time(self, seconds: int):
        self.remaining_seconds += seconds
        self._save_state()
        self._write_display()
        self.start()

    def start(self):
        if self.remaining_seconds > 0 and not self.is_running:
            self._task = asyncio.create_task(self._run())

    async def _run(self):
        while self.remaining_seconds > 0:
            await asyncio.sleep(1)
            self.remaining_seconds -= 1
            self._write_display()
            self._save_state()
        self.remaining_seconds = 0
        self._write_display()
        self._save_state()
        logger.info("⏳ Timer terminé : 00:00")

    def resume_if_needed(self):
        self._write_display()
        self.start()

    def reset(self):
        """Remet le timer à 0. Annule la tâche de décompte en cours si besoin,
        sinon elle continuerait à tourner et écraserait le reset à la seconde
        suivante."""
        if self.is_running:
            self._task.cancel()
        self.remaining_seconds = 0
        self._save_state()
        self._write_display()
