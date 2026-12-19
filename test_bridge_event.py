#!/usr/bin/env python3
"""Testes do plano do evento visual (ponte de madeira: intacta → cedendo → ruptura →
queda → impacto na água → consequência).

Cobre: sequência completa planejada; ruptura ausente; perda de estabilidade antes da
rup­tura; queda antes da ruptura; impacto antes da queda; consequência antes do impacto;
mundo do rio ausente/inválido; cobertura pelos shots; validação DETERMINÍSTICA.
"""
import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from src.bridge_event import (
    BRIDGE_ARCHETYPE,
    ARCHETYPES_SUPPORTED,
    build_bridge_event_plan,
    validate_bridge_event_plan,
    build_and_validate,
)


def _minimal_valid_plan():
    return build_bridge_event_plan(12.0)


def _find_step(plan, step_id):
    for s in plan["event"]["steps"]:
        if s["id"] == step_id:
            return s
    return None


def test_plan_is_valid():
    plan = _minimal_valid_plan()
    r = validate_bridge_event_plan(plan)
    assert r["valid"] is True, r["problems"]
    assert r["problems"] == []
    step_ids = [s["id"] for s in plan["event"]["steps"]]
    assert step_ids == ["ponte_intacta", "estrutura_cedendo", "ruptura", "queda", "impacto_na_agua", "consequencia"]


def test_plan_steps_are_ordered_and_within_video():
    plan = _minimal_valid_plan()
    times = [(s["startSec"], s["endSec"]) for s in plan["event"]["steps"]]
    for i in range(1, len(times)):
        assert times[i][0] >= times[i - 1][0] - 0.5, times
    consequence = _find_step(plan, "consequencia")
    total = plan["durationSec"]
    assert consequence["endSec"] <= total


def test_bridge_archetype_is_engine_backed():
    plan = _minimal_valid_plan()
    used = set()
    for s in plan["shots"]:
        for p in s["props"]:
            assert p.get("type") == "custom_3d", f"archetype prop deve ser custom_3d: {p}"
            used.add(p.get("shape"))
    for t in used:
        assert t in ARCHETYPES_SUPPORTED, f"{t} ausente de ARCHETYPES_SUPPORTED"
    assert BRIDGE_ARCHETYPE in used


def test_missing_step_fails():
    plan = _minimal_valid_plan()
    plan["event"]["steps"] = [s for s in plan["event"]["steps"] if s["id"] != "ruptura"]
    r = validate_bridge_event_plan(plan)
    assert r["valid"] is False
    assert any("ruptura" in p for p in r["problems"])


def test_rupture_before_intact_fails():
    plan = _minimal_valid_plan()
    for s in plan["event"]["steps"]:
        if s["id"] == "ruptura":
            s["startSec"] = 1.0
            s["endSec"] = 2.2
    r = validate_bridge_event_plan(plan)
    assert r["valid"] is False
    assert any("ruptura" in p for p in r["problems"])


def test_queda_before_rupture_fails():
    plan = _minimal_valid_plan()
    for s in plan["event"]["steps"]:
        if s["id"] == "queda":
            s["startSec"] = 4.0
            s["endSec"] = 4.4
    r = validate_bridge_event_plan(plan)
    assert r["valid"] is False
    assert any("queda" in p.lower() for p in r["problems"])


def test_impacto_before_queda_fails():
    plan = _minimal_valid_plan()
    for s in plan["event"]["steps"]:
        if s["id"] == "impacto_na_agua":
            s["startSec"] = 5.6
            s["endSec"] = 6.0
    r = validate_bridge_event_plan(plan)
    assert r["valid"] is False
    assert any("queda" in p.lower() or "impacto" in p.lower() for p in r["problems"])


def test_consequencia_before_impacto_fails():
    plan = _minimal_valid_plan()
    for s in plan["event"]["steps"]:
        if s["id"] == "consequencia":
            s["startSec"] = 6.3
            s["endSec"] = 7.5
    r = validate_bridge_event_plan(plan)
    assert r["valid"] is False
    assert any("consequ" in p.lower() for p in r["problems"])


def test_step_outside_video_fails():
    plan = _minimal_valid_plan()
    plan["durationSec"] = 10.0
    for s in plan["event"]["steps"]:
        if s["id"] == "consequencia":
            s["endSec"] = 11.5
    r = validate_bridge_event_plan(plan)
    assert r["valid"] is False
    assert any("além do vídeo" in p for p in r["problems"])


def test_window_start_ge_end_fails():
    plan = _minimal_valid_plan()
    for s in plan["event"]["steps"]:
        if s["id"] == "queda":
            s["startSec"] = 5.4
            s["endSec"] = 5.4
    r = validate_bridge_event_plan(plan)
    assert r["valid"] is False
    assert any("janela inválida" in p for p in r["problems"])


def test_uncovered_step_fails():
    plan = _minimal_valid_plan()
    plan["shots"] = []
    r = validate_bridge_event_plan(plan)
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
    r = validate_bridge_event_plan(plan)
    assert r["valid"] is False
    assert any("sobreposição" in p for p in r["problems"])


def test_world_spec_required_water_pattern():
    plan = _minimal_valid_plan()
    shot = plan["shots"][0]
    shot["worldSpec"]["ground"]["pattern"] = "plain"
    r = validate_bridge_event_plan(plan)
    assert r["valid"] is True  # warns, doesn't fail
    assert any("water_waves" in w for w in r["warnings"])


def test_world_spec_missing_sky_fails():
    plan = _minimal_valid_plan()
    shot = plan["shots"][0]
    del shot["worldSpec"]["atmosphere"]["skyColor"]
    r = validate_bridge_event_plan(plan)
    assert r["valid"] is False
    assert any("skyColor" in p for p in r["problems"])


def test_world_spec_missing_ground_color_fails():
    plan = _minimal_valid_plan()
    shot = plan["shots"][0]
    del shot["worldSpec"]["ground"]["primaryColor"]
    r = validate_bridge_event_plan(plan)
    assert r["valid"] is False
    assert any("primaryColor" in p for p in r["problems"])


def test_build_and_validate_returns_valid_happy_path():
    r = build_and_validate(12.0)
    assert r["validation"]["valid"] is True
    assert r["validation"]["problems"] == []
    plan = r["plan"]
    assert plan["fps"] == 30
    assert plan["width"] == 1080
    assert plan["height"] == 1920
    assert len(plan["shots"]) == 1
    assert plan["event"]["required_archetypes"] == [BRIDGE_ARCHETYPE]
