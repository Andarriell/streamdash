from modules.run_formatter import (
    compute_step_progress,
    compute_steam_progress,
    format_objectifs,
    format_run,
)


# ── compute_step_progress ────────────────────────────────────────────────────

def test_step_progress_zone_normale():
    data = {
        "current_step": 1,
        "steps": [
            {"type": "story", "name": "Manoir"},
            {"type": "story", "name": "Garage"},
            {"type": "story", "name": "Cave"},
            {"type": "story", "name": "Fin"},
        ],
    }
    info = compute_step_progress(data)
    assert info == {
        "finished": False,
        "progress": 25,
        "step_type": "story",
        "step_name": "Garage",
        "boss_name": "?",
    }


def test_step_progress_boss():
    data = {
        "current_step": 0,
        "steps": [{"type": "boss", "name": "Salle du sous-sol", "boss": "Jack Baker"}],
    }
    info = compute_step_progress(data)
    assert info["step_type"] == "boss"
    assert info["boss_name"] == "Jack Baker"
    assert info["step_name"] == "Salle du sous-sol"


def test_step_progress_termine():
    data = {"current_step": 3, "steps": [{"type": "story", "name": "A"}] * 3}
    info = compute_step_progress(data)
    assert info == {"finished": True, "progress": 100}


def test_step_progress_aucune_etape():
    data = {"current_step": 0, "steps": []}
    info = compute_step_progress(data)
    assert info["finished"] is True
    assert info["progress"] == 0


# ── compute_steam_progress ───────────────────────────────────────────────────

def test_steam_progress_normal():
    data = {"checklist": {"steam": {"items":
        [{"name": f"s{i}", "done": i < 3} for i in range(12)]
    }}}
    info = compute_steam_progress(data)
    assert info == {"done": 3, "total": 12, "pct": 25}


def test_steam_progress_total_zero():
    data = {"checklist": {"steam": {"items": []}}}
    info = compute_steam_progress(data)
    assert info == {"done": 0, "total": 0, "pct": 0}


def test_steam_progress_section_absente():
    info = compute_steam_progress({})
    assert info == {"done": 0, "total": 0, "pct": 0}


# ── format_objectifs ─────────────────────────────────────────────────────────

def test_format_objectifs_vide():
    assert format_objectifs([]) == "?"


def test_format_objectifs_en_cours():
    objectifs = [
        {"name": "Vaincre Gehrman", "done": False},
        {"name": "100% succès", "done": False},
    ]
    assert format_objectifs(objectifs) == "0/2 — prochain : Vaincre Gehrman"


def test_format_objectifs_tous_valides():
    objectifs = [{"name": "Vaincre Gehrman", "done": True}]
    assert format_objectifs(objectifs) == "1/1 ✅ tous validés"


# ── format_run ────────────────────────────────────────────────────────────

def test_format_run_aucun_jeu():
    assert format_run(None, death_count=0) == "❌ Aucun jeu reconnu en cours sur la chaîne."


def test_format_run_bloodborne():
    data = {
        "game": "Bloodborne",
        "objectifs": [{"name": "100%", "done": False}],
        "type": "bloodborne",
        "modules": {"death": True, "collectibles": True},
        "collectibles": {"boss": {"current": 4, "total": 17, "current_name": "Vicar Amelia"}},
    }
    msg = format_run(data, death_count=12)
    assert "🎮 Bloodborne" in msg
    assert "💀 Morts : 12" in msg
    assert "👹 Boss : 4/17" in msg
    assert "Vicar Amelia" in msg


def test_format_run_resident_evil_boss():
    data = {
        "game": "Resident Evil 7",
        "objectifs": [{"name": "Histoire", "done": False}],
        "type": "resident_evil",
        "modules": {"death": True, "steps": True},
        "current_step": 0,
        "steps": [{"type": "boss", "name": "Salle à manger", "boss": "Jack Baker"}],
    }
    msg = format_run(data, death_count=2)
    assert "👹 Boss actuel : Jack Baker" in msg
    assert "📍 Zone : Salle à manger" in msg
    assert "💀 Morts : 2" in msg


def test_format_run_dragon_quest():
    data = {
        "game": "Dragon Quest III",
        "objectifs": [{"name": "100%", "done": False}],
        "type": "dragon_quest",
        "modules": {"checklist": True, "steps": True},
        "checklist": {"steam": {"label": "Succès", "icon": "🏆", "items": [{"name": f"s{i}", "done": i < 5} for i in range(40)]}},
        "current_step": 0,
        "steps": [{"type": "story", "name": "Alefgard"}],
    }
    msg = format_run(data, death_count=0)
    assert "🏆 Succès : 5/40 (12%)" in msg
    assert "📍 Zone : Alefgard" in msg


def test_format_run_steps_et_collectibles_combines():
    """Bloodborne peut avoir à la fois le compteur de boss ET la progression
    par zones actifs simultanément (steps ajoutés en plus des modules existants)."""
    data = {
        "game": "Bloodborne",
        "objectifs": [{"name": "100%", "done": False}],
        "type": "bloodborne",
        "modules": {"death": True, "collectibles": True, "steps": True},
        "collectibles": {"boss": {"current": 1, "total": 17, "current_name": "Vicar Amelia"}},
        "current_step": 0,
        "steps": [{"type": "story", "name": "Central Yharnam"}, {"type": "story", "name": "Cleric Beast"}],
    }
    msg = format_run(data, death_count=3)
    assert "👹 Boss : 1/17" in msg
    assert "📍 Zone : Central Yharnam" in msg
