#!/usr/bin/env python3
"""Testes do plano do evento visual: besta ataca o viajante (aproxima → prepara → investe → derruba).

Cobre: sequência planejada; ordem das etapas; timing markers (approach < shot2 < lunge < fall);
archetype engine-backed (creature_beast); validação DETERMINÍSTICA; falhas intencionais
(etapa faltando, lunge depois do fall, disparo inválido).

Estes testes verificam a ESTRUTURA do plano — não provam qualidade visual. A comprovação
visual vem do render real (remotion render).
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from src.beast_attack_event import (
    CREATURE_ARCHETYPE,
    ARCHETYPES_SUPPORTED,
    STEPS,
    SHOT2_START,
    APPROACH_END,
    LUNGE_ABS,
    FALL_ABS,
    build_beast_attack_plan,
    validate_beast_attack_plan,
    build_and_validate,
)


def _plan():
    return build_beast_attack_plan(12.0)


def test_plan_is_valid_and_ordered():
    plan = _plan()
    r = validate_beast_attack_plan(plan)
    assert r["valid"] is True, r["problems"]
    step_ids = [s["id"] for s in plan["event"]["steps"]]
    assert step_ids == list(STEPS)
    times = [(s["startSec"], s["endSec"]) for s in plan["event"]["steps"]]
    for i in range(1, len(times)):
        assert times[i][0] >= times[i - 1][0] - 0.5, times
    total = plan["durationSec"]
    assert times[-1][1] <= total


def test_creature_archetype_is_engine_backed():
    plan = _plan()
    used = set()
    for s in plan["shots"]:
        for p in s["props"]:
            assert p.get("type") == "custom_3d"
            used.add(p.get("shape"))
    assert CREATURE_ARCHETYPE in used
    for t in used:
        assert t in ARCHETYPES_SUPPORTED


def test_marker_order_approach_shot2_lunge_fall():
    markers = _plan()["event"]["timing_markers"]
    assert float(markers["approachEndSec"]) < float(markers["shot2StartSec"])
    assert float(markers["lungeSec"]) > float(markers["shot2StartSec"])
    assert float(markers["fallSec"]) > float(markers["lungeSec"])
    assert float(markers["lungeSec"]) < _plan()["durationSec"]


def test_creature_spec_has_prep_lunge_and_extension():
    plan = _plan()
    for idx, s in enumerate(plan["shots"]):
        for p in s["props"]:
            if p.get("shape") != CREATURE_ARCHETYPE:
                continue
            assert p["prepSec"] is not None
            assert p["lungeSec"] is not None
            assert p["lungeExt"] is not None and p["lungeExt"] > 0
            assert p["lungeSec"] > p["prepSec"]


def test_missing_step_fails():
    plan = _plan()
    plan["event"]["steps"] = [s for s in plan["event"]["steps"] if s["id"] != "besta_investe"]
    r = validate_beast_attack_plan(plan)
    assert r["valid"] is False
    assert any("etapas" in p or "besta_investe" in p for p in r["problems"])


def test_fall_before_lunge_fails():
    plan = _plan()
    plan["event"]["timing_markers"]["fallSec"] = float(plan["event"]["timing_markers"]["lungeSec"]) - 0.4
    r = validate_beast_attack_plan(plan)
    assert r["valid"] is False


def test_creature_prop_missing_fails():
    plan = _plan()
    plan["shots"][0]["props"] = [p for p in plan["shots"][0]["props"] if p.get("shape") != CREATURE_ARCHETYPE]
    r = validate_beast_attack_plan(plan)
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
