from modules.steam_manager import build_checklist_items


def test_build_checklist_items_normal():
    schema = [
        {"name": "ACH_WIN", "displayName": "Victoire", "description": "Gagner une partie"},
        {"name": "ACH_LOSE", "displayName": "Défaite", "description": "Perdre une partie"},
    ]
    player_achievements = {"ACH_WIN": 1, "ACH_LOSE": 0}
    items = build_checklist_items(schema, player_achievements)
    assert items == [
        {"name": "Victoire", "desc": "Gagner une partie", "done": True},
        {"name": "Défaite", "desc": "Perdre une partie", "done": False},
    ]


def test_build_checklist_items_achievement_absent_du_joueur():
    """Un succès présent dans le schéma mais absent de la réponse joueur
    (ne devrait pas arriver mais l'API Steam n'est pas garantie) reste non
    déverrouillé plutôt que de faire planter la fusion."""
    schema = [{"name": "ACH_SECRET", "displayName": "Secret", "description": ""}]
    items = build_checklist_items(schema, {})
    assert items == [{"name": "Secret", "desc": "", "done": False}]


def test_build_checklist_items_schema_vide():
    assert build_checklist_items([], {"ACH_WIN": 1}) == []


def test_build_checklist_items_sans_display_name():
    """Si le schéma n'a pas de displayName (rare), on retombe sur l'apiname
    technique plutôt que de planter."""
    schema = [{"name": "ACH_RAW", "description": "desc"}]
    items = build_checklist_items(schema, {})
    assert items[0]["name"] == "ACH_RAW"
