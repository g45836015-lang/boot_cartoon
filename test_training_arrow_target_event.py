#!/usr/bin/env python3
"""Testes do plano do evento visual: treino com arco (mira → voo → impacto).

Cobre: sequência planejada; ordem das etapas; timings (lançamento depois da chegada,
flightSec > 0, hit = launch + flight); archetypes engine-backed; validação DETERMINÍSTICA;
falhas intencionais (etapa faltando, flightSec = 0, hit fora da janela).

Estes testes verificam a ESTRUTURA do plano — não provam qualidade visual. A comprovação
visual vem do render real (remotion render).
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from src.training_arrow_target_event import (
    ARROW_ARCHETYPE,
    TARGET_ARCHETYPE,
    ARCHETYPES_SUPPORTED,
    STEPS,
    ARRIVAL_TIME,
    ARROW_LAUNCH_SEC,
    TARGET_HIT_SEC,
    ARROW_FLIGHT,
    build_training_arrow_target_plan,
    validate_training_arrow_target_plan,
    build_and_validate,
)


def _plan():
    return build_training_arrow_target_plan(12.0)


def test_plan_is_valid_and_ordered():
    plan = _plan()
    r = validate_training_arrow_target_plan(plan)
    assert r["valid"] is True, r["problems"]
    step_ids = [s["id"] for s in plan["event"]["steps"]]
    assert step_ids == list(STEPS)
    times = [(s["startSec"], s["endSec"]) for s in plan["event"]["steps"]]
    for i in range(1, len(times)):
        assert times[i][0] >= times[i - 1][0] - 0.5, times
    total = plan["durationSec"]
    assert times[-1][1] <= total


def test_launch_and_hit_markers():
    markers = _plan()["event"]["timing_markers"]
    assert float(markers["launchSec"]) > float(markers["arrivalSec"])
    assert float(markers["hitSec"]) == pytest.approx(
        float(markers["launchSec"]) + float(markers["flightSec"]), abs=0.001
    )
    assert float(markers["flightSec"]) > 0.0
    assert float(markers["hitSec"]) < _plan()["durationSec"]


def test_archetypes_are_engine_backed():
    plan = _plan()
    used = set()
    for s in plan["shots"]:
        for p in s["props"]:
            assert p.get("type") == "custom_3d"
            used.add(p.get("shape"))
    for t in used:
        assert t in ARCHETYPES_SUPPORTED
    assert ARROW_ARCHETYPE in used
    assert TARGET_ARCHETYPE in used


def test_arrow_flight_is_perceptible():
    plan = _plan()
    for idx, s in enumerate(plan["shots"]):
        for p in s["props"]:
            if p.get("shape") != ARROW_ARCHETYPE:
                continue
            assert p["arrowFlightSec"] == pytest.approx(ARROW_FLIGHT, abs=0.001)
            assert p["arrowFlightSec"] >= 1.0
            assert len(p["arrowDelta"]) == 3


def test_missing_step_fails():
    plan = _plan()
    plan["event"]["steps"] = [s for s in plan["event"]["steps"] if s["id"] != "impacto_no_alvo"]
    r = validate_training_arrow_target_plan(plan)
    assert r["valid"] is False
    assert any("etapas" in p or "impacto_no_alvo" in p for p in r["problems"])


def test_flight_sec_zero_fails():
    plan = _plan()
    plan["event"]["timing_markers"]["flightSec"] = 0.0
    r = validate_training_arrow_target_plan(plan)
    assert r["valid"] is False


def test_hit_beyond_launch_flight_fails():
    plan = _plan()
    markers = plan["event"]["timing_markers"]
    markers["hitSec"] = float(markers["launchSec"]) + float(markers["flightSec"]) + 0.6
    r = validate_training_arrow_target_plan(plan)
    assert r["valid"] is False


def test_shots_are_continuous():
    plan = _plan()
    assert plan["shots"][0]["endSec"] == plan["shots"][1]["startSec"]
    assert plan["shots"][-1]["endSec"] == plan["durationSec"]


def test_build_and_validate_happy_path():
    res = build_and_validate()
    assert res["validation"]["valid"] is True
    assert res["validation"]["problems"] == []
