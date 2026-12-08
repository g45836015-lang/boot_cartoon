"""v10.9: guarda-costas WYHIWYS UNIVERSAL — as 2 camadas baratas ANTES do render.

Camada 1 (roteiro): valida que TUDO que o narrador diz é desenhável com o catálogo 3D.
    Se o roteirista falar de um objeto que não existe no motor (ex.: trem, catedral),
    a frase é reescrita para um objeto do catálogo ANTES da voz ser sintetizada.
Camada 2 (plano): audita fala->cena shot por shot (só texto, sem vídeo) ANTES do render.
    Retorna feedback dirigido para re-coreografar (custa segundos, não 11 minutos).

Ambas usam 1–2 chamadas LLM baratas e NUNCA bloqueiam produção: qualquer falha
nelas é benigna (log + segue) — o Quality Gate visual continua como rede final.
"""
import json
import re
from typing import Any, Dict, List

from src.spoken_text import scrub_spoken, unnatural_reason, pt_catalog_phrase


def _props_catalog() -> List[str]:
    from src.storyboard_director import VALID_PROPS
    return sorted(VALID_PROPS)


def audit_script_drawable(script: Dict[str, Any], channel, llm, facts_text: str = "") -> Dict[str, Any]:
    """Camada 1 — retorna o script (possivelmente com frases reescritas). Nunca levanta.
    v10.14: com facts_text, também caça nomes próprios INVENTADOS/alterados
    (ex.: 'Gialisha' que devia ser Haji Ali — falado e legendado no vídeo!)."""
    try:
        sents = script.get("sentences") or []
        if not sents:
            return script
        catalog = ", ".join(_props_catalog())
        # v10.11 GUARDA DE LINGUAGEM (determinística, custa 0): texto falado tem que
        # ser linguagem natural — props citados viram frase PT pelo dicionário único
        lang_fixed = 0
        for i, s in enumerate(sents):
            if unnatural_reason(str(s.get("text", ""))):
                s["text"] = scrub_spoken(str(s.get("text", "")))
                lang_fixed += 1
        lines = [f'{i + 1}. {s.get("text", "")}' for i, s in enumerate(sents)]
        user_p = (
            f"3D prop catalog (ONLY these physical objects exist in the 3D engine): {catalog}\n\n"
            "Script sentences:\n" + "\n".join(lines) +
            "\n\nTask: for EACH sentence, list concrete physical objects it mentions that CANNOT be "
            "drawn with the catalog above. Abstract concepts, feelings, numbers, places, people, "
            "job titles (mayor/king/president) and ANIMALS (cat_3d/dog_3d exist!) do NOT count. "
            "DOMAIN OBJECTS (train, wagon, tram, station, ferry, mine elevator, story-specific "
            "vehicles/structures) are DRAWABLE via the parametric custom_object — do NOT report "
            "them either. NEVER report the story's protagonist or any character/species as not "
            "drawable — swapping the protagonist (person/animal) for an object destroys the story. "
            + (f"\nVerified facts: {facts_text[:500]}\nALSO: list under \"names\" every capitalized proper name "
               "in the sentences that is NOT present in the Verified facts (invented or misspelled "
               "names) — real stories must speak fact-verified names or generic terms. " if facts_text else "") +
            "Return ONLY JSON: "
            '{"bad": [{"idx": 1, "objects": ["trem"]}, ...], "names": [{"idx": 5, "name": "X"}]} '
            '(omit "names" when empty).'
        )
        res = llm.chat_json(
            "You are a strict script-visual feasibility auditor. Return valid JSON only.",
            user_p, temperature=0.0,
        )
        bad = res.get("bad") if isinstance(res, dict) else []
        bad_map: Dict[int, List[str]] = {}
        for b in (bad or []):
            if isinstance(b, dict):
                try:
                    idx = int(b.get("idx"))
                    objs = [str(o) for o in (b.get("objects") or []) if str(o).strip()]
                    if 1 <= idx <= len(sents) and objs:
                        bad_map[idx] = objs
                except (TypeError, ValueError):
                    continue
        # v10.14: nomes próprios inventados/alterados -> reescrita para o nome verificado ou termo genérico
        name_map: Dict[int, str] = {}
        if facts_text:
            for nv in (res.get("names") or [] if isinstance(res, dict) else []):
                if isinstance(nv, dict):
                    try:
                        nidx = int(nv.get("idx"))
                        nm = str(nv.get("name", "")).strip()
                        if 1 <= nidx <= len(sents) and nm:
                            name_map[nidx] = nm
                    except (TypeError, ValueError):
                        continue
            if name_map:
                print(f"[scene_guard] Camada 1: nome(s) não-verificado(s) nos fatos: {sorted(set(name_map.values()))}")
        if not bad_map and not name_map:
            print(f"[scene_guard] Camada 1: {lang_fixed} frase(s) limpa(s) pelo dicionário PT ✓ | roteiro desenhável ✓")
            return script
        # v10.11: reescrita LLM SÓ para desenhabilidade (máx 5 — o auditor flash-lite
        # marcou 10/16 numa run: reescrita em massa virou vetor da doença) e com o
        # catálogo em PALAVRAS PT — o modelo de reescrita nunca vê IDs para colar!
        rewrite_map2: Dict[int, str] = {idx: f"not drawable: {', '.join(objs)}" for idx, objs in bad_map.items()}
        for nidx, nm in name_map.items():
            rewrite_map2[nidx] = f'"{nm}" is an invented/misspelled proper name — replace it with the fact-verified name or a generic term'
        rewrite_items = sorted(rewrite_map2.items())[:5]
        rewrite_lines = [
            f"{idx}. ({reason}) current text: {sents[idx - 1].get('text', '')}"
            for idx, reason in rewrite_items
        ]
        res2 = llm.chat_json(
            "You rewrite cartoon script sentences. Return valid JSON only.",
            "Rewrite ONLY these sentences keeping meaning, rhythm and 2nd person, swapping the "
            "not-drawable objects for concrete objects from this catalog (write ONLY natural "
            "spoken words in the script's language): " + pt_catalog_phrase() +
            ". NEVER write identifiers like stamp_seal or gold_bar, NEVER the word underline, "
            "NEVER underscores. NEVER change the sentence's subject/protagonist identity "
            "(a person or animal stays the same — only swap the impossible OBJECT). "
            "NEVER swap a DOMAIN object for an unrelated one: a train station stays a station, "
            "a wagon stays a wagon (rephrase naturally; do NOT write mansion/car instead). "
            "For invented/misspelled proper names, use the exact verified name or a generic term. "
            "Keep each sentence under 12 words.\n" + "\n".join(rewrite_lines) +
            '\nReturn ONLY JSON: {"sentences": [{"idx": N, "text": "new text"}, ...]}',
            temperature=0.35,
        )
        rewritten = res2.get("sentences") if isinstance(res2, dict) else []
        n = 0
        for rw in (rewritten or []):
            try:
                idx = int(rw["idx"])
                if 1 <= idx <= len(sents) and str(rw.get("text", "")).strip():
                    novo = scrub_spoken(str(rw["text"]).strip())
                    if unnatural_reason(novo):
                        # v10.11: reescrita VEIO DOENTE -> descarta e mantém a original limpa
                        continue
                    sents[idx - 1]["text"] = novo
                    n += 1
            except (KeyError, TypeError, ValueError):
                continue
        print(f"[scene_guard] Camada 1: {lang_fixed} limpa(s) pelo dicionário PT + {n}/{len(rewrite_items)} reescrita(s) LLM (desenhabilidade/nomes) — tudo pós-scrub ✓")
        return script
    except Exception as exc:
        print(f"[scene_guard] Camada 1 pulada (falha benigna): {type(exc).__name__}: {exc}")
        return script


def audit_scene_plan_coverage(scene_plan: Dict[str, Any], llm) -> str:
    """Camada 2 — feedback dirigido (ou '') para re-coreografar antes do render. Nunca levanta."""
    try:
        shots_slim = [
            {
                "shot": s.get("id"),
                "env": s.get("environment"),
                "spoken": s.get("narrationText", ""),
                "props": [p.get("type") for p in (s.get("props") or []) if isinstance(p, dict)],
                "heldProps": [c.get("heldProp") for c in (s.get("characters") or []) if c.get("heldProp")],
                "n_characters": len(s.get("characters") or []),
            }
            for s in (scene_plan.get("shots") or [])
        ]
        user_p = (
            "WYHIWYS check for a 3D cartoon short: the visuals of each shot MUST match what the "
            "narration says. Object named in the narration must exist in props/heldProps; several "
            "people mentioned (crowd/soldiers/crew/a number like 500) requires n_characters >= 2; "
            "the environment must fit the spoken words. Ignore abstract words, greetings, feelings "
            "and pure transitions.\nShots:\n" +
            json.dumps(shots_slim, ensure_ascii=False)[:6000] +
            '\nReturn ONLY JSON with ONLY the violations: {"violations": [{"shot": 5, '
            '"problem": "spoken ships but props empty"}]} — empty violations if all good.'
        )
        res = llm.chat_json(
            "You are a strict storyboard coverage auditor. Return valid JSON only.",
            user_p, temperature=0.0,
        )
        violations = res.get("violations") if isinstance(res, dict) else []
        if not violations:
            print("[scene_guard] Camada 2: cobertura fala->cena OK em todos os shots ✓")
            return ""
        lines = [f"- Shot {v.get('shot')}: {v.get('problem')}" for v in violations if isinstance(v, dict)][:10]
        print(f"[scene_guard] Camada 2: {len(lines)} shot(s) fora do WYHIWYS -> re-coreografando antes de renderizar")
        return "VIOLAÇÕES WYHIWYS detectadas no plano de cenas (corrija TODAS; a fala é a fonte da verdade):\n" + "\n".join(lines)
    except Exception as exc:
        print(f"[scene_guard] Camada 2 pulada (falha benigna): {type(exc).__name__}: {exc}")
        return ""
