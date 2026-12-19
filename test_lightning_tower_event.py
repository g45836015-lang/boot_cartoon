#!/usr/bin/env python3
"""Testes do plano do evento visual (torre medieval atingida por um raio:
antacta → tempestade → raio → impacto → danos localizados → fragmentos caem → estado final danificado).

Cobre: sequência completa planejada; raio ausente; tempestade antes da intacta; impacto
antes do raio; danos antes do impacto; fragmentos antes do impacto; estado final antes da
queda; mundo da tempestade ausente/inválido; cobertura pelos shots; validação DETERMINÍSTICA.

Estes testes verificam a ESTRUTURA do plano — não provam qualidade visual. A comprovação
visual vem do render real (remotion render).
"""
import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from src.lightning_tower_event import (
    TOWER_ARCHETYPE,
    ARCHETYPES_SUPPORTED,
    STEPS,
    build_lightning_tower_plan,
    validate_lightning_tower_plan,
    build_and_validate,
)


def _minimal_valid_plan():
    return build_lightning_tower_plan(12.0)


def _find_step(plan, step_id):
    for s in plan["event"]["steps"]:
        if s["id"] == step_id:
            return s
    return None


def test_plan_is_valid():
    plan = _minimal_valid_plan()
    r = validate_lightning_tower_plan(plan)
    assert r["valid"] is True, r["problems"]
    assert r["problems"] == []
    step_ids = [s["id"] for s in plan["event"]["steps"]]
    assert step_ids == [
        "torre_intacta", "tempestade", "raio_atingindo", "impacto",
        "danos_localizados", "queda_fragmentos", "estado_final_danificado",
    ]


def test_plan_steps_are_ordered_and_within_video():
    plan = _minimal_valid_plan()
    times = [(s["startSec"], s["endSec"]) for s in plan["event"]["steps"]]
    for i in range(1, len(times)):
        assert times[i][0] >= times[i - 1][0] - 0.5, times
    final = _find_step(plan, "estado_final_danificado")
    total = plan["durationSec"]
    assert final["endSec"] <= total


def test_tower_archetype_is_engine_backed():
    plan = _minimal_valid_plan()
    used = set()
    for s in plan["shots"]:
        for p in s["props"]:
            assert p.get("type") == "custom_3d", f"archetype prop deve ser custom_3d: {p}"
            used.add(p.get("shape"))
    for t in used:
        assert t in ARCHETYPES_SUPPORTED, f"{t} ausente de ARCHETYPES_SUPPORTED"
    assert TOWER_ARCHETYPE in used


def test_timing_markers_present_and_ordered():
    plan = _minimal_valid_plan()
    m = plan["event"]["timing_markers"]
    for key in ("impactSec", "boltStartSec", "rainStartSec", "damageSec", "fragmentDetachSec"):
        assert key in m, f"timing_markers sem {key}"
    assert 0.0 < m["boltStartSec"] < m["impactSec"]
    assert m["rainStartSec"] < m["impactSec"]
    assert m["impactSec"] < m["damageSec"]
    assert m["impactSec"] < m["fragmentDetachSec"]


def test_missing_step_fails():
    plan = _minimal_valid_plan()
    plan["event"]["steps"] = [s for s in plan["event"]["steps"] if s["id"] != "raio_atingindo"]
    r = validate_lightning_tower_plan(plan)
    assert r["valid"] is False
    assert any("raio_atingindo" in p for p in r["problems"])


def test_storm_before_intact_fails():
    plan = _minimal_valid_plan()
    for s in plan["event"]["steps"]:
        if s["id"] == "tempestade":
            s["startSec"] = -0.1
            s["endSec"] = 0.9
    r = validate_lightning_tower_plan(plan)
    assert r["valid"] is False
    assert any("tempestade" in p for p in r["problems"])


def test_raio_before_storm_fails():
    plan = _minimal_valid_plan()
    for s in plan["event"]["steps"]:
        if s["id"] == "raio_atingindo":
            s["startSec"] = 1.5
            s["endSec"] = 2.2
    r = validate_lightning_tower_plan(plan)
    assert r["valid"] is False
    assert any("raio" in p for p in r["problems"])


def test_impact_before_strike_fails():
    plan = _minimal_valid_plan()
    for s in plan["event"]["steps"]:
        if s["id"] == "impacto":
            s["startSec"] = 3.5
            s["endSec"] = 4.2
    r = validate_lightning_tower_plan(plan)
    assert r["valid"] is False
    assert any("impacto" in p for p in r["problems"])


def test_damage_before_impact_fails():
    plan = _minimal_valid_plan()
    for s in plan["event"]["steps"]:
        if s["id"] == "danos_localizados":
            s["startSec"] = 4.0
            s["endSec"] = 5.2
    r = validate_lightning_tower_plan(plan)
    assert r["valid"] is False
    assert any("danos" in p for p in r["problems"])


def test_fragments_before_impact_fails():
    plan = _minimal_valid_plan()
    for s in plan["event"]["steps"]:
        if s["id"] == "queda_fragmentos":
            s["startSec"] = 4.0
            s["endSec"] = 5.0
    r = validate_lightning_tower_plan(plan)
    assert r["valid"] is False
    assert any("fragmento" in p.lower() for p in r["problems"])


def test_final_before_fragments_fails():
    plan = _minimal_valid_plan()
    for s in plan["event"]["steps"]:
        if s["id"] == "estado_final_danificado":
            s["startSec"] = 6.0
            s["endSec"] = 7.5
    r = validate_lightning_tower_plan(plan)
    assert r["valid"] is False
    assert any("estado_final" in p for p in r["problems"])


def test_step_outside_video_fails():
    plan = _minimal_valid_plan()
    plan["durationSec"] = 10.0
    for s in plan["event"]["steps"]:
        if s["id"] == "estado_final_danificado":
            s["endSec"] = 11.5
    r = validate_lightning_tower_plan(plan)
    assert r["valid"] is False
    assert any("além do vídeo" in p for p in r["problems"])


def test_uncovered_step_fails():
    plan = _minimal_valid_plan()
    plan["shots"] = []
    r = validate_lightning_tower_plan(plan)
    assert r["valid"] is False
    assert any("não coberta" in p for p in r["problems"])
    assert any("sem shots" in p for p in r["problems"])


def test_overlapping_shots_fail():
    plan = _minimal_valid_plan()
    extra = copy.deepcopy(plan["shots"][0])
    extra["id"] = 2
    extra["startSec"] = 3.5
    extra["endSec"] = 5.0
    plan["shots"] = plan["shots"] + [extra]
    r = validate_lightning_tower_plan(plan)
    assert r["valid"] is False
    assert any("sobreposição" in p for p in r["problems"])


def test_world_spec_required_dark_sky():
    plan = _minimal_valid_plan()
    shot = plan["shots"][0]
    sky = shot["worldSpec"]["atmosphere"]["skyColor"].lower()
    # storm sky is a dark slate — never a pure black white/blue and never the default light sky
    assert sky not in ("#87ceeb", "#000000", "#fff", "#ffffff")
    assert shot["worldSpec"]["atmosphere"]["fogColor"]


def test_world_spec_missing_sky_fails():
    plan = _minimal_valid_plan()
    shot = plan["shots"][0]
    del shot["worldSpec"]["atmosphere"]["skyColor"]
    r = validate_lightning_tower_plan(plan)
    assert r["valid"] is False
    assert any("skyColor" in p for p in r["problems"])


def test_world_spec_missing_fog_fails():
    plan = _minimal_valid_plan()
    shot = plan["shots"][0]
    del shot["worldSpec"]["atmosphere"]["fogColor"]
    r = validate_lightning_tower_plan(plan)
    assert r["valid"] is False
    assert any("fogColor" in p for p in r["problems"])


def test_world_spec_missing_ground_color_fails():
    plan = _minimal_valid_plan()
    shot = plan["shots"][0]
    del shot["worldSpec"]["ground"]["primaryColor"]
    r = validate_lightning_tower_plan(plan)
    assert r["valid"] is False
    assert any("primaryColor" in p for p in r["problems"])


def test_missing_impact_marker_fails():
    plan = _minimal_valid_plan()
    del plan["event"]["timing_markers"]["impactSec"]
    r = validate_lightning_tower_plan(plan)
    assert r["valid"] is False
    assert any("impactSec" in p for p in r["problems"])


def test_markers_ordered_fails():
    plan = _minimal_valid_plan()
    plan["event"]["timing_markers"]["damageSec"] = 4.5  # before impact
    r = validate_lightning_tower_plan(plan)
    assert r["valid"] is False
    assert any("damageSec" in p for p in r["problems"])


def test_build_and_validate_returns_valid_happy_path():
    r = build_and_validate(12.0)
    assert r["validation"]["valid"] is True
    assert r["validation"]["problems"] == []
    plan = r["plan"]
    assert plan["fps"] == 30
    assert plan["width"] == 1080
    assert plan["height"] == 1920
    assert len(plan["shots"]) == 1
    assert plan["event"]["required_archetypes"] == [TOWER_ARCHETYPE]
    assert plan["event"]["id"] == "lightning_tower_strike"
