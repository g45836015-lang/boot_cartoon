#!/usr/bin/env python3
"""Teste: o pipeline aprendeu as lições do v10?
Usa o scene_plan REAL do v9 (original) e o v10 (melhorado).

Standalone:  python3 test_pipeline_learning.py
Pytest:      pytest test_pipeline_learning.py
"""
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent  # caminho portável (resolve pelo próprio arquivo)
sys.path.insert(0, str(ROOT))

# Stub do voice_engine (só precisamos dos dataclasses; edge_tts não é usado aqui)
import types
from dataclasses import dataclass as _dc
_ve = types.ModuleType("src.voice_engine")
@_dc
class SentenceWindow:
    start: float = 0.0
    end: float = 0.0
    text: str = ""
@_dc
class WordTiming:
    word: str = ""
    start: float = 0.0
    end: float = 0.0
_ve.SentenceWindow = SentenceWindow
_ve.WordTiming = WordTiming
sys.modules["src.voice_engine"] = _ve

from src.storyboard_director import _validate_and_fix_geometry, inject_final_cta, SAFE_CHIP_POS_BY_ENV, CTA_ENDCARD_POS
from src.quality_gate_3d import check_wyhiwys_gaps, _has_final_cta

# Restore the real module: edge_tts may be unavailable in offline envs for these
# legacy tests, but the stub must not leak into other test modules that import
# main (e.g. test_publication_integrity / test_repair_flow_integration).
sys.modules.pop("src.voice_engine", None)

v9 = json.loads((ROOT / "engine_3d/public/scene_plan_v9_original.json").read_text(encoding="utf-8"))
v10 = json.loads((ROOT / "engine_3d/public/scene_plan_v10.json").read_text(encoding="utf-8"))


def test_v9_gaps_detected():
    """T1: v9 ORIGINAL deve ter >= 1 gap detectado e nenhum CTA final."""
    gaps9 = check_wyhiwys_gaps(v9)
    cta9 = _has_final_cta(v9["shots"][-1])
    assert len(gaps9) >= 1, "deveria detectar ao menos o gap 'placas' do v9"
    assert not cta9, "v9 não tem CTA — detector deve confirmar ausência"


def test_v10_passes_clean():
    """T2: v10 MELHORADO deve passar (0 gaps + CTA)."""
    gaps10 = check_wyhiwys_gaps(v10)
    cta10 = _has_final_cta(v10["shots"][-1])
    assert gaps10 == [], "v10 não deveria ter gaps"
    assert cta10, "v10 deveria ter CTA"


def test_chip_reanchor_by_environment_v9():
    """T3: o validador reancora a posição segura dos chips por ambiente."""
    sh_test = copy.deepcopy(v9["shots"])
    by_id = {s["id"]: s for s in sh_test}
    chip = lambda: {"style": "sign_board", "title": "TESTE", "subtitle": "", "position": [0.0, 3.22, 0.25], "triggerSec": 15.0}
    chip_b = lambda: {"style": "sign_board", "title": "TESTE_B", "subtitle": "", "position": [0.0, 3.22, 0.25], "triggerSec": 15.0}
    by_id[5]["environment"] = "mansion_exterior"; by_id[5]["infoProps"] = [chip()]
    by_id[8]["environment"] = "market_square";    by_id[8]["infoProps"] = [chip()]
    by_id[9]["environment"] = "bank_counter";     by_id[9]["infoProps"] = [chip_b()]
    out = _validate_and_fix_geometry(sh_test)
    m = {s["id"]: s for s in out}
    assert m[5]["infoProps"][0]["position"] == SAFE_CHIP_POS_BY_ENV["mansion_exterior"]
    assert m[8]["infoProps"][0]["position"] == SAFE_CHIP_POS_BY_ENV["market_square"]
    assert m[9]["infoProps"][0]["position"] == SAFE_CHIP_POS_BY_ENV["bank_counter"]


def test_pan_safety_v9():
    """T4: cash_bundle na borda em pan_right deve encaixar dentro dos limites."""
    sh_test = copy.deepcopy(v9["shots"])
    by_id = {s["id"]: s for s in sh_test}
    chip = lambda: {"style": "sign_board", "title": "TESTE", "subtitle": "", "position": [0.0, 3.22, 0.25], "triggerSec": 15.0}
    by_id[8]["environment"] = "market_square"; by_id[8]["infoProps"] = [chip()]
    out = _validate_and_fix_geometry(sh_test)
    m = {s["id"]: s for s in out}
    assert m[8]["props"][0]["position"][0] <= 0.62


def test_cta_auto_injected_last_shot_v9():
    """T5: CTA automático injetado no último shot do v9 (idempotente)."""
    sh_cta = copy.deepcopy(v9["shots"])
    inject_final_cta(sh_cta, v9.get("language", "pt"))
    last = sh_cta[-1]["infoProps"][-1]
    assert last["title"] == "INSCREVA-SE!"
    assert last["position"] == CTA_ENDCARD_POS
    assert sh_cta[-1]["startSec"] + 0.3 <= last["triggerSec"] <= sh_cta[-1]["endSec"]
    inject_final_cta(sh_cta, "pt")  # idempotente
    n_cta = sum(1 for ip in sh_cta[-1]["infoProps"] if "inscreva" in ip["title"].lower())
    assert n_cta == 1


def test_scales_with_healthy_limits():
    """T6: escala com limites sanos (9.5 -> 3.0; scale inválida -> None)."""
    sh_sc = copy.deepcopy(v9["shots"][:1])
    sh_sc[0]["props"].append({"type": "globe", "position": [0.5, 0.0, 0.0], "scale": 9.5})
    sh_sc[0]["props"].append({"type": "globe", "position": [0.5, 0.0, 0.0], "scale": "quebra"})
    out_sc = _validate_and_fix_geometry(sh_sc)
    globes = [p for p in out_sc[0]["props"] if p["type"] == "globe"]
    scales = [g.get("scale") for g in globes]
    assert 3.0 in scales, "scale 9.5 deveria virar 3.0"
    assert None in scales, "scale inválida deveria ser removida"


if __name__ == "__main__":
    test_v9_gaps_detected()
    test_v10_passes_clean()
    test_chip_reanchor_by_environment_v9()
    test_pan_safety_v9()
    test_cta_auto_injected_last_shot_v9()
    test_scales_with_healthy_limits()
    print("🏆 TODOS OS TESTES PASSARAM")
