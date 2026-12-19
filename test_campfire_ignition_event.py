#!/usr/bin/env python3
"""Testes do plano do evento visual (viajante acende uma fogueira:
campfire_apagada → viajante_aproxima → posicionado_na_frente → acao_fogo_aceso →
ignicao → madeira_que_pega → chamas_crescem → luz_aquecendo → estado_final_acesa).

Cobre: sequência completa planejada; início de sequência fora de ordem; falhas de continuidade
(personagem/câmera na junção de shots); tempos de fire prop fora do window; mundo noturno
ausente/inválido; cobertura; validação DETERMINÍSTICA.

Estes testes verificam a ESTRUTURA do plano — não provam qualidade visual. A comprovação
visual vem do render real (remotion render).
"""
import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from src.campfire_ignition_event import (
    CAMPFIRE_ARCHETYPE,
    ARCHETYPES_SUPPORTED,
    STEPS,
    ARRIVAL_TIME,
    LEAN_SEC,
    SPARK_SEC,
    EMBER_SEC,
    FLAME_START_SEC,
    FLAME_FULL_SEC,
    LIGHT_SEC,
    build_campfire_ignition_plan,
    validate_campfire_ignition_plan,
    build_and_validate,
)


def _minimal_valid_plan():
    return build_campfire_ignition_plan(12.0)


def _find_step(plan, step_id):
    for s in plan["event"]["steps"]:
        if s["id"] == step_id:
            return s
    return None


def _fire_spec(plan, shot_idx=0):
    for p in plan["shots"][shot_idx]["props"]:
        if isinstance(p, dict) and p.get("shape") == CAMPFIRE_ARCHETYPE:
            return p
    return None


def test_plan_is_valid():
    plan = _minimal_valid_plan()
    r = validate_campfire_ignition_plan(plan)
    assert r["valid"] is True, r["problems"]
    assert r["problems"] == []
    step_ids = [s["id"] for s in plan["event"]["steps"]]
    assert step_ids == [
        "campfire_apagada", "viajante_aproxima", "posicionado_na_frente",
        "acao_fogo_aceso", "ignicao", "madeira_que_pega", "chamas_crescem",
        "luz_aquecendo", "estado_final_acesa",
    ]


def test_plan_steps_are_ordered_and_within_video():
    plan = _minimal_valid_plan()
    times = [(s["startSec"], s["endSec"]) for s in plan["event"]["steps"]]
    for i in range(1, len(times)):
        assert times[i][0] >= times[i - 1][0] - 0.5, times
    final = _find_step(plan, "estado_final_acesa")
    total = plan["durationSec"]
    assert final["endSec"] <= total


def test_campfire_archetype_is_engine_backed():
    plan = _minimal_valid_plan()
    used = set()
    for s in plan["shots"]:
        for p in s["props"]:
            assert p.get("type") == "custom_3d", f"archetype prop deve ser custom_3d: {p}"
            used.add(p.get("shape"))
    for t in used:
        assert t in ARCHETYPES_SUPPORTED, f"{t} ausente de ARCHETYPES_SUPPORTED"
    assert CAMPFIRE_ARCHETYPE in used


def test_camera_and_character_are_continuous_at_shot_boundary():
    plan = _minimal_valid_plan()
    s1, s2 = plan["shots"][0], plan["shots"][1]
    assert s1["cameraEndPos"] == s2["cameraStartPos"]
    assert s1["cameraTarget"] == s2["cameraTarget"]
    p1 = s1["characters"][0]
    p2 = s2["characters"][0]
    assert p1["walkEndPosition"] == p2["position"]
    assert p1["rotationY"] == p2["rotationY"]


def test_timing_markers_present_and_ordered_and_causal():
    plan = _minimal_valid_plan()
    m = plan["event"]["timing_markers"]
    for key in ("leanSec", "sparkSec", "emberSec", "flameStartSec", "flameFullSec", "fireLightSec", "arrivalSec"):
        assert key in m, f"timing_markers sem {key}"
    assert m["arrivalSec"] < m["leanSec"]
    assert m["leanSec"] < m["sparkSec"]
    assert m["sparkSec"] < m["emberSec"]
    assert m["emberSec"] < m["flameStartSec"]
    assert m["flameStartSec"] < m["flameFullSec"]
    assert m["fireLightSec"] <= m["flameStartSec"] + 0.6


def test_fire_step_in_every_shot_with_causal_local_times():
    plan = _minimal_valid_plan()
    for idx, s in enumerate(plan["shots"]):
        p = _fire_spec(plan, idx)
        assert p is not None, "shot sem fire archetype"
        for key in ("sparkSec", "emberSec", "flameStartSec", "flameFullSec"):
            assert p[key] >= 0.0, f"shot {idx}: {key} negativo"
    shot2 = plan["shots"][1]
    p = _fire_spec(plan, 1)
    assert p["sparkSec"] == pytest.approx(SPARK_SEC - ARRIVAL_TIME, abs=0.001)
    assert p["emberSec"] == pytest.approx(EMBER_SEC - ARRIVAL_TIME, abs=0.001)
    assert p["flameStartSec"] == pytest.approx(FLAME_START_SEC - ARRIVAL_TIME, abs=0.001)
    assert p["flameFullSec"] == pytest.approx(FLAME_FULL_SEC - ARRIVAL_TIME, abs=0.001)


def test_missing_step_fails():
    plan = _minimal_valid_plan()
    plan["event"]["steps"] = [s for s in plan["event"]["steps"] if s["id"] != "ignicao"]
    r = validate_campfire_ignition_plan(plan)
    assert r["valid"] is False
    assert any("ignicao" in p for p in r["problems"])


def test_walk_before_extinguished_scene_fails():
    plan = _minimal_valid_plan()
    for s in plan["event"]["steps"]:
        if s["id"] == "viajante_aproxima":
            s["startSec"] = -0.5
            s["endSec"] = 0.8
    r = validate_campfire_ignition_plan(plan)
    assert r["valid"] is False
    assert any("viajante" in p for p in r["problems"])


def test_action_before_arrival_fails():
    plan = _minimal_valid_plan()
    for s in plan["event"]["steps"]:
        if s["id"] == "acao_fogo_aceso":
            s["startSec"] = 1.0
            s["endSec"] = 1.8
    r = validate_campfire_ignition_plan(plan)
    assert r["valid"] is False
    assert any("acao_fogo_aceso" in p or "chegada" in p for p in r["problems"])


def test_sparks_before_action_fail():
    plan = _minimal_valid_plan()
    plan["event"]["timing_markers"]["sparkSec"] = 4.0  # before the lean
    r = validate_campfire_ignition_plan(plan)
    assert r["valid"] is False
    assert any("sparkSec" in p for p in r["problems"])


def test_embers_before_sparks_fail():
    plan = _minimal_valid_plan()
    markers = plan["event"]["timing_markers"]
    markers["emberSec"] = 5.5
    markers["sparkSec"] = 6.0
    r = validate_campfire_ignition_plan(plan)
    assert r["valid"] is False
    assert any("emberSec" in p for p in r["problems"])


def test_flames_before_embers_fail():
    plan = _minimal_valid_plan()
    markers = plan["event"]["timing_markers"]
    markers["flameStartSec"] = 6.0
    markers["emberSec"] = 6.5
    r = validate_campfire_ignition_plan(plan)
    assert r["valid"] is False
    assert any("flameStartSec" in p for p in r["problems"])


def test_final_step_before_flames_fail():
    plan = _minimal_valid_plan()
    for s in plan["event"]["steps"]:
        if s["id"] == "estado_final_acesa":
            s["startSec"] = 6.0
            s["endSec"] = 7.0
    r = validate_campfire_ignition_plan(plan)
    assert r["valid"] is False
    assert any("estado_final" in p for p in r["problems"])


def test_step_outside_video_fails():
    plan = _minimal_valid_plan()
    plan["durationSec"] = 10.0
    for s in plan["event"]["steps"]:
        if s["id"] == "estado_final_acesa":
            s["endSec"] = 11.5
    r = validate_campfire_ignition_plan(plan)
    assert r["valid"] is False
    assert any("além do vídeo" in p for p in r["problems"])


def test_uncovered_step_fails():
    plan = _minimal_valid_plan()
    plan["shots"] = []
    r = validate_campfire_ignition_plan(plan)
    assert r["valid"] is False
    assert any("não coberta" in p for p in r["problems"])
    assert any("sem shots" in p for p in r["problems"])


def test_overlapping_shots_fail():
    plan = _minimal_valid_plan()
    extra = copy.deepcopy(plan["shots"][0])
    extra["id"] = 3
    extra["startSec"] = 4.0
    extra["endSec"] = 5.5
    plan["shots"] = plan["shots"] + [extra]
    r = validate_campfire_ignition_plan(plan)
    assert r["valid"] is False
    assert any("sobreposição" in p for p in r["problems"])


def test_camera_continuity_fails_when_broken():
    plan = _minimal_valid_plan()
    plan["shots"][1]["cameraStartPos"] = [5.0, 5.0, 5.0]
    r = validate_campfire_ignition_plan(plan)
    assert r["valid"] is False
    assert any("câmera" in p for p in r["problems"])


def test_character_continuity_fails_when_broken():
    plan = _minimal_valid_plan()
    plan["shots"][1]["characters"][0]["position"] = [-1.99, 0.0, 0.55]
    r = validate_campfire_ignition_plan(plan)
    assert r["valid"] is False
    assert any("personagem" in p for p in r["problems"])


def test_night_world_spec_is_dark_and_indoor():
    plan = _minimal_valid_plan()
    shot = plan["shots"][0]
    atm = shot["worldSpec"]["atmosphere"]
    assert atm["isIndoor"] is True
    sky = atm["skyColor"].lower()
    fog = atm["fogColor"].lower()
    assert sky not in ("#87ceeb", "#ffffff", "#fff", "#f8fafc", "#e5e7eb")
    assert fog not in ("#ffffff", "#fff")
    assert atm["fogDensity"] > 0
    gnd = shot["worldSpec"]["ground"]
    assert gnd["primaryColor"].lower().startswith("#")


def test_world_spec_missing_sky_fails():
    plan = _minimal_valid_plan()
    del plan["shots"][0]["worldSpec"]["atmosphere"]["skyColor"]
    r = validate_campfire_ignition_plan(plan)
    assert r["valid"] is False
    assert any("skyColor" in p for p in r["problems"])


def test_world_spec_missing_fog_fails():
    plan = _minimal_valid_plan()
    del plan["shots"][0]["worldSpec"]["atmosphere"]["fogColor"]
    r = validate_campfire_ignition_plan(plan)
    assert r["valid"] is False
    assert any("fogColor" in p for p in r["problems"])


def test_world_spec_missing_ground_fails():
    plan = _minimal_valid_plan()
    del plan["shots"][0]["worldSpec"]["ground"]["primaryColor"]
    r = validate_campfire_ignition_plan(plan)
    assert r["valid"] is False
    assert any("primaryColor" in p for p in r["problems"])


def test_missing_lean_marker_fails():
    plan = _minimal_valid_plan()
    del plan["event"]["timing_markers"]["leanSec"]
    r = validate_campfire_ignition_plan(plan)
    assert r["valid"] is False
    assert any("leanSec" in p for p in r["problems"])


def test_markers_ordered_fails():
    plan = _minimal_valid_plan()
    plan["event"]["timing_markers"]["flameFullSec"] = 5.0  # before flameStart
    r = validate_campfire_ignition_plan(plan)
    assert r["valid"] is False
    assert any("flameFullSec" in p for p in r["problems"])


def test_negative_local_fire_time_fails():
    plan = _minimal_valid_plan()
    plan["shots"][1]["props"][0]["sparkSec"] = -1.2
    r = validate_campfire_ignition_plan(plan)
    assert r["valid"] is False
    assert any("sparkSec" in p for p in r["problems"])


def test_character_catalog_present_for_traveler():
    plan = _minimal_valid_plan()
    catalog = {c["id"]: c for c in plan["charactersCatalog"]}
    assert "traveler" in catalog
    traveler = catalog["traveler"]
    assert traveler["role"] == "traveler"
    assert traveler["shirtColor"].startswith("#")
    for shot in plan["shots"]:
        for cp in shot["characters"]:
            assert cp["characterId"] == "traveler"


def test_walk_pose_exists_in_approach_shot():
    plan = _minimal_valid_plan()
    approach = plan["shots"][0]
    cp = approach["characters"][0]
    assert cp["gesture"] == "walk"
    assert cp["walkEndPosition"] is not None


def test_lean_pose_exists_in_action_shot():
    plan = _minimal_valid_plan()
    action = plan["shots"][1]
    cp = action["characters"][0]
    assert cp["gesture"] == "inspect_lean"
    assert cp["gestureTriggerSec"] == pytest.approx(LEAN_SEC)
    assert cp["expressionAlt"] == "happy"
    assert cp["expressionAltSec"] == pytest.approx(EMBER_SEC)


def test_sparks_in_the_action_shot_are_after_action():
    plan = _minimal_valid_plan()
    markers = plan["event"]["timing_markers"]
    # a sequência de causa→efeito exige que a acción tenha resolvido (leanSec < sparkSec)
    assert markers["leanSec"] < markers["sparkSec"]
    assert markers["sparkSec"] < markers["emberSec"]
    assert markers["emberSec"] < markers["flameStartSec"]
    assert markers["flameStartSec"] < markers["flameFullSec"]


def test_build_and_validate_returns_valid_happy_path():
    r = build_and_validate(12.0)
    assert r["validation"]["valid"] is True
    assert r["validation"]["problems"] == []
    plan = r["plan"]
    assert plan["fps"] == 30
    assert plan["width"] == 1080
    assert plan["height"] == 1920
    assert len(plan["shots"]) == 2
    assert plan["event"]["required_archetypes"] == [CAMPFIRE_ARCHETYPE]
    assert plan["event"]["id"] == "campfire_ignition"
