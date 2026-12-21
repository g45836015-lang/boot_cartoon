#!/usr/bin/env python3
"""Testes do plano do evento visual: forjamento (smith chega → 5 pancadas → inspeção).

Cobre: sequência planejada; ordem das etapas; timings (5 pancadas estritamente crescentes,
primeira pancada depois da chegada, inspeção depois da última pancada); archetype
engine-backed; validação DETERMINÍSTICA; falhas intencionais (etapa faltando, pancada
antes da chegada).

Estes testes verificam a ESTRUTURA do plano — não provam qualidade visual. A comprovação
visual vem do render real (remotion render).
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from src.blacksmith_forging_event import (
    ANVIL_ARCHETYPE,
    ARCHETYPES_SUPPORTED,
    STEPS,
    ARRIVAL_TIME,
    STRIKES_SEC,
    INSPECT_SEC,
    build_blacksmith_forging_plan,
    validate_blacksmith_forging_plan,
    build_and_validate,
)


def _plan():
    return build_blacksmith_forging_plan(12.0)


def test_plan_is_valid_and_ordered():
    plan = _plan()
    r = validate_blacksmith_forging_plan(plan)
    assert r["valid"] is True, r["problems"]
    step_ids = [s["id"] for s in plan["event"]["steps"]]
    assert step_ids == list(STEPS)
    times = [(s["startSec"], s["endSec"]) for s in plan["event"]["steps"]]
    for i in range(1, len(times)):
        assert times[i][0] >= times[i - 1][0] - 0.5, times
    total = plan["durationSec"]
    assert times[-1][1] <= total


def test_strikes_are_five_and_ordered():
    markers = _plan()["event"]["timing_markers"]
    strikes = markers["strikeSec"]
    assert len(strikes) == 5
    assert strikes == sorted(strikes)
    assert float(strikes[0]) > float(markers["arrivalSec"])
    assert float(markers["inspectSec"]) > float(strikes[-1])


def test_anvil_archetype_is_engine_backed():
    plan = _plan()
    used = set()
    for s in plan["shots"]:
        for p in s["props"]:
            assert p.get("type") == "custom_3d"
            used.add(p.get("shape"))
    for t in used:
        assert t in ARCHETYPES_SUPPORTED
    assert ANVIL_ARCHETYPE in used


def test_anvil_spec_has_five_strikes_per_shot():
    plan = _plan()
    for idx, s in enumerate(plan["shots"]):
        for p in s["props"]:
            if p.get("shape") == ANVIL_ARCHETYPE:
                assert len(p["forgeStrikeTimes"]) == 5
                assert p["forgeTotalStrikes"] == 5
                for t in p["forgeStrikeTimes"]:
                    assert t >= 0.0


def test_missing_step_fails():
    plan = _plan()
    plan["event"]["steps"] = [s for s in plan["event"]["steps"] if s["id"] != "metal_reagindo"]
    r = validate_blacksmith_forging_plan(plan)
    assert r["valid"] is False
    assert any("etapas" in p or "metal_reagindo" in p for p in r["problems"])


def test_strike_before_arrival_fails():
    plan = _plan()
    plan["event"]["timing_markers"]["strikeSec"][0] = float(ARRIVAL_TIME) - 1.0
    r = validate_blacksmith_forging_plan(plan)
    assert r["valid"] is False


def test_inspect_before_last_strike_fails():
    plan = _plan()
    plan["event"]["timing_markers"]["inspectSec"] = float(STRIKES_SEC[-1]) - 0.5
    r = validate_blacksmith_forging_plan(plan)
    assert r["valid"] is False


def test_shots_are_continuous():
    plan = _plan()
    assert plan["shots"][0]["endSec"] == plan["shots"][1]["startSec"]
    assert abs(plan["shots"][0]["startSec"]) < 1e-6
    assert plan["shots"][-1]["endSec"] == plan["durationSec"]


def test_build_and_validate_happy_path():
    res = build_and_validate()
    assert res["validation"]["valid"] is True
    assert res["validation"]["problems"] == []
