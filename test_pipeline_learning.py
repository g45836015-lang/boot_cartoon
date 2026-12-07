#!/usr/bin/env python3
"""Teste: o pipeline aprendeu as lições do v10?
Usa o scene_plan REAL do v9 (original) e o v10 (melhorado)."""
import json, sys, copy
from pathlib import Path

ROOT = Path("/home/user/analysis/cartoon-3d-factory")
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

v9 = json.loads((ROOT / "engine_3d/public/scene_plan_v9_original.json").read_text(encoding="utf-8"))
v10 = json.loads((ROOT / "engine_3d/public/scene_plan.json").read_text(encoding="utf-8"))

print("=" * 64)
print("TESTE 1 — Gap detector WYHIWYS no v9 ORIGINAL (deve achar gaps)")
print("=" * 64)
gaps9 = check_wyhiwys_gaps(v9)
penalty9 = min(4.5, 1.5 * len(gaps9))
cta9 = _has_final_cta(v9["shots"][-1])
for g in gaps9:
    print(f"  GAP shot {g['shot_id']} @ {g['timeSec']}s: '{g['word']}'")
print(f"  total gaps={len(gaps9)} penalidade p5=-{penalty9} | CTA final: {cta9} (penalidade -1.0 se ausente)")
assert len(gaps9) >= 1, "deveria detectar ao menos o gap 'placas' do v9"
assert not cta9, "v9 não tem CTA — detector deve confirmar ausência"

print()
print("=" * 64)
print("TESTE 2 — v10 MELHORADO (deve passar: 0 gaps + CTA)")
print("=" * 64)
gaps10 = check_wyhiwys_gaps(v10)
cta10 = _has_final_cta(v10["shots"][-1])
print(f"  gaps={gaps10} | CTA final: {cta10}")
assert gaps10 == [], "v10 não deveria ter gaps"
assert cta10, "v10 deveria ter CTA"
score_v9 = 95.37 - penalty9 - (0.0 if cta9 else 1.0)
print(f"  Score v9 recalculado com o novo gate: {score_v9} (antes 95.37, threshold 95.0)")

print()
print("=" * 64)
print("TESTE 3 — Validador reancora chips por ambiente (plano v9)")
print("=" * 64)
sh_test = copy.deepcopy(v9["shots"])
by_id = {s["id"]: s for s in sh_test}
chip = lambda: {"style":"sign_board","title":"TESTE","subtitle":"","position":[0.0,3.22,0.25],"triggerSec":15.0}
by_id[5]["environment"] = "mansion_exterior"; by_id[5]["infoProps"] = [chip()]
by_id[8]["environment"] = "market_square";    by_id[8]["infoProps"] = [chip()]
by_id[9]["environment"] = "bank_counter";     by_id[9]["infoProps"] = [chip()]
out = _validate_and_fix_geometry(sh_test)
m = {s["id"]: s for s in out}
print(f"  mansion_exterior -> {m[5]['infoProps'][0]['position']}  (esperado {SAFE_CHIP_POS_BY_ENV['mansion_exterior']})")
print(f"  market_square    -> {m[8]['infoProps'][0]['position']}  (esperado {SAFE_CHIP_POS_BY_ENV['market_square']})")
print(f"  bank_counter     -> {m[9]['infoProps'][0]['position']}  (esperado {SAFE_CHIP_POS_BY_ENV['bank_counter']})")
assert m[5]["infoProps"][0]["position"] == SAFE_CHIP_POS_BY_ENV["mansion_exterior"]
assert m[8]["infoProps"][0]["position"] == SAFE_CHIP_POS_BY_ENV["market_square"]
assert m[9]["infoProps"][0]["position"] == SAFE_CHIP_POS_BY_ENV["bank_counter"]

print()
print("=" * 64)
print("TESTE 4 — Pan-safety: cash_bundle na borda em pan_right (caso real do v9)")
print("=" * 64)
print(f"  shot id=8 (pan_right) cash x: 0.95 -> {m[8]['props'][0]['position'][0]}  (esperado <= 0.62)")
assert m[8]["props"][0]["position"][0] <= 0.62

print()
print("=" * 64)
print("TESTE 5 — CTA automático injetado no último shot do v9")
print("=" * 64)
sh_cta = copy.deepcopy(v9["shots"])
inject_final_cta(sh_cta, v9.get("language", "pt"))
last = sh_cta[-1]["infoProps"][-1]
print(f"  CTA: title={last['title']!r} sub={last['subtitle']!r} pos={last['position']} trigger={last['triggerSec']}s (shot {sh_cta[-1]['startSec']}-{sh_cta[-1]['endSec']}s)")
assert last["title"] == "INSCREVA-SE!"
assert last["position"] == CTA_ENDCARD_POS
assert sh_cta[-1]["startSec"] + 0.3 <= last["triggerSec"] <= sh_cta[-1]["endSec"]
inject_final_cta(sh_cta, "pt")  # idempotente?
n_cta = sum(1 for ip in sh_cta[-1]["infoProps"] if "inscreva" in ip["title"].lower())
print(f"  re-injeção: {n_cta} CTA no último shot (idempotente: {n_cta == 1})")
assert n_cta == 1

print()
print("=" * 64)
print("TESTE 6 — Escala com limites sanos")
print("=" * 64)
sh_sc = copy.deepcopy(v9["shots"][:1])
sh_sc[0]["props"].append({"type": "globe", "position": [0.5, 0.0, 0.0], "scale": 9.5})
sh_sc[0]["props"].append({"type": "globe", "position": [0.5, 0.0, 0.0], "scale": "quebra"})
out_sc = _validate_and_fix_geometry(sh_sc)
globes = [p for p in out_sc[0]["props"] if p["type"] == "globe"]
scales = [g.get("scale") for g in globes]
print(f"  globes após validador: {scales}")
assert 3.0 in scales, "scale 9.5 deveria virar 3.0"
assert None in scales, "scale inválida deveria ser removida"

print()
print("🏆 TODOS OS TESTES PASSARAM — o pipeline aprendeu as 3 lições do v10!")
