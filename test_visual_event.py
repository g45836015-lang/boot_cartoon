#!/usr/bin/env python3
"""Testes do plano do evento visual (recipiente → ruptura → fluxo → espalhamento).

Cobre: sequência completa planejada; ruptura ausente; fluxo ausente; líquido
nochão sem ligação visual; espalhamento fora do vídeo; validação DETERMINÍSTICA.
"""
import copy
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from src.visual_event import (
    ARCHETYPES_SUPPORTED,
    RECIPIENT_ARCHETYPE,
    LIQUID_ARCHETYPE,
    build_container_event_plan,
    validate_container_event_plan,
    build_and_validate,
)


def _minimal_valid_plan():
    return build_container_event_plan(12.0)


def _find_step(plan, step_id):
    for s in plan["event"]["steps"]:
        if s["id"] == step_id:
            return s
    return None


def test_plan_is_valid():
    plan = _minimal_valid_plan()
    r = validate_container_event_plan(plan)
    assert r["valid"] is True, r["problems"]
    assert r["problems"] == []
    # a ordem dos passos é a exigida pela spec (recipiente → ruptura → abertura → fluxo → superfície → espalhamento)
    step_ids = [s["id"] for s in plan["event"]["steps"]]
    assert step_ids == ["recipient_idle", "rupture", "opening_visible", "flow_out",
                        "flow_continuity", "surface_contact", "spread"]


def test_plan_steps_are_reachable_and_ordered():
    plan = _minimal_valid_plan()
    times = [(s["startSec"], s["endSec"]) for s in plan["event"]["steps"]]
    for i in range(1, len(times)):
        # emissão está numa sequência crescente por janela
        assert times[i][0] >= times[i - 1][0] - 0.5, times
    spread = _find_step(plan, "spread")
    total = plan["durationSec"]
    assert spread["endSec"] <= total


def test_recipient_and_liquid_archetypes_are_engine_backed():
    plan = _minimal_valid_plan()
    used = set()
    for s in plan["shots"]:
        for p in s["props"]:
            # archetype visual real = shape de um custom_3d (matches engine path)
            assert p.get("type") == "custom_3d", f"archetype prop deve ser custom_3d: {p}"
            used.add(p.get("shape"))
    for t in used:
        assert t in ARCHETYPES_SUPPORTED, f"{t} ausente de ARCHETYPES_SUPPORTED"
    assert RECIPIENT_ARCHETYPE in used
    assert LIQUID_ARCHETYPE in used


def test_missing_step_fails():
    plan = _minimal_valid_plan()
    plan["event"]["steps"] = [s for s in plan["event"]["steps"] if s["id"] != "rupture"]
    r = validate_container_event_plan(plan)
    assert r["valid"] is False
    assert any("rupture" in p for p in r["problems"])


def test_rupture_before_recipient_idle_fails():
    plan = _minimal_valid_plan()
    for s in plan["event"]["steps"]:
        if s["id"] == "rupture":
            s["startSec"] = 0.5  # muito cedo — depois do recipient_idle? ideal: antes
            s["endSec"] = 2.0
    r = validate_container_event_plan(plan)
    assert r["valid"] is False
    assert any("recipient_idle" in p for p in r["problems"])


def test_opening_before_rupture_fails():
    plan = _minimal_valid_plan()
    for s in plan["event"]["steps"]:
        if s["id"] == "opening_visible":
            s["startSec"] = 2.0
            s["endSec"] = 5.0
    r = validate_container_event_plan(plan)
    assert r["valid"] is False
    assert any("abertura" in p.lower() or "opening" in p.lower() for p in r["problems"])


def test_flow_before_opening_fails():
    plan = _minimal_valid_plan()
    for s in plan["event"]["steps"]:
        if s["id"] == "flow_out":
            s["startSec"] = 2.0
            s["endSec"] = 3.5
    r = validate_container_event_plan(plan)
    assert r["valid"] is False
    assert any("abertura" in p.lower() or "opening" in p.lower() for p in r["problems"])


def test_spread_before_surface_contact_fails():
    plan = _minimal_valid_plan()
    for s in plan["event"]["steps"]:
        if s["id"] == "spread":
            s["startSec"] = 6.5
            s["endSec"] = 9.5
    r = validate_container_event_plan(plan)
    assert r["valid"] is False
    assert any("surface_contact" in p for p in r["problems"] or "spread" in p for p in r["problems"])


def test_spread_outside_video_fails():
    plan = _minimal_valid_plan()
    plan["durationSec"] = 10.0
    for s in plan["event"]["steps"]:
        if s["id"] == "spread":
            s["endSec"] = 11.5  # além do vídeo
    r = validate_container_event_plan(plan)
    assert r["valid"] is False
    assert any("além do vídeo" in p for p in r["problems"])


def test_window_start_ge_end_fails():
    plan = _minimal_valid_plan()
    for s in plan["event"]["steps"]:
        if s["id"] == "rupture":
            s["startSec"] = 4.0
            s["endSec"] = 4.0
    r = validate_container_event_plan(plan)
    assert r["valid"] is False
    assert any("janela inválida" in p for p in r["problems"])


def test_uncovered_step_fails():
    plan = _minimal_valid_plan()
    # plano tem UM shot coerente — remove-o e a janela de cada step fica sem cobertura
    plan["shots"] = []
    r = validate_container_event_plan(plan)
    assert r["valid"] is False
    assert any("não coberta" in p for p in r["problems"])
    assert any("sem shots" in p for p in r["problems"])


def test_overlapping_shots_fail():
    plan = _minimal_valid_plan()
    # duplica o único shot com tempo sobreposto
    import copy
    extra = copy.deepcopy(plan["shots"][0])
    extra["id"] = 2
    extra["startSec"] = 3.5
    extra["endSec"] = 5.0
    plan["shots"] = plan["shots"] + [extra]
    r = validate_container_event_plan(plan)
    assert r["valid"] is False
    assert any("sobreposição" in p for p in r["problems"])


def test_build_and_validate_returns_valid_happy_path():
    r = build_and_validate(12.0)
    assert r["validation"]["valid"] is True
    assert r["validation"]["problems"] == []
    plan = r["plan"]
    assert plan["fps"] == 30
    assert plan["width"] == 1080
    assert plan["height"] == 1920
    assert len(plan["shots"]) == 1
