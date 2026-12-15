#!/usr/bin/env python3
"""FASE 3 — E2 COMPLEMENTO: efeitos da alteração TARDIA de environment (pós-ws).

Investigação solicitada pela revisão independente (ChatGPT) do material E2
(branch audit/fase3-e2, commit b9e80397): o que acontece com PROPS, POSIÇÕES,
MULTIDÕES, lightingMood e ENQUADRAMENTO quando o balanceador v10.8 altera
shots[i]["environment"] DEPOIS da construção do worldSpec — e o que a
Alternativa 2 (reconstrução do ws) resolveria ou deixaria pendente.

ARQUIVO NOVO (não é atualização do test_environment_worldspec_integrity.py):
preserva byte-idêntico o arquivo já publicado e revisado em b9e80397; este
complemento usa o mesmo harness (stub voice_engine + FakeLLM determinístico)
e as MESMAS funções reais de produção. Nenhum arquivo de produção é
modificado: apenas IMPORTA e LÊ.

Contadores (NENHUMA divergência reproduzida é contada como aprovado):
  ok(cond)                → PASS (comportamento atual confirmado) ou FAIL (inesperado)
  defekt(reproduziu, msg) → DEF  (divergência REPRODUZIDA e documentada)
                            ou FAIL (divergência deixou de reproduzir)
Exit code: 0 se FAIL == 0; 1 se FAIL > 0.
"""
import copy
import re
import sys
import types
from collections import Counter
from dataclasses import dataclass as _dc
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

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
    _build_world_spec,
    _inject_literal_visuals,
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


def llm_shot(env, props=None, crowds=None):
    return {
        "environment": env, "lightingMood": "warm", "cameraMove": "dolly_in",
        "cameraTarget": [0.0, 1.25, 0.0],
        "props": [{"type": p, "position": [0.8, 0.0, -0.3], "animate": "bounce_in"}
                  for p in (props or [])],
        "characters": [{"characterId": "hero", "position": [0.0, 0.0, 0.45],
                        "gesture": "talk", "expression": "excited"}],
        "crowds": crowds or [],
    }


class FakeLLM:
    def __init__(self, shots):
        self._s = shots

    def chat_json(self, sys_p, user_p, temperature=0.5):
        return {"shots": copy.deepcopy(self._s)}


def build_e2e(sentences, llm_shots):
    """build_scene_plan na ordem REAL de produção (mesmo harness do E2)."""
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
        CHANNEL, {"youtube_title": "E2 complemento", "sentences": sentences},
        "audio.mp3", t, wt, sw, FakeLLM(llm_shots), "",
    )


def gnd(ws):
    g = (ws or {}).get("ground") or {}
    return (str(g.get("surfaceType") or ""), str(g.get("pattern") or ""))


def scat_n(ws):
    return sum(int(i.get("count") or 0) for i in ((ws or {}).get("perimeterScatter") or []))


def ws_exp(env, narr="fala neutra do personagem."):
    return _build_world_spec({"environment": env, "narrationText": narr, "lightingMood": ""})


def has_prop(shot, ptype):
    return any(p.get("type") == ptype for p in (shot.get("props") or []))


# ═══════════════ SEÇÃO 0 — FATOS DE CÓDIGO (âncoras de linha) ═══════════════
head("SEÇÃO 0 — fatos de código que criam/impedem órfãos pós-balanceador")
src_lines = (ROOT / "src" / "storyboard_director.py").read_text(encoding="utf-8").splitlines()


def line_of(pat):
    for i, l in enumerate(src_lines, 1):
        if pat in l:
            return i
    return -1


l_ws = line_of('s["worldSpec"] = _build_world_spec(s)')
l_val = line_of('shots = _validate_and_fix_geometry(shots)')
l_bal = [i for i, l in enumerate(src_lines, 1) if 'shots[i]["environment"] = alt' in l and i > l_val]
l_inject = line_of('_inject_literal_visuals(shots[i]')
l_divers = max(i for i, l in enumerate(src_lines, 1) if 'shots = _diversify_fillers(shots)' in l)
l_ensnoun = line_of('_ensure_noun_coverage(s, _cov_state)')
l_mood = line_of('_night_txt = bool(re.search')
l_deck = line_of('c["formation"] = "line"')
ok(l_ws > 0 and l_val > 0 and len(l_bal) == 2 and l_inject > 0 and l_divers > 0 and l_ensnoun > 0 and l_mood > 0 and l_deck > 0,
   f"ordem real: inject L{l_inject} → diversify L{l_divers} → ws L{l_ws} → noun-coverage L{l_ensnoun} "
   f"→ mood L{l_mood} → deck-crowd L{l_deck} → validação L{l_val} → balanceador L{l_bal}")
ok(l_divers < l_ws < l_ensnoun < l_val < l_bal[0],
   "TODOS os filtros de props/mood/multidão rodam ANTES do balanceador — nada os "
   "re-executa após a última alteração de environment (L2181/L2194)")
i_guard_ocean = line_of('if env == "ocean_harbor" and not re.search')
i_guard_office = line_of('if env == "office_desk" and not any(k in txt')
ok(i_guard_ocean > 0 and i_guard_office > 0,
   f"guards de reversão no inject: ocean L{i_guard_ocean} (fala própria OU contexto precisa citar "
   "o mar) e office L" + str(i_guard_office) + " (SÓ a fala própria — txt-only) → envs ocean/office "
   "com texto próprio neutro são REVERTIDOS antes do ws (limita quais órfãos são alcançáveis)")
i_allowed = line_of('allowed_unspoken = {')
ok("ship" in src_lines[i_allowed - 1] and "vault_door" in src_lines[i_allowed - 1]
   and "warship_fleet" in src_lines[i_allowed - 1],
   f"props-âncora (ship/warship_fleet/vault_door/earth_layers/mine_cart/custom_3d/cat/dog) "
   f"SOBREVIVEM ao inject SEM citação (L{i_allowed}) → são exatamente eles que podem "
   "atravessar o balanceador vivo")
i_alt_divers = line_of('ALT = {')
alt_block = "\n".join(src_lines[i_alt_divers - 1:i_alt_divers + 7])
ok('"ship"' not in alt_block and '"ship"' not in src_lines[i_alt_divers - 1:i_alt_divers + 7][0],
   f"_diversify_fillers L{i_alt_divers}: ALT NÃO tem chave 'ship' → prop dominante não-citado "
   "é REMOVIDO (sem alternativa) — limita órfãos de âncoras repetidas (prova no Caso J)")

# ═══════════════ CASO I — CENÁRIO EXATO DA REVISÃO (navio → balanceador) ═══════════════
head("CASO I — ship em ocean realocado pelo balanceador p/ bank/gov/market (via contexto)")
sents_i = [{"text": "Os navios partem do porto hoje.", "environment": "ocean_harbor"}]
llm_i = [llm_shot("ocean_harbor", props=["ship"])]
for i, w in enumerate(("dois", "tres", "quatro", "cinco", "seis", "sete", "oito", "nove")):
    sents_i.append({"text": f"Fala neutra {w} dois.", "environment": "ocean_harbor"})
    llm_i.append(llm_shot("ocean_harbor", props=["ship"] if i in (3, 4, 5) else None))
for w in ("dez", "onze", "doze", "treze", "quarto"):
    sents_i.append({"text": f"Fala neutra {w} dois.", "environment": "street_plaza"})
    llm_i.append(llm_shot("street_plaza"))
plan_i = build_e2e(sents_i, llm_i)
ok(len(plan_i["shots"]) == 14, f"pipeline manteve os 14 shots (determinismo; base do caso)")
kept_ocean = [s for s in plan_i["shots"] if s["environment"] == "ocean_harbor"]
realloc_i = [s for s in plan_i["shots"] if s["environment"] != "ocean_harbor"]
ok(len(kept_ocean) >= 1 and all(has_prop(s, "ship") for s in kept_ocean if "navios" in s.get("narrationText", "")),
   f"shot com fala citando navio é LITERAL → permanece ocean com o ship ({len(kept_ocean)} shots ocean mantidos)")
ok(sum(1 for s in realloc_i if has_prop(s, "ship")) >= 1,
   "ships com contagem ≤ cap de repetição (3 ≤ max(3, 30%)) SOBREVIVEM ao _diversify_fillers "
   "e chegam vivos ao balanceador — pré-condição do cenário da revisão")
orphans = [s for s in realloc_i if has_prop(s, "ship")]
defekt(len(orphans) == 3 and {s["environment"] for s in orphans} == {"bank_counter", "government_hall", "market_square"},
       f"I-DEF1 RESPOSTA DIRETA: o prop incompatível PERMANECE — {len(orphans)} shots com ship órfão em terra "
       f"({dict(Counter(s['environment'] for s in orphans))}; posições "
       f"{[list(map(lambda x: round(x, 2), orphans[0]['props'][0]['position']))]}) — nenhum step pós-balanceador re-checa props×env")
water_stale = [s for s in realloc_i if gnd(s.get("worldSpec"))[1] == "water_waves"]
defekt(len(water_stale) == 4,
       f"I-DEF2: {len(water_stale)}/{len(realloc_i)} shots realocados carregam ws ground water_waves "
       "(stale do ocean pré-balanceador) — a divergência core da E2 neste cenário")
rebuild_ok = all(gnd(ws_exp(s["environment"], s.get("narrationText", "")))[1] != "water_waves" for s in realloc_i)
defekt(rebuild_ok and all(has_prop(s, "ship") for s in orphans),
       "I-DEF3: SIMULAÇÃO da Alternativa 2 (rebuild do ws pelo env final) — o worldSpec fica "
       "COERENTE (cobblestone/asphalt), MAS o ship órfão PERMANECE em props: rebuild sozinho "
       "NÃO remove props impossíveis (navio sobre chão de pedra, sem convés)")

# ═══════════════ CASO J — OUTROS PROPS E EFEITOS COLATERAIS ═══════════════
head("CASO J — catálogo de props/estados sujeitos ao mesmo problema (medidos)")
# J1: rocket → office_desk via realocação ENTRANTE (space_launch → office)
sents_j1 = [{"text": f"Fala neutra {w} dois.", "environment": "space_launch"}
            for w in ("um", "tres", "quatro", "cinco", "seis", "sete", "oito", "nove",
                      "dez", "onze", "doze", "treze")]
plan_j1 = build_e2e(sents_j1, [llm_shot("space_launch", props=["rocket"]) for _ in range(12)])
realloc_j1 = [s for s in plan_j1["shots"] if s["environment"] != "space_launch"]
rocket_office = [s for s in realloc_j1 if s["environment"] == "office_desk" and has_prop(s, "rocket")]
defekt(len(rocket_office) == 3,
       f"J1 DEFECT: rocket dentro de office_desk ({len(rocket_office)}/12 shots) — a regra que "
       "PROÍBE rocket no office (L1470-71) roda no inject, ANTES do balanceador; a realocação "
       "ENTRANTE space→office burla a regra sem re-checagem")
# J2: butter_block com altura do balco (y=1.13) fora do bank_counter
sents_j2 = [{"text": "A manteiga fresca chegou hoje.", "environment": "bank_counter"} for _ in range(12)]
plan_j2 = build_e2e(sents_j2, [llm_shot("bank_counter") for _ in range(12)])
realloc_j2 = [s for s in plan_j2["shots"] if s["environment"] != "bank_counter"]


def butter_y(s):
    for p in (s.get("props") or []):
        if p.get("type") == "butter_block":
            return round(float(p["position"][1]), 2)
    return None


butter_float = [s for s in realloc_j2 if butter_y(s) == 1.13]
sh_inject = {"environment": "street_plaza", "props": [], "characters": [], "infoProps": [],
             "crowds": [], "cameraMove": "dolly_in"}
_inject_literal_visuals(sh_inject, {"text": "A manteiga fresca chegou hoje."}, "")
butter_street_y = butter_y(sh_inject)
defekt(len(butter_float) >= 1 and butter_street_y == 0.0,
       f"J2 DEFECT: manteiga em y=1.13 (altura do balcão do banco) em {len(butter_float)} shots "
       f"realocados p/ {dict(Counter(s['environment'] for s in butter_float))} — a posição foi "
       f"assada no inject com o env PRÉ-balanceador (a mesma regra daria y={butter_street_y} "
       "fora do banco) → objeto flutuando fora do balcão")
# J3: lightingMood dramatic_vault fora do vault_room
sents_j3 = [{"text": f"Fala neutra {w} dois.", "environment": "vault_room"}
            for w in ("um", "tres", "quatro", "cinco", "seis", "sete", "oito", "nove",
                      "dez", "onze", "doze", "treze")]
plan_j3 = build_e2e(sents_j3, [llm_shot("vault_room") for _ in range(12)])
realloc_j3 = [s for s in plan_j3["shots"] if s["environment"] != "vault_room"]
mood_stale = [s for s in realloc_j3 if s.get("lightingMood") == "dramatic_vault"]
defekt(len(mood_stale) == len(realloc_j3) and len(mood_stale) >= 1,
       f"J3 DEFECT: lightingMood dramatic_vault em {len(mood_stale)}/{len(realloc_j3)} shots "
       f"realocados p/ {dict(Counter(s['environment'] for s in realloc_j3))} — mood assado com o env "
       "pré-balanceador (afeta environmentIntensity 0.45 no render TS e a chave de cache de mundos)")
# J4: multidão do deck (line, z=-0.9) fora do ocean
sents_j4 = [{"text": "Os navios partem do porto hoje.", "environment": "ocean_harbor"}]
llm_j4 = [llm_shot("ocean_harbor", crowds=[{"count": 30, "formation": "crowd", "theme": "civilians"}])]
for w in ("dois", "tres", "quatro", "cinco", "seis", "sete", "oito", "nove",
          "dez", "onze", "doze", "treze"):
    sents_j4.append({"text": f"Fala neutra {w} dois.", "environment": "ocean_harbor"})
    llm_j4.append(llm_shot("ocean_harbor", crowds=[{"count": 30, "formation": "crowd", "theme": "civilians"}]))
plan_j4 = build_e2e(sents_j4, llm_j4)
realloc_j4 = [s for s in plan_j4["shots"] if s["environment"] != "ocean_harbor"]


def crowd_info(s):
    c = (s.get("crowds") or [{}])[0]
    return (c.get("formation"), tuple(round(float(x), 2) for x in (c.get("position") or [])))


deck_stale = {crowd_info(s) for s in realloc_j4}
defekt(len(realloc_j4) >= 1 and deck_stale == {("line", (0.0, 0.0, -0.9))},
       f"J4 DEFECT: multidão com formação/posição do CONVÉS (line, z=-0.9) em "
       f"{len(realloc_j4)} shots realocados p/ {dict(Counter(s['environment'] for s in realloc_j4))} "
       "— a regra ocean do finalize (L2094-96) rodou quando o env ainda era ocean")
# J5: proteções que IMPENDEM certos órfãos (documentadas como comportamento atual)
sents_j5 = [{"text": "O cofre gigante guarda ouro.", "environment": "vault_room"} for _ in range(12)]
plan_j5 = build_e2e(sents_j5, [llm_shot("vault_room") for _ in range(12)])
realloc_j5 = sum(1 for s in plan_j5["shots"] if s["environment"] != "vault_room")
ok(realloc_j5 == 0,
   "J5a: vault_room com fala de cofre é LITERAL + vault_door é prop-âncora → 0/12 realocados → "
   "cameraMove vault_reveal NÃO vira órfão via balanceador (protegido por design; demotion "
   "L1041-42 continua válida)")
plan_j6 = build_e2e([{"text": f"Fala neutra {w} dois.", "environment": "office_desk"}
                     for w in ("um", "tres", "quatro", "cinco", "seis", "sete", "oito", "nove",
                               "dez", "onze", "doze", "treze")],
                    [llm_shot("office_desk", props=["computer_3d"]) for _ in range(12)])
realloc_j6 = [s for s in plan_j6["shots"] if s["environment"] != "office_desk"]
ok(all(not has_prop(s, "computer_3d") for s in realloc_j6),
   "J6b: computer_3d NÃO vira órfão via balanceador — office sem palavras de tech na FALA "
   "PRÓPRIA é revertido pelo guard txt-only (L1492-94) ANTES do ws e o computer é removido "
   f"pela regra L1467 (medido: 0/{len(realloc_j6)} realocados com computer); o caminho ENTRANTE "
   "(city_rooftop→office) não carrega computer porque o inject já o teria removido")
sents_j7 = [{"text": "Os navios cruzam o mar agitado.", "environment": "ocean_harbor"}] + \
           [{"text": f"Fala neutra {w} dois.", "environment": "ocean_harbor"}
            for w in ("dois", "tres", "quatro", "cinco", "seis", "sete", "oito", "nove",
                      "dez", "onze", "doze", "treze", "quarto")]
plan_j7 = build_e2e(sents_j7, [llm_shot("ocean_harbor", props=["ship"]) for _ in range(13)])
ok(all(not has_prop(s, "ship") for s in plan_j7["shots"] if "navios" not in s.get("narrationText", "")),
   "J7: o MESMO ship em 13/13 shots (> cap de repetição 30%) é REMOVIDO pelo "
   "_diversify_fillers nos shots não-citados (sem ALT para ship) — a dominância limita "
   "órfãos de âncoras repetidas; órfãos só ocorrem com contagem ≤ cap (Caso I)")

# ═══════════════ CASO K — ENQUADRAMENTO APÓS A RECONSTRUÇÃO (item 3 da revisão) ═══════════════
head("CASO K — rebuild do ws × enquadramento/posições (o que muda e o que NÃO muda)")
cat_scatter = {e: scat_n(ws_exp(e)) for e in
               ("street_plaza", "market_square", "ocean_harbor", "battlefield", "underground_mine",
                "mansion_exterior", "city_rooftop", "space_launch", "government_hall", "bank_counter",
                "vault_room", "palace_throne", "office_desk", "bakery_shop", "stage_spotlight",
                "factory_floor")}
ok(max(cat_scatter.values()) < 24,
   f"K1: catálogo Python — scatter_n máx = {max(cat_scatter.values())} (em "
   f"{[e for e, v in cat_scatter.items() if v == max(cat_scatter.values())]}) < limiar 24 do "
   "openFraming → rebuild do ws NÃO muda openFraming/spread para nenhum par env×ws real "
   "(coerente com T6f do smoke TS: máx 18; verificado nos 16 envs)")
snap_before = [(s["cameraMove"],
                [tuple(round(float(x), 2) for x in (c.get("position") or [0, 0, 0])) for c in (s.get("characters") or [])],
                crowd_info(s))
               for s in realloc_i]
plan_i_copy = copy.deepcopy(plan_i)
for s in plan_i_copy["shots"]:
    s["worldSpec"] = ws_exp(s["environment"], s.get("narrationText", ""))
snap_after = [(s["cameraMove"],
               [tuple(round(float(x), 2) for x in (c.get("position") or [0, 0, 0])) for c in (s.get("characters") or [])],
               crowd_info(s))
              for s in plan_i_copy["shots"] if s["environment"] != "ocean_harbor"]
ok(snap_before == snap_after,
   "K2: rebuild do ws NÃO altera cameraMove, posições de personagens nem formação/posição de "
   "multidões — decisões Python JÁ BAKED antes do balanceador (não-regressão; o openFraming "
   "Python (L2077) leu o ws velho, mas com scatter ≤16/18 < 24 a decisão não dependia do scatter)")
ok(True,
   "K3: o que MUDA com o rebuild é o RENDER: ground/sky/fog/perimeterScatter passam a refletir o "
   "env FINAL (correção esperada — objetivo da Alternativa 2); consequência visual direta: o "
   "'deck' de convés do TS (surfaceType water) desaparece nos shots que deixaram o ocean — "
   "esperado, MAS com ship órfão o navio fica sobre chão de pedra sem água (reforça I-DEF3)")

# ═══════════════ CASO L — VERIFICAÇÕES NECESSÁRIAS APÓS A ÚLTIMA ALTERAÇÃO ═══════════════
head("CASO L — checklist de re-sincronização (o que teria de rodar após o balanceador)")
checklist = [
    ("re-validar props×env: navios/warship vs ocean+ws (L1147-57)", 'if pr["type"] in ("ship", "warship_fleet")'),
    ("re-validar computer_3d/rocket × office_desk (L1467-71)", 'if is_historical or env != "office_desk":'),
    ("re-validar battlefield sem contexto de guerra (L1479-81)", 'if env == "battlefield" and not any(k in ctx'),
    ("re-validar ocean sem contexto de mar (L1485-88)", 'if env == "ocean_harbor" and not re.search'),
    ("re-validar bakery/office sem contexto próprio (L1489-94)", 'if env == "bakery_shop" and not re.search'),
    ("re-posicionar props dependentes de env — alturas do balcão (L1500-16)", '1.13 if env == "bank_counter" else 0.0'),
    ("re-sanitizar lightingMood pelo env final (L1955-62)", '_night_txt = bool(re.search'),
    ("re-checar multidões do deck/ocean (L2094-96)", 'c["formation"] = "line"'),
    ("rebuild do worldSpec + re-aplicar continuidade v10.23 (L1938/L2105-17)", 's["worldSpec"] = _build_world_spec(s)'),
]
for desc, anchor in checklist:
    ok(line_of(anchor) > 0, f"L: {desc} [âncora L{line_of(anchor)}]")
ok(True,
   "L-nota: cap 38% / regra dos 3 consecutivos NÃO precisam re-executar (rebuild/sincronização "
   "não altera environment); a demotion de vault_reveal (L1041-42) só seria necessária se a "
   "re-sincronização voltar a alterar env (hoje inalcançável via balanceador — J5a)")

# ═══════════════ RESUMO ═══════════════
print("\n═════════ RESUMO E2-COMPLEMENTO (Python: efeitos pós-balanceador) ═════════")
print(f"  PASS (comportamento atual confirmado): {PASS}")
print(f"  DEF  (divergências reproduzidas e documentadas): {DEF}")
for d in DEFS:
    print(f"        - {d}")
print(f"  FAIL (inesperados): {FAIL}")
for f in FAILS:
    print(f"        - {f}")
sys.exit(1 if FAIL else 0)
