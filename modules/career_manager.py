"""
Gestion de la carrière du streamer.
Couvre career.json, legacy.json et roadmap.json.
"""

import json
import logging
import os
from datetime import datetime

from modules.file_lock import FileLock

logger = logging.getLogger(__name__)

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_DIR = os.path.join(BASE_DIR, "data")

CAREER_FILE  = os.path.join(DATA_DIR, "career.json")
LEGACY_FILE  = os.path.join(DATA_DIR, "legacy.json")
ROADMAP_FILE = os.path.join(DATA_DIR, "roadmap.json")


def career_lock() -> FileLock:
    """Verrou à tenir pendant tout cycle lecture-modification-écriture sur career.json
    (le bot et le dashboard peuvent y écrire en même temps)."""
    return FileLock(CAREER_FILE)


def legacy_lock() -> FileLock:
    """Idem pour legacy.json."""
    return FileLock(LEGACY_FILE)


def roadmap_lock() -> FileLock:
    """Idem pour roadmap.json."""
    return FileLock(ROADMAP_FILE)


# ── Helpers génériques ────────────────────────────────────────────────────────

def _load(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}
    except json.JSONDecodeError as e:
        logger.warning(f"⚠️ {path} corrompu ({e}), traité comme vide.")
        return {}


def _save(path: str, data: dict):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)


# ── Carrière ──────────────────────────────────────────────────────────────────

def get_career() -> dict:
    return _load(CAREER_FILE)


def save_career(data: dict):
    _save(CAREER_FILE, data)


def format_carriere(career: dict) -> str:
    lines = [
        f"🏆 Carrière d'Andarriell | "
        f"Streamer depuis {career.get('started','?')}",
        f"🎮 Jeux terminés : {career.get('games_finished', 0)} | "
        f"💯 100% : {career.get('games_100', 0)} | "
        f"👹 Boss vaincus : {career.get('bosses_defeated', 0)} | "
        f"💀 Morts totales : {career.get('total_deaths', 0)} | "
        f"⏱️ Heures de stream : {career.get('stream_hours', 0)}h | "
        f"🔥 Projet actuel : {career.get('current_project', '?')}"
    ]
    return " — ".join(lines)


# ── Legacy ────────────────────────────────────────────────────────────────────

def is_valid_date(date_str, fmt: str = "%d/%m/%Y") -> bool:
    """Valide une date au format JJ/MM/AAAA (format attendu pour 'started_on')."""
    if not isinstance(date_str, str):
        return False
    try:
        datetime.strptime(date_str, fmt)
        return True
    except ValueError:
        return False


def get_legacy() -> dict:
    return _load(LEGACY_FILE)


def save_legacy(data: dict):
    _save(LEGACY_FILE, data)


def add_run(game_name: str, completion: str, deaths: int,
            sessions: int, started_on: str) -> dict:
    """
    Ajoute un run terminé dans legacy.json.
    Retourne le run ajouté.
    """
    run = {
        "game":       game_name,
        "completion": completion,           # "100%", "Histoire", etc.
        "finished":   datetime.now().strftime("%d/%m/%Y"),
        "started":    started_on,
        "deaths":     deaths,
        "sessions":   sessions,
    }
    with legacy_lock():
        # Recharge sous verrou : le bot (!finishrun) et le dashboard
        # peuvent appeler add_run() en même temps.
        legacy = get_legacy()
        runs = legacy.get("runs", [])
        runs.append(run)
        legacy["runs"] = runs
        save_legacy(legacy)
    return run


def format_legacy(legacy: dict, limit: int = 3) -> str:
    runs = legacy.get("runs", [])
    if not runs:
        return "📜 Aucun run terminé pour l'instant — le palmarès se construit stream après stream !"

    recent = runs[-limit:][::-1]  # Les N derniers, du plus récent au plus ancien
    parts = ["📜 Legacy d'Andarriell"]
    for r in recent:
        parts.append(
            f"🏆 {r['game']} ({r['completion']}) | "
            f"Terminé le {r['finished']} | "
            f"💀 {r['deaths']} morts | "
            f"🎮 {r['sessions']} sessions"
        )
    if len(runs) > limit:
        parts.append(f"… et {len(runs) - limit} run(s) de plus dans l'histoire !")
    return " ▸ ".join(parts)


# ── Roadmap ───────────────────────────────────────────────────────────────────

def get_roadmap() -> dict:
    return _load(ROADMAP_FILE)


def save_roadmap(data: dict):
    _save(ROADMAP_FILE, data)


_VALID_ROADMAP_STATUSES = {"termine", "en_cours", "prevu"}


def validate_roadmap(payload) -> str | None:
    """Valide la structure d'un payload roadmap avant écriture.
    Retourne un message d'erreur, ou None si le payload est valide."""
    if not isinstance(payload, dict):
        return "Le payload doit être un objet JSON."
    games = payload.get("games")
    if not isinstance(games, list):
        return "Le champ 'games' doit être une liste."
    for i, g in enumerate(games):
        if not isinstance(g, dict):
            return f"L'entrée {i} doit être un objet JSON."
        if not isinstance(g.get("name"), str) or not g["name"].strip():
            return f"L'entrée {i} doit avoir un champ 'name' non vide."
        if g.get("status") not in _VALID_ROADMAP_STATUSES:
            valid = ", ".join(sorted(_VALID_ROADMAP_STATUSES))
            return f"L'entrée {i} a un statut invalide : {g.get('status')!r} (attendu : {valid})."
    return None


def format_roadmap(roadmap: dict) -> str:
    games = roadmap.get("games", [])
    if not games:
        return "🗺️ Roadmap vide — tout est possible !"

    STATUS_EMOJI = {
        "termine":  "✅",
        "en_cours": "🎮",
        "prevu":    "⬜",
    }

    parts = ["🗺️ Roadmap d'Andarriell"]
    for g in games:
        emoji = STATUS_EMOJI.get(g.get("status", "prevu"), "⬜")
        type_label = g.get("type", "")
        name = g.get("name", "?")
        entry = f"{emoji} {name}"
        if type_label:
            entry += f" ({type_label})"
        parts.append(entry)

    return " | ".join(parts)
