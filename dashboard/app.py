"""
Dashboard web pour gérer la progression en live sans taper de commandes.
Lance avec : python dashboard/app.py
Accessible sur : http://localhost:5000
"""

import hmac
import json
import logging
import os
import sys

from flask import Flask, jsonify, render_template, request, Response

# Permet d'importer depuis la racine du projet
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from modules.game_manager import (
    game_lock, load_game, load_mapping, save_game,
    mapping_lock, save_mapping_entry,
)
from modules.death_counter import DeathCounter
from modules.career_manager import (
    get_career, save_career, career_lock,
    get_legacy, save_legacy, add_run, is_valid_date,
    get_roadmap, save_roadmap, roadmap_lock, validate_roadmap,
)
from modules.steam_manager import get_owned_games, get_game_achievements, SteamAPIError

logger = logging.getLogger(__name__)

if not config.DASHBOARD_USERNAME or not config.DASHBOARD_PASSWORD:
    logger.error("❌ DASHBOARD_USERNAME / DASHBOARD_PASSWORD manquants dans le .env.")
    logger.error("👉 Ajoute ces deux variables pour protéger l'accès au dashboard.")
    sys.exit(1)

app = Flask(__name__)
deaths = DeathCounter()


@app.before_request
def require_auth():
    """Protège toutes les routes par HTTP Basic Auth : même en local (127.0.0.1),
    ça évite qu'un autre process/utilisateur de la machine — ou un futur accès
    distant (tunnel, port forwarding) — puisse lire/modifier les données sans
    identifiants."""
    auth = request.authorization
    valid = (
        auth is not None
        and hmac.compare_digest(auth.username or "", config.DASHBOARD_USERNAME)
        and hmac.compare_digest(auth.password or "", config.DASHBOARD_PASSWORD)
    )
    if not valid:
        return Response(
            "Authentification requise.", 401,
            {"WWW-Authenticate": 'Basic realm="Dashboard Andarriell"'},
        )


@app.errorhandler(TimeoutError)
def handle_lock_timeout(e):
    logger.warning(f"⚠️ Verrou occupé sur une route dashboard : {e}")
    return jsonify({"error": "Fichier momentanément verrouillé (accès concurrent), réessaie dans quelques secondes."}), 503

GAMES_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "games")


def get_all_games() -> dict:
    """Retourne tous les jeux disponibles avec leurs données."""
    mapping = load_mapping()
    games = {}
    for game_name, filename in mapping.items():
        data = load_game(filename)
        if data:
            games[filename] = {"name": game_name, "data": data}
    return games


@app.route("/")
def index():
    games = get_all_games()
    return render_template("dashboard.html", games=games)


@app.route("/api/games")
def api_games():
    return jsonify(get_all_games())


def _is_known_game_file(filename: str) -> bool:
    """Empêche la traversée de répertoire : filename doit être un fichier déclaré dans le mapping."""
    return filename in load_mapping().values()


@app.route("/api/game/<filename>")
def api_game(filename):
    if not _is_known_game_file(filename):
        return jsonify({"error": "Jeu non trouvé"}), 404
    data = load_game(filename)
    if not data:
        return jsonify({"error": "Jeu non trouvé"}), 404
    return jsonify(data)


@app.route("/api/game/<filename>/update", methods=["POST"])
def api_update(filename):
    """Met à jour un champ imbriqué du JSON du jeu."""
    if not _is_known_game_file(filename):
        return jsonify({"error": "Jeu non trouvé"}), 404

    payload = request.get_json()
    if not payload:
        return jsonify({"error": "Payload invalide"}), 400

    # payload = {"field": "boss.current", "value": 5}
    field = payload.get("field")
    value = payload.get("value")

    if not field:
        return jsonify({"error": "Champ manquant"}), 400

    with game_lock(filename):
        # Relit depuis le disque sous le verrou : garantit qu'on ne repart
        # pas d'une version périmée si le bot vient d'écrire entre-temps.
        data = load_game(filename)
        if not data:
            return jsonify({"error": "Jeu non trouvé"}), 404

        # Navigation dans le JSON imbriqué
        parts = field.split(".")
        obj = data
        for part in parts[:-1]:
            if part not in obj:
                return jsonify({"error": f"Champ '{part}' introuvable"}), 400
            obj = obj[part]

        # 'steps'/'current_step' n'existent pas forcément à la création d'une
        # fiche (imports Steam, fiches minimalistes) — on les autorise en
        # création plutôt que de bloquer l'ajout manuel d'une progression par
        # étapes depuis le dashboard sur une fiche qui n'en avait pas.
        last_key = parts[-1]
        creatable = {"steps", "current_step"}
        if last_key not in obj and last_key not in creatable:
            return jsonify({"error": f"Champ '{last_key}' introuvable"}), 400

        # Clamp entre 0 et le total si disponible
        if isinstance(value, int) and "total" in obj:
            value = max(0, min(value, obj["total"]))

        obj[last_key] = value
        save_game(filename, data)

    return jsonify({"ok": True, "field": field, "value": value})


@app.route("/api/death", methods=["POST"])
def api_death():
    payload = request.get_json() or {}
    action = payload.get("action", "increment")
    if action == "increment":
        count = deaths.increment()
    elif action == "decrement":
        count = deaths.decrement()
    elif action == "reset":
        deaths.reset()
        count = 0
    else:
        return jsonify({"error": "Action inconnue"}), 400
    return jsonify({"count": count})


@app.route("/api/death/value")
def api_death_value():
    return jsonify({"count": deaths.count})


# ── Routes carrière ───────────────────────────────────────────────────────────

@app.route("/api/career")
def api_career():
    return jsonify(get_career())


@app.route("/api/career/update", methods=["POST"])
def api_career_update():
    payload = request.get_json()
    if not payload:
        return jsonify({"error": "Payload invalide"}), 400
    field = payload.get("field")
    value = payload.get("value")
    with career_lock():
        career = get_career()
        if field not in career:
            return jsonify({"error": f"Champ '{field}' introuvable"}), 400
        career[field] = value
        save_career(career)
    return jsonify({"ok": True, "field": field, "value": value})


@app.route("/api/legacy")
def api_legacy():
    return jsonify(get_legacy())


@app.route("/api/legacy/add", methods=["POST"])
def api_legacy_add():
    """Enregistre un run terminé depuis le dashboard."""
    payload = request.get_json()
    if not payload:
        return jsonify({"error": "Payload invalide"}), 400
    required = ["game", "completion", "deaths", "sessions", "started"]
    for key in required:
        if key not in payload:
            return jsonify({"error": f"Champ manquant : {key}"}), 400

    if not is_valid_date(payload["started"]):
        return jsonify({"error": "Date invalide, format attendu : JJ/MM/AAAA"}), 400

    try:
        deaths = int(payload["deaths"])
        sessions = int(payload["sessions"])
    except (TypeError, ValueError):
        return jsonify({"error": "'deaths' et 'sessions' doivent être des entiers"}), 400

    run = add_run(
        game_name=payload["game"],
        completion=payload["completion"],
        deaths=deaths,
        sessions=sessions,
        started_on=payload["started"],
    )

    # Met à jour la carrière automatiquement
    with career_lock():
        career = get_career()
        career["games_finished"] = career.get("games_finished", 0) + 1
        if payload["completion"] == "100%":
            career["games_100"] = career.get("games_100", 0) + 1
        career["total_deaths"] = career.get("total_deaths", 0) + int(payload["deaths"])
        save_career(career)

    return jsonify({"ok": True, "run": run})


@app.route("/api/roadmap")
def api_roadmap():
    return jsonify(get_roadmap())


@app.route("/api/roadmap/update", methods=["POST"])
def api_roadmap_update():
    payload = request.get_json()
    if not payload:
        return jsonify({"error": "Payload invalide"}), 400

    error = validate_roadmap(payload)
    if error:
        return jsonify({"error": error}), 400

    with roadmap_lock():
        save_roadmap(payload)
    return jsonify({"ok": True})


# ── Import Steam ────────────────────────────────────────────────────────────

@app.route("/api/steam/library")
def api_steam_library():
    if not config.STEAM_API_KEY or not config.STEAM_ID:
        return jsonify({"error": "STEAM_API_KEY / STEAM_ID manquants dans le .env."}), 400
    try:
        games = get_owned_games(config.STEAM_API_KEY, config.STEAM_ID)
    except SteamAPIError as e:
        return jsonify({"error": str(e)}), 502
    return jsonify(games)


@app.route("/api/steam/import", methods=["POST"])
def api_steam_import():
    """Génère une fiche par jeu sélectionné (succès Steam pré-remplis si
    disponibles), et l'enregistre dans game_mapping.json sous le nom Twitch
    fourni par l'utilisateur."""
    if not config.STEAM_API_KEY or not config.STEAM_ID:
        return jsonify({"error": "STEAM_API_KEY / STEAM_ID manquants dans le .env."}), 400

    payload = request.get_json()
    if not payload or not isinstance(payload.get("games"), list):
        return jsonify({"error": "Payload invalide, attendu : {'games': [{'appid':.., 'name':..}]}"}), 400

    results = []
    for game in payload["games"]:
        appid = game.get("appid")
        name = (game.get("name") or "").strip()
        if not isinstance(appid, int) or not name:
            results.append({"appid": appid, "ok": False, "error": "appid/nom invalide"})
            continue

        filename = f"steam_{appid}.json"
        try:
            items = get_game_achievements(config.STEAM_API_KEY, config.STEAM_ID, appid)
        except SteamAPIError as e:
            results.append({"appid": appid, "ok": False, "error": str(e)})
            continue

        fiche = {
            "game": name,
            "type": "steam",
            "steam_appid": appid,
            "objectifs": [{"name": "Terminer le jeu", "desc": "", "done": False}],
            "modules": {
                "death": True,
                "timer": True,
                "collectibles": False,
                "steps": False,
                "checklist": items is not None,
            },
        }
        if items is not None:
            fiche["checklist"] = {"steam": {"label": "Succès Steam", "icon": "🏆", "items": items}}

        with game_lock(filename):
            save_game(filename, fiche)
        with mapping_lock():
            save_mapping_entry(name, filename)

        logger.info(f"🎮 Fiche Steam importée : {name} (appid {appid}, {len(items) if items else 0} succès)")
        results.append({"appid": appid, "ok": True, "achievements": len(items) if items else 0})

    return jsonify({"results": results})


@app.route("/api/game/<filename>/steam-refresh", methods=["POST"])
def api_game_steam_refresh(filename):
    """Recharge la checklist de succès Steam d'une fiche depuis l'API Steam —
    pour une fiche dont les succès n'ont pas encore été chargés (appid ajouté
    a posteriori) ou pour resynchroniser un jeu importé il y a longtemps."""
    if not _is_known_game_file(filename):
        return jsonify({"error": "Jeu non trouvé"}), 404
    if not config.STEAM_API_KEY or not config.STEAM_ID:
        return jsonify({"error": "STEAM_API_KEY / STEAM_ID manquants dans le .env."}), 400

    with game_lock(filename):
        data = load_game(filename)
        if not data:
            return jsonify({"error": "Jeu non trouvé"}), 404

        appid = data.get("steam_appid")
        if not appid:
            return jsonify({"error": "Ce jeu n'a pas d'appid Steam associé."}), 400

        try:
            items = get_game_achievements(config.STEAM_API_KEY, config.STEAM_ID, appid)
        except SteamAPIError as e:
            return jsonify({"error": str(e)}), 502

        if items is None:
            return jsonify({"error": "Aucun succès Steam disponible pour ce jeu."}), 404

        data.setdefault("checklist", {})["steam"] = {"label": "Succès Steam", "icon": "🏆", "items": items}
        data.setdefault("modules", {})["checklist"] = True
        save_game(filename, data)

    logger.info(f"🔄 Succès Steam actualisés : {filename} ({len(items)} succès)")
    return jsonify({"ok": True, "achievements": len(items)})


if __name__ == "__main__":
    logger.info(f"🎛️  Dashboard disponible sur http://localhost:{config.DASHBOARD_PORT}")
    app.run(host="127.0.0.1", port=config.DASHBOARD_PORT, debug=False)
