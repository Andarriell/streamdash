"""
Formate le message affiché dans le chat pour la commande !run.
S'adapte automatiquement selon les modules actifs dans le JSON du jeu.
"""


def compute_step_progress(game_data: dict) -> dict:
    """Calcule l'état d'avancement d'un jeu à partir de ses steps (zone/chapitre
    par zone/chapitre) — générique, utilisé par tous les jeux qui ont le module
    'steps' actif. Partagé entre !run et !step pour ne pas dupliquer le calcul."""
    steps = game_data.get("steps", [])
    current_idx = game_data.get("current_step", 0)
    total = len(steps)
    progress = round((current_idx / total) * 100) if total > 0 else 0

    if current_idx >= total:
        return {"finished": True, "progress": progress}

    step = steps[current_idx]
    return {
        "finished": False,
        "progress": progress,
        "step_type": step.get("type", "story"),
        "step_name": step.get("name", "?"),
        "boss_name": step.get("boss", "?"),
    }


def compute_steam_progress(game_data: dict, key: str = "steam") -> dict:
    """Calcule le pourcentage d'une checklist (ex: succès Steam) à partir de
    ses items. done/total sont toujours recalculés depuis la liste plutôt que
    stockés, pour ne jamais désynchroniser avec les coches individuelles.
    Partagé entre !run et !succes pour ne pas dupliquer le calcul."""
    items = game_data.get("checklist", {}).get(key, {}).get("items", [])
    total = len(items)
    done = sum(1 for i in items if i.get("done"))
    pct = round((done / total) * 100) if total > 0 else 0
    return {"done": done, "total": total, "pct": pct}


def format_objectifs(objectifs: list) -> str:
    """Résume une liste de sous-objectifs cochables : nombre validé + le
    prochain à faire. Partagé entre !run et !objectif."""
    if not objectifs:
        return "?"
    total = len(objectifs)
    done = sum(1 for o in objectifs if o.get("done"))
    if done >= total:
        return f"{done}/{total} ✅ tous validés"
    next_obj = next((o.get("name", "?") for o in objectifs if not o.get("done")), "?")
    return f"{done}/{total} — prochain : {next_obj}"


def format_run(game_data: dict, death_count: int) -> str:
    if not game_data:
        return "❌ Aucun jeu reconnu en cours sur la chaîne."

    game = game_data.get("game", "Jeu inconnu")
    objectifs = format_objectifs(game_data.get("objectifs", []))
    modules = game_data.get("modules", {})
    parts = [f"🎮 {game} | 🎯 {objectifs}"]

    if modules.get("death"):
        parts.append(f"💀 Morts : {death_count}")

    game_type = game_data.get("type")

    # Bloodborne : compteur de boss dédié (nom du prochain boss inclus), en plus
    # de la progression par zones ci-dessous si le module steps est aussi actif.
    if game_type == "bloodborne" and modules.get("collectibles"):
        boss = game_data.get("collectibles", {}).get("boss", {})
        current = boss.get("current", 0)
        total = boss.get("total", 0)
        boss_name = boss.get("current_name", "?")
        parts.append(f"👹 Boss : {current}/{total} | Prochain : {boss_name}")

    if modules.get("steps"):
        info = compute_step_progress(game_data)

        if info["finished"]:
            parts.append("🏁 Run terminé !")
        elif info["step_type"] == "boss":
            # Message spécial pour les boss : on reconstruit depuis zéro
            boss_parts = [f"🎮 {game}"]
            if modules.get("death"):
                boss_parts.append(f"💀 Morts : {death_count}")
            boss_parts.append(f"👹 Boss actuel : {info['boss_name']}")
            boss_parts.append(f"📍 Zone : {info['step_name']}")
            boss_parts.append(f"📊 Progression : {info['progress']}%")
            return " | ".join(boss_parts)
        elif info["step_type"] == "ending":
            parts.append("🏁 Fin du jeu !")
        else:
            parts.append(f"📍 Zone : {info['step_name']} | 📊 Progression : {info['progress']}%")

    if modules.get("checklist"):
        for key, cl in (game_data.get("checklist") or {}).items():
            info = compute_steam_progress(game_data, key)
            label = f"{cl.get('icon', '')} {cl.get('label', key)}".strip()
            parts.append(f"{label} : {info['done']}/{info['total']} ({info['pct']}%)")

    return " | ".join(parts)
