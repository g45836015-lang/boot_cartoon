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

_UNDERLINE_RE = re.compile(r"(?i)underline")


def _scrub_spoken_text(text: str) -> str:
    """Determinístico: IDs de prop nunca são faláveis. 'Gold_Underline_Bar' -> 'Gold Bar'."""
    t = _UNDERLINE_RE.sub(" ", text)
    t = t.replace("_", " ")
    return re.sub(r"\s{2,}", " ", t).strip()


def _unnatural_reason(text: str, catalog_ids: List[str]) -> str:
    """v10.10: detecta códigos técnicos dentro do texto FALADO (a doença do run
    cancelado: o roteirista colava IDs do catálogo e o TTS dizia 'gold underline bar')."""
    if "_" in text:
        return "contém underscore (código técnico)"
    if _UNDERLINE_RE.search(text):
        return "contém a palavra 'underline'"
    low = " " + re.sub(r"\s+", " ", text.lower()) + " "
    for pid in catalog_ids:
        if f" {pid.replace('_', ' ')} " in low:
            return f"contém o código de prop '{pid}' literalmente"
    return ""


def _props_catalog() -> List[str]:
    from src.storyboard_director import VALID_PROPS
    return sorted(VALID_PROPS)


def audit_script_drawable(script: Dict[str, Any], channel, llm) -> Dict[str, Any]:
    """Camada 1 — retorna o script (possivelmente com frases reescritas). Nunca levanta."""
    try:
        sents = script.get("sentences") or []
        if not sents:
            return script
        catalog = ", ".join(_props_catalog())
        # v10.10 GUARDA DE LINGUAGEM (determinística, custa 0): texto falado tem que
        # ser linguagem natural — sem underscores, sem "underline", sem IDs de prop
        lang_bad: Dict[int, str] = {}
        for i, s in enumerate(sents):
            reason = _unnatural_reason(str(s.get("text", "")), _props_catalog())
            if reason:
                lang_bad[i + 1] = reason
                s["text"] = _scrub_spoken_text(str(s.get("text", "")))
        lines = [f'{i + 1}. {s.get("text", "")}' for i, s in enumerate(sents)]
        user_p = (
            f"3D prop catalog (ONLY these physical objects exist in the 3D engine): {catalog}\n\n"
            "Script sentences:\n" + "\n".join(lines) +
            "\n\nTask: for EACH sentence, list concrete physical objects it mentions that CANNOT be "
            "drawn with the catalog above. Abstract concepts, feelings, numbers, places, people and "
            "units do NOT count. Return ONLY JSON: "
            '{"bad": [{"idx": 1, "objects": ["trem"]}, ...]} — empty "bad" if everything is drawable.'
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
        if not bad_map and not lang_bad:
            print("[scene_guard] Camada 1: roteiro 100% desenhável e em linguagem natural ✓")
            return script
        rewrite_map: Dict[int, str] = {idx: f"not drawable: {', '.join(objs)}" for idx, objs in bad_map.items()}
        for idx, reason in lang_bad.items():
            rewrite_map.setdefault(idx, f"unnatural spoken language: {reason}")
        rewrite_lines = [
            f"{idx}. ({reason}) current text: {sents[idx - 1].get('text', '')}"
            for idx, reason in sorted(rewrite_map.items())
        ]
        res2 = llm.chat_json(
            "You rewrite cartoon script sentences. Return valid JSON only.",
            "Rewrite ONLY these sentences keeping meaning, rhythm and 2nd person. For 'not drawable' "
            "entries swap the objects for concrete objects from this catalog: " + catalog +
            ". For 'unnatural spoken language' entries rewrite as natural spoken storytelling "
            "(NO prop codes, NO underscores, NO the word underline). Keep each sentence under 12 words.\n" + "\n".join(rewrite_lines) +
            '\nReturn ONLY JSON: {"sentences": [{"idx": N, "text": "new text"}, ...]}',
            temperature=0.35,
        )
        rewritten = res2.get("sentences") if isinstance(res2, dict) else []
        n = 0
        for rw in (rewritten or []):
            try:
                idx = int(rw["idx"])
                if 1 <= idx <= len(sents) and str(rw.get("text", "")).strip():
                    sents[idx - 1]["text"] = str(rw["text"]).strip()
                    n += 1
            except (KeyError, TypeError, ValueError):
                continue
        print(f"[scene_guard] Camada 1: {len(rewrite_map)} frase(s) corrigida(s) ({len(lang_bad)} linguagem/ids + {len(bad_map)} desenhabilidade) -> reescritas")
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
