#!/usr/bin/env python3
"""FASE 3 — ETAPA E2: AUDITORIA DE INTEGRIDADE environment × worldSpec.

Investiga o problema arquitetural apontado pela auditoria: o worldSpec é
construído (L1938) ANTES de todas as etapas que ainda podem modificar
shots[i]["environment"] (validação geométrica L2119 e balanceamento v10.8
L2122+), permitindo que o environment final represente um cenário enquanto o
worldSpec continua representando outro.

Este arquivo DOCUMENTA o comportamento ATUAL (commit-base c27aa3d) SEM
corrigir nada. Nenhum arquivo de produção é modificado: apenas IMPORTA e LÊ.

Seções:
  0 — Fluxo real: ordem das escritas (fatos de código; provas runtime nos casos)
  A — Ambiente inválido recebido e substituído depois (worldSpec acompanha?)
  B — Correção pela validação geométrica (fallback + antiflicker)
  C — Alteração pelo balanceamento v10.8
  D — Injeção literal (_inject_literal_visuals) antes/depois do worldSpec
  E — Múltiplas alterações (validação + balanceamento; cadeia A-B-A)
  F — Caminho sem alterações + continuidade v10.23 (escrita de worldSpec #2)
  G — Dependência da validação geométrica AO worldSpec (navios × ground)
  H — Consequências funcionais (contradição indoor×outdoor nos dados)

Contadores (NENHUMA divergência reproduzida é contada como aprovado):
  ok(cond)                → PASS (comportamento atual confirmado) ou FAIL (inesperado)
  defekt(reproduziu, msg) → DEF  (divergência REPRODUZIDA e documentada)
                            ou FAIL (divergência deixou de reproduzir)
Exit code: 0 se FAIL == 0; 1 se FAIL > 0.

Par (TS — consumo/render): engine_3d/smoke_worldspec_integrity.ts.
"""
import copy
import json
import re
import sys
import types
from collections import Counter
from dataclasses import dataclass as _dc
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

# Stub do voice_engine (mesmo padrão de test_monetary_context.py / E1)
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

from src.storyboard_director import (  # noqa: E402
    VALID_ENVS,
    _build_world_spec,
    _inject_literal_visuals,
    _validate_and_fix_geometry,
    build_scene_plan,
)
from config import Channel3DConfig  # noqa: E402

CHANNEL = Channel3DConfig(
    code="br", language="pt", language_name="Português (BR)",
    voice="pt-BR-AntonioNeural", voice_rate="+0%", youtube_token_env="",
    default_hashtags=[],
)

PASS = 0
DEF = 0
FAIL = 0
FAILS = []
DEFS = []


def ok(cond, msg):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  ✓ {msg}")
    else:
        FAIL += 1
        FAILS.append(msg)
        print(f"  ✗ INESPERADO: {msg}")


def defekt(reproduziu, msg):
    global DEF, FAIL
    if reproduziu:
        DEF += 1
        DEFS.append(msg)
        print(f"  ⚠ DEF-documentado: {msg}")
    else:
        FAIL += 1
        FAILS.append("divergência não reproduziu: " + msg)
        print(f"  ✗ INESPERADO (divergência NÃO reproduziu): {msg}")


def head(t):
    print(f"\n══ {t} ══")


# ── helpers (mesmos do E1, aprovados) ────────────────────────────────────────
def make_shot(env, narr="fala neutra do personagem.", props=None, cam="dolly_in"):
    return {
        "id": 1, "startSec": 0.0, "endSec": 3.0, "environment": env,
        "cameraMove": cam, "cameraTarget": [0.0, 1.25, 0.0],
        "props": [{"type": p, "position": [0.8, 0.0, -0.3], "animate": "bounce_in"}
                  for p in (props or [])],
        "characters": [{"characterId": "hero", "position": [0.0, 0.0, 0.45],
                        "gesture": "talk", "expression": "excited"}],
        "infoProps": [], "sfxEvents": [], "crowds": [],
        "narrationText": narr,
    }


def llm_shot(env, props=None, cam="dolly_in"):
    return {
        "environment": env, "lightingMood": "warm", "cameraMove": cam,
        "cameraTarget": [0.0, 1.25, 0.0],
        "props": [{"type": p, "position": [0.8, 0.0, -0.3], "animate": "bounce_in"}
                  for p in (props or [])],
        "characters": [{"characterId": "hero", "position": [0.0, 0.0, 0.45],
                        "gesture": "talk", "expression": "excited"}],
    }


class FakeLLM:
    def __init__(self, shots):
        self._shots = shots

    def chat_json(self, sys_p, user_p, temperature=0.5):
        return {"shots": copy.deepcopy(self._shots)}


def build_e2e(sentences, llm_shots):
    """build_scene_plan na ordem REAL de produção."""
    wt, sw = [], []
    t = 0.0
    for i, sdict in enumerate(sentences):
        text = sdict["text"]
        start = t
        for w in re.findall(r"[^\W_]+|\$", text, re.UNICODE):
            wt.append(WordTiming(word=w, start=round(t, 3), end=round(t + 0.18, 3)))
            t += 0.22
        dur = max(0.9, t - start + 0.05)
        sw.append(SentenceWindow(id=i + 1, text=text, start_sec=round(start, 3),
                                 end_sec=round(t, 3)))
        t = start + dur
    return build_scene_plan(
        CHANNEL, {"youtube_title": "E2 integridade", "sentences": sentences},
        "audio.mp3", t, wt, sw, FakeLLM(llm_shots), "",
    )


def ws_ground(ws):
    g = (ws or {}).get("ground") or {}
    return (str(g.get("surfaceType") or ""), str(g.get("pattern") or ""))


def ws_indoor(ws):
    return bool(((ws or {}).get("atmosphere") or {}).get("isIndoor"))


_MISSING = object()


def _flatten_ws(obj, prefix=""):
    if isinstance(obj, dict):
        items = {}
        for k in sorted(obj):
            items.update(_flatten_ws(obj[k], f"{prefix}.{k}" if prefix else str(k)))
        return items
    if isinstance(obj, (list, tuple)):
        items = {}
        for i, v in enumerate(obj):
            items.update(_flatten_ws(v, f"{prefix}[{i}]"))
        return items
    return {prefix: obj}


def ws_expected(env, narr="fala neutra do personagem."):
    """worldSpec ESPERADO para um env final (fonte real: _build_world_spec)."""
    return _build_world_spec({"environment": env, "narrationText": narr, "lightingMood": ""})


def ws_diff_fields(final_env, world_spec, narr="fala neutra do personagem."):
    a = _flatten_ws(world_spec or {})
    b = _flatten_ws(ws_expected(final_env, narr))
    return [k for k in sorted(set(a) | set(b)) if a.get(k, _MISSING) != b.get(k, _MISSING)]


def ws_mismatch(final_env, world_spec, narr="fala neutra do personagem."):
    return len(ws_diff_fields(final_env, world_spec, narr)) > 0


INDOOR_ENVS = {"vault_room", "bank_counter", "government_hall", "palace_throne",
               "office_desk", "bakery_shop", "stage_spotlight"}

# ═══════════════ SEÇÃO 0 — FLUXO REAL: ORDEM DAS ESCRITAS ═══════════════
head("SEÇÃO 0 — fluxo real (fatos de código; provas runtime nos casos A–F)")
src_txt = (ROOT / "src" / "storyboard_director.py").read_text(encoding="utf-8")
src_lines = src_txt.splitlines()


def line_of(pat):
    for i, l in enumerate(src_lines, 1):
        if pat in l:
            return i
    return -1


l_merge = line_of('shots[i]["environment"] = b.get("suggested_env"')
l_inject = line_of('_inject_literal_visuals(shots[i]')
l_ws = line_of('s["worldSpec"] = _build_world_spec(s)')
l_cont = line_of('_prev_ws = shots[_i - 1].get("worldSpec")')
l_val = line_of('shots = _validate_and_fix_geometry(shots)')
l_bal = [i for i, l in enumerate(src_lines, 1)
         if 'shots[i]["environment"] = alt' in l and i > l_val]
l_cta = line_of('inject_final_cta(shots, channel.language)')
ok(l_merge > 0 and l_inject > 0 and l_ws > 0 and l_cont > 0 and l_val > 0 and l_cta > 0 and len(l_bal) == 2,
   f"sites de escrita localizados: merge L{l_merge} → inject L{l_inject} → worldSpec L{l_ws} → "
   f"continuidade L{l_cont} → validação L{l_val} → balanceador L{l_bal} → CTA L{l_cta}")
ok(l_merge < l_inject < l_ws < l_cont < l_val < l_bal[0] < l_bal[1] < l_cta,
   "ORDEM REAL: merge → inject → CONSTRUÇÃO do worldSpec → continuidade (escrita ws #2) → "
   "validação (escreve env DEPOIS do ws) → balanceador (escreve env DEPOIS do ws) → CTA")

fn_ranges = {}
_cur = None
for i, l in enumerate(src_lines, 1):
    m = re.match(r"^def (\w+)", l)
    if m:
        if _cur:
            fn_ranges[_cur[0]] = (_cur[1], i - 1)
        _cur = (m.group(1), i)
if _cur:
    fn_ranges[_cur[0]] = (_cur[1], len(src_lines))


def func_of(i):
    for name, (a, b) in fn_ranges.items():
        if a <= i <= b:
            return name
    return "?"


env_writes = [i for i, l in enumerate(src_lines, 1) if re.search(r'\["environment"\]\s*=[^=]', l)]
ws_writes = [i for i, l in enumerate(src_lines, 1)
             if re.search(r'\["worldSpec"\]\s*=[^=]|setdefault\("worldSpec"', l)]
allowed_env = {"build_scene_plan", "_validate_and_fix_geometry", "_inject_literal_visuals"}
forbidden = ("_diversify_fillers", "_cap_custom_hero", "_bind_prop_triggers",
             "structural_lint", "inject_final_cta")
ok(all(func_of(i) in allowed_env for i in env_writes)
   and not any(func_of(i) in forbidden for i in env_writes),
   f"todas as {len(env_writes)} escritas de environment estão em "
   f"{sorted({func_of(i) for i in env_writes})} — NENHUMA em fillers/cap/bind/lint/CTA "
   f"(funções verificadas por janela de linhas)")
ok(all(func_of(i) == "build_scene_plan" for i in ws_writes),
   f"todas as {len(ws_writes)} escritas de worldSpec estão em build_scene_plan: "
   f"construção L{l_ws} (única) + continuidade L{l_cont}")
n_ws_build = sum(1 for l in src_lines if re.search(r'\["worldSpec"\]\s*=\s*_build_world_spec\(', l))
ok(n_ws_build == 1, f"o worldSpec é construído EXATAMENTE 1 vez (L{l_ws}) e nunca reconstruído "
                    "depois — nenhuma sincronização pós-mudança de env existe")

bws_txt = "\n".join(src_lines[fn_ranges["_build_world_spec"][0] - 1:fn_ranges["_build_world_spec"][1]])
mood_code_lines = [l for l in bws_txt.splitlines() if re.search(r"\bmood\b", l.split("#")[0])]
ok(len(mood_code_lines) == 1,
   "_build_world_spec NÃO usa lightingMood no corpo (apenas atribuição morta em "
   f"L{fn_ranges['_build_world_spec'][0] + 2}) → a sanitização de mood L{l_ws + 17}+ "
   "RODA DEPOIS da construção mas NÃO diverge o worldSpec (não-dependência confirmada)")
ok(line_of('_ground_pat = str(((sh.get("worldSpec")') in range(*fn_ranges["_validate_and_fix_geometry"]),
   "DEPENDÊNCIA: _validate_and_fix_geometry LÊ o worldSpec (ground.pattern p/ navios, L"
   f"{line_of('_ground_pat = str(((sh.get(') }) — a validação depende do ws JÁ construído")
qg_txt = (ROOT / "src" / "quality_gate_3d.py").read_text(encoding="utf-8")
mc_txt = (ROOT / "src" / "monetary_context.py").read_text(encoding="utf-8")
ok(not re.search(r'\["environment"\]\s*=[^=]|\["worldSpec"\]\s*=[^=]', qg_txt)
   and not re.search(r'\["environment"\]\s*=[^=]|\["worldSpec"\]\s*=[^=]', mc_txt),
   "quality_gate_3d.py e monetary_context.py NÃO escrevem environment/worldSpec "
   "(apenas leitura/pontuação) — fora da cadeia de divergência")

# ═══════════════ CASO A — AMBIENTE INVÁLIDO ═══════════════
head("CASO A — env inválido (ship_deck) recebido e substituído DEPOIS: o ws acompanha?")
plan_a = build_e2e([{"text": "Fala neutra um dois tres.", "environment": "ship_deck"}],
                   [llm_shot("ship_deck")])
s0 = plan_a["shots"][0]
ok(s0["environment"] == "street_plaza",
   "A1: env final validado TARDIAMENTE = street_plaza (merge mantém o inválido porque "
   "suggested_env também é inválido — substituição só ocorre na validação L2119)")
ok(ws_ground(s0.get("worldSpec")) == ("grass", "plain"),
   "A2: worldSpec FINAL = grass — construído de ship_deck PRÉ-validação (L1938 < L2119); "
   "o ws NÃO acompanha a substituição")
defekt(ws_mismatch(s0["environment"], s0.get("worldSpec"), s0.get("narrationText", "")),
       "A3 DEFECT: env final street_plaza × worldSpec grass divergem — campos: "
       + ", ".join(ws_diff_fields(s0["environment"], s0.get("worldSpec"), s0.get("narrationText", ""))))
plan_a2 = build_e2e([{"text": "Fala neutra um dois tres."}], [llm_shot("ship_deck")])
s0b = plan_a2["shots"][0]
ok(s0b["environment"] == "street_plaza" and ws_ground(s0b.get("worldSpec")) == ("asphalt", "asphalt_road")
   and not ws_mismatch(s0b["environment"], s0b.get("worldSpec"), s0b.get("narrationText", "")),
   "A4 contraste: suggested_env AUSENTE → merge L1894 substitui pelo default street_plaza "
   "ANTES do ws → worldSpec asphalt coerente (o merge é o validador efetivo desse caminho)")

# ═══════════════ CASO B — VALIDAÇÃO GEOMÉTRICA ALTERA ENV ═══════════════
head("CASO B — _validate_and_fix_geometry altera env com ws JÁ construído (unidade)")
sh_b = make_shot("ship_deck")
sh_b["worldSpec"] = _build_world_spec(sh_b)
v_b = _validate_and_fix_geometry([sh_b])[0]
ok(v_b["environment"] == "street_plaza",
   "B1: fallback de env inválido escreve street_plaza (L1039) — env alterado pela validação")
ok(ws_ground(v_b.get("worldSpec")) == ("grass", "plain"),
   "B1: worldSpec permanece grass (não regenerado pela validação)")
defekt(ws_mismatch(v_b["environment"], v_b.get("worldSpec"), v_b.get("narrationText", "")),
       "B1 DEFECT: validação alterou o env e o worldSpec ficou stale (grass × street_plaza)")

trip = [make_shot("street_plaza"), make_shot("vault_room"), make_shot("street_plaza")]
for s in trip:
    s["worldSpec"] = _build_world_spec(s)
v_t = _validate_and_fix_geometry(trip)
ok(v_t[1]["environment"] == "street_plaza",
   "B2: ANTIFLICKER (L1030-1037) escreve o env do shot do MEIO = prev (vault_room → "
   "street_plaza; env não-protegido e sem props-âncora) — site de escrita de env #6")
ok(ws_ground(v_t[1].get("worldSpec")) == ("cobblestone", "stone_floor") and ws_indoor(v_t[1].get("worldSpec")),
   "B2: worldSpec do meio permanece cobblestone/INDOOR (vault_room) — nenhum site "
   "reconstrói o ws depois (L1938 é único; continuidade rodou ANTES da validação)")
defekt(ws_mismatch(v_t[1]["environment"], v_t[1].get("worldSpec"), v_t[1].get("narrationText", ""))
       and ws_indoor(v_t[1].get("worldSpec")) and v_t[1]["environment"] == "street_plaza",
       "B2 DEFECT: shot de RUA (outdoor) com worldSpec de INTERIOR (vault) — contradição "
       "indoor×outdoor criada pelo antiflicker APÓS o bloco de continuidade já ter rodado")

# ═══════════════ CASO C — BALANCEAMENTO ALTERA ENV ═══════════════
head("CASO C — balanceador v10.8 altera env DEPOIS do ws (12 shots neutros válidos)")
sents_c = [{"text": f"Fala neutra {w} dois.", "environment": "street_plaza"}
           for w in ("um", "tres", "quatro", "cinco", "seis", "sete", "oito", "nove",
                     "dez", "onze", "doze", "treze")]
plan_c = build_e2e(sents_c, [llm_shot("street_plaza") for _ in range(12)])
realloc_c = [s for s in plan_c["shots"] if s["environment"] != "street_plaza"]
ok(len(realloc_c) >= 1,
   f"C1: balanceador realocou {len(realloc_c)}/12 shots p/ "
   f"{dict(Counter(s['environment'] for s in realloc_c))} (cap 38% + regra dos 3 consecutivos)")
stale_c = [s for s in realloc_c if ws_mismatch(s["environment"], s.get("worldSpec"), s.get("narrationText", ""))]
defekt(len(stale_c) == len(realloc_c) and len(stale_c) >= 1,
       f"C2 DEFECT: {len(stale_c)}/{len(realloc_c)} shots realocados MANTÊM o worldSpec de "
       "street_plaza (asphalt) — env alterado pelo balanceador (L2181/L2194) com ws stale")
kept_c = [s for s in plan_c["shots"] if s["environment"] == "street_plaza"]
ok(all(not ws_mismatch(s["environment"], s.get("worldSpec"), s.get("narrationText", "")) for s in kept_c),
   f"C3 contraste: os {len(kept_c)} shots NÃO realocados permanecem coerentes (env × ws × asphalt)")

# ═══════════════ CASO D — INJEÇÃO LITERAL (ANTES/DEPOIS DO WS) ═══════════════
head("CASO D — _inject_literal_visuals muda env ANTES da construção do ws (coerente)")
sh_d = make_shot("street_plaza", narr="Os navios partiram do porto antigo.")
_inject_literal_visuals(sh_d, {"text": sh_d["narrationText"]}, "")
ok(sh_d["environment"] == "ocean_harbor",
   "D1: inject escreve ocean_harbor no env (ramo marítimo L1428-1434) — site de escrita "
   "de env #3..#5, TODOS antes do ws (L1927 < L1938)")
ws_d = _build_world_spec(sh_d)  # mimetiza a ordem real: inject → build ws
ok(ws_ground(ws_d) == ("water", "water_waves")
   and not ws_mismatch(sh_d["environment"], ws_d, sh_d["narrationText"]),
   "D2: worldSpec construído DEPOIS do inject reflete o env corrigido (water) — cadeia "
   "coerente; a divergência NÃO nasce no inject (nasce nas etapas pós-ws: casos A/B/C/E)")

# ═══════════════ CASO E — MÚLTIPLAS ALTERAÇÕES ═══════════════
head("CASO E — env alterado por MAIS de uma etapa após o ws (12 shots ship_deck)")
sents_e = [{"text": f"Fala neutra {w} dois.", "environment": "ship_deck"}
           for w in ("um", "tres", "quatro", "cinco", "seis", "sete", "oito", "nove",
                     "dez", "onze", "doze", "treze")]
plan_e = build_e2e(sents_e, [llm_shot("ship_deck") for _ in range(12)])
dist_e = Counter(s["environment"] for s in plan_e["shots"])
ok(len(dist_e) > 1 and set(dist_e) <= {"street_plaza", "bank_counter", "government_hall", "market_square"},
   f"E1: DUAS etapas escreveram env após o ws — validação (→ street_plaza) e balanceador "
   f"(→ {sorted(set(dist_e) - {'street_plaza'})}); distribuição final {dict(dist_e)}")
ok(all(ws_ground(s.get("worldSpec")) == ("grass", "plain") for s in plan_e["shots"]),
   "E2: TODOS os 12 worldSpecs = grass (derivados de ship_deck pré-validação) — o ws "
   "não acompanha NENHUMA das duas alterações; a ÚLTIMA escrita vence no env, e o ws "
   "fica preso à PRIMEIRA")
div_e = [s for s in plan_e["shots"] if ws_mismatch(s["environment"], s.get("worldSpec"), s.get("narrationText", ""))]
defekt(len(div_e) == len(plan_e["shots"]),
       f"E3 DEFECT: {len(div_e)}/{len(plan_e['shots'])} shots divergem env×ws no JSON final "
       "(ws grass de ship_deck × envs street/bank/gov/market)")
conf_e = [s for s in plan_e["shots"] if s["environment"] in INDOOR_ENVS and not ws_indoor(s.get("worldSpec"))]
defekt(len(conf_e) >= 1,
       f"E4 DEFECT: {len(conf_e)} shots com env de INTERIOR {dict(Counter(s['environment'] for s in conf_e))} "
       "carregam worldSpec OUTDOOR (grass) — contradição indoor×outdoor nos dados entregues ao render")
chain = build_e2e(
    [{"text": "Fala neutra um dois tres.", "environment": "street_plaza"},
     {"text": "Fala neutra quatro cinco seis.", "environment": "vault_room"},
     {"text": "Fala neutra sete oito nove.", "environment": "street_plaza"}],
    [llm_shot(e) for e in ("street_plaza", "vault_room", "street_plaza")])
ok(all(s["environment"] == "street_plaza" for s in chain["shots"]),
   "E5: no fluxo REAL (A-B-A), o antiflicker unifica os 3 envs em street_plaza")
ok(ws_ground(chain["shots"][1].get("worldSpec")) == ("cobblestone", "stone_floor")
   and ws_indoor(chain["shots"][1].get("worldSpec")),
   "E5: o worldSpec do shot do meio NO JSON FINAL continua vault (cobblestone/indoor) — "
   "a continuidade v10.23 não o corrigiu (rodou antes) e nada reconstrói depois")
defekt(ws_mismatch(chain["shots"][1]["environment"], chain["shots"][1].get("worldSpec"),
                   chain["shots"][1].get("narrationText", "")),
       "E6 DEFECT (fluxo E2E completo): shot de rua com worldSpec indoor entregue ao render — "
       "a última alteração de env (antiflicker) prevalece no env, mas o ws NÃO acompanha")

# ═══════════════ CASO F — CAMINHO SEM ALTERAÇÕES ═══════════════
head("CASO F — fluxo normal sem mudanças de env + continuidade v10.23 (ws-write #2)")
plan_f = build_e2e([{"text": "O mercado vender preço alto.", "environment": "market_square"}],
                   [llm_shot("market_square")])
sf = plan_f["shots"][0]
ok(sf["environment"] == "market_square",
   "F1: env literal protegido NÃO é alterado por nenhuma etapa (validação/balanceador)")
ok(not ws_mismatch(sf["environment"], sf.get("worldSpec"), sf.get("narrationText", "")),
   "F2: sem mudança de env, o worldSpec permanece coerente "
   f"({ws_ground(sf.get('worldSpec'))} × market_square)")
pf1 = build_e2e([{"text": "O mercado vender preço alto.", "environment": "market_square"}],
                [llm_shot("market_square")])
pf2 = build_e2e([{"text": "O mercado vender preço alto.", "environment": "market_square"}],
                [llm_shot("market_square")])
ok(json.dumps(pf1, sort_keys=True) == json.dumps(pf2, sort_keys=True),
   "F3 determinismo: duas execuções idênticas → scene_plan byte-idêntico")
plan_f2 = build_e2e(
    [{"text": "Os navios cruzam o mar.", "environment": "ocean_harbor"},
     {"text": "A areia da praia guarda conchas.", "environment": "ocean_harbor"}],
    [llm_shot("ocean_harbor"), llm_shot("ocean_harbor")])
ws_alone = _build_world_spec({"environment": "ocean_harbor",
                              "narrationText": "A areia da praia guarda conchas.",
                              "lightingMood": ""})
ok(ws_ground(plan_f2["shots"][1].get("worldSpec")) == ws_ground(plan_f2["shots"][0].get("worldSpec"))
   == ("water", "water_waves"),
   "F4: CONTINUIDADE v10.23 (L2105-2117) copia o ground do shot anterior p/ o atual "
   "(mesma locação + mesmo mood) — SEGUNDO site de escrita de worldSpec, reproduzido no fluxo real")
ok(ws_ground(ws_alone) == ("sand", "sand_dunes") and ws_ground(ws_alone) != ws_ground(plan_f2["shots"][1].get("worldSpec")),
   "F5: o ground próprio do shot 2 (sand, derivado da fala 'areia/praia') foi SOBRESCrito "
   "pela continuidade — comportamento atual confirmado (por design v10.23(4); env×ws segue "
   "coerente aqui: ocean_harbor ↔ water)")

# ═══════════════ CASO G — DEPENDÊNCIA VALIDAÇÃO × WORLDSPEC ═══════════════
head("CASO G — a validação geométrica DEPENDE do worldSpec (navios × ground.pattern)")
dep_w = make_shot("street_plaza", props=["ship"])
dep_w["worldSpec"] = _build_world_spec({"environment": "ocean_harbor",
                                        "narrationText": "fala neutra do personagem.",
                                        "lightingMood": ""})
dep_g = make_shot("street_plaza", props=["ship"])
dep_g["worldSpec"] = _build_world_spec({"environment": "ship_deck",
                                        "narrationText": "fala neutra do personagem.",
                                        "lightingMood": ""})
v_dep = _validate_and_fix_geometry([copy.deepcopy(dep_w), copy.deepcopy(dep_g)])
ok([p["type"] for p in v_dep[0]["props"]] == ["ship"],
   "G1: MESMO env street_plaza com ws ground water_waves → ship PRESERVADO "
   "(L1151: o validador lê o ws, não o env)")
ok([p["type"] for p in v_dep[1]["props"]] == [],
   "G2: MESMO env street_plaza com ws ground grass → ship REMOVIDO — mudando SOMENTE o "
   "worldSpec, o resultado da validação muda (prova de dependência p/ Alternativa 1: "
   "mover a construção do ws ALTERARIA o comportamento do validador)")

# ═══════════════ RESUMO ═══════════════
print("\n═════════ RESUMO E2 (Python: integridade environment × worldSpec) ═════════")
print(f"  PASS (comportamento atual confirmado): {PASS}")
print(f"  DEF  (divergências reproduzidas e documentadas): {DEF}")
for d in DEFS:
    print(f"        - {d}")
print(f"  FAIL (inesperados): {FAIL}")
for f in FAILS:
    print(f"        - {f}")
sys.exit(1 if FAIL else 0)
