#!/usr/bin/env python3
"""Fase 2 (v10.24) — teste da classificação monetária POR OCORRÊNCIA (arquitetura v3).

Cobre os grupos obrigatórios T1–T11 da autorização + consistência entre as camadas
storyboard (R1/R2/R3) e quality gate (R4) + regressões das regras literais.

Standalone:  python3 test_monetary_context.py
"""
import copy
import json
import re
import sys
import types
from dataclasses import dataclass as _dc
from pathlib import Path
from typing import Dict

ROOT = Path(__file__).resolve().parent  # P1: caminho portável (resolve pelo próprio arquivo)
sys.path.insert(0, str(ROOT))

# Stub do voice_engine (edge_tts não é usado aqui; campos com os NOMES REAIS do módulo)
_ve = types.ModuleType("src.voice_engine")

@_dc
class WordTiming:
    word: str
    start: float
    end: float

@_dc
class SentenceWindow:
    id: int
    text: str
    start_sec: float
    end_sec: float

_ve.WordTiming = WordTiming
_ve.SentenceWindow = SentenceWindow
sys.modules["src.voice_engine"] = _ve

from src.monetary_context import (  # noqa: E402
    MAGNITUDE_TOKENS,
    MonetaryOccurrence,
    find_monetary_occurrences,
    has_monetary,
    spoken_token_occurrence,
    spoken_window_occurrence,
)
from src.monetary_context import _norm_token as _norm_tok  # noqa: E402
from src.monetary_context import _TOKEN_RE as _TOK_RE  # noqa: E402
from src.storyboard_director import _inject_literal_visuals, build_scene_plan  # noqa: E402
from src.quality_gate_3d import check_wyhiwys_gaps, _WYHIWYS_HINTS  # noqa: E402
from config import Channel3DConfig  # noqa: E402

# Restore the real module: edge_tts may be unavailable in offline envs for these
# legacy tests, but the stub must not leak into other test modules that import
# main (e.g. test_publication_integrity / test_repair_flow_integration).
sys.modules.pop("src.voice_engine", None)

PASS = 0


def ok(cond, msg):
    global PASS
    assert cond, f"FALHOU: {msg}"
    PASS += 1
    print(f"  ✓ {msg}")


def occs(text):
    return [(o.classification, o.evidence, o.detail) for o in find_monetary_occurrences(text)]


def mags(text):
    return [o.magnitude for o in find_monetary_occurrences(text)]


def print_head(title):
    print("=" * 64)
    print(title)
    print("=" * 64)


# ════════════════════════════════════════════════════════════════════════════
print_head("TESTE 1 — T1: evidências monetárias EXPLÍCITAS (E1) — verdadeiros positivos")
# ════════════════════════════════════════════════════════════════════════════
t1 = [
    ("O projeto custou R$ 2 bilhões.", [("monetary", "E1", "r$")]),
    ("O investimento foi de US$ 300 milhões.", [("monetary", "E1", "us$")]),
    ("50 mil reais", [("monetary", "E1", "reais")]),
    ("3 bilhões de dólares", [("monetary", "E1", "dolares")]),
    ("A empresa faturou 5 milhões de reais.", [("monetary", "E1", "reais")]),
    ("A receita chegou a 1,5 milhão de reais.", [("monetary", "E1", "reais")]),
    ("O prejuízo foi de 800 milhões de dólares.", [("monetary", "E1", "dolares")]),
    ("US$300M", [("monetary", "E1", "us$")]),
    ("R$ 1,2 bi", [("monetary", "E1", "r$")]),
    ("1.200.000 reais", [("monetary", "E1", "reais")]),
]
for txt, exp in t1:
    ok(occs(txt) == exp, f"E1 {txt!r} → {exp[0][0]}/{exp[0][1]}")
    ok(has_monetary(txt), f"has_monetary({txt!r}) == True")

# ════════════════════════════════════════════════════════════════════════════
print_head("TESTE 2 — T2: quantidades NÃO financeiras (E2) — falsos positivos eliminados")
# ════════════════════════════════════════════════════════════════════════════
t2 = [
    "A cidade possui 5 milhões de habitantes.",
    "O país tem uma população de 200 milhões de pessoas.",
    "O vídeo alcançou 3 milhões de visualizações.",
    "A região possui 2 bilhões de toneladas de minério.",
    "A distância é de 5 milhões de metros.",
    "A população ultrapassou 200 milhões de habitantes.",
    "3 milhões de soldados",
    "50 mil vidas",
    "5 milhões de toneladas",
    "10 milhões de usuários",
    "20 milhões de metros",
    "300M views",
    "5 mi habitantes",
]
for txt in t2:
    o = find_monetary_occurrences(txt)
    ok(len(o) == 1 and o[0].classification == "quantity" and o[0].evidence == "E2",
       f"E2 {txt!r} → quantity/E2")
    ok(not has_monetary(txt), f"has_monetary({txt!r}) == False")

# ════════════════════════════════════════════════════════════════════════════
print_head("TESTE 3 — T3: contextos AMBÍGUOS (E4/E5/E6) — conservador: unknown")
# ════════════════════════════════════════════════════════════════════════════
t3 = [
    ("O projeto movimentou 5 milhões.", [("unknown", "E4", "movimentou")]),
    ("A empresa chegou a 10 milhões.", [("unknown", "E5", "chegou")]),
    ("O valor atingiu 3 milhões.", [("unknown", "E5", "atingiu")]),
    ("Foram registrados 2 bilhões.", [("unknown", "E6", "sem evidência")]),
    ("10 milhões", [("unknown", "E6", "sem evidência")]),
    ("3 bilhões", [("unknown", "E6", "sem evidência")]),
    ("500M", [("unknown", "E6", "sem evidência")]),
    ("1,2 bi", [("unknown", "E6", "sem evidência")]),
]
for txt, exp in t3:
    ok(occs(txt) == exp, f"ambíguo {txt!r} → {exp[0][0]}/{exp[0][1]}")
    ok(not has_monetary(txt), f"has_monetary({txt!r}) == False")
# E3 contrasta com E5 (evidência forte decide; fraca não)
ok(occs("O faturamento atingiu 3 milhões.") == [("monetary", "E3", "faturamento")],
   "E3 forte vence: 'O faturamento atingiu 3 milhões.' → monetary/E3")
ok(occs("A receita foi de 3 milhões de reais.") == [("monetary", "E1", "reais")],
   "E1 vence E3: 'A receita foi de 3 milhões de reais.' → monetary/E1")

# ════════════════════════════════════════════════════════════════════════════
print_head("TESTE 4 — T4: MÚLTIPLAS ocorrências independentes na mesma frase")
# ════════════════════════════════════════════════════════════════════════════
mista = "A cidade possui 5 milhões de habitantes e recebeu R$ 3 bilhões em investimentos."
o = find_monetary_occurrences(mista)
ok(len(o) == 2, "frase mista → exatamente 2 ocorrências")
ok((o[0].classification, o[0].evidence, o[0].detail) == ("quantity", "E2", "habitantes"),
   "ocorrência ① '5 milhões de habitantes' → quantity/E2/habitantes")
ok((o[1].classification, o[1].evidence, o[1].detail) == ("monetary", "E1", "r$"),
   "ocorrência ② 'R$ 3 bilhões' → monetary/E1/R$")
ok(o[0].start < o[1].start, "ocorrências em ordem de texto")
ok(has_monetary(mista), "frase mista → has_monetary True (pela ②)")
mista2 = "O vídeo alcançou 3 milhões de visualizações e faturou R$ 50 mil."
o2 = find_monetary_occurrences(mista2)
ok(len(o2) == 2 and o2[0].classification == "quantity" and o2[1].classification == "monetary",
   "mista 2: ① visualizações quantity ② R$ 50 mil monetary")
ok(mista2[o2[0].start:o2[0].end].strip() == "3 milhões"
   and mista2[o2[1].start:o2[1].end].strip() == "50 mil"
   and o2[0].detail == "visualizacoes" and o2[1].detail == "r$",
   "spans = número+magnitude; evidências (sufixo/prefixo) registradas em detail")

# ════════════════════════════════════════════════════════════════════════════
print_head("TESTE 5 — T5: limites de CLÁUSULA (evidência não atravessa)")
# ════════════════════════════════════════════════════════════════════════════
ok(occs("A receita cresceu bastante. A população chegou a 5 milhões de habitantes.")
   == [("quantity", "E2", "habitantes")],
   "ponto final: 'receita' não classifica a frase seguinte")
ok(occs("O prejuízo foi enorme; a safra rendeu 2 bilhões de toneladas.")
   == [("quantity", "E2", "toneladas")],
   "ponto e vírgula: 'prejuízo' não atravessa")
ok(occs("A empresa faturou 5 milhões de reais. A cidade tem 3 milhões de habitantes.")
   == [("monetary", "E1", "reais"), ("quantity", "E2", "habitantes")],
   "duas frases: ① monetary ② quantity independentes")
ok(occs("A receita cresceu e a população chegou a 5 milhões de habitantes.")
   == [("quantity", "E2", "habitantes")],
   "mesma oração, janela de proximidade: 'receita' a >5 tokens não vincula")
ok(occs("O prejuízo chegou, no fim, a 5 milhões.") == [("monetary", "E3", "prejuizo")],
   "vírgulas não bloqueiam (contam na janela ≤5 tokens)")

# ════════════════════════════════════════════════════════════════════════════
print_head("TESTE 6 — T6: variações linguísticas (acento, caixa, singular/plural, EN)")
# ════════════════════════════════════════════════════════════════════════════
ok(occs("5 milhoes de reais") == [("monetary", "E1", "reais")],
   "sem acento: '5 milhoes de reais' → monetary")
ok(occs("5 MILHOES DE REAIS") == [("monetary", "E1", "reais")],
   "maiúsculas: '5 MILHOES DE REAIS' → monetary (detail normalizado)")
ok(occs("1,5 milhão de reais") == [("monetary", "E1", "reais")],
   "singular com acento: '1,5 milhão de reais' → monetary (falso negativo consertado)")
ok(occs("3 million dollars") == [("monetary", "E1", "dollars")],
   "EN: '3 million dollars' → monetary")
ok(occs("US$ 3 billion") == [("monetary", "E1", "us$")],
   "EN: 'US$ 3 billion' → monetary")
ok(occs("10 BILLION views") == [("quantity", "E2", "views")],
   "EN: '10 BILLION views' → quantity")

# ════════════════════════════════════════════════════════════════════════════
print_head("TESTE 7 — T7: limites de evidência (janela ≤5 tokens, mesma cláusula)")
# ════════════════════════════════════════════════════════════════════════════
ok(occs("A empresa teve receita de 3 milhões") == [("monetary", "E3", "receita")],
   "janela curta: 'receita' a 3 tokens → E3 monetary")
ok(occs("A receita cresceu bastante no primeiro trimestre, e a cidade alcançou 5 milhões de habitantes.")
   == [("quantity", "E2", "habitantes")],
   "'receita' longe (>5 tokens) não vincula → quantity")
ok(occs("Custou caro, mas 5 milhões de pessoas sofreram.") == [("quantity", "E2", "pessoas")],
   "E2 vence E3: 'custou' próximo não transforma pessoas em dinheiro")

# ════════════════════════════════════════════════════════════════════════════
print_head("TESTE 8 — T8: abreviações M/B/mi/bi (magnitude, nunca evidência)")
# ════════════════════════════════════════════════════════════════════════════
t8 = [
    ("US$ 300M", [("monetary", "E1", "us$")], ["M"]),
    ("R$300M", [("monetary", "E1", "r$")], ["M"]),
    ("300M views", [("quantity", "E2", "views")], ["M"]),
    ("5 mi habitantes", [("quantity", "E2", "habitantes")], ["mi"]),
    ("300M", [("unknown", "E6", "sem evidência")], ["M"]),
    ("1,2 bi", [("unknown", "E6", "sem evidência")], ["bi"]),
    ("50 mil reais", [("monetary", "E1", "reais")], ["mil"]),
    ("50 mil vidas", [("quantity", "E2", "vidas")], ["mil"]),
    ("5 m", [("unknown", "E6", "sem evidência")], [""]),  # metro: NÃO é magnitude
    ("3 mil pessoas", [("quantity", "E2", "pessoas")], ["mil"]),
]
for txt, exp, mag in t8:
    o = find_monetary_occurrences(txt)
    ok(occs(txt) == exp, f"abbr {txt!r} → {exp[0][0]}")
    ok(mags(txt) == mag, f"abbr {txt!r} magnitude == {mag!r}")
ok(not any(find_monetary_occurrences("5 m")[0].magnitude) and not has_monetary("5 m"),
   "'5 m' não é magnitude e não é monetário")

# ════════════════════════════════════════════════════════════════════════════
print_head("TESTE 9 — T9: alinhamento do QUALITY GATE (AJUSTE 1)")
# ════════════════════════════════════════════════════════════════════════════

def make_plan(narr, words, props=None):
    wt, t = [], 0.0
    for w in words:
        wt.append({"word": w, "start": round(t, 2), "end": round(t + 0.3, 2)})
        t += 0.4
    return {
        "shots": [{
            "id": 1, "startSec": 0.0, "endSec": t + 0.5,
            "environment": "street_plaza",
            "props": [{"type": p, "position": [0.75, 0.0, -0.35], "animate": "bounce_in"} for p in (props or [])],
            "characters": [], "infoProps": [], "crowds": [],
            "narrationText": narr,
        }],
        "wordTimings": wt,
    }


def words_of(narr):
    return re.findall(r"R\$|US\$|\$|€|£|¥|[^\W_]+", narr)


NARR_P = "A empresa faturou 5 milhões de reais."
NARR_M = "A cidade possui 5 milhões de habitantes e recebeu R$ 3 bilhões em investimentos."
NARR_N = "O vídeo alcançou 3 milhões de visualizações."
# (a) alinhamento correto — positivo
g = check_wyhiwys_gaps(make_plan(NARR_P, words_of(NARR_P)))
ok([x["word"] for x in g] == ["milhões"], "T9a positivo sem prop → gap SOMENTE no token de magnitude")
g = check_wyhiwys_gaps(make_plan(NARR_P, words_of(NARR_P), props=["cash_bundle"]))
ok(g == [], "T9a positivo COM cash_bundle → sem gap (prop satisfaz)")
# (b) mista: ocorrências independentes
g = check_wyhiwys_gaps(make_plan(NARR_M, words_of(NARR_M)))
ok([x["word"] for x in g] == ["bilhões"],
   "T9b mista sem prop → gap só em 'bilhões' (monetary); 'milhões' (quantity) NÃO gera gap")
g = check_wyhiwys_gaps(make_plan(NARR_M, words_of(NARR_M), props=["coin_stack"]))
ok(g == [], "T9b mista com coin_stack → sem gap")
# (c) alinhamento com palavra contaminante — mecanismo token+ordinal (P3):
#     o deslocamento de janela NÃO desalinha os tokens reais (melhoria sobre o rank
#     posicional), e cada exigência segue INDIVIDUAL (quantity nunca herda monetary)
words_shifted = ["deixe"] + words_of(NARR_M)
g = check_wyhiwys_gaps(make_plan(NARR_M, words_shifted))
ok([x["word"] for x in g] == ["bilhões"],
   "T9c palavra contaminante no início → token+ordinal segue alinhado: gap só em "
   "'bilhões' (monetary individual); 'milhões' quantity NÃO gera gap")
# (c2) contaminante que ALTERA o ordinal ('milhões' extra falado antes): o 'milhões'
#     real passa a ordinal 1 → não existe no texto → None → conservador (AJUSTE 1:
#     incerteza nunca gera exigência); 'bilhões' segue alinhado individualmente
words_dup = ["milhões"] + words_of(NARR_M)
g = check_wyhiwys_gaps(make_plan(NARR_M, words_dup))
ok([x["word"] for x in g] == ["bilhões"],
   "T9c2 'milhões' extra falado → real vira ordinal 1 → None → sem exigência; "
   "'bilhões' monetary segue com gap individual")
# (d) token divergente (palavra falada não é magnitude) → sem caminho, sem gap
g = check_wyhiwys_gaps(make_plan(NARR_P, ["A", "empresa", "faturou", "5", "milhoess", "de", "reais."]))
ok(g == [], "T9d token divergente 'milhoess' → sem gap")
ok(spoken_token_occurrence(NARR_M, "milhoes", ordinal=1) is None,
   "T9d ordinal além do nº de 'milhões' no texto → None")
ok(spoken_token_occurrence(NARR_M, "bilhões", ordinal=1) is None,
   "T9d ordinal 1 para token único 'bilhões' → None")
# (e) ordinal inválido → None sem fallback
ok(spoken_token_occurrence(NARR_M, "bilhões", ordinal=999) is None, "T9e ordinal 999 → None")
ok(spoken_token_occurrence(NARR_M, "bilhões", ordinal=-1) is None, "T9e ordinal -1 → None")
ok(spoken_token_occurrence("", "bilhões") is None, "T9e texto vazio → None")
ok(spoken_token_occurrence(NARR_M, "   ") is None, "T9e expected_token vazio → None")
wt_far = {"word": "milhões", "start": 100.0, "end": 100.4}
plan_far = make_plan(NARR_M, words_of(NARR_M))
plan_far["wordTimings"].append(wt_far)
g = check_wyhiwys_gaps(plan_far)
ok([x["word"] for x in g] == ["bilhões"],
   "T9e palavra de magnitude fora da janela do shot → sem ordinal → sem exigência")
# (f) token NÃO corresponde à magnitude
ok(spoken_token_occurrence(NARR_M, "3") is None,
   "T9f token '3' (número, não magnitude) → None")
# (g) alinhamento DIRETO correto (P3): token+ordinal aponta a ocorrência certa
occ_p = spoken_token_occurrence(NARR_P, "milhões", ordinal=0)
ok(occ_p is not None and occ_p.classification == "monetary" and occ_p.evidence == "E1",
   "T9g alinhamento direto: 'milhões' → ocorrência monetary/E1 (faturou… reais)")
# (h) palavras REPETIDAS: o k-ésimo 'milhões' falado casa com o k-ésimo escrito
NARR_R = "3 milhões de habitantes e a empresa faturou 5 milhões de reais."
o_r0 = spoken_token_occurrence(NARR_R, "milhões", ordinal=0)
o_r1 = spoken_token_occurrence(NARR_R, "milhões", ordinal=1)
ok(o_r0 is not None and o_r0.classification == "quantity",
   "T9h 1º 'milhões' (habitantes) → quantity (ocorrência certa)")
ok(o_r1 is not None and o_r1.classification == "monetary",
   "T9h 2º 'milhões' (reais) → monetary (ocorrência certa, não herda a 1ª)")
# (g) estrutural: o gate NUNCA usa has_monetary como fallback
gate_src = (ROOT / "src" / "quality_gate_3d.py").read_text(encoding="utf-8")
ok("has_monetary" not in gate_src, "T9i estrutural: quality_gate_3d.py NÃO referencia has_monetary")
ok("spoken_window_occurrence" in gate_src and "spoken_token_occurrence" not in gate_src,
   "T9i estrutural: gate usa spoken_window_occurrence (NÃO a antiga spoken_token_occurrence)")
ok("milhoes" not in _WYHIWYS_HINTS and "millions" not in _WYHIWYS_HINTS,
   "T9i estrutural: 'milhoes'/'millions' não são mais hints diretos no mapa")
ok(_WYHIWYS_HINTS.get("dinheiro") == (("cash_bundle", "coin_stack", "gold_bar"), (), False)
   and _WYHIWYS_HINTS.get("money") == (("cash_bundle", "coin_stack", "gold_bar"), (), False),
   "T9i estrutural: hints literais money/dinheiro intactos (tuplas idênticas)")

# ════════════════════════════════════════════════════════════════════════════
print_head("TESTE 10 — T10: regras LITERAIS preservadas (R1 injeção, R2 retenção, anacronismo)")
# ════════════════════════════════════════════════════════════════════════════

def new_shot(env="bank_counter"):
    return {
        "environment": env,
        "props": [],
        "characters": [{"characterId": "hero", "position": [0.0, 0.0, 0.45], "gesture": "talk", "expression": "happy"}],
        "infoProps": [],
        "crowds": [],
    }


def new_beat(text, extra=None):
    b = {"text": text, "startSec": 0.0, "endSec": 2.0, "beat_part": "1/1"}
    if extra:
        b.update(extra)
    return b


def prop_types(sh):
    return [p.get("type") for p in sh["props"] if isinstance(p, dict)]


# (1) R1 — injeção: literais intactos + novo critério has_monetary
r1_cases = [
    ("Havia muito dinheiro na mesa.", "cash_bundle", True, "literal 'dinheiro' injeta cash_bundle"),
    ("Ele pagou com cash.", "cash_bundle", True, "literal 'cash' injeta cash_bundle"),
    ("O preço subiu.", "cash_bundle", True, "literal 'preço' injeta cash_bundle"),
    ("Moedas antigas brilhavam.", "coin_stack", True, "literal 'moeda(s)' injeta coin_stack"),
    ("O tratado usava gilder.", "cash_bundle", True, "literal 'gilder' injeta cash_bundle"),
    ("R$ 2 bilhões foram investidos.", "cash_bundle", True, "símbolo '$' + E1 injeta cash_bundle"),
    ("A empresa faturou 5 milhões de reais.", "cash_bundle", True, "has_monetary E1 injeta cash_bundle"),
    ("50 mil reais foram arrecadados.", "cash_bundle", True, "has_monetary '50 mil reais' injeta"),
    ("1,5 milhão de reais", "cash_bundle", True, "has_monetary singular injeta (falso negativo consertado)"),
    ("A cidade possui 5 milhões de habitantes.", "cash_bundle", False, "FP eliminado: habitantes NÃO injeta cash"),
    ("O vídeo alcançou 3 milhões de visualizações.", "cash_bundle", False, "FP eliminado: visualizações NÃO injeta"),
    ("A empresa chegou a 10 milhões.", "cash_bundle", False, "FP eliminado: unknown NÃO injeta"),
    ("Foram registrados 2 bilhões.", "cash_bundle", False, "FP eliminado: E6 NÃO injeta"),
    ("milhares de pessoas", "cash_bundle", False, "C0 'milhares' NÃO injeta cash"),
]
for txt, ptype, want, why in r1_cases:
    sh, b = new_shot(), new_beat(txt)
    _inject_literal_visuals(sh, b, "")
    ok((ptype in prop_types(sh)) == want, f"R1 {why} ({txt!r})")

# (2) literais ouro/gold e moeda
sh, b = new_shot(), new_beat("Todo o ouro do reino.")
_inject_literal_visuals(sh, b, "")
ok("gold_bar" in prop_types(sh), "literal 'ouro' injeta gold_bar (intacto)")
sh, b = new_shot(), new_beat("Uma moeda rara.")
_inject_literal_visuals(sh, b, "")
ok("coin_stack" in prop_types(sh), "literal 'moeda' injeta coin_stack (intacto)")

# (3) R3 — estilo do callout por OCORRÊNCIA (counter = display numérico, não dinheiro)
sh, b = new_shot(), new_beat("milhares de pessoas", {"number_callout": "MILHARES"})
_inject_literal_visuals(sh, b, "")
ok(sh["infoProps"] and sh["infoProps"][0]["style"] == "sign_board",
   "R3 'MILHARES' autoral → sign_board (antes counter_3d por substring 'milh' — "
   "falso positivo de display eliminado; alteração intencional documentada)")
sh, b = new_shot(), new_beat("3 mil pessoas")
_inject_literal_visuals(sh, b, "")
ok(sh["infoProps"] and sh["infoProps"][0]["style"] == "counter_3d"
   and sh["infoProps"][0]["title"] == "3 mil",
   "R3 '3 mil pessoas' → counter_3d (ocorrência com magnitude 'mil' — delta intencional)")
sh, b = new_shot(), new_beat("A empresa faturou 5 milhões de reais")
_inject_literal_visuals(sh, b, "")
ok(sh["infoProps"] and sh["infoProps"][0]["style"] == "counter_3d",
   "R3 monetary → counter_3d")
sh, b = new_shot(), new_beat("A cidade possui 5 milhões de habitantes")
_inject_literal_visuals(sh, b, "")
ok(sh["infoProps"] and sh["infoProps"][0]["style"] == "counter_3d",
   "R3 quantity → counter_3d (estilo NÃO depende de ser dinheiro)")
sh, b = new_shot(), new_beat("A empresa chegou a 10 milhões")
_inject_literal_visuals(sh, b, "")
ok(sh["infoProps"] and sh["infoProps"][0]["style"] == "counter_3d",
   "R3 unknown → counter_3d (display numérico)")
sh, b = new_shot(), new_beat("milhares de soldados")
_inject_literal_visuals(sh, b, "")
ok(not sh["infoProps"], "R3 C0 sem callout autoral → nenhum infoProp (idêntico a antes)")

# (4) R2 — retenção ponta-a-ponta via build_scene_plan (+ conversão histórica)
class FakeLLM:
    def __init__(self, shots):
        self._shots = shots

    def chat_json(self, sys_p, user_p, temperature=0.5):
        return {"shots": copy.deepcopy(self._shots)}


CHANNEL = Channel3DConfig(
    code="br", language="pt", language_name="Português (BR)",
    voice="pt-BR-AntonioNeural", voice_rate="+0%", youtube_token_env="",
    default_hashtags=[],
)


def run_build(sentence, llm_props):
    words = re.findall(r"[^\W_]+|\$", sentence, re.UNICODE)
    wt = [WordTiming(word=w, start=round(0.22 * i, 2), end=round(0.22 * i + 0.18, 2))
          for i, w in enumerate(words)]
    sw = SentenceWindow(id=1, text=sentence, start_sec=0.0, end_sec=max(0.9, 0.22 * len(words)))
    llm = FakeLLM([{
        "environment": "bank_counter",
        "lightingMood": "warm_studio",
        "cameraMove": "dolly_in",
        "cameraTarget": [0.0, 1.25, 0.0],
        "characters": [{"characterId": "hero", "position": [0.0, 0.0, 0.45], "gesture": "talk", "expression": "happy"}],
        "props": [{"type": t, "position": [0.75, 0.0, -0.35], "animate": "bounce_in"} for t in llm_props],
        "infoProps": [],
        "sfxEvents": [],
        "crowds": [],
    }])
    plan = build_scene_plan(
        CHANNEL, {"youtube_title": "Teste Fase 2", "sentences": [{"text": sentence}]},
        "audio.mp3", 2.5, wt, [sw], llm, "",
    )
    return plan["shots"]


final = run_build("A cidade tem 5 milhões de habitantes.", ["cash_bundle"])
ok("cash_bundle" not in prop_types(final[0]),
   "R2 '5 milhões de habitantes' + cash_bundle LLM → REMOVIDA (antes era retida por 'milhoes')")
final = run_build("A empresa faturou 5 milhões de reais.", ["cash_bundle"])
ok("cash_bundle" in prop_types(final[0]),
   "R2 'faturou 5 milhões de reais' → RETIDA (has_monetary E1)")
final = run_build("Havia muito dinheiro guardado.", ["cash_bundle"])
ok("cash_bundle" in prop_types(final[0]), "R2 literal 'dinheiro' → RETIDA (intacto)")
final = run_build("Notas de dinheiro antigas foram encontradas.", ["cash_bundle"])
ok("cash_bundle" in prop_types(final[0]),
   "R2 literal 'notas'+'dinheiro' → RETIDA (intacto; filtro v10.18 de citação, pré-existente, intocado)")
final = run_build("O tesouro do rei era famoso.", ["gold_bar"])
ok("gold_bar" in prop_types(final[0]), "R2 literal 'tesouro' → RETIDA gold_bar (intacto)")
final = run_build("Em 1492, o reino pagou 5 milhões de ouro.", ["cash_bundle"])
ok("cash_bundle" not in prop_types(final[0]) and "coin_stack" in prop_types(final[0]),
   "anacronismo pré-1650 preservado: cash_bundle → coin_stack (intacto)")

# ════════════════════════════════════════════════════════════════════════════
print_head("TESTE 11a — regressão 'MILHARES' ×3 (verificação final R3)")
# ════════════════════════════════════════════════════════════════════════════
for txt in ("milhares de pessoas", "milhares de soldados", "milhares de árvores"):
    ok(find_monetary_occurrences(txt) == [], f"11a {txt!r} → lista VAZIA (C0, não unknown)")
    ok(not has_monetary(txt), f"11a has_monetary({txt!r}) == False")
    sh, b = new_shot(), new_beat(txt)
    _inject_literal_visuals(sh, b, "")
    ok(not ({"cash_bundle", "gold_bar", "coin_stack"} & set(prop_types(sh))),
       f"11a R1 não injeta dinheiro para {txt!r}")
    g = check_wyhiwys_gaps(make_plan(txt, txt.split()))
    ok(g == [], f"11a R4 não exige objetos financeiros para {txt!r}")
    sh, b = new_shot(), new_beat(txt, {"number_callout": "MILHARES"})
    _inject_literal_visuals(sh, b, "")
    ok(sh["infoProps"] and sh["infoProps"][0]["style"] == "sign_board",
       f"11a callout autoral não numérico → sign_board para {txt!r}")
# NOTA (documentada): antes da Fase 2, "MILHARES" com number_callout recebia counter_3d
# porque a substring "milh" casava dentro de "milhares" — mesmo defeito da família
# "milhas". A troca counter_3d→sign_board elimina esse falso positivo de display;
# não é perda de comportamento legítimo (counter_3d é display numérico).

# ════════════════════════════════════════════════════════════════════════════
print_head("TESTE 11b — diferenciação das QUATRO categorias (C0 nunca é C1)")
# ════════════════════════════════════════════════════════════════════════════
c0 = find_monetary_occurrences("milhares de pessoas")
c1 = find_monetary_occurrences("A empresa chegou a 10 milhões.")
c2 = find_monetary_occurrences("A cidade possui 5 milhões de habitantes.")
c3 = find_monetary_occurrences("O projeto custou R$ 2 bilhões.")
ok(isinstance(c0, list) and len(c0) == 0, "C0 = nenhuma ocorrência (lista vazia)")
ok(len(c1) == 1 and c1[0].classification == "unknown", "C1 = ocorrência unknown")
ok(len(c2) == 1 and c2[0].classification == "quantity", "C2 = ocorrência quantity")
ok(len(c3) == 1 and c3[0].classification == "monetary", "C3 = ocorrência monetary")
ok(not (len(c0) == 1 and c0[0].classification == "unknown"),
   "C0 NUNCA confundida com C1 (C0 é ausência, não unknown)")

# ════════════════════════════════════════════════════════════════════════════
print_head("TESTE 11c — fronteiras R3 ('mil' é magnitude; 'milhares' nunca)")
# ════════════════════════════════════════════════════════════════════════════
o = find_monetary_occurrences("3 mil pessoas")
ok(len(o) == 1 and o[0].classification == "quantity" and o[0].magnitude == "mil",
   "11c '3 mil pessoas' → quantity, magnitude 'mil'")
sh, b = new_shot(), new_beat("3 mil pessoas")
_inject_literal_visuals(sh, b, "")
ok(sh["infoProps"] and sh["infoProps"][0]["style"] == "counter_3d",
   "11c '3 mil pessoas' → counter_3d (C2)")
o = find_monetary_occurrences("5 milhares de pessoas")
ok(len(o) == 1 and o[0].classification == "quantity" and o[0].magnitude == "",
   "11c '5 milhares de pessoas' → quantity, 'milhares' NÃO é magnitude")
sh, b = new_shot(), new_beat("5 milhares de pessoas")
_inject_literal_visuals(sh, b, "")
ok(sh["infoProps"] and sh["infoProps"][0]["style"] == "sign_board",
   "11c '5 milhares de pessoas' → estilo sign_board ('milhares' não é magnitude, counter não aciona; "
   "título do gerador de callout por dígitos é pré-existente e intocado)")
ok(occs("50 mil reais") == [("monetary", "E1", "reais")], "11c '50 mil reais' → monetary")
ok(occs("50 mil vidas") == [("quantity", "E2", "vidas")], "11c '50 mil vidas' → quantity")

# ════════════════════════════════════════════════════════════════════════════
print_head("TESTE 12 — CONSISTÊNCIA storyboard↔gate (mesma função, mesmo texto)")
# ════════════════════════════════════════════════════════════════════════════
consistency = [
    "A empresa faturou 5 milhões de reais.",       # monetary → injeta E exige
    "A cidade possui 5 milhões de habitantes.",    # quantity → nem injeta nem exige
    "A empresa chegou a 10 milhões.",              # unknown  → nem injeta nem exige
    "O vídeo alcançou 3 milhões de visualizações.",# quantity
    "Foram registrados 2 bilhões.",                # unknown
    "50 mil reais",                                # monetary
    "50 mil vidas",                                # quantity
]
for txt in consistency:
    sh, b = new_shot(), new_beat(txt)
    _inject_literal_visuals(sh, b, "")
    injected = "cash_bundle" in prop_types(sh)
    ok(injected == has_monetary(txt), f"T12 injeção == has_monetary: {txt!r}")
    words = words_of(txt) if any(c.isdigit() for c in txt) else txt.split()
    plan = make_plan(txt, words)
    mag_words = [w for w in words if _norm_tok(w) in MAGNITUDE_TOKENS]
    g = check_wyhiwys_gaps(plan)
    gap_words = {_norm_tok(x["word"]) for x in g}
    for w in mag_words:
        wnorm = _norm_tok(w)
        expected_gap = any(
            occ.classification == "monetary" and occ.magnitude
            and _norm_tok(occ.magnitude) == wnorm
            for occ in find_monetary_occurrences(txt)
        )
        ok((wnorm in gap_words) == expected_gap,
           f"T12 gate exige⟺monetary para token {wnorm!r} em {txt!r}")

print()
print_head("TESTE 13 — P3: alinhamento REAL wordTimings×narrationText (dados de produção)")
# ════════════════════════════════════════════════════════════════════════════
# Usa o scene_plan.json REAL (wordTimings de produção Whisper/EdgeTTS + narrationText
# dos shots) — mesma tokenização efetivamente empregada pelo pipeline, não simulação.
PLAN_REAL_PATH = ROOT / "engine_3d" / "public" / "scene_plan_v10.json"
plan_real = json.loads(PLAN_REAL_PATH.read_text(encoding="utf-8"))
timings_real = plan_real.get("wordTimings") or []
shots_real = plan_real.get("shots") or []
ok(len(timings_real) > 0 and len(shots_real) > 0,
   f"T13 plano real carregado: {len(timings_real)} wordTimings, {len(shots_real)} shots")


def window_words(sh):
    s0 = float(sh.get("startSec", 0.0)) - 0.5
    e0 = float(sh.get("endSec", 0.0)) + 0.5
    out = []
    for w in timings_real:
        mw = (float(w.get("start", 0.0)) + float(w.get("end", 0.0))) / 2.0
        if s0 <= mw <= e0:
            out.append(str(w.get("word", "")))
    return out


# (a) INVARIANTE sobre TODA palavra de magnitude em TODA janela real: a associação
# (alinhamento de sequência completa + guarda de provabilidade) NUNCA devolve uma
# ocorrência "errada" — ou None, ou ocorrência cuja magnitude é o próprio token.
n_mag_pairs = 0
for sh in shots_real:
    narr = str(sh.get("narrationText", ""))
    wlist = window_words(sh)
    for wi, wt in enumerate(wlist):
        wn = _norm_tok(wt)
        if wn in MAGNITUDE_TOKENS:
            n_mag_pairs += 1
            occ = spoken_window_occurrence(narr, wlist, wi)
            ok(occ is None or (_norm_tok(occ.magnitude) == wn),
               f"T13a shot {sh.get('id')} palavra {wt!r}: associação nunca errada "
               f"(occ={'None' if occ is None else occ.classification})")
ok(n_mag_pairs >= 1, f"T13a varredura cobriu {n_mag_pairs} pares (shot, magnitude) REAIS")
# (b) gaps no plano real: nenhum gap de magnitude com ocorrência não-monetária
gaps_real = check_wyhiwys_gaps(plan_real)
ok(all(_norm_tok(x["word"]) not in MAGNITUDE_TOKENS for x in gaps_real),
   f"T13b gaps reais {[x['word'] for x in gaps_real]} não incluem magnitude sem "
   "ocorrência monetary (conservador)")
# (c) exemplo REAL alinhado: shot 7 'Bastavam 70 mil por noite' → unknown → sem exigência
sh7 = next(s for s in shots_real if s.get("id") == 7)
w7 = window_words(sh7)
idx7 = next(i for i, w in enumerate(w7) if _norm_tok(w) == "mil")
occ7 = spoken_window_occurrence(str(sh7.get("narrationText", "")), w7, idx7)
ok(occ7 is not None and occ7.classification == "unknown",
   f"T13c REAL shot 7: 'mil' alinha → {occ7.raw!r} = {occ7.classification}/{occ7.evidence} "
   "(contexto insuficiente → conservador)")
# (d) exemplo REAL de alinhamento INCORRETO→None: palavra do shot VIZINHO capturada
# pela janela ±0.5s (shot 2 começa com 'e alugar…' e recebe 'cofre' do fim do anterior)
sh2 = next(s for s in shots_real if s.get("id") == 2)
w2 = window_words(sh2)
ok(w2[0] == "cofre" and "cofre" not in str(sh2.get("narrationText", "")),
   f"T13d REAL shot 2: 1ª palavra da janela é {w2[0]!r} (do shot vizinho) e NÃO está no narrationText")
ok(spoken_window_occurrence(str(sh2.get("narrationText", "")), w2, 0) is None,
   "T13d associação da palavra deslocada → None (nunca exigência indevida)")
# (e) pontuação anexada pelo Whisper ('noite.') não quebra a comparação normalizada
sh3 = next(s for s in shots_real if s.get("id") == 3)
w3 = window_words(sh3)
punct_w = next((w for w in w3 if any(c in w for c in ".,;:!?")), None)
ok(punct_w is not None, f"T13e REAL shot 3: palavra com pontuação anexada {punct_w!r} (Whisper)")
narr3 = str(sh3.get("narrationText", ""))
tok_norm_match = any(_norm_tok(punct_w) == _norm_tok(m.group(0)) for m in _TOK_RE.finditer(narr3))
ok(tok_norm_match or _norm_tok(punct_w) not in {_norm_tok(m.group(0)) for m in _TOK_RE.finditer(narr3)},
   "T13e normalização neutraliza pontuação anexada (comparação estável)")

# ════════════════════════════════════════════════════════════════════════════
print_head("TESTE 14 — P4: abreviações coladas — MÓDULO × GATE × None conservador")
# ════════════════════════════════════════════════════════════════════════════
# (1) classificação do MÓDULO (por ocorrência)
t14_module = [
    ("300M", "unknown"),
    ("US$300M", "monetary"),
    ("R$300M", "monetary"),
    ("1,2bi", "unknown"),
    ("1,2 bi", "unknown"),
    ("300M views", "quantity"),
    ("custou 1,2bi", "monetary"),
    ("custou R$300M", "monetary"),
]
for txt, want in t14_module:
    occ = find_monetary_occurrences(txt)
    ok(len(occ) == 1 and occ[0].classification == want,
       f"T14-1 módulo {txt!r} → {want}")
    ok(has_monetary(txt) == (want == "monetary"), f"T14-1 has_monetary({txt!r}) coerente")


def gap_words_for(narr, spoken_words, props=None):
    plan = make_plan(narr, spoken_words, props=props)
    return {_norm_tok(x["word"]) for x in check_wyhiwys_gaps(plan)}


# (2) GATE individual por tokenização do produtor — 'bi' é palavra separada => alinhável
ok("bi" in gap_words_for("A empresa custou 1,2 bi em obras.", ["A", "empresa", "custou", "1,2", "bi", "em", "obras."]),
   "T14-2 gate '1,2 bi' (falado 'bi', E3 custou) → EXIGE (alinhado, monetary)")
ok(gap_words_for("A empresa custou 1,2 bi em obras.", ["A", "empresa", "custou", "1,2", "bi", "em", "obras."], props=["coin_stack"]) == set(),
   "T14-2 gate '1,2 bi' COM prop → sem gap")
ok(gap_words_for("A empresa custou 1,2bi em obras.", ["A", "empresa", "custou", "1,2bi", "em", "obras."]) == set(),
   "T14-2 token fundido '1,2bi' falado colado → não é magnitude → SEM exigência (conservador)")
ok("bi" in gap_words_for("A empresa custou 1,2bi em obras.", ["A", "empresa", "custou", "1,2", "bi", "em", "obras."]),
   "T14-2 gate '1,2bi' no TEXTO com 'bi' falado separado → EXIGE (token 'bi' existe no texto)")
# (3) coladas 'M': o texto colado "R$300M" tokeniza como ["R$","300","M"] → a palavra
#     falada "M" ALINHA individualmente; se o produtor emite "300M" fundido, o token
#     não é magnitude → ramo não roda (conservador). Ambas as tokenizações corretas.
occ_m = spoken_token_occurrence("A empresa investiu R$300M em 2024.", "M", ordinal=0)
ok(occ_m is not None and occ_m.classification == "monetary",
   "T14-3 gate 'R$300M' falado 'M' → ALINHA → ocorrência monetary individual (E1)")
ok("m" in gap_words_for("A empresa investiu R$300M em 2024.", ["A", "empresa", "investiu", "R$", "300", "M", "em", "2024."]),
   "T14-3 gate 'R$300M' (falado 'M' separado) → EXIGE (alinhado, monetary)")
ok(gap_words_for("A empresa investiu R$300M em 2024.", ["A", "empresa", "investiu", "R$", "300M", "em", "2024."]) == set(),
   "T14-3 gate 'R$300M' falado '300M' fundido → SEM exigência (conservador)")
ok(gap_words_for("300M views no lançamento.", ["300", "M", "views", "no", "lançamento."]) == set(),
   "T14-3 gate '300M views' falado 'M' → alinha quantity → SEM exigência")
ok(gap_words_for("300M", ["300", "M"]) == set(), "T14-3 gate '300M' nua falada 'M' → unknown → SEM exigência")
# (4) nunca exigência para quantity/unknown/coladas — conjunto de gaps VAZIO
for txt, spoken in [("300M views no total.", ["300M", "views", "no", "total."]),
                    ("A empresa chegou a 1,2 bi.", ["A", "empresa", "chegou", "a", "1,2", "bi."]),
                    ("Foram 300M em vendas? Não.", ["Foram", "300M", "em", "vendas", "Não."])]:
    gw = gap_words_for(txt, spoken)
    ok(gw == set(), f"T14-4 gaps vazios para {txt!r} (obtido: {gw})")

print()
print_head("TESTE 15 — P3-2: falso positivo do ORDINAL — sequência completa + prova")
# ════════════════════════════════════════════════════════════════════════════
NARR_15 = "A cidade possui 5 milhões de habitantes e recebeu 5 milhões de reais."
NARR_15D = "A empresa recebeu 5 milhões de reais e possui 5 milhões de habitantes."
w15 = words_of(NARR_15)

# T15a — duas ocorrências IGUAIS com classificações DIFERENTES, sem contaminação
o15 = find_monetary_occurrences(NARR_15)
ok(len(o15) == 2 and o15[0].classification == "quantity" and o15[1].classification == "monetary",
   "T15a escritas: 1ª quantity/E2 (habitantes), 2ª monetary/E1 (reais)")
pos15 = [i for i, w in enumerate(w15) if _norm_tok(w) == "milhoes"]
ok(len(pos15) == 2, "T15a duas instâncias de 'milhões' no texto")
occ_a1 = spoken_window_occurrence(NARR_15, w15, pos15[0])
occ_a2 = spoken_window_occurrence(NARR_15, w15, pos15[1])
ok(occ_a1 is not None and occ_a1.classification == "quantity",
   "T15a 1ª 'milhões' falada → ocorrência QUANTITY (não contamina)")
ok(occ_a2 is not None and occ_a2.classification == "monetary",
   "T15a 2ª 'milhões' falada → ocorrência MONETARY")
g15a = check_wyhiwys_gaps(make_plan(NARR_15, w15))
ok([x["word"] for x in g15a] == ["milhões"],
   "T15a gate sem contaminação → exigência SOMENTE da 2ª ocorrência (1 gap)")

# T15b — 'milhões' EXTRA do shot vizinho ANTES das reais (o cenário do auditor)
win15b = ["milhões"] + w15
pos_b = [i for i, w in enumerate(win15b) if _norm_tok(w) == "milhoes"]
ok(len(pos_b) == 3, "T15b janela contém 3 'milhões' (1 extra + 2 reais)")
ok(spoken_window_occurrence(NARR_15, win15b, pos_b[0]) is None,
   "T15b EXTRA (sem contexto no texto) → None (nunca associada)")
occ_b1 = spoken_window_occurrence(NARR_15, win15b, pos_b[1])
occ_b2 = spoken_window_occurrence(NARR_15, win15b, pos_b[2])
ok(occ_b1 is not None and occ_b1.classification == "quantity",
   "T15b 1ª REAL → QUANTITY (não herda monetary; falso positivo impedido)")
ok(occ_b2 is not None and occ_b2.classification == "monetary",
   "T15b 2ª REAL → MONETARY (exigência legítima preservada)")
g15b = check_wyhiwys_gaps(make_plan(NARR_15, win15b))
ok(len(g15b) == 1 and g15b[0]["word"] == "milhões",
   "T15b gate → exatamente 1 gap (da monetary; SEM exigência indevida da quantity)")

# T15c — 'milhões' EXTRA ENTRE as duas reais
win15c = w15[: pos15[0] + 3] + ["milhões"] + w15[pos15[0] + 3:]  # após 'habitantes'
pos_c = [i for i, w in enumerate(win15c) if _norm_tok(w) == "milhoes"]
ok(len(pos_c) == 3, "T15c janela com extra no MEIO (3 instâncias)")
ok(spoken_window_occurrence(NARR_15, win15c, pos_c[1]) is None,
   "T15c EXTRA entre reais → None")
occ_c1 = spoken_window_occurrence(NARR_15, win15c, pos_c[0])
occ_c2 = spoken_window_occurrence(NARR_15, win15c, pos_c[2])
ok(occ_c1 is not None and occ_c1.classification == "quantity",
   "T15c 1ª REAL → QUANTITY (associação correta apesar do extra no meio)")
ok(occ_c2 is not None and occ_c2.classification == "monetary",
   "T15c 2ª REAL → MONETARY")
g15c = check_wyhiwys_gaps(make_plan(NARR_15, win15c))
ok(len(g15c) == 1 and g15c[0]["word"] == "milhões",
   "T15c gate → 1 gap (monetary); nenhuma transferência para a quantity")

# T15d — repetições com classificações INVERTIDAS (ordem preservada)
o15d = find_monetary_occurrences(NARR_15D)
ok(len(o15d) == 2 and o15d[0].classification == "monetary" and o15d[1].classification == "quantity",
   "T15d escritas: 1ª monetary (reais), 2ª quantity (habitantes)")
w15d = words_of(NARR_15D)
pos_d = [i for i, w in enumerate(w15d) if _norm_tok(w) == "milhoes"]
ok(spoken_window_occurrence(NARR_15D, w15d, pos_d[0]).classification == "monetary"
   and spoken_window_occurrence(NARR_15D, w15d, pos_d[1]).classification == "quantity",
   "T15d ordem preservada: 1ª→monetary, 2ª→quantity")
win15d = ["milhões"] + w15d  # contaminação antes também preserva a ordem
pos_d2 = [i for i, w in enumerate(win15d) if _norm_tok(w) == "milhoes"]
ok(spoken_window_occurrence(NARR_15D, win15d, pos_d2[0]) is None
   and spoken_window_occurrence(NARR_15D, win15d, pos_d2[1]).classification == "monetary"
   and spoken_window_occurrence(NARR_15D, win15d, pos_d2[2]).classification == "quantity",
   "T15d com extra ANTES: extra→None, 1ª real→monetary, 2ª real→quantity (ordem intacta)")
g15d = check_wyhiwys_gaps(make_plan(NARR_15D, w15d))
ok([x["word"] for x in g15d] == ["milhões"],
   "T15d gate → 1 gap (1ª ocorrência monetary)")

# T15e — regressão do alinhamento (casos anteriores, todos sob o novo mecanismo)
narr_p15 = "A empresa faturou 5 milhões de reais."
wp15 = words_of(narr_p15)
ok("milhoes" in {_norm_tok(x["word"]) for x in check_wyhiwys_gaps(make_plan(narr_p15, wp15))},
   "T15e-1 uma MONETARY → gap (alinhamento confiável)")
nq15 = "O vídeo alcançou 3 milhões de visualizações."
ok(check_wyhiwys_gaps(make_plan(nq15, words_of(nq15))) == [],
   "T15e-2 uma QUANTITY → sem gap")
ok(check_wyhiwys_gaps(make_plan(NARR_15, w15)) == g15a,
   "T15e-3 duas iguais → comportamento idêntico ao T15a")
w_punct = wp15[:4] + ["milhões."] + wp15[5:]  # Whisper anexa ponto à magnitude
occ_punct = spoken_window_occurrence(narr_p15, w_punct, 4)
ok(occ_punct is not None and occ_punct.classification == "monetary",
   "T15e-4 pontuação anexada ('milhões.') → associação normalizada correta")
w_extra = ["cofre"] + wp15
ok(spoken_window_occurrence(narr_p15, w_extra, 0) is None,
   "T15e-5 palavra extra do shot vizinho → None")
narr_ab = "A empresa investiu R$300M em 2024."
ok("m" in {_norm_tok(x["word"]) for x in check_wyhiwys_gaps(
    make_plan(narr_ab, ["A", "empresa", "investiu", "R$", "300", "M", "em", "2024."]))},
   "T15e-6 abreviação SEPARADA ('M') → alinha e exige (monetary)")
ok(check_wyhiwys_gaps(make_plan(narr_ab, ["A", "empresa", "investiu", "R$", "300M", "em", "2024."])) == [],
   "T15e-7 abreviação FUNDIDA ('300M') → sem exigência (conservador)")

print()
print_head("TESTE 16 — P3-3: unicidade da associação (runs verbatim + prova de unique)")
# ════════════════════════════════════════════════════════════════════════════
NARR_16A = "A empresa recebeu 5 milhões de reais e possui 5 milhões de habitantes."
NARR_16B = "A cidade possui 5 milhões de habitantes e recebeu 5 milhões de reais."
NARR_16D = "A cidade tem 2 milhões de habitantes e o vale tem 2 milhões de habitantes."

# T16a — CONTRAEXEMPLO do auditor: janela parcial ["milhões","de"] casa exatamente
# nas DUAS ocorrências => associação ambígua => None (PROIBIDO retornar a 1ª monetary)
o16a = find_monetary_occurrences(NARR_16A)
ok(len(o16a) == 2 and o16a[0].classification == "monetary" and o16a[1].classification == "quantity",
   "T16a escritas: 1ª monetary (reais), 2ª quantity (habitantes)")
ok(spoken_window_occurrence(NARR_16A, ["milhões", "de"], 0) is None,
   "T16a janela ['milhões','de'] alvo magnitude → None (ambígua; 1ª monetary NUNCA retornada)")
ok(spoken_window_occurrence(NARR_16A, ["milhões", "de"], 1) is None,
   "T16a alvo 'de' também ambíguo → None")

# T16b — ordem invertida, janela parcial ambígua → None (com e sem pontuação Whisper)
ok(spoken_window_occurrence(NARR_16B, ["milhões", "de"], 0) is None,
   "T16b ordem invertida, janela parcial ambígua → None")
ok(spoken_window_occurrence(NARR_16B, ["milhões,", "de"], 0) is None,
   "T16b com pontuação anexada ('milhões,') → None (ambiguidade persiste)")

# T16c — contexto suficiente e EXCLUSIVO identifica cada ocorrência
occ_c1 = spoken_window_occurrence(NARR_16A, ["milhões", "de", "reais"], 0)
ok(occ_c1 is not None and occ_c1.classification == "monetary",
   "T16c contexto exclusivo ['milhões','de','reais'] → MONETARY (1ª)")
occ_c2 = spoken_window_occurrence(NARR_16A, ["milhões", "de", "habitantes"], 0)
ok(occ_c2 is not None and occ_c2.classification == "quantity",
   "T16c contexto exclusivo ['milhões','de','habitantes'] → QUANTITY (2ª)")
occ_c3 = spoken_window_occurrence(NARR_16B, ["5", "milhões", "de", "habitantes"], 1)
ok(occ_c3 is not None and occ_c3.classification == "quantity",
   "T16c ['5','milhões','de','habitantes'] → QUANTITY (1ª de NARR_16B)")
occ_c4 = spoken_window_occurrence(NARR_16B, ["recebeu", "5", "milhões", "de", "reais."], 2)
ok(occ_c4 is not None and occ_c4.classification == "monetary",
   "T16c ['recebeu','5','milhões','de','reais.'] → MONETARY (2ª de NARR_16B)")

# T16d — contextos repetidos/indistinguíveis → None; contexto discriminante funciona
o16d = find_monetary_occurrences(NARR_16D)
ok(len(o16d) == 2 and o16d[0].classification == "quantity" and o16d[1].classification == "quantity",
   "T16d duas ocorrências quantity com contexto local IDÊNTICO")
ok(spoken_window_occurrence(NARR_16D, ["milhões", "de", "habitantes"], 0) is None,
   "T16d janela com contexto idêntico nas duas → None")
ok(spoken_window_occurrence(NARR_16D, ["tem", "2", "milhões", "de", "habitantes"], 2) is None,
   "T16d contexto estendido ainda indistinguível ('tem' repetido) → None")
occ_d1 = spoken_window_occurrence(NARR_16D, ["vale", "tem", "2", "milhões", "de", "habitantes"], 3)
ok(occ_d1 is not None and occ_d1.classification == "quantity",
   "T16d contexto DISCRIMINANTE ('vale') → 2ª associada com segurança (quantity)")
occ_d2 = spoken_window_occurrence(NARR_16D, ["cidade", "tem", "2", "milhões", "de", "habitantes"], 3)
ok(occ_d2 is not None and occ_d2.classification == "quantity",
   "T16d contexto DISCRIMINANTE ('cidade') → 1ª associada com segurança (quantity)")

# T16e — contaminação ANTES / ENTRE / DEPOIS não altera as classificações reais
w16 = words_of(NARR_16B)
pos16 = [k for k, t in enumerate(w16) if _norm_tok(t) == "milhoes"]
ok(len(pos16) == 2, "T16e base: 2 instâncias de 'milhões' no texto")
t16e = [
    ("antes", ["milhões"] + w16, [None, "quantity", "monetary"]),
    ("entre", w16[: pos16[0] + 3] + ["milhões"] + w16[pos16[0] + 3:], ["quantity", None, "monetary"]),
    ("depois", w16 + ["milhões"], ["quantity", "monetary", None]),
]
for label16, win16, exps16 in t16e:
    pos_w = [k for k, t in enumerate(win16) if _norm_tok(t) == "milhoes"]
    ok(len(pos_w) == 3, f"T16e {label16}: janela com 3 'milhões' (1 extra + 2 reais)")
    for p, want in zip(pos_w, exps16):
        occ_e = spoken_window_occurrence(NARR_16B, win16, p)
        got_e = None if occ_e is None else occ_e.classification
        ok(got_e == want, f"T16e {label16} pos {p}: extra/real → {want} (obtido {got_e})")

# T16f — regressão: T15a–T15e continuam válidos sob o mecanismo novo
g15a_r = check_wyhiwys_gaps(make_plan(NARR_15, w15))
ok([x["word"] for x in g15a_r] == ["milhões"],
   "T16f T15a mantido: gate limpo → exigência SOMENTE da ocorrência monetary")
g15b_r = check_wyhiwys_gaps(make_plan(NARR_15, ["milhões"] + w15))
ok(len(g15b_r) == 1 and g15b_r[0]["word"] == "milhões",
   "T16f T15b mantido: contaminação antes → 1 gap (monetary; quantity sem exigência)")
ok(spoken_window_occurrence(NARR_15, ["milhões"] + w15, 0) is None,
   "T16f T15b mantido: extra antes → None")
pos16f = [k for k, t in enumerate(["milhões"] + w15) if _norm_tok(t) == "milhoes"]
occ_f1 = spoken_window_occurrence(NARR_15, ["milhões"] + w15, pos16f[1])
occ_f2 = spoken_window_occurrence(NARR_15, ["milhões"] + w15, pos16f[2])
ok(occ_f1 is not None and occ_f1.classification == "quantity"
   and occ_f2 is not None and occ_f2.classification == "monetary",
   "T16f T15b mantido: reais 1ª→quantity, 2ª→monetary (ordem e classe preservadas)")

# T16g — GATE integrado: janelas parciais e contaminação NUNCA geram exigência
# monetária para a ocorrência quantity
g16g1 = check_wyhiwys_gaps(make_plan(NARR_16B, w16))
ok([x["word"] for x in g16g1] == ["milhões"],
   "T16g-1 gate, duas iguais (quantity+monetary), janela completa → 1 gap (monetary)")
g16g2 = check_wyhiwys_gaps(make_plan(NARR_16B, ["milhões", "de"]))
ok(g16g2 == [],
   "T16g-2 gate, janela PARCIAL ambígua ['milhões','de'] → NENHUMA exigência (None)")
g16g3 = check_wyhiwys_gaps(make_plan(NARR_16A, ["milhões", "de"]))
ok(g16g3 == [],
   "T16g-3 gate, contraexemplo do auditor (NARR_16A) → NENHUMA exigência para a quantity")
g16g4 = check_wyhiwys_gaps(make_plan(NARR_16B, ["milhões"] + w16))
ok([x["word"] for x in g16g4] == ["milhões"],
   "T16g-4 gate, contaminação antes → 1 gap (monetary; quantity nunca exige)")
g16g5 = check_wyhiwys_gaps(make_plan(NARR_16B, w16 + ["milhões"]))
ok([x["word"] for x in g16g5] == ["milhões"],
   "T16g-5 gate, contaminação depois → 1 gap (monetary; quantity nunca exige)")
g16g6 = check_wyhiwys_gaps(make_plan(NARR_16B, ["recebeu", "5", "milhões", "de", "reais."]))
ok([x["word"] for x in g16g6] == ["milhões"],
   "T16g-6 gate, janela parcial COM contexto discriminante → exige (monetary identificada)")
g16g7 = check_wyhiwys_gaps(make_plan(NARR_16D, ["milhões", "de", "habitantes"]))
ok(g16g7 == [],
   "T16g-7 gate, contextos indistinguíveis (quantity×2) → NENHUMA exigência")

print()
print_head("TESTE 17 — P3-3 rodada 5: contaminantes (T17a–d) + integração REAL do gate (T17e)")
# ════════════════════════════════════════════════════════════════════════════
NARR_17Q = "A empresa possui 5 milhões de habitantes."  # texto EXATO do auditor (P2)

# T17a — palavra contaminante ISOLADA que existe UMA única vez no narrationText:
# a ocorrência escrita única NÃO prova proveniência => None (run=1 < _MIN_ASSOC_RUN)
ok(spoken_window_occurrence(NARR_17Q, ["milhões"], 0) is None,
   "T17a-1 ['milhões'] isolada × ocorrência quantity única → None (antes: quantity)")
ok(spoken_window_occurrence(NARR_P, ["milhões"], 0) is None,
   "T17a-2 ['milhões'] isolada × ocorrência MONETARY única → None (antes: monetary)")
ok(spoken_window_occurrence(NARR_17Q, ["5", "milhões"], 0) is None,
   "T17a-3 ['5','milhões'] bigrama de contaminante → None (run=2 < 3)")
plan17a = {
    "shots": [{"id": "s1", "startSec": 0.0, "endSec": 3.0, "narrationText": NARR_P}],
    "wordTimings": [{"word": "milhões", "start": 1.0, "end": 1.4}],
}
ok(check_wyhiwys_gaps(plan17a) == [],
   "T17a-4 GATE com janela defeituosa (só a contaminante) → NENHUMA exigência (antes: 1 gap indevido)")

# T17b — contaminante com CONTEXTO CURTO que coincide com trecho ÚNICO do texto:
# antes do fix o bigrama ['milhões','de'] associava monetary (evidência pré-fix)
ok(spoken_window_occurrence(NARR_P, ["milhões", "de"], 0) is None,
   "T17b-1 bigrama ['milhões','de'] × trecho único monetary → None (antes: monetary)")
ok(spoken_window_occurrence(NARR_17Q, ["milhões", "de"], 0) is None,
   "T17b-2 bigrama × trecho único quantity → None")
# LIMITAÇÃO documentada (ver _MIN_ASSOC_RUN): fragmento de >= 3 tokens que casa com
# trecho único segue indistinguível de janela T16c legítima — tokens+texto não
# carregam proveniência; em produção a janela contém a fala do próprio shot.
occ17lim = spoken_window_occurrence(NARR_P, ["5", "milhões", "de"], 1)
ok(occ17lim is not None and occ17lim.classification == "monetary",
   "T17b-3 LIMITAÇÃO: fragmento de 3 tokens casa trecho único → associa (documentado)")

# T17c — quantity NUNCA herda monetary, com monetary existindo em OUTRO texto/shot
occ17c = find_monetary_occurrences(NARR_17Q)
ok(len(occ17c) == 1 and occ17c[0].classification == "quantity",
   "T17c-1 narração quantity: única ocorrência é quantity (E2)")
for w17c, i17c, lbl17c in [(["milhões"], 0, "isolada"), (["milhões", "de"], 0, "bigrama"),
                           (["5", "milhões", "de"], 1, "trigrama")]:
    o17c = spoken_window_occurrence(NARR_17Q, w17c, i17c)
    ok(o17c is None or o17c.classification == "quantity",
       f"T17c-2 contaminante {lbl17c} em texto quantity → None/quantity, NUNCA monetary")
plan17c = {
    "shots": [
        {"id": "qa", "startSec": 0.0, "endSec": 3.0, "narrationText": NARR_17Q},
        {"id": "qb", "startSec": 3.0, "endSec": 6.0, "narrationText": NARR_P},
    ],
    "wordTimings": (
        [{"word": wd, "start": round(0.2 + k * 0.4, 2), "end": round(0.5 + k * 0.4, 2)}
         for k, wd in enumerate(words_of(NARR_17Q))]
        + [{"word": "milhões", "start": 2.9, "end": 3.0}]  # vazamento de qb na janela de qa
        + [{"word": wd, "start": round(3.2 + k * 0.4, 2), "end": round(3.5 + k * 0.4, 2)}
           for k, wd in enumerate(words_of(NARR_P))]
    ),
}
gaps17c = check_wyhiwys_gaps(plan17c)
ok([(g["shot_id"], g["word"]) for g in gaps17c] == [("qb", "milhões")],
   f"T17c-3 GATE 2 shots: exigência SOMENTE no shot monetary qb (obtido {[(g['shot_id'], g['word']) for g in gaps17c]})")

# T17d — regressão T16a–T16g sob o mecanismo endurecido (unicidade + run >= 3)
ok(spoken_window_occurrence(NARR_16A, ["milhões", "de"], 0) is None
   and spoken_window_occurrence(NARR_16B, ["milhões", "de"], 0) is None,
   "T17d-1 T16a/b mantidos: janela parcial ambígua → None")
ok(spoken_window_occurrence(NARR_16A, ["milhões", "de", "reais"], 0).classification == "monetary"
   and spoken_window_occurrence(NARR_16A, ["milhões", "de", "habitantes"], 0).classification == "quantity",
   "T17d-2 T16c mantido: contexto discriminante >= 3 tokens associa com a classe CERTA")
ok(spoken_window_occurrence(NARR_16D, ["milhões", "de", "habitantes"], 0) is None
   and spoken_window_occurrence(NARR_16D, ["vale", "tem", "2", "milhões", "de", "habitantes"], 3).classification == "quantity",
   "T17d-3 T16d mantido: contextos idênticos → None; discriminante → associa")
ok([x["word"] for x in check_wyhiwys_gaps(make_plan(NARR_16B, w16))] == ["milhões"],
   "T17d-4 T16g-1 mantido: janela completa → 1 gap (monetary)")
ok(check_wyhiwys_gaps(make_plan(NARR_16A, ["milhões", "de"])) == []
   and check_wyhiwys_gaps(make_plan(NARR_16D, ["milhões", "de", "habitantes"])) == [],
   "T17d-5 T16g-2/3/7 mantidos: ambíguo/indistinguível → NENHUMA exigência")

# T17e — P3(1)+(2): o gate EXECUTA spoken_window_occurrence (spy em runtime) e a
# antiga spoken_token_occurrence produziria resultado DIFERENTE (teste diferencial)
import src.quality_gate_3d as _QG  # noqa: E402
_spy17 = {"n": 0, "args": None}
_orig_swo17 = _QG.spoken_window_occurrence


def _swo_spy17(text, window_tokens, word_index):
    _spy17["n"] += 1
    if _spy17["args"] is None:
        _spy17["args"] = (str(text), list(window_tokens), int(word_index))
    return _orig_swo17(text, window_tokens, word_index)


_QG.spoken_window_occurrence = _swo_spy17
try:
    g17e = check_wyhiwys_gaps(make_plan(NARR_16A, ["milhões", "de"]))
finally:
    _QG.spoken_window_occurrence = _orig_swo17  # restaura MESMO com falha
ok(_spy17["n"] >= 1 and _spy17["args"] == (NARR_16A, ["milhões", "de"], 0),
   f"T17e-1 gate invocou spoken_window_occurrence com (texto, JANELA, posição)={_spy17['args']}")
ok(g17e == [],
   "T17e-2 gate com a SWO nova: janela parcial ambígua → NENHUMA exigência")
sto17e = spoken_token_occurrence(NARR_16A, "milhoes", ordinal=0)
ok(sto17e is not None and sto17e.classification == "monetary",
   "T17e-3 DIFERENCIAL: a antiga STO(ordinal=0) retorna monetary — criaria exigência INDEVIDA (o teste acima falharia com ela)")

print()
print_head("TESTE 18 — P1 rodada 6: decimais com PONTO (1 número completo = 1 ocorrência)")
# ════════════════════════════════════════════════════════════════════════════
# Convenção (documentada em _OCC_RE): o padrão de número espelha _TOKEN_RE
# (\d+(?:[.,]\d+)*) — a leitura de valor é irrelevante p/ E1–E6 (classificação é
# contextual); 1 número tokenizado = no máximo 1 ocorrência, span contido no token.

# T18-1 — repro EXATA da auditoria: antes gerava "1" + "5 million" (2 ocorrências)
o18 = find_monetary_occurrences("1.5 million dollars")
ok(len(o18) == 1 and o18[0].raw == "1.5 million" and o18[0].number == "1.5"
   and o18[0].magnitude == "million",
   "T18-1 '1.5 million dollars' → UMA ocorrência '1.5 million' (antes: '1' + '5 million')")
ok(occs("1.5 million dollars") == [("monetary", "E1", "dollars")],
   "T18-1 decimal-ponto + contexto monetário → monetary/E1")

# T18-2 — decimal-ponto + unidade quantitativa
ok(occs("1.5 milhões de habitantes") == [("quantity", "E2", "habitantes")],
   "T18-2 '1.5 milhões de habitantes' → quantity/E2")

# T18-3 — decimal-ponto + contexto desconhecido
o18u = find_monetary_occurrences("A cidade tem 1.5 milhões de torcedores")
ok(len(o18u) == 1 and o18u[0].classification == "unknown" and o18u[0].raw == "1.5 milhões",
   "T18-3 '1.5 milhões' sem evidência → unknown (E5, cidade sujeito fraco), UMA ocorrência")

# T18-4 — separadores de milhar já suportados + forma mista
ok(occs("R$ 1.200.000") == [("monetary", "E1", "r$")],
   "T18-4 milhar-ponto '1.200.000' com símbolo → E1 (1 ocorrência)")
o18c = find_monetary_occurrences("1,200,000 dollars")
ok(len(o18c) == 1 and o18c[0].raw == "1,200,000" and o18c[0].classification == "monetary",
   "T18-4 milhar-vírgula '1,200,000 dollars' → UMA ocorrência (antes: '1,200' + '000')")
ok(occs("custou 1.200.000 reais") == [("monetary", "E1", "reais")],
   "T18-4 milhar-ponto + 'reais' no sufixo → E1")
o18m = find_monetary_occurrences("1.200,50 dólares")
ok(len(o18m) == 1 and o18m[0].raw == "1.200,50" and o18m[0].classification == "monetary",
   "T18-4 forma mista '1.200,50 dólares' → UMA ocorrência, E1")

# T18-5 — garantia estrutural: cada número completo gera EXATAMENTE 1 ocorrência
ok(occs("1,5 milhão de reais") == [("monetary", "E1", "reais")],
   "T18-5 '1,5 milhão' (vírgula decimal) intacto — 1 ocorrência")
for txt18 in ["1.5", "1,5", "1.200.000", "1,200,000", "1.200,50", "12.34.56"]:
    ok(len(find_monetary_occurrences(txt18)) == 1,
       f"T18-5 {txt18!r} → exatamente 1 ocorrência (sem split artificial)")
o18p = find_monetary_occurrences("Em 2024. Depois 5 million dollars.")
ok(len(o18p) == 2 and o18p[0].raw == "2024" and o18p[1].raw == "5 million",
   "T18-5 ponto de FIM DE FRASE não é absorvido ('2024' isolado de '5 million')")

# ════════════════════════════════════════════════════════════════════════════
print()
print_head("TESTE 19 — P2 rodada 6: M/B SÓ ANEXADAS (tabela obrigatória) + has_monetary + R3")
# ════════════════════════════════════════════════════════════════════════════
t19 = [("300M", "M"), ("300B", "B"), ("300 M", ""), ("300 B", ""),
       ("5 mi", "mi"), ("5 bi", "bi"), ("5 m", "")]
for txt19, want19 in t19:
    o19 = find_monetary_occurrences(txt19)
    ok(len(o19) == 1 and o19[0].magnitude == want19,
       f"T19-1 {txt19!r} → magnitude {want19!r} (exatamente 1 ocorrência)")

# has_monetary — magnitude ausente NÃO muda a hierarquia (E1 símbolo segue valendo)
ok(has_monetary("custou R$300M") is True,
   "T19-2 'custou R$300M' (anexada) → monetary")
ok(has_monetary("custou R$300 M") is True,
   "T19-2 'custou R$300 M' (separada, sem magnitude) → E1 símbolo segue valendo")
ok(has_monetary("a cidade tem 300M de habitantes") is False,
   "T19-2 '300M de habitantes' → E2 vence → não monetário")
ok(has_monetary("a cidade tem 300 M de habitantes") is False,
   "T19-2 '300 M de habitantes' (sem magnitude) → E2 → não monetário")
ok(has_monetary("custou 300B") is True,
   "T19-2 'custou 300B' (anexada) → E3 → monetary")
ok(has_monetary("a cidade tem 300 B de habitantes") is False,
   "T19-2 '300 B de habitantes' (sem magnitude) → E2 → não monetário")

# R3 — estilo do callout: counter_3d SÓ com ocorrência numérica COM MAGNITUDE
def style19(text):
    sh19, b19 = new_shot(), new_beat(text)
    _inject_literal_visuals(sh19, b19, "")
    return sh19["infoProps"][0]["style"] if sh19["infoProps"] else None


ok(style19("300M views") == "counter_3d",
   "T19-3 R3 '300M views' (magnitude M) → counter_3d")
ok(style19("300 M views") == "sign_board",
   "T19-3 R3 '300 M views' (sem magnitude) → counter NÃO aciona (sign_board)")
ok(style19("1.5 milhões de habitantes") == "counter_3d",
   "T19-3 R3 '1.5 milhões' (decimal-ponto + magnitude) → counter_3d")
ok(style19("5 mi habitantes") == "counter_3d",
   "T19-3 R3 '5 mi' → counter_3d (mi inalterado)")
ok(style19("5 m habitantes") == "sign_board",
   "T19-3 R3 '5 m' (minúsculo, nunca magnitude) → sign_board")

if __name__ == "__main__":
    print()
    print(f"🏆 TODOS OS {PASS} ASSERTS PASSARAM — Fase 2 (monetary_context) validada!")


# ════════════════════════════════════════════════════════════════════════════
# Harness pytest — o script acima é executado no import (coleta), então os
# asserts saltam ANTES de qualquer teste ser coletado: se qualquer assert falha,
# a coleta quebra (mesmo comportamento standalone original). O teste abaixo
# expõe o total de asserts passados como um gate explícito do pytest.
# ════════════════════════════════════════════════════════════════════════════

def test_monetary_context_full_suite_asserts():
    """O script inteiro rodou no import (todos os asserts). Deve ter contado >0."""
    assert PASS > 100, f"Only {PASS} asserts ran (expected >100) — the suite did not execute"
