"""v10.9: guarda-costas WYHIWYS UNIVERSAL — as 2 camadas baratas ANTES do render.

Camada 1 (roteiro): valida que TUDO que o narrador diz é desenhável com o catálogo 3D.
    v10.20: desde o motor de `custom_object parts` (v10.19) QUALQUER objeto é desenhável
    (manto, penas, coroa, tucano, trem, máquina...), então a Camada 1 NUNCA MAIS reescreve
    vocabulário de objetos — só corrige NOMES PRÓPRIOS inventados (checagem de fatos).
    A reescrita de nomes tem guarda de sobreposição de palavras (>=60%) — se o LLM
    reescrever demais, a frase original é mantida. Isso elimina a corrupção
    'manto'->'mansão', 'penas'->'flor' da run v10.19.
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
            "v10.20: ALL story-specific objects ARE drawable via the parametric custom_object with "
            "primitive parts — clothing (manto, capa, manto real), feathers (penas), crowns (coroa), "
            "birds (tucano), machines, trains, wagons, monuments: NEVER report them as not drawable. "
            "ONLY report objects that are IMPOSSIBLE to show as a physical 3D object in the scene. "
            "When in doubt, do NOT report. "
            "NEVER report the story's protagonist or any character/species as not "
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
        # v10.20 HARD RULE: objetos "não desenháveis" NUNCA MAIS reescrevem o texto!
        # Desde o v10.19 qualquer objeto vira custom_3d com primitivas — reescrever
        # vocabulário corrompia a história ('manto'->'mansão', 'penas'->'flor').
        # O relatório de objetos fica apenas INFORMATIVO (log); a reescrita LLM só
        # existe para NOMES PRÓPRIOS inventados (checagem de fatos, v10.14).
        if bad_map:
            print(f"[scene_guard] Camada 1: objetos marcados pelo auditor ficam SEM reescrita (desenháveis via custom_object): "
                  f"{sorted({o for objs in bad_map.values() for o in objs})}")
        n = 0
        if name_map:
            rewrite_lines = [
                f'{idx}. current text: {sents[idx - 1].get("text", "")} -> replace the invented/misspelled name with "{nm}"'
                for idx, nm in sorted(name_map.items())
            ]
            res2 = llm.chat_json(
                "You rewrite cartoon script sentences. Return valid JSON only.",
                "For each sentence below, change ONLY the invented/misspelled proper name indicated — keep EVERY other "
                "word EXACTLY as written (same nouns, same verbs, same order). Do NOT paraphrase, do NOT simplify, "
                "do NOT swap any object word. Keep each sentence under 14 words.\n" + "\n".join(rewrite_lines) +
                '\nReturn ONLY JSON: {"sentences": [{"idx": N, "text": "new text"}, ...]}',
                temperature=0.0,
            )
            rewritten = res2.get("sentences") if isinstance(res2, dict) else []

            def _overlap_ok(orig: str, novo: str) -> bool:
                """v10.20: guarda anti-corrupção — a reescrita tem que manter >=60% das
                palavras de conteúdo da original; senão é reescrita criativa -> descarta."""
                ow = {w.lower()[:20] for w in re.findall(r"[a-záàâãéèêíïóôõöúçñ]{4,}", orig, re.IGNORECASE)}
                nw = {w.lower()[:20] for w in re.findall(r"[a-záàâãéèêíïóôõöúçñ]{4,}", novo, re.IGNORECASE)}
                if not ow:
                    return True
                return len(ow & nw) / len(ow) >= 0.6

            for rw in (rewritten or []):
                try:
                    idx = int(rw["idx"])
                    if 1 <= idx <= len(sents) and str(rw.get("text", "")).strip():
                        novo = scrub_spoken(str(rw["text"]).strip())
                        orig = str(sents[idx - 1].get("text", ""))
                        if unnatural_reason(novo) or not _overlap_ok(orig, novo):
                            # v10.11/v10.20: reescrita doente ou criativa demais -> mantém a original
                            continue
                        sents[idx - 1]["text"] = novo
                        n += 1
                except (KeyError, TypeError, ValueError):
                    continue
        print(f"[scene_guard] Camada 1: {lang_fixed} limpa(s) pelo dicionário PT + {n} nome(s) corrigido(s) | vocabulário de objetos INTOCATO (v10.20) ✓")
        return script
    except Exception as exc:
        print(f"[scene_guard] Camada 1 pulada (falha benigna): {type(exc).__name__}: {exc}")
        return script


def phonetic_tts_overrides(sentences: List[Dict[str, Any]], llm) -> Dict[int, str]:
    """v10.22 (4): TRANSLITERAÇÃO FONÉTICA para o TTS — nomes próprios estrangeiros
    ('São Giles' -> 'São Jái-les') vão SÓ no texto do edge-tts (pronúncia correta);
    legendas/tela continuam com a GRAFIA CORRETA (SentenceWindow usa s["text"]).
    Guard de sanidade: a variante só entra se o tamanho for parecido (respell de
    nomes, não reescrita da frase). Nunca levanta."""
    try:
        lines = [f"{i + 1}. {str(s.get('text', ''))}" for i, s in enumerate(sentences)]
        res = llm.chat_json(
            "You are a phonetic transcription assistant for text-to-speech. Return valid JSON only.",
            "For each sentence below, IF it contains foreign proper names (people, places, brands) that the "
            "TTS voice would mispronounce, rewrite ONLY those names phonetically so they sound right "
            "(e.g. 'Roald Amundsen' -> 'Ró-ald A-mún-sen'; 'São Giles' -> 'São Jái-les' style). Keep EVERYTHING "
            "else identical: same words, same order, same punctuation. If a sentence has no foreign names, "
            "return it unchanged.\nSentences:\n" + "\n".join(lines) +
            '\nReturn ONLY JSON: {"tts": [{"idx": N, "text": "..."}]} (idx = line number).',
            temperature=0.0,
        )
        out: Dict[int, str] = {}
        for it in (res.get("tts") or [] if isinstance(res, dict) else []):
            try:
                idx = int(it.get("idx"))
                new = str(it.get("text", "")).strip()
                orig = str(sentences[idx - 1].get("text", "")).strip() if 1 <= idx <= len(sentences) else ""
                if 1 <= idx <= len(sentences) and new and new != orig:
                    # respell de NOMES não reescreve a frase: tamanho similar obrigatório
                    if abs(len(new) - len(orig)) <= max(8, int(len(orig) * 0.25)):
                        out[idx - 1] = new
            except (TypeError, ValueError, KeyError):
                continue
        if out:
            print(f"[tts] v10.22: {len(out)} frase(s) com nomes transliterados foneticamente (edge-tts) — grafia original nas legendas ✓")
        return out
    except Exception as exc:
        print(f"[tts] transliteração fonética pulada (falha benigna): {type(exc).__name__}: {exc}")
        return {}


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
