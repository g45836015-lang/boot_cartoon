import copy
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

from config import VIDEO_SPECS, Channel3DConfig
from src.llm_client import LLMClient
from src.voice_engine import SentenceWindow, WordTiming
from src.monetary_context import find_monetary_occurrences, has_monetary

VALID_ENVS = {
    "bank_counter", "vault_room", "street_plaza", "factory_floor",
    "office_desk", "stage_spotlight", "city_rooftop",
    "bakery_shop", "ocean_harbor", "palace_throne", "battlefield", "space_launch",
    "mansion_exterior", "market_square", "underground_mine", "government_hall",
}
VALID_CAMERAS = [
    "dolly_in", "dolly_out", "orbit_left", "orbit_right",
    "pan_left", "pan_right", "low_angle_push", "over_shoulder", "vault_reveal",
    "wide_establishing", "crane_up",
]
VALID_GESTURES = {
    "idle", "talk", "point_up", "point_command", "present_object",
    "give_item", "receive_item", "push_wheel", "hammer_tap", "smash_attack",
    "duck_cover", "celebrate", "shocked_hands", "facepalm", "carry_box",
    "walk", "cry_hands", "nod", "inspect_lean",
}
VALID_EXPRESSIONS = {
    "neutral", "happy", "excited", "smile_closed", "smug",
    "thinking", "curious", "suspicious", "confused", "shocked",
    "mindblown", "worried", "sad", "crying", "angry", "furious",
    "tired", "money_eyes", "star_eyes", "determined", "wink", "oops",
}
VALID_PROPS = {
    "cheese_wheel", "cheese_pile", "butter_block", "mallet", "vault_door", "coin_stack", "cash_bundle",
    "wooden_crate", "crate_stack", "earth_layers", "mine_cart", "gold_bar", "briefcase", "bread_loaf", "pastry_cake",
    "trophy", "cat_3d", "dog_3d", "custom_3d", "hourglass", "contract_paper", "newspaper", "stamp_seal",
    "globe", "crown_pedestal", "soda_can", "submarine", "ship",
    "warship_fleet", "cannon_3d", "explosion_smoke", "sword_shield",
    "treasure_chest", "document_scroll", "car_3d", "rocket", "computer_3d", "red_button",
    "bottle_3d", "flag_3d", "flower_3d", "bulb_3d", "mansion_3d", "chart_up", "chart_down",
}

# ── v10: aprendizado do último vídeo (calibração quadro a quadro via renderStill) ──────────
# O chip default [0, 3.22, 0.25] só é visível em government_hall/street_plaza (teto alto).
# Em mansion_exterior/market_square/bank_counter ele ficava oculto atrás de telhados/caixas.
SAFE_CHIP_POS_BY_ENV: Dict[str, List[float]] = {
    "government_hall":  [0.0, 3.22, 0.25],    # receita v9 (comprovada em "2011", "$70 MIL")
    "street_plaza":     [0.0, 3.22, 0.25],    # v9 "RUA VIP" visível
    "palace_throne":    [0.0, 3.22, 0.25],    # teto alto, mesmo padrão
    "vault_room":       [0.0, 3.3, 0.2],
    "mansion_exterior": [-0.78, 2.72, -0.5],  # v10 "RESERVAS ABERTAS" visível (dolly_in)
    "market_square":    [0.5, 2.85, -0.2],    # v10 "MANDA EM TUDO" visível (pan_right)
    "bank_counter":     [0.15, 2.75, -0.4],   # v10 "MOEDA TEMPORÁRIA" visível (pan_left)
}
DEFAULT_CHIP_POS = [0.0, 3.22, 0.25]
# CTA em end-card (primeiro plano, TERÇO INFERIOR) — não cobre rosto/tronco do boneco
# v10.23 (5): banner DESCE e ENCOLHE — projeção real (fov 46, cam y 1.7-3.2, z 6.9-10):
# com y 0.32/z 1.3 o topo do banner caía em 616-700px, exatamente na faixa das legendas
# (bottom 615px). Com y 0.05/z 1.7 + escala vertical 0.42 o topo fica <=584px em TODAS
# as famílias de câmera (dolly/wide/crane) — nunca sobre as palavras amarelas.
CTA_ENDCARD_POS = [0.0, 0.05, 1.7]
CTA_TEXTS = {"pt": ("INSCREVA-SE!", "mais histórias assim"), "en": ("SUBSCRIBE!", "more wild stories")}


def inject_final_cta(shots: List[Dict[str, Any]], language: str) -> None:
    """v10: todo vídeo termina com CTA de inscrição (end-card sincronizado ao fim do último shot)."""
    if not shots:
        return
    last = shots[-1]
    cta_words = ("inscreva", "subscribe")
    if any(any(k in str(ip.get("title", "")).lower() for k in cta_words) for ip in (last.get("infoProps") or [])):
        return  # LLM já colocou um CTA
    title, sub = CTA_TEXTS.get(language, CTA_TEXTS["en"])
    # v10.20 (4): banner surge nos ÚLTIMOS 1.2s (após a narração terminar)
    trig = round(max(float(last.get("startSec", 0.0)) + 0.3, float(last.get("endSec", 2.0)) - 1.2), 2)
    last.setdefault("infoProps", []).append({
        "style": "stamp_banner",
        "title": title,
        "subtitle": sub,
        "position": list(CTA_ENDCARD_POS),
        "triggerSec": trig,
        "accentColor": "#dc2626",
    })


def _infer_outfit(role: str, accessories: List[str]) -> str:
    r = role.lower()
    acc = set(accessories)
    if "suit_tie" in acc or any(k in r for k in ("bank", "ceo", "official", "lawyer", "exec", "boss")):
        return "suit"
    if any(k in r for k in ("guard", "police", "cop", "officer", "warden", "soldier")):
        return "guard"
    if any(k in r for k in ("prisoner", "inmate", "thief", "burglar")):
        return "prisoner"
    if "hard_hat" in acc or any(k in r for k in ("worker", "builder", "engineer", "mechanic", "maker", "baker")):
        return "overalls"
    if "crown" in acc or "king" in r:
        return "king"
    return "casual"


# v10.15: NÚMEROS são átomos — o corte entre palavras NUNCA separa "27,5" de "kg",
# "261" de "mil", "7000" de "toneladas" (um shot cuja fala inteira é "kg." = vídeo quebrado)
_UNIT_WORDS = {
    "kg", "quilos", "tonelada", "toneladas", "mil", "milhao", "milhão", "milhoes", "milhões",
    "bilhao", "bilhão", "bilhoes", "bilhões", "milha", "milhas", "km", "metro", "metros",
    "dolar", "dólar", "dolares", "dólares", "reais", "cento", "ano", "anos", "hora", "horas",
    "dia", "dias", "minuto", "minutos", "segundo", "segundos", "graus", "moeda", "moedas",
    "barra", "barras", "banco", "bancos", "pessoas", "tonelada", "litros", "litro",
}
_NUM_RE = re.compile(r"\d")


def _is_num_atom(w: str) -> bool:
    ww = str(w).lower().strip(".,;:%$!")
    return bool(_NUM_RE.search(ww)) or ww in _UNIT_WORDS


def _cut_inside_number(words: List[Dict[str, Any]], k: int) -> bool:
    """True se o corte entre k-1 e k separa um número de sua unidade ('27,5|kg')."""
    return 0 < k < len(words) and _is_num_atom(words[k - 1]["w"]) and _is_num_atom(words[k]["w"])


_DANGLING_RE = re.compile(r"([.!?])\s+((?:[\wÀ-ÿ]+(?:[,;]? )?){0,2}[\wÀ-ÿ]+)\s*$")


def _rebalance_beat_text(beats: List[Dict[str, Any]]) -> None:
    """v10.14: move fragmento órfão pós-pontuação ('...da água. Você') do beat atual
    para o INÍCIO do próximo beat ('Você espalha...'). Splits no MEIO da frase
    (sem pontuação antes) ficam intocados. Metadados apenas — timings/áudio intactos."""
    # v10.15: duplicação entre beats consecutivos ("O valor Você... | O valor total...")
    # -> remove o prefixo comum (>= 2 palavras) do beat ANTERIOR
    for i in range(len(beats) - 1):
        w1 = re.sub(r"\s+", " ", str(beats[i].get("text", "")).strip().lower()).split()
        w2 = re.sub(r"\s+", " ", str(beats[i + 1].get("text", "")).strip().lower()).split()
        if len(w1) >= 3 and len(w2) >= 3:
            n = 0
            while n < len(w1) and n < len(w2) and w1[n] == w2[n]:
                n += 1
            if n >= 2:
                keep = " ".join(str(beats[i].get("text", "")).split()[n:])
                if keep:
                    beats[i]["text"] = keep
    for i, b in enumerate(beats):
        m = _DANGLING_RE.search(str(b.get("text", "")))
        if not m:
            continue
        frag = m.group(2)
        if len(frag.split()) > 3:
            continue
        clean = str(b["text"])[: m.start() + 1].strip()
        if i + 1 < len(beats):
            nxt = str(beats[i + 1].get("text", ""))
            if nxt.startswith(frag):
                beats[i + 1]["text"] = nxt
            else:
                beats[i + 1]["text"] = f"{frag} {nxt}".strip()
        b["text"] = clean


def _postprocess_beats(beats: List[Dict[str, Any]], total_duration: float) -> None:
    """v10.15: pós-processamento determinístico dos beats — mata a sensação de vídeo
    incompleto na FONTE: (1) micro-beats ('kg.', 0.0s) fundem no vizinho; (2) o ÚLTIMO
    beat cobre até o fim do áudio (final com tempo de tela); (3) piso de duração."""
    # 1) micro-beats (<0.7s ou <2 palavras) -> fundem no vizinho (o último NUNCA funde:
    #    é o desfecho e ganha extensão no passo 2)
    changed = True
    while changed and len(beats) > 1:
        changed = False
        for i, b in enumerate(beats):
            if i == len(beats) - 1:
                continue
            dur = float(b["endSec"]) - float(b["startSec"])
            words_n = len(str(b.get("text", "")).split())
            if dur >= 0.7 and words_n >= 2:
                continue
            j = i - 1 if i > 0 else i + 1
            a, nb = beats[i], beats[j]
            if j < i:
                # funde no ANTERIOR: ele estende até o fim do micro e absorve o texto
                nb["endSec"] = a["endSec"]
                nb["text"] = (str(nb.get("text", "")) + " " + str(a.get("text", ""))).strip()
                nb["words"] = (nb.get("words") or []) + (a.get("words") or [])
                nb["number_callout"] = nb.get("number_callout") or a.get("number_callout") or ""
            else:
                # funde no PRÓXIMO: ele começa no início do micro e recebe o texto
                nb["startSec"] = a["startSec"]
                nb["text"] = (str(a.get("text", "")) + " " + str(nb.get("text", ""))).strip()
                nb["words"] = (a.get("words") or []) + (nb.get("words") or [])
                nb["number_callout"] = nb.get("number_callout") or a.get("number_callout") or ""
            beats.pop(i)
            changed = True
            break
    for k2, b in enumerate(beats):
        b["id"] = k2 + 1
    # 2) último beat cobre até o FIM do áudio — o vídeo termina com respiro, não no seco
    if beats and total_duration and total_duration > 0:
        last = beats[-1]
        last["endSec"] = max(float(last.get("endSec", 0.0)), round(float(total_duration) - 0.10, 2))
        if last["endSec"] - float(last["startSec"]) < 1.0:
            last["startSec"] = max(0.0, last["endSec"] - 1.2)
    # 3) qualquer beat com duração ~0 ganha piso de 0.8s
    for b in beats:
        if float(b["endSec"]) - float(b["startSec"]) < 0.8:
            b["endSec"] = round(float(b["startSec"]) + 0.8, 2)


def _split_into_visual_beats(
    sentence_windows: List[SentenceWindow],
    word_timings: List[WordTiming],
    script_sentences: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """
    Divide cada frase > 2.4s em 2 sub-cenas cronometradas pelas timestamps reais das palavras!
    Isso cria 16–22 cortes rápidos (~1.4s–2.2s por cena), mantendo sincronia literal com o que é falado.
    """
    beats: List[Dict[str, Any]] = []
    beat_id = 1
    for idx_sw, (sw, raw_s) in enumerate(zip(sentence_windows, script_sentences)):
        next_start = sentence_windows[idx_sw + 1].start_sec if idx_sw + 1 < len(sentence_windows) else sw.end_sec + 10.0
        words_in = [
            {"w": wt.word, "start": round(wt.start, 2), "end": round(wt.end, 2)}
            for wt in word_timings
            if wt.start >= sw.start_sec - 0.04 and wt.start < min(sw.end_sec + 0.04, next_start - 0.02)
        ]
        dur = sw.end_sec - sw.start_sec
        if dur >= 2.2 and len(words_in) >= 6:
            # Escolhe ponto de corte semântico perto do meio (em preposições/pontuação de virada!)
            lo = max(2, int(len(words_in) * 0.35))
            hi = min(len(words_in) - 2, int(len(words_in) * 0.72))
            mid_idx = len(words_in) // 2
            pivot_words = {"por", "mas", "então", "para", "com", "até", "enquanto", "for", "but", "then", "and", "e", "when", "quando"}
            for k in range(lo, hi + 1):
                prev_w = words_in[k - 1]["w"]
                cur_w = words_in[k]["w"].lower().strip(".,;!?")
                if prev_w.endswith((",", ".", "?", "!")) or cur_w in pivot_words:
                    mid_idx = k
                    break
            # v10.15: o corte nunca separa número de unidade ('27,5|kg', '261|mil')
            if _cut_inside_number(words_in, mid_idx):
                for k in sorted(range(lo, hi + 1), key=lambda x: abs(x - mid_idx)):
                    if not _cut_inside_number(words_in, k):
                        mid_idx = k
                        break
            split_t = round(words_in[mid_idx]["start"], 3)
            if split_t - sw.start_sec >= 0.95 and sw.end_sec - split_t >= 0.95:
                part1_txt = " ".join(w["w"] for w in words_in[:mid_idx])
                part2_txt = " ".join(w["w"] for w in words_in[mid_idx:])
                raw_num = str(raw_s.get("number_callout") or "").strip()
                p1_has_num = bool(re.search(r"\d", part1_txt))
                p2_has_num = bool(re.search(r"\d", part2_txt))
                nc1 = raw_num if p1_has_num else ""
                nc2 = raw_num if (p2_has_num and not p1_has_num) else ""
                beats.append({
                    "id": beat_id,
                    "startSec": sw.start_sec,
                    "endSec": split_t,
                    "text": part1_txt,
                    "full_sentence": sw.text,
                    "beat_part": "1/2",
                    "suggested_env": raw_s.get("environment", "street_plaza"),
                    "primary_props": raw_s.get("primary_props", []),
                    "characters_in_scene": raw_s.get("characters_in_scene", []),
                    "visual_action": raw_s.get("visual_action", ""),
                    "number_callout": nc1,
                    "callout_style": raw_s.get("callout_style", "sign_board"),
                    "sfx": raw_s.get("sfx", "none"),
                    "words": words_in[:mid_idx],
                    "custom_object": raw_s.get("custom_object"),
                    "crowds": raw_s.get("crowds") or [],
                })
                beat_id += 1
                beats.append({
                    "id": beat_id,
                    "startSec": split_t,
                    "endSec": sw.end_sec,
                    "text": part2_txt,
                    "full_sentence": sw.text,
                    "beat_part": "2/2",
                    "suggested_env": raw_s.get("environment", "street_plaza"),
                    "primary_props": raw_s.get("primary_props", []),
                    "characters_in_scene": raw_s.get("characters_in_scene", []),
                    "visual_action": raw_s.get("visual_action", ""),
                    "number_callout": nc2,
                    "callout_style": raw_s.get("callout_style", "sign_board"),
                    "sfx": raw_s.get("sfx", "none"),
                    "words": words_in[mid_idx:],
                    "custom_object": raw_s.get("custom_object"),
                    "crowds": raw_s.get("crowds") or [],
                })
                beat_id += 1
                continue

        beats.append({
            "id": beat_id,
            "startSec": sw.start_sec,
            "endSec": sw.end_sec,
            "text": sw.text,
            "full_sentence": sw.text,
            "beat_part": "1/1",
            "suggested_env": raw_s.get("environment", "street_plaza"),
            "primary_props": raw_s.get("primary_props", []),
            "characters_in_scene": raw_s.get("characters_in_scene", []),
            "visual_action": raw_s.get("visual_action", ""),
            "number_callout": raw_s.get("number_callout", ""),
            "callout_style": raw_s.get("callout_style", "sign_board"),
            "sfx": raw_s.get("sfx", "none"),
            "words": words_in,
            "custom_object": raw_s.get("custom_object"),
            "crowds": raw_s.get("crowds") or [],
        })
        beat_id += 1
    return beats


# v10.15: palavras-chave PT que PROTEGEM um prop de ser trocado (WYHIWYS: se a fala
# menciona o objeto, ele fica; só ENCHIMENTO repetido é diversificado)
_SPOKEN_HINTS = {
    "gold_bar": ("ouro", "barra"), "coin_stack": ("moeda",), "cash_bundle": ("dinheiro", "trouxa"),
    "crate_stack": ("caixote", "caixa"), "wooden_crate": ("caixote", "caixa", "crate"),
    "earth_layers": ("camadas", "terra", "subsolo"), "vault_door": ("porta", "cofre"),
    "contract_paper": ("contrato", "documento", "pergaminho", "papel"), "trophy": ("troféu", "trofeu", "prêmio", "premio"),
    "butter_block": ("manteiga",), "warship_fleet": ("navio", "esquadra", "frota"), "ship": ("navio", "barco"),
    "mine_cart": ("carrinho", "vagonete"), "explosion_smoke": ("explos", "fumaça", "fumaca"),
    "cheese_wheel": ("queijo",), "cheese_pile": ("queijo",), "computer_3d": ("computador",),
    "newspaper": ("jornal", "notícia", "noticia"), "treasure_chest": ("baú", "bau", "tesouro"),
    "rocket": ("foguete",), "cannon_3d": ("canh", "artilha"), "car_3d": ("carro",),
    "flag_3d": ("bandeira",), "flower_3d": ("flor", "flores"), "bulb_3d": ("lâmpada", "lampada", "luz"),
    "bread_loaf": ("pão", "pao", "padaria"), "pastry_cake": ("bolo", "doce"), "briefcase": ("maleta",),
    "document_scroll": ("pergaminho", "documento", "carta"), "stamp_seal": ("carimbo", "selo"),
    "globe": ("globo", "mundo", "planeta"), "soda_can": ("refrigerante", "lata"), "submarine": ("submarino",),
    "sword_shield": ("espada", "escudo"), "hourglass": ("ampulheta", "tempo"),
}
_PROTECTED_TYPES = {"custom_3d", "cat_3d", "dog_3d", "vault_door", "rocket", "warship_fleet"}


def _spoken_mention(t: str, txt: str) -> bool:
    if t in _PROTECTED_TYPES:
        return True
    kws = _SPOKEN_HINTS.get(t)
    if not kws:
        return True  # sem hint conhecido -> proteger (não arriscar WYHIWYS)
    return any(k in txt for k in kws)


def _diversify_fillers(shots: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """v10.15 anti-'mais do mesmo': um MESMO prop não pode dominar o vídeo (gold_bar 8x!).
    Onde ele é ENCHIMENTO (fala não menciona), troca por alternativa visual; onde é falado,
    fica — mas cenas com único prop repetido ganham um contraste visual.
    v10.22.1 FIX (run 48234495240): o early `return` do `if not over:` retornava None e
    o caller reatribuía `shots = _diversify_fillers(shots)` -> shots virava None ->
    TypeError 'NoneType' object is not iterable no _cap_custom_hero. Disparava quando
    NENHUM prop dominava (história com props variados, ex. Arquivos Secretos do Vaticano).
    A correção da v10.17 só arrumou o return FINAL; este early return ficou para trás."""
    from collections import Counter
    cnt = Counter(p.get("type") for s in shots for p in (s.get("props") or []))
    cap = max(3, int(len(shots) * 0.3))
    over = {t for t, n in cnt.items() if n > cap}
    if not over:
        return shots
    ALT = {
        "gold_bar": ["coin_stack", "cash_bundle", "treasure_chest"],
        "coin_stack": ["cash_bundle", "gold_bar"], "crate_stack": ["wooden_crate", "treasure_chest"],
        "wooden_crate": ["crate_stack", "briefcase"], "earth_layers": ["mine_cart", "wooden_crate"],
        "contract_paper": ["newspaper", "document_scroll"], "butter_block": ["cheese_wheel", "crate_stack"],
        "trophy": ["crown_pedestal", "treasure_chest"], "crown_pedestal": ["trophy", "flag_3d"],
    }
    for s in shots:
        txt = str(s.get("narrationText", "")).lower()
        props = s.get("props") or []
        keep, seen = [], set()
        for p in props:
            t = p.get("type")
            if t in seen:
                continue  # duplicado dentro do mesmo shot
            seen.add(t)
            if t in over and not _spoken_mention(t, txt):
                alt = next((a for a in ALT.get(t, []) if a not in over and a not in seen), None)
                if alt:
                    p = {**p, "type": alt}
                    t = alt
                else:
                    continue  # sem alternativa -> remove (shot fica com o resto)
            keep.append(p)
        if not keep:
            keep = [{"type": "crate_stack", "position": [0.6, 0.0, 0.3], "animate": "bounce_in"}]
        # cena ficou com UM prop que é o repetido dominante -> adiciona contraste
        if len(keep) == 1 and keep[0].get("type") in over:
            alt = next((a for a in ALT.get(keep[0]["type"], []) if a not in over), None)
            if alt:
                keep.append({"type": alt, "position": [-0.72, 0.0, 0.28], "animate": "bounce_in"})
        s["props"] = keep
    # v10.17: retorna os shots (a função muta in-place, mas o caller reatribui —
    # bug latente pego pela suite: shots = _diversify_fillers(shots) virava None!)
    return shots


def _bind_prop_triggers(beat: Dict[str, Any], sh: Dict[str, Any]) -> None:
    """v10.16 item 2: ancora o triggerSec de cada prop no timestamp EXATO da palavra que
    o citou (wordTimings do Whisper) — o objeto NASCE na palavra, não no início do shot.
    Kit ambiental e props sem palavra correspondente ficam no início do shot (default)."""
    words = beat.get("words") or []
    kit = set(sh.get("_kit_props") or [])
    for p in (sh.get("props") or []):
        if p.get("_trigBound") or not words:
            continue
        ptype = str(p.get("type", ""))
        if ptype in kit:
            continue  # recheio nasce junto com a cena
        trigger = None
        if ptype == "custom_3d":
            lbl = str(p.get("label") or "").lower()[:5].strip()
            if lbl:
                for w in words:
                    wl = str(w.get("w", "")).lower().strip(".,;:!?")
                    if wl and (wl[:4] == lbl[:4] or lbl in wl):
                        trigger = float(w.get("start", 0.0))
                        break
        else:
            hints = _SPOKEN_HINTS.get(ptype, ())
            for w in words:
                wl = str(w.get("w", "")).lower().strip(".,;:!?")
                # guarda anti-substring: 'o' (artigo) não pode casar com 'ouro';
                # cruzamento parcial só vale com >= 4 chars em AMBOS os lados
                if wl and any(h and (h == wl or (len(wl) >= 4 and len(h) >= 4 and (h in wl or wl in h))) for h in hints):
                    trigger = float(w.get("start", 0.0))
                    break
        if trigger is not None:
            p["triggerSec"] = round(max(trigger, float(beat.get("startSec", 0.0))), 2)
            p["_trigBound"] = True
    # v10.17 item 3: multidões também nascem NA palavra ("multidão", "tripulação"...)
    for c in (sh.get("crowds") or []):
        if c.get("_trigBound") or not words:
            continue
        for w in words:
            wl = str(w.get("w", "")).lower().strip(".,;:!?")
            if wl and re.match(
                r"(?i)^(pessoas|povo|multidão|multidao|gente|soldados|soldado|tripulação|tripulacao|"
                r"marinheiros|habitantes|moradores|colonos|torcedores|crowd|people|soldiers|crew|tropas|exército|exercito)$",
                wl,
            ):
                c["triggerSec"] = round(max(float(w.get("start", 0.0)), float(beat.get("startSec", 0.0))), 2)
                c["_trigBound"] = True
                break


def structural_lint(scene_plan: Dict[str, Any], total_duration: float) -> List[str]:
    """v10.15: lint estrutural de CÓDIGO PURO (custa 0, não depende de LLM) — os defeitos
    que o auditor visual NÃO vê: shot 0.0s, fala de 1 palavra ('kg.'), cena vazia,
    prop dominante, narração duplicada e final que não cobre o áudio."""
    probs: List[str] = []
    shots = scene_plan.get("shots") or []
    for s in shots:
        sid = s.get("id")
        dur = float(s.get("endSec", 0)) - float(s.get("startSec", 0))
        nwords = len(str(s.get("narrationText", "")).split())
        if dur <= 0.05:
            probs.append(f"shot {sid}: duração {dur:.2f}s (cena cortada)")
        if 0 < nwords < 2:
            probs.append(f"shot {sid}: narração com {nwords} palavra(s)")
        # v10.20: multidão também é conteúdo de cena (gente citada != cena vazia)
        if not (s.get("props") or []) and not (s.get("crowds") or []):
            probs.append(f"shot {sid}: cena sem nenhum objeto")
        for c in (s.get("crowds") or []):
            try:
                if not (4 <= int(c.get("count") or 0) <= 120):
                    probs.append(f"shot {sid}: multidão com count inválido ({c.get('count')})")
            except (TypeError, ValueError):
                probs.append(f"shot {sid}: multidão com count não numérico")
    if shots:
        from collections import Counter
        # v10.19: objetos de DOMÍNIO (custom_3d com `parts` ou etiqueta citada) SÃO a
        # história — reaparecer não é monotonia; só props genéricos repetidos são flag
        cnt = Counter(
            p.get("type") for s in shots for p in (s.get("props") or [])
            if not (p.get("_noun") or (p.get("type") == "custom_3d" and (p.get("parts") or (p.get("label") and str(p.get("label")).lower()[:5] in str(s.get("narrationText", "")).lower()))))
        )
        for t, n in cnt.items():
            if n > max(3, int(len(shots) * 0.3)):
                probs.append(f"prop '{t}' em {n}/{len(shots)} shots (monotonia)")
        texts = [re.sub(r"\s+", " ", str(s.get("narrationText", "")).strip().lower()) for s in shots]
        for t, n in Counter(texts).items():
            if n > 1 and len(t) > 10:
                probs.append(f"narração duplicada em {n} shots: '{t[:40]}'")
        # v10.15.1: duplicação por PREFIXO entre shots consecutivos ("O valor Você... | O valor total...")
        for i in range(len(texts) - 1):
            w1, w2 = texts[i].split(), texts[i + 1].split()
            n = 0
            while n < len(w1) and n < len(w2) and w1[n] == w2[n]:
                n += 1
            if n >= 2:
                probs.append(f"prefixo duplicado entre shots {i + 1}/{i + 2}: '{' '.join(w1[:n])}'")
        if total_duration and total_duration > 0 and float(shots[-1].get("endSec", 0)) < total_duration - 0.5:
            probs.append(f"final cortado: último shot acaba em {float(shots[-1]['endSec']):.1f}s, áudio vai até {total_duration:.1f}s")
    return probs


def _sanitize_parts(parts: Any) -> List[Dict[str, Any]]:
    """v10.19: valida as primitivas de um custom_3d — números em faixa segura,
    cores hex válidas, máx 10 partes. LLM improvável quebra o render."""
    if not isinstance(parts, list):
        return []

    def _num(v: Any, lo: float, hi: float, dflt: float) -> float:
        try:
            return max(lo, min(hi, float(v)))
        except (TypeError, ValueError):
            return dflt

    def _col(v: Any) -> str:
        s = str(v or "").strip()
        return s if re.fullmatch(r"#[0-9a-fA-F]{3,8}", s) else "#6b7280"

    out: List[Dict[str, Any]] = []
    for p in parts[:10]:
        if not isinstance(p, dict):
            continue
        shape = str(p.get("shape") or "box").lower()
        if shape not in ("box", "cylinder", "sphere", "cone", "torus"):
            shape = "box"
        size = p.get("size") or [0.3, 0.3, 0.3]
        pos = p.get("pos") or [0.0, 0.3, 0.0]
        rot = p.get("rot") or [0.0, 0.0, 0.0]
        out.append({
            "shape": shape,
            "size": [_num(size[i] if len(size) > i else 0.3, 0.02, 3.5, 0.3) for i in range(3)],
            "pos": [_num(pos[i] if len(pos) > i else 0.0, -2.5, 2.5, 0.0) for i in range(3)],
            "rot": [_num(rot[i] if len(rot) > i else 0.0, -3.3, 3.3, 0.0) for i in range(3)],
            "color": _col(p.get("color")),
            "metal": bool(p.get("metal")),
        })
    return out


def _cap_custom_hero(shots: List[Dict[str, Any]], max_hero: int = 3) -> None:
    """v10.19: objetos de DOMÍNIO (com `parts` ou etiqueta citada na fala) são a estrela
    do shot e ficam ISENTOS do teto decorativo; só os custom_3d não citados são aparados
    (max_hero). Teto absoluto de segurança: 8 por vídeo (run 48123242980 spamou 22/22)."""
    entries: List[Tuple[int, int, Dict[str, Any]]] = []
    for i, s in enumerate(shots):
        txt = str(s.get("narrationText", "")).lower()
        for p in (s.get("props") or []):
            if p.get("type") != "custom_3d":
                continue
            cited = bool(p.get("label")) and str(p.get("label")).lower()[:5] in txt
            # v10.22: _noun (objeto-herói do validador de cobertura/arquétipos) é DOMÍNIO —
            # o teto NUNCA aparou a onda/placa/cavalo que a história exige!
            domain = bool(p.get("parts")) or bool(p.get("_noun")) or cited
            entries.append((0 if domain else 1, i, p))
    domain_e = [e for e in entries if e[0] == 0]
    plain_e = [e for e in entries if e[0] == 1]
    drop: List[Tuple[int, int, Dict[str, Any]]] = []
    if len(domain_e) > 12:
        drop.extend(domain_e[12:])
    if len(plain_e) > max_hero:
        drop.extend(plain_e[max_hero:])
    for _, i, p in drop:
        pr = shots[i].get("props") or []
        if p in pr:
            pr.remove(p)


# v10.19 item 2: RECEITAS de objetos de domínio — se a fala cita um objeto/veículo/animal
# que NÃO tem case nativo no Props3D (trem, vagão, avião, emu, moinho), o objeto aparece
# MESMO SE o LLM falhar: custom_3d com primitivas leves, em destaque no chão.
_DOMAIN_RECIPES: Dict[str, Dict[str, Any]] = {
    r"\b(trem|trens|locomotiva|locomotivas|trains?|locomotives?)\b": {
        "scale": 1.4,
        "parts": [
            {"shape": "box", "size": [1.55, 0.52, 0.52], "pos": [0.0, 0.55, 0.0], "color": "#8f3b2e"},
            {"shape": "box", "size": [0.5, 0.44, 0.48], "pos": [-0.5, 1.0, 0.0], "color": "#6d2f26"},
            {"shape": "cylinder", "size": [0.09, 0.11, 0.4], "pos": [0.55, 1.1, 0.0], "color": "#2f333b", "metal": True},
            {"shape": "cylinder", "size": [0.17, 0.17, 0.09], "pos": [0.52, 0.18, 0.3], "rot": [0.0, 0.0, 1.5708], "color": "#1d2126", "metal": True},
            {"shape": "cylinder", "size": [0.17, 0.17, 0.09], "pos": [0.52, 0.18, -0.3], "rot": [0.0, 0.0, 1.5708], "color": "#1d2126", "metal": True},
            {"shape": "cylinder", "size": [0.15, 0.15, 0.09], "pos": [-0.12, 0.18, 0.3], "rot": [0.0, 0.0, 1.5708], "color": "#1d2126", "metal": True},
            {"shape": "cylinder", "size": [0.15, 0.15, 0.09], "pos": [-0.12, 0.18, -0.3], "rot": [0.0, 0.0, 1.5708], "color": "#1d2126", "metal": True},
            {"shape": "cone", "size": [0.3, 0.34, 0.3], "pos": [0.95, 0.26, 0.0], "rot": [0.0, 0.0, -1.5708], "color": "#3b4148"},
        ],
    },
    r"\b(vag[ãa]o|vagao|vag[õo]es|wagons?|carriages?)\b": {
        "scale": 1.3,
        "parts": [
            {"shape": "box", "size": [1.15, 0.6, 0.52], "pos": [0.0, 0.55, 0.0], "color": "#7a5230"},
            {"shape": "box", "size": [1.17, 0.07, 0.54], "pos": [0.0, 0.88, 0.0], "color": "#5b3d23"},
            {"shape": "cylinder", "size": [0.15, 0.15, 0.08], "pos": [0.38, 0.16, 0.29], "rot": [0.0, 0.0, 1.5708], "color": "#1d2126", "metal": True},
            {"shape": "cylinder", "size": [0.15, 0.15, 0.08], "pos": [0.38, 0.16, -0.29], "rot": [0.0, 0.0, 1.5708], "color": "#1d2126", "metal": True},
            {"shape": "cylinder", "size": [0.15, 0.15, 0.08], "pos": [-0.38, 0.16, 0.29], "rot": [0.0, 0.0, 1.5708], "color": "#1d2126", "metal": True},
            {"shape": "cylinder", "size": [0.15, 0.15, 0.08], "pos": [-0.38, 0.16, -0.29], "rot": [0.0, 0.0, 1.5708], "color": "#1d2126", "metal": True},
        ],
    },
    r"\b(avi[ãa]o|aviao|avi[õo]es|planes?|airplanes?|aeroplano)\b": {
        "scale": 1.35,
        "parts": [
            {"shape": "cylinder", "size": [0.16, 0.16, 1.3], "pos": [0.0, 0.62, 0.0], "rot": [0.0, 0.0, 1.5708], "color": "#4a6b8f", "metal": True},
            {"shape": "cone", "size": [0.16, 0.34, 0.16], "pos": [0.8, 0.62, 0.0], "rot": [0.0, 0.0, -1.5708], "color": "#d94848"},
            {"shape": "box", "size": [0.3, 0.05, 1.35], "pos": [-0.05, 0.68, 0.0], "color": "#5d7ba0"},
            {"shape": "box", "size": [0.16, 0.05, 0.5], "pos": [-0.58, 0.72, 0.0], "color": "#5d7ba0"},
            {"shape": "box", "size": [0.16, 0.34, 0.05], "pos": [-0.58, 0.86, 0.0], "color": "#d94848"},
            {"shape": "torus", "size": [0.16, 0.035, 0.16], "pos": [1.0, 0.62, 0.0], "rot": [0.0, 0.0, 1.5708], "color": "#2f333b", "metal": True},
            {"shape": "cylinder", "size": [0.05, 0.05, 0.42], "pos": [-0.1, 0.22, 0.16], "color": "#1d2126", "metal": True},
            {"shape": "cylinder", "size": [0.05, 0.05, 0.42], "pos": [-0.1, 0.22, -0.16], "color": "#1d2126", "metal": True},
        ],
    },
    r"\bemu\b|\bemus\b|\bema\b|\bemas\b|avestruz|ostrich": {
        "scale": 1.15,
        "parts": [
            {"shape": "sphere", "size": [0.3, 0.34, 0.26], "pos": [0.0, 0.62, 0.0], "color": "#8a6d4b"},
            {"shape": "cylinder", "size": [0.05, 0.06, 0.52], "pos": [0.14, 1.02, 0.0], "rot": [0.0, 0.0, 0.35], "color": "#96805f"},
            {"shape": "sphere", "size": [0.09, 0.09, 0.09], "pos": [0.24, 1.28, 0.0], "color": "#7a6650"},
            {"shape": "cone", "size": [0.045, 0.16, 0.045], "pos": [0.33, 1.27, 0.0], "rot": [0.0, 0.0, -1.5708], "color": "#e8973f"},
            {"shape": "cylinder", "size": [0.035, 0.04, 0.48], "pos": [-0.08, 0.25, 0.07], "color": "#6e6259"},
            {"shape": "cylinder", "size": [0.035, 0.04, 0.48], "pos": [0.06, 0.25, -0.07], "color": "#6e6259"},
        ],
    },
    r"\b(moinho|windmill|mill)\b": {
        "scale": 1.5,
        "parts": [
            {"shape": "cone", "size": [0.4, 1.9, 0.4], "pos": [0.0, 0.95, 0.0], "color": "#b08e68"},
            {"shape": "sphere", "size": [0.09, 0.09, 0.09], "pos": [0.0, 2.15, 0.32], "color": "#3b4148", "metal": True},
            {"shape": "box", "size": [0.11, 1.3, 0.05], "pos": [0.0, 2.83, 0.32], "color": "#e2d6c3"},
            {"shape": "box", "size": [0.11, 1.3, 0.05], "pos": [-0.65, 2.15, 0.32], "rot": [0.0, 0.0, 1.5708], "color": "#e2d6c3"},
            {"shape": "box", "size": [0.11, 1.3, 0.05], "pos": [0.0, 1.47, 0.32], "color": "#e2d6c3"},
            {"shape": "box", "size": [0.11, 1.3, 0.05], "pos": [0.65, 2.15, 0.32], "rot": [0.0, 0.0, 1.5708], "color": "#e2d6c3"},
            {"shape": "box", "size": [0.5, 0.3, 0.4], "pos": [0.0, 0.15, 0.0], "color": "#6d5138"},
        ],
    },
    # v10.21: receitas dos SUBSTANTIVOS-CHAVE da auditoria (cavalo, placa de cobre,
    # carrinho de mão) — validador de cobertura injeta quando o LLM omite!
    r"\b(cavalos?|horses?)\b": {
        # v10.22: ARQUÉTIPO compostos — anatomia bem proporcionada parametrizada por cor
        "archetype": "quadruped_animal",
        "color": "#7a5230",
        "scale": 1.4,
    },
    r"placas?( [a-zà-ú]{1,15})? de (cobre|metal)|\bcopper plates?\b": {
        "scale": 1.25,
        "parts": [
            {"shape": "box", "size": [0.9, 0.68, 0.08], "pos": [-0.08, 0.55, 0.0], "color": "#B87333", "metal": True},
            {"shape": "box", "size": [0.46, 0.32, 0.03], "pos": [-0.08, 0.58, 0.055], "color": "#facc15", "metal": True},
            {"shape": "box", "size": [0.82, 0.6, 0.07], "pos": [0.72, 0.42, -0.12], "rot": [0.0, 0.42, 0.06], "color": "#a4622b", "metal": True},
        ],
    },
    r"\b(carrinhos? de m[ãa]o|carrinhos?|carro[çc]as?|wheelbarrows?|carts?)\b": {
        # v10.22: arquétipo com rodas giratórias
        "archetype": "wheeled_carriage",
        "color": "#8a6a48",
        "scale": 1.25,
    },
    r"\b(barris?|tonel|tonéis|toneis|barrels?|kegs?)\b": {
        # v10.22: tonel abaulado com cintas — 2.7m * scale (2.5–4m reais)
        "archetype": "giant_barrel",
        "color": "#8a6a48",
        "scale": 1.35,
    },
    r"\b(vacas?|gado|bois?|bois|cattle|cows?|oxen)\b": {
        "archetype": "quadruped_animal",
        "color": "#6b4423",
        "scale": 1.4,
    },
}


# v10.21: VALIDAÇÃO DE COBERTURA DE SUBSTANTIVOS — cada entrada é um substantivo-chave;
# se a fala cita e o shot não tem o objeto (nativo ou custom_3d da receita), INJETA.
# prop_types: tipos nativos que satisfazem | recipe: chave de _DOMAIN_RECIPES (custom_3d)
_NOUN_COVERAGE: List[Dict[str, Any]] = [
    {"pat": r"\b(cavalos?|horses?)\b", "prop_types": set(), "recipe": r"\b(cavalos?|horses?)\b"},
    {"pat": r"\b(carrinhos? de m[ãa]o|carrinhos?|carro[çc]as?|wheelbarrows?|carts?)\b", "prop_types": set(), "recipe": r"\b(carrinhos? de m[ãa]o|carrinhos?|carro[çc]as?|wheelbarrows?|carts?)\b"},
    {"pat": r"\b(barris?|tonel|tonéis|toneis|barrels?|kegs?)\b", "prop_types": set(), "recipe": r"\b(barris?|tonel|tonéis|toneis|barrels?|kegs?)\b"},
    {"pat": r"\b(vacas?|gado|bois?|cattle|cows?|oxen)\b", "prop_types": set(), "recipe": r"\b(vacas?|gado|bois?|cattle|cows?|oxen)\b"},
    {"pat": r"placas?( [a-zà-ú]{1,15})? de (cobre|metal)|\bcopper plates?\b", "family": "placa", "prop_types": set(), "recipe": r"placas?( [a-zà-ú]{1,15})? de (cobre|metal)|\bcopper plates?\b"},
    {"pat": r"\bplacas?\b", "family": "placa", "prop_types": set(), "recipe": r"placas?( [a-zà-ú]{1,15})? de (cobre|metal)|\bcopper plates?\b"},
    {"pat": r"\b(trem|trens|locomotiva|locomotivas|trains?|locomotives?)\b", "prop_types": set(), "recipe": r"\b(trem|trens|locomotiva|locomotivas|trains?|locomotives?)\b"},
    {"pat": r"\b(vag[ãa]o|vagao|vag[õo]es|wagons?|carriages?)\b", "prop_types": set(), "recipe": r"\b(vag[ãa]o|vagao|vag[õo]es|wagons?|carriages?)\b"},
    {"pat": r"\b(avi[ãa]o|aviao|avi[õo]es|planes?|airplanes?|aeroplano)\b", "prop_types": set(), "recipe": r"\b(avi[ãa]o|aviao|avi[õo]es|planes?|airplanes?|aeroplano)\b"},
    {"pat": r"\b(emu|emus|ema|emas|avestruz|ostrich)\b", "prop_types": set(), "recipe": r"\bemu\b|\bemus\b|\bema\b|\bemas\b|avestruz|ostrich"},
    {"pat": r"\b(moinho|windmill|mill)\b", "prop_types": set(), "recipe": r"\b(moinho|windmill|mill)\b"},
    {"pat": r"\b(navios?|embarca\w*|frotas?|ships?|fleets?)\b", "prop_types": {"warship_fleet", "ship"}, "recipe": None},
    {"pat": r"\b(canh[õo]es|canh[ãa]os?|canhaos?|cannons?)\b", "prop_types": {"cannon_3d"}, "recipe": None},
    {"pat": r"\b(p[ãa]es?|paos?|breads?)\b", "prop_types": {"bread_loaf"}, "recipe": None},
    {"pat": r"\b(moedas?|coins?)\b", "prop_types": {"coin_stack", "gold_bar"}, "recipe": None},
]


def _front_slot(s: Dict[str, Any], state: List[int]) -> List[float]:
    """v10.21 (3): posição EM DESTAQUE ao lado dos bonecos (x ±1.55, z 0.35),
    desviando da posição dos personagens E dos heróis já posicionados; alterna
    de lado quando ocupado."""
    occ = []
    for c in (s.get("characters") or []):
        if isinstance(c, dict):
            try:
                occ.append(abs(float((c.get("position") or [0, 0, 0])[0])))
            except (TypeError, ValueError, IndexError):
                continue
    for p in (s.get("props") or []):
        # v10.22: heróis anteriores no MESMO shot ocupam o lado (não empilhar!)
        if isinstance(p, dict) and p.get("type") == "custom_3d" and p.get("position"):
            try:
                occ.append(float(p["position"][0]))
            except (TypeError, ValueError, IndexError):
                continue
    x = None
    for cand in (1.0, -1.0):
        if all(abs(oc - cand * 1.55) > 0.6 for oc in occ):
            x = cand * 1.55
            break
    if x is None:
        x = 1.55 if state[0] % 2 == 0 else -1.55
    state[0] += 1
    return [x, 0.0, 0.35]


def _ensure_noun_coverage(s: Dict[str, Any], state: List[int]) -> None:
    """v10.21 (1): GARANTIA de 100% dos substantivos visuais na tela — extrai os
    substantivos-chave do narrationText e verifica se existe prop correspondente;
    se o LLM omitiu, injeta o prop nativo ou um custom_3d da receita em destaque."""
    txt = str(s.get("narrationText", "")).lower()
    props = [p for p in (s.get("props") or []) if isinstance(p, dict)]
    _fam_of = {e["pat"]: e.get("family", e["pat"]) for e in _NOUN_COVERAGE}
    changed = False
    env = str(s.get("environment") or "")
    for entry in _NOUN_COVERAGE:
        pat = entry["pat"]
        if not re.search(pat, txt):
            continue
        fam = entry.get("family", pat)
        covered = False
        for p in props:
            p_fam = _fam_of.get(p.get("_noun") or "", None)
            if p_fam is not None and p_fam == fam:
                covered = True
                break
            if p.get("type") != "custom_3d" and p.get("type") in (entry.get("prop_types") or set()):
                covered = True
                break
        if not covered and entry.get("recipe") is None and env in ("ocean_harbor",) and "navi" in pat:
            covered = True  # cenário portuário cobre navio genérico
        if covered:
            continue
        natives = (entry.get("prop_types") or set()) - {"custom_3d"}
        if entry.get("recipe"):
            recipe = _DOMAIN_RECIPES[entry["recipe"]]
            hero = {
                "type": "custom_3d",
                "position": _front_slot(s, state),
                "animate": "bounce_in",
                "shape": str(recipe.get("archetype") or "monument"),
                "finish": "bronze",
                "label": "",
                "scale": float(recipe.get("scale") or 1.3),
                "_noun": pat,
            }
            if recipe.get("archetype"):
                hero["color"] = recipe.get("color")
            else:
                hero["parts"] = _sanitize_parts(recipe.get("parts"))
            props.append(hero)
            changed = True
            print(f"[coverage] shot {s.get('id')}: substantivo citado sem visual -> custom_3d injetado ({pat[:28]})")
        elif natives:
            ntype = sorted(natives)[0]
            props.append({"type": ntype, "position": _front_slot(s, state), "animate": "bounce_in", "scale": 1.15, "_noun": pat})
            changed = True
            print(f"[coverage] shot {s.get('id')}: substantivo citado sem visual -> {ntype} injetado")
    if changed:
        s["props"] = props


# v10.22 (2): REGRA DE AÇÃO FÍSICA — movimento/inundação/explosão/queda na fala
# EXIGE liquid_wave (+ collapsible_building quando há destruição), nunca rua parada
_ACTION_RE = re.compile(
    r"(?i)\b(tsunami|ondas? gigantes?|maremoto|marmoto|inunda\w*|alag\w*|dilúvio|diluvio|rebent\w*|"
    r"rompe\w*|torrente|enxurrada|avalanche|desab\w*|derrub\w*|arrast\w*|colaps\w*|explod\w*|"
    r"explosão|explosao|terremoto|engoliu|varreu|avançou|avancou|flood|burst|torrent|collapsed|crushed|swept)\b"
)
_ACTION_BEER_WORDS = ("cerveja", "beer", "lager", "stout", "pilsen", "chope", "barril", "tonel", "brewery", "destilaria")
_ACTION_LAVA_WORDS = ("lava", "vulcão", "vulcao", "magma", "piroclasto")
_ACTION_DESTROY_RE = re.compile(
    r"(?i)\b(derrub\w*|desab\w*|colaps\w*|casas?|prédios?|predios?|edif\w+|muros?|igrejas?|torres?|buildings?|houses?|walls?|towers?)\b"
)

# v10.22 (2): props DESCONEXOS — só ficam se a palavra for literal no texto do shot
_DISCONNECT_RE = {
    "flag_3d": re.compile(r"(?i)\b(bandeira|flag|estandarte|pavilhão|pavilhao|flâmula|flamula)\b"),
    "mallet": re.compile(r"(?i)\b(martelo|marreta|mallet|hammer)\b"),
    "bulb_3d": re.compile(r"(?i)\b(lâmpada|lampada|bulb)\b"),
    "soda_can": re.compile(r"(?i)\b(lata|refrigerante|soda)\b"),
    "trophy": re.compile(r"(?i)\b(troféu|trofeu|prêmio|premio|trophy)\b"),
    "crown_pedestal": re.compile(r"(?i)\b(coroa|crown)\b"),
    "globe": re.compile(r"(?i)\b(globo|mundo|mundial|globe)\b"),
    "hourglass": re.compile(r"(?i)\b(ampulheta|ampulheta|hourglass)\b"),
    "briefcase": re.compile(r"(?i)\b(maleta|briefcase)\b"),
}


def _ensure_action_scene(s: Dict[str, Any], state: List[int], wave_color: str = "#1E90FF") -> None:
    """v10.22 (2): cena de AÇÃO — liquid_wave avançando (+ prédio derrubável com
    física registrada) quando a narração descreve movimento/destruição.
    `wave_color` vem do CONTEXTO da história (cerveja escura, lava ou água)."""
    txt = str(s.get("narrationText", "")).lower()
    if not _ACTION_RE.search(txt):
        return
    props = [p for p in (s.get("props") or []) if isinstance(p, dict)]
    have = {str(p.get("shape")) for p in props if p.get("type") == "custom_3d"}
    if "liquid_wave" not in have:
        props.append({
            "type": "custom_3d",
            "position": [0.0, 0.0, 0.0],
            "animate": "bounce_in",
            "shape": "liquid_wave",
            "color": wave_color,
            "label": "",
            "scale": 1.25,
            "_noun": "action_wave",
        })
        print(f"[action] shot {s.get('id')}: narração de ação -> liquid_wave ({wave_color}) injetada")
    if "collapsible_building" not in have and _ACTION_DESTROY_RE.search(txt):
        props.append({
            "type": "custom_3d",
            "position": [-2.05, 0.0, -1.75],
            "animate": "bounce_in",
            "shape": "collapsible_building",
            "color": "#c9a87c",
            "label": "",
            "scale": 1.4,
            "_noun": "action_building",
        })
        print(f"[action] shot {s.get('id')}: destruição citada -> collapsible_building com física")
    s["props"] = props


# v10.19 item 3: IDENTIDADE DA MULTIDÃO — tema detectado pela fala (soldados -> militar,
# emus/animais -> animais, estudantes -> estudantes; padrão: civis neutros)
def _crowd_theme(txt: str) -> str:
    if re.search(r"\b(emu|emus|ema|emas|avestruz|aves|animais|cangurus|kangaroos|ostriches|ostrich|birds?)\b", txt):
        return "animals"
    if re.search(r"\b(soldados|soldiers|exército|exercito|tropas|tripulação|tripulacao|crew|marinheiros)\b", txt):
        return "military"
    if re.search(r"\b(estudantes|alunos|alunas|students|crianças|criancas|children)\b", txt):
        return "students"
    if re.search(r"\b(trabalhadores|operários|operarios|workers|funcionários|employees)\b", txt):
        return "workers"
    return "civilians"


def _build_world_spec(s: Dict[str, Any]) -> Dict[str, Any]:
    """v10.19 item 1: MUNDO DINÂMICO por shot — atmosfera + chão procedural +
    cenografia de perímetro, derivados do DOMÍNIO da história (fala > ambiente)."""
    txt = str(s.get("narrationText", "")).lower()
    env = str(s.get("environment") or "")
    mood = str(s.get("lightingMood") or "").lower()
    # v10.20 (3): ESCURO APENAS com citação EXPLÍCITA de noite/espaço na fala —
    # o mood do LLM não escurece mais o mundo (bug: 'calor do Rio' ganhou céu noturno)
    dark = bool(re.search(r"\b(noite|noturno|meia-noite|madrugada|estrela\w*|espaço|espaco|space|galáxia|galaxia|constelação|constelacao)\b", txt))

    def atm(sky: str, fog: str, dens: float, amb: str, key: str, indoor: bool) -> Dict[str, Any]:
        return {"skyColor": sky, "fogColor": fog, "fogDensity": dens, "ambientColor": amb, "directionalColor": key, "isIndoor": indoor}

    def ground(st: str, p: str, sec: str, pat: str) -> Dict[str, Any]:
        return {"surfaceType": st, "primaryColor": p, "secondaryColor": sec, "pattern": pat}

    def sc(shape: str, c1: str, c2: str, count: int, mn: float, mx: float, dist: str) -> Dict[str, Any]:
        return {"shapeType": shape, "color": c1, "secondaryColor": c2, "count": count, "minScale": mn, "maxScale": mx, "distribution": dist}

    if dark:
        sky_out, fog_out, dens_out, amb_out, key_out = ("#0f172a", "#1e3a8a", 0.02, "#c7d7f0", "#93c5fd")
    else:
        # v10.20 (3): céu AZUL CLARO garantido para cenas diurnas/tropicais + sol quente
        sky_out, fog_out, dens_out, amb_out, key_out = ("#87CEEB", "#dbeafe", 0.016, "#fffaf0", "#fff2d0")

    # DOMÍNIO pela fala (vence o ambiente): ferrovia, fazenda, mar, deserto, guerra...
    if re.search(r"\b(trem|estação|estacao|trilho|trilhos|vagão|vagao|locomotiva|plataforma|ferrovia|ferroviári)\w*\b", txt):
        return {
            "atmosphere": atm(sky_out, fog_out, dens_out, amb_out, key_out, False),
            "ground": ground("ballast", "#8a7968", "#5d6b4d", "rail_tracks"),
            "perimeterScatter": [
                sc("wooden_fence", "#8a6a48", "#6d5138", 8, 0.95, 1.25, "both_sides"),
                sc("street_lamp", "#4b5563", "#374151", 5, 0.95, 1.2, "both_sides"),
                sc("building_block", "#c9a87c", "#a8825c", 7, 1.0, 1.7, "horizon_ring"),
            ],
        }
    if re.search(r"\b(fazenda|fazend|trigo|plantação|plantacao|colheita|campo|plantio|farm|wheat|harvest|crop)\w*\b", txt):
        return {
            "atmosphere": atm(sky_out, fog_out, dens_out, amb_out, key_out, False),
            "ground": ground("farmland", "#6b8f3f", "#4f6b2f", "crop_rows"),
            "perimeterScatter": [
                sc("wheat_stalk", "#d9b45c", "#c9a244", 60, 0.8, 1.3, "grid_rows"),
                sc("deciduous_tree", "#3f8f3f", "#356b2f", 8, 0.9, 1.7, "horizon_ring"),
            ],
        }
    # v10.20 (3): PRAIA/TROPICAL (Rio, calor, verão) — areia + céu azul, NUNCA neve/noite
    if re.search(r"\b(praia|praias|rio de janeiro|calor|caloroso|tropical|verão|verao|verão intenso|sol\b|ensolarado|beach|tropic|summer|heat)\b", txt):
        return {
            "atmosphere": atm("#87CEEB", "#e0f2fe", 0.014, "#fff7ed", "#fff2d0", False),
            "ground": ground("sand", "#d9b06c", "#c9a05f", "sand_dunes"),
            "perimeterScatter": [
                sc("ocean_wave", "#e0f2fe", "#93c5fd", 10, 0.9, 1.7, "horizon_ring"),
                sc("deciduous_tree", "#3f8f3f", "#356b2f", 5, 0.9, 1.5, "both_sides"),
            ],
        }
    if re.search(r"\b(mar|oceano|navio|frota|barco|porto|costa|ilha|embarca|sea|ocean|ship|fleet|harbor)\b", txt):
        return {
            "atmosphere": atm(sky_out, fog_out, dens_out, amb_out, key_out, False),
            "ground": ground("water", "#1d5e8f", "#2f7fb5", "water_waves"),
            "perimeterScatter": [
                sc("ocean_wave", "#e0f2fe", "#93c5fd", 12, 0.8, 1.6, "horizon_ring"),
                sc("mountain_peak", "#475569", "#384c5e", 3, 1.2, 2.0, "horizon_ring"),
            ],
        }
    if re.search(r"\b(deserto|areia|dunas|oásis|oasis|sahara|desert|sand|dune)\w*\b", txt):
        return {
            "atmosphere": atm("#f2c879", "#f7e3b1", 0.018, "#fff7ed", "#ffe9c4", False),
            "ground": ground("sand", "#d9b06c", "#c9a05f", "sand_dunes"),
            "perimeterScatter": [
                sc("rock_formation", "#b08e68", "#96744f", 8, 0.7, 1.5, "horizon_ring"),
                sc("mountain_peak", "#c9a05f", "#b08e68", 3, 1.0, 1.8, "horizon_ring"),
            ],
        }
    if re.search(r"\b(batalha|guerra|soldados|exército|exercito|trincheira|battlefield|war\b|army|trench)\w*\b", txt):
        return {
            "atmosphere": atm("#9db3c8", "#c8d3dd", 0.02, "#e8edf5", "#ffe9c4", False),
            "ground": ground("dirt", "#7a6a55", "#655944", "plain"),
            "perimeterScatter": [
                sc("rock_formation", "#6b7280", "#575f6b", 7, 0.7, 1.5, "horizon_ring"),
                sc("wooden_fence", "#6d5138", "#57402b", 6, 0.9, 1.2, "both_sides"),
            ],
        }
    if re.search(r"\b(mina|caverna|túnel|tunel|subterrân\w*|subterrane\w*|mine|cave|tunnel)\b", txt) or env == "underground_mine":
        return {
            "atmosphere": atm("#1c1917", "#292524", 0.03, "#d6d3d1", "#fbbf24", True),
            "ground": ground("rock", "#57534e", "#44403c", "stone_floor"),
            "perimeterScatter": [sc("rock_formation", "#57534e", "#3f3c38", 9, 0.8, 1.6, "both_sides")],
        }
    if env == "space_launch":
        return {
            # v10.20 (3): lançamento DIA tem céu azul; noite/espaço citados é que escurecem
            "atmosphere": atm("#0b1230" if dark else "#87CEEB", "#1e293b" if dark else "#e0f2fe", 0.02, "#cbd5e1" if dark else "#fff7ed", "#dbeafe" if dark else "#fff2d0", False),
            "ground": ground("launchpad", "#4b5563", "#3c4653", "plain"),
            "perimeterScatter": [sc("rock_formation", "#5b6472", "#495260", 6, 0.8, 1.4, "horizon_ring")],
        }
    # Domínio pelo AMBIENTE
    if env in ("street_plaza", "city_rooftop"):
        return {
            "atmosphere": atm(sky_out, fog_out, dens_out, amb_out, key_out, False),
            "ground": ground("asphalt", "#5b6472", "#495260", "asphalt_road"),
            "perimeterScatter": [
                sc("building_block", "#c9a87c", "#a8825c", 10, 1.1, 1.9, "both_sides"),
                sc("street_lamp", "#4b5563", "#374151", 6, 0.9, 1.15, "both_sides"),
            ],
        }
    if env == "market_square":
        return {
            "atmosphere": atm(sky_out, fog_out, dens_out, amb_out, key_out, False),
            "ground": ground("stone", "#9ca3af", "#8a9099", "stone_floor"),
            "perimeterScatter": [
                sc("building_block", "#d3b58f", "#b08e68", 9, 1.0, 1.7, "horizon_ring"),
                sc("wooden_fence", "#8a6a48", "#6d5138", 5, 0.9, 1.2, "both_sides"),
            ],
        }
    if env == "mansion_exterior":
        return {
            "atmosphere": atm(sky_out, fog_out, dens_out, amb_out, key_out, False),
            "ground": ground("grass", "#4a8a3f", "#39702f", "plain"),
            "perimeterScatter": [
                sc("deciduous_tree", "#3f8f3f", "#356b2f", 9, 0.9, 1.7, "horizon_ring"),
                sc("wooden_fence", "#8a6a48", "#6d5138", 7, 1.0, 1.3, "both_sides"),
            ],
        }
    if env == "ocean_harbor":
        return {
            "atmosphere": atm(sky_out, fog_out, dens_out, amb_out, key_out, False),
            "ground": ground("water", "#1d5e8f", "#2f7fb5", "water_waves"),
            "perimeterScatter": [
                sc("ocean_wave", "#e0f2fe", "#93c5fd", 12, 0.8, 1.6, "horizon_ring"),
            ],
        }
    if env == "battlefield":
        return {
            "atmosphere": atm("#9db3c8", "#c8d3dd", 0.02, "#e8edf5", "#ffe9c4", False),
            "ground": ground("dirt", "#7a6a55", "#655944", "plain"),
            "perimeterScatter": [sc("rock_formation", "#6b7280", "#575f6b", 8, 0.7, 1.5, "horizon_ring")],
        }
    # Interiores — v10.21 (2): CLAROS e quentes (fim do 'céu preto + chão branco':
    # o azul-acinzentado escuro + mármore branco lixavam a cena)
    if env in ("vault_room", "bank_counter", "government_hall", "palace_throne"):
        return {
            "atmosphere": atm("#e8e2d6", "#e8e2d6", 0.02, "#f5efe4", "#ffe9c4", True),
            "ground": ground("cobblestone", "#a8998a", "#8a7d6d", "stone_floor"),
            "perimeterScatter": [],
        }
    if env in ("office_desk", "bakery_shop"):
        return {
            "atmosphere": atm("#d7dbe2", "#d7dbe2" if env == "office_desk" else "#eddcc3", 0.02, "#fff7ed", "#ffd8a8", True),
            "ground": ground("wood", "#a16b3b", "#8a5a30", "wood_planks"),
            "perimeterScatter": [],
        }
    if env == "stage_spotlight":
        return {
            "atmosphere": atm("#171320", "#241d30", 0.03, "#f3e8ff", "#fde68a", True),
            "ground": ground("stage", "#4a3a56", "#3a2d44", "wood_planks"),
            "perimeterScatter": [],
        }
    # Padrão: rua/vila genérica ao ar livre — DIA com céu azul (ou interior se dark)
    if dark:
        return {
            "atmosphere": atm(sky_out, fog_out, dens_out, amb_out, key_out, False),
            "ground": ground("grass", "#4a6b3d", "#3d5c33", "plain"),
            "perimeterScatter": [
                sc("deciduous_tree", "#356b2f", "#2d5c28", 7, 0.9, 1.6, "horizon_ring"),
            ],
        }
    return {
        "atmosphere": atm(sky_out, fog_out, dens_out, amb_out, key_out, False),
        "ground": ground("grass", "#5a7a4a", "#4a6b3d", "plain"),
        "perimeterScatter": [
            sc("deciduous_tree", "#3f8f3f", "#356b2f", 8, 0.9, 1.6, "horizon_ring"),
        ],
    }


def _validate_and_fix_geometry(shots: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    # Evita flicker visual de 1 beat (A -> B -> A) quando B não exige cenário exclusivo
    for idx in range(1, len(shots) - 1):
        prev_e = shots[idx - 1].get("environment")
        cur_e = shots[idx].get("environment")
        next_e = shots[idx + 1].get("environment")
        if prev_e and prev_e == next_e and cur_e != prev_e:
            ptypes = {p.get("type") for p in (shots[idx].get("props") or []) if isinstance(p, dict)}
            if cur_e not in ("underground_mine", "government_hall", "market_square", "mansion_exterior") and not (ptypes & {"computer_3d", "rocket", "pastry_cake", "vault_door", "crate_stack", "cheese_pile", "earth_layers", "mine_cart"}):
                shots[idx]["environment"] = prev_e

    for idx, sh in enumerate(shots):
        env = sh.get("environment")
        if env not in VALID_ENVS:
            env = "street_plaza"
            sh["environment"] = env

        if sh.get("cameraMove") not in VALID_CAMERAS:
            sh["cameraMove"] = VALID_CAMERAS[idx % len(VALID_CAMERAS)]
        if sh.get("cameraMove") == "vault_reveal" and env != "vault_room":
            sh["cameraMove"] = "dolly_in"
        if idx > 0 and sh["cameraMove"] == shots[idx - 1].get("cameraMove"):
            sh["cameraMove"] = VALID_CAMERAS[(idx + 2) % len(VALID_CAMERAS)]
            if sh["cameraMove"] == "vault_reveal" and env != "vault_room":
                sh["cameraMove"] = "orbit_left"

        chars = sh.get("characters") or []
        if len(chars) == 0:
            chars = [{
                "characterId": "hero",
                "position": [0.0, 0.0, 0.45],
                "rotationY": 0.0,
                "gesture": "talk",
                "expression": "excited",
                "extra": "none",
            }]
            sh["characters"] = chars

        chars = chars[:3]
        sh["characters"] = chars
        is_handover = any(cp.get("gesture") in ("give_item", "receive_item") for cp in chars)
        placed: List[List[float]] = []

        for ci, cp in enumerate(chars):
            pos = list(cp.get("position") or [0.0, 0.0, 0.0])
            pos[1] = 0.0
            if is_handover and len(chars) >= 2:
                if cp.get("gesture") == "give_item" or ci == 0:
                    pos = [-0.84, 0.0, 0.48]
                    cp["rotationY"] = 0.92
                else:
                    pos = [0.84, 0.0, 0.48]
                    cp["rotationY"] = -0.92
            elif len(chars) == 3:
                xs = [-1.08, 0.0, 1.08]
                pos[0] = xs[ci]
                pos[2] = -0.35 if ci == 1 else 0.52
                cp["rotationY"] = 0.32 if ci == 0 else (-0.32 if ci == 2 else 0.0)
            elif len(chars) == 2:
                if env == "office_desk":
                    pos[0] = -0.78 if ci == 0 else 0.78
                    pos[2] = 0.56
                    cp["rotationY"] = 0.34 if ci == 0 else -0.34
                elif env in ("bank_counter", "bakery_shop"):
                    pos[0] = -0.72 if ci == 0 else 0.72
                    pos[2] = 0.65 if ci == 0 else -1.25
                    cp["rotationY"] = 0.36 if ci == 0 else -0.36
                else:
                    pos[0] = -0.72 if ci == 0 else 0.72
                    pos[2] = 0.42
                    cp["rotationY"] = 0.36 if ci == 0 else -0.36
            elif env in ("bank_counter", "office_desk", "bakery_shop"):
                pos[0] = -0.58 if env == "office_desk" else 0.0
                pos[2] = 0.55
                cp["rotationY"] = 0.18 if env == "office_desk" else 0.0
            elif env == "palace_throne":
                pos[0] = 0.0
                pos[2] = -0.85
            else:
                pos[0] = 0.0
                pos[2] = 0.42
                rot = float(cp.get("rotationY", 0.0) or 0.0)
                cp["rotationY"] = round(rot if abs(rot) <= 0.65 else 0.0, 2)
            if len(chars) == 1 and env in ("bank_counter", "office_desk", "bakery_shop"):
                cp["rotationY"] = 0.18 if env == "office_desk" else 0.0
            cp["position"] = [round(pos[0], 2), 0.0, round(pos[2], 2)]

            if cp.get("walkEndPosition"):
                wep = list(cp["walkEndPosition"])
                wep[1] = 0.0
                cp["walkEndPosition"] = [round(wep[0], 2), 0.0, round(wep[2], 2)]
            placed.append(cp["position"])

            if cp.get("gesture") not in VALID_GESTURES:
                cp["gesture"] = "talk"
            if cp.get("expression") not in VALID_EXPRESSIONS:
                cp["expression"] = "happy"
            if cp.get("expressionAlt") and cp.get("expressionAlt") not in VALID_EXPRESSIONS:
                cp["expressionAlt"] = "excited"
            if cp.get("heldProp") and (
                cp.get("heldProp") not in VALID_PROPS
                or cp.get("heldProp") in (
                    "flag_3d", "chart_up", "chart_down", "mansion_3d", "rocket",
                    "cannon_3d", "wooden_crate", "crate_stack", "cheese_pile",
                    "earth_layers", "mine_cart", "vault_door", "explosion_smoke", "warship_fleet",
                )
            ):
                hp = cp.get("heldProp")
                if hp in VALID_PROPS:
                    sh.setdefault("props", []).append({"type": hp, "position": [0.85, 0.0, -0.25], "animate": "bounce_in"})
                cp.pop("heldProp", None)

            st = float(sh["startSec"])
            en = float(sh["endSec"])
            trig = float(cp.get("gestureTriggerSec", st + 0.18))
            cp["gestureTriggerSec"] = round(max(st, min(en - 0.1, trig - 0.15)), 3)

        clean_props = []
        for pr in (sh.get("props") or []):
            if isinstance(pr, str):
                pr = {"type": pr, "position": [0.7, 0.0, -0.4], "animate": "none"}
            if not isinstance(pr, dict) or pr.get("type") not in VALID_PROPS:
                continue
            # v10.17: Navios só no mar! v10.21: MAS o mar agora é o CHÃO do worldSpec
            # (water_waves) e o navio citado pela fala é objeto-herói (_noun) — remove
            # apenas se não houver domínio marítimo nem citação
            if pr["type"] in ("ship", "warship_fleet") and env != "ocean_harbor":
                _ground_pat = str(((sh.get("worldSpec") or {}).get("ground") or {}).get("pattern") or "")
                if not (
                    pr.get("_noun")
                    or _ground_pat == "water_waves"
                    or re.search(r"(?i)\b(navio|navios|frota|barcos?|embarca\w*|ship|fleet)", str(sh.get("narrationText", "")).lower())
                ):
                    continue
            ppos = list(pr.get("position") or [0.0, 0.0, 0.0])
            # v10.21: objeto-herói (_noun) mantém a posição EM DESTAQUE (x ±1.55, z 0.35);
            # canhão CITADO pela fala também é herói (o default antigo o escondia no canto)
            _cannon_cited = pr["type"] == "cannon_3d" and bool(
                re.search(r"(?i)\b(canh[õo]es|canh[ãa]os?|canhaos?|cannons?)\b", str(sh.get("narrationText", "")).lower())
            )
            if pr.get("_noun") or _cannon_cited:
                if _cannon_cited and not pr.get("_noun") and abs(float(ppos[0])) < 1.2:
                    _occ = []
                    for _c in chars:
                        try:
                            _occ.append(abs(float((_c.get("position") or [0, 0, 0])[0])))
                        except (TypeError, ValueError, IndexError):
                            continue
                    _side = 1.0 if all(abs(oc - 1.55) > 0.6 for oc in _occ) else -1.0
                    ppos = [_side * 1.55, max(0.0, float(ppos[1])), 0.35]
                ppos[1] = max(0.0, ppos[1])
                ppos[0] = max(-2.3, min(2.3, ppos[0]))
                ppos[2] = max(-2.6, min(0.8, ppos[2]))
            elif env in ("bank_counter", "bakery_shop") and pr["type"] not in ("vault_door", "vault_shelves") and abs(ppos[2] + 0.4) < 0.7:
                ppos[1] = max(ppos[1], 1.13)
                ppos[2] = -0.35
            elif env == "office_desk" and abs(ppos[2] + 0.4) < 0.7:
                ppos[1] = max(ppos[1], 0.98)
                ppos[2] = -0.4
            elif pr["type"] in ("warship_fleet", "ship"):
                ppos = [0.0, 0.0, -2.2]
            elif pr["type"] == "rocket":
                ppos = [0.85, 0.32, -0.75]
                if any(k in str(sh.get("narrationText", "")).lower() for k in ("decol", "rasga", "voo", "launch", "fly", "sky", "céu")):
                    pr["animate"] = "launch_fly"
            elif pr["type"] == "explosion_smoke":
                ppos = [0.85, 1.35, -0.75]
            elif pr["type"] == "cannon_3d":
                ppos = [0.88, 0.0, 0.12]
            elif pr["type"] == "vault_door":
                ppos = [0.0, 0.0, -1.8]
            elif pr["type"] in ("crate_stack", "cheese_pile"):
                ppos = [0.95, 0.0, -0.25]
            elif pr["type"] == "earth_layers":
                ppos = [0.95, 0.0, -0.2]
            elif pr["type"] == "mine_cart":
                ppos = [-0.95, 0.0, -0.5]
            else:
                ppos[1] = max(0.0, ppos[1])
                ppos[2] = max(-3.2, min(0.25, ppos[2]))
                if pr.get("animate") != "hand_off" and pr["type"] != "vault_door" and len(chars) == 1 and abs(ppos[0] - chars[0]["position"][0]) < 0.48:
                    ppos[0] = 0.82
                    ppos[2] = max(0.05, ppos[2])
            # v10.22: heróis (_noun/canhão citado) ficam fora do clamp de pan — o
            # objeto-chave citado pela narração NUNCA é esmagado para o centro
            _is_hero_prop = bool(pr.get("_noun")) or _cannon_cited
            if not _is_hero_prop:
                if sh.get("cameraMove") == "pan_right" and ppos[0] > 0.62:
                    ppos[0] = 0.62
                elif sh.get("cameraMove") == "pan_left" and ppos[0] < -0.62:
                    ppos[0] = -0.62
            ppos[0] = max(-1.6, min(1.6, ppos[0]))
            pr["position"] = [round(x, 2) for x in ppos]
            # v10: escala com limites sanos (0.3–3.0) — globo/props maiores no hook, sem gigantismos
            if pr.get("scale") is not None:
                try:
                    pr["scale"] = round(max(0.3, min(3.0, float(pr["scale"]))), 2)
                except (TypeError, ValueError):
                    pr.pop("scale", None)
            if pr.get("animate") == "hand_off" and not pr.get("endPosition"):
                pr["position"] = [-0.48, 1.08, 0.45]
                pr["endPosition"] = [0.48, 1.08, 0.45]
            clean_props.append(pr)
        sh["props"] = clean_props

        clean_info = []
        for ip in (sh.get("infoProps") or []):
            if not isinstance(ip, dict):
                continue
            title_txt = str(ip.get("title") or "").strip().rstrip(".,;:!?")
            if not title_txt:
                continue
            ip["title"] = title_txt
            ip["subtitle"] = str(ip.get("subtitle") or "").strip()
            ip["triggerSec"] = float(ip.get("triggerSec") if ip.get("triggerSec") is not None else sh.get("startSec", 0.0))
            ip_pos = list(ip.get("position") or DEFAULT_CHIP_POS)
            if len(ip_pos) < 3:
                ip_pos = list(DEFAULT_CHIP_POS)
            # v10: end-card em primeiro plano (CTA) tem posição própria; chips "no céu"
            # são reancorados na posição segura do ambiente (o default do v9 era
            # invisível em mansion_exterior/market_square/bank_counter!)
            if ip_pos[1] < 1.6 and ip_pos[2] > 0.8:
                ip_pos[0] = round(max(-0.9, min(0.9, ip_pos[0])), 2)
                ip_pos[1] = round(max(0.3, min(1.6, ip_pos[1])), 2)
                ip_pos[2] = round(max(0.9, min(1.6, ip_pos[2])), 2)
            else:
                ip_pos = list(SAFE_CHIP_POS_BY_ENV.get(env, DEFAULT_CHIP_POS))
                ip_pos[0] = round(max(-0.9, min(0.9, ip_pos[0])), 2)
            ip["position"] = ip_pos
            clean_info.append(ip)
        sh["infoProps"] = clean_info

        clean_sfx = []
        for sx in (sh.get("sfxEvents") or []):
            if isinstance(sx, str):
                clean_sfx.append({"type": sx, "timeSec": float(sh.get("startSec", 0.0)) + 0.2})
            elif isinstance(sx, dict):
                clean_sfx.append(sx)
        sh["sfxEvents"] = clean_sfx

        if len(chars) == 1 and any(p.get("type") in ("rocket", "cannon_3d", "warship_fleet") for p in clean_props):
            # Em cenas com foguete/canhão grande no palco, desloca o personagem levemente para -0.55 para o prop gigante aparecer ao lado!
            chars[0]["position"][0] = -0.55
            sh["cameraTarget"] = [0.0, 1.35, 0.0]

        # Garante expressão coerente com crise/explosão (nunca sorrindo em tragédia!)
        txt_low = str(sh.get("narrationText", "")).lower()
        has_danger = any(p.get("type") == "explosion_smoke" for p in clean_props) or any(
            k in txt_low for k in ("falha", "ameaça", "destru", "explode", "morto", "perde", "erro", "fail", "destroy", "dead")
        )
        if has_danger:
            for cp in chars:
                if cp.get("expression") in ("happy", "excited", "smile_closed", "smug"):
                    cp["expression"] = "shocked"
                if cp.get("gesture") in ("talk", "idle"):
                    cp["gesture"] = "shocked_hands"

        for cp in chars:
            if cp.get("gesture") == "walk" and not cp.get("walkEndPosition"):
                sx, sy, sz = cp.get("position", [0.0, 0.0, 0.45])
                cp["walkEndPosition"] = [round(-sx if abs(sx) > 0.25 else sx + 0.75, 2), sy, sz]

        if any(p["type"] == "vault_door" and p.get("animate") == "door_open" for p in clean_props):
            sh["cameraMove"] = "vault_reveal"
            sh["cameraTarget"] = [0.0, 1.4, -2.0]
        elif env == "office_desk":
            sh["cameraTarget"] = [0.0, 1.25, 0.0]
        elif placed and not any(p.get("type") in ("rocket", "cannon_3d", "warship_fleet") for p in clean_props):
            avg_x = sum(p[0] for p in placed) / len(placed)
            avg_z = sum(p[2] for p in placed) / len(placed)
            sh["cameraTarget"] = [round(avg_x, 2), 1.25, round(avg_z, 2)]
        else:
            sh["cameraTarget"] = [0.0, 1.25, 0.0]

        # Evita gestos idênticos repetidos em cortes consecutivos para manter ritmo vivo!
        if idx > 0 and chars and shots[idx - 1].get("characters"):
            prev_g = shots[idx - 1]["characters"][0].get("gesture")
            cur_g = chars[0].get("gesture")
            if cur_g == prev_g or cur_g == "idle":
                alt_pool = ["point_command", "present_object", "inspect_lean", "point_up", "shocked_hands", "smash_attack", "celebrate", "talk"]
                for cand in alt_pool:
                    if cand != prev_g:
                        chars[0]["gesture"] = cand
                        break

    # v10.4: placa com MESMO título em shots consecutivos = desconto "placa_duplicada_consecutiva"
    # (ex.: "2022" repetido em dois cortes seguidos). Fica só na PRIMEIRA aparição.
    for i in range(1, len(shots)):
        prev_titles = {str(ip.get("title", "")).strip().upper() for ip in (shots[i - 1].get("infoProps") or []) if isinstance(ip, dict)}
        if not prev_titles:
            continue
        cur = [ip for ip in (shots[i].get("infoProps") or []) if isinstance(ip, dict)]
        kept = [ip for ip in cur if str(ip.get("title", "")).strip().upper() not in prev_titles]
        if len(kept) != len(cur):
            shots[i]["infoProps"] = kept

    return shots


def _inject_literal_visuals(sh: Dict[str, Any], beat: Dict[str, Any], story_context: str = "") -> None:
    """Garante sincronia literal (What You Hear Is What You See) beat a beat, sem anacronismos nem props aleatórios."""
    txt = str(beat.get("text", "")).lower()
    ctx = story_context.lower()
    is_space_story = any(k in ctx for k in ("foguete", "rocket", "nasa", "mariner", "espaço", "space"))
    years = [int(y) for y in re.findall(r"\b(1[0-9]{3}|20[0-9]{2})\b", ctx)]
    is_historical = bool(years and min(years) < 1950)

    env = sh.get("environment") or beat.get("suggested_env") or "street_plaza"
    props = [p for p in (sh.get("props") or []) if isinstance(p, dict)]
    chars = sh.get("characters") or []

    # v10.8/v10.17: pessoas citadas na fala APARECEM — grupo grande -> Crowd3D
    # (InstancedMesh, até 120 bonecos em 2 draw calls); grupo pequeno -> bonecos plenos
    PEOPLE_WORDS = ("pessoas", "povo", "multidão", "multidao", "gente", "soldados", "soldado",
                    "tripulação", "tripulacao", "marinheiros", "habitantes", "colonos", "moradores",
                    "torcedores", "espectadores", "crowd", "people", "soldiers", "crew", "settlers")
    if any(k in txt for k in PEOPLE_WORDS):
        m_crowd = re.search(r"\b(\d{2,4})\b", txt)
        # v10.17: plurais militares/tripulação TAMBÉM são grupo ("soldados em fileira",
        # "a tripulação do navio") — não precisam de número explícito
        is_military = bool(re.search(r"(?i)\b(soldados|soldiers|exército|exercito|tropas|tripulação|tripulacao|crew|marinheiros|fileira)\b", txt))
        is_big = bool(m_crowd) or is_military or bool(re.search(r"(?i)(multidão|multidao|centenas|milhares|hundreds|thousands|crowd)", txt))
        is_danger = any(k in txt for k in ("ferid", "morto", "morre", "morreu", "wounded", "dead", "killed"))
        if is_big and not is_danger:
            n = int(m_crowd.group(1)) if m_crowd else (
                80 if any(k in txt for k in ("milhares", "thousands")) else
                (45 if any(k in txt for k in ("centenas", "hundreds")) else
                 (14 if is_military else 30))
            )
            formation = "line" if any(k in txt for k in ("soldados", "soldiers", "exército", "exercito", "tropas", "fileira", "fila")) else "crowd"
            sh.setdefault("crowds", []).append({
                "count": int(min(120, max(8, n))),
                "formation": formation,
                "triggerSec": float(beat.get("startSec", 0.0)),
                # v10.20 (2): multidão mais ao FUNDO (z < -3) — profundidade real
                "position": [0.0, 0.0, -3.4],
                "theme": _crowd_theme(txt),
            })
        else:
            wanted = 3 if (
                bool(m_crowd)
                or any(k in txt for k in ("multidão", "multidao", "centenas", "milhares", "thousand", "hundreds", "crowd"))
            ) else 2
            while len(chars) < wanted:
                chars.append({
                    "characterId": "npc",
                    "position": [0.78 * len(chars), 0.0, 0.45],
                    "rotationY": -0.35,
                    "gesture": "shocked_hands" if is_danger else "talk",
                    "expression": "worried" if is_danger else "curious",
                    "extra": "none",
                })

    # v10.18: props NÃO citados na fala saem da cena (fim do dinheiro/caixa aleatório) —
    # só permanecem âncoras de continuidade (porta do cofre, navio, terreno, animal,
    # objeto-herói) ou o que _spoken_mention confirma pela fala do beat.
    allowed_unspoken = {"vault_door", "warship_fleet", "ship", "earth_layers", "mine_cart", "custom_3d", "cat_3d", "dog_3d"}
    props = [
        p for p in props
        if p.get("type") in allowed_unspoken
        or _spoken_mention(p.get("type"), txt)
        or (p.get("type") == "wooden_crate" and any(k in txt for k in ("caixa", "crate", "carga", "box")))
        or (p.get("type") == "explosion_smoke" and any(k in txt for k in ("explod", "explos", "chamas", "fogo", "fumaça", "poeira", "flame", "blast", "smoke")))
        or (p.get("type") == "trophy" and any(k in txt for k in ("troféu", "prêmio", "campeão", "trophy", "award", "win")))
        or (p.get("type") == "globe" and any(k in txt for k in ("mundo", "mundial", "globo", "planeta", "world", "globe", "earth", "país")))
    ]
    existing_types = {p.get("type") for p in props}

    def add_prop(ptype: str, pos: List[float], anim: str = "bounce_in") -> None:
        if ptype not in existing_types:
            props.append({"type": ptype, "position": pos, "animate": anim})
            existing_types.add(ptype)

    # Corrige cenários por época & fala exata (Scene-First Visual Storytelling)
    is_mine_beat = bool(re.search(r"\b(mina|minas|calcário|calcario|caverna|subterrân\w*|túnel|tunel|profundidade|abaixo do solo|mine|limestone|cave|underground)\b", txt))
    is_gov_beat = bool(re.search(r"\b(governo|presidente|congresso|senado|polític\w*|estado|autoridade\w*|government|president|congress|official\w*)\b", txt))
    is_vault_beat = bool(re.search(r"\b(cofre|cofres|armazém|armazem|depósito|deposito|vault|warehouse)\b", txt))
    is_market_beat = bool(re.search(r"\b(mercado|pânico|panico|multidão|feira|fazend\w*|leite|preço\w*|comprar|comprando|market|crowd|farmer|milk|price|buying)\b", txt))

    if is_historical and env in ("office_desk", "city_rooftop", "space_launch"):
        env = "market_square"
        sh["environment"] = env
    if is_space_story and env == "battlefield":
        env = "office_desk" if any(k in txt for k in ("botão", "button", "cronômetro", "computador", "código", "erro")) else "space_launch"
        sh["environment"] = env
    elif is_mine_beat:
        env = "underground_mine"
        sh["environment"] = env
        add_prop("mine_cart", [-0.95, 0.0, -0.5], "bounce_in")
        if any(k in txt for k in ("metro", "metros", "fundo", "profundidade", "abaixo", "solo", "meter", "deep", "20")):
            add_prop("earth_layers", [0.95, 0.0, -0.2], "bounce_in")
    elif is_gov_beat and not is_vault_beat and not is_market_beat:
        env = "government_hall"
        sh["environment"] = env
    elif any(k in txt for k in ("mansão", "mansao", "palacete", "canal", "mansion")):
        env = "mansion_exterior"
        sh["environment"] = env
    elif is_market_beat and env in ("street_plaza", "office_desk", "vault_room", "factory_floor"):
        env = "market_square"
        sh["environment"] = env
    elif any(k in txt for k in ("tratado", "acordo", "assin", "contrato", "border", "fronteira", "treaty", "sign", "contract")):
        has_tech_ctx = any(k in ctx for k in ("computador", "código", "empresa", "escritório", "startup", "computer", "code", "office"))
        env = "bank_counter" if (is_historical or not has_tech_ctx) else "office_desk"
        sh["environment"] = env
    elif any(k in txt for k in ("ilha", "mar ", "mar,", "oceano", "navio", "navios", "frota", "frotas", "barco", "embarca", "island", "ocean", "sea", "ship", "fleet", "naval")):
        # v10.8: fala de navio/frota/mar => cenário de mar SEMPRE, inclusive em BATALHA
        # NAVAL! O guard antigo de "guerra/canhão" impedia exatamente as histórias de
        # guerra no mar de mostrarem navios (ex.: "navios de guerra apontando canhões"
        # ficava numa rua vazia). Navios de guerra são navios: a batalha acontece NO MAR.
        env = "ocean_harbor"
        sh["environment"] = env

    # Abertura literal de cofre quando entra/abre cofre!
    if is_vault_beat and any(k in txt for k in ("entra", "abr", "porta", "gigante", "segred", "secreto", "enter", "open", "door", "secret")):
        env = "vault_room"
        sh["environment"] = env
        add_prop("vault_door", [0.0, 0.0, -1.8], "door_open")
        sh["cameraMove"] = "vault_reveal"

    has_coding = (not is_historical) and any(k in txt for k in ("computador", "código", "teclado", "digita", "hífen", "ife", "traço", "programador", "computer", "code", "hyphen", "typo", "erro"))
    has_explosion = any(k in txt for k in ("explod", "explos", "chamas", "fogo", "fumaça", "poeira", "flame", "blast", "smoke"))
    has_rocket = any(k in txt for k in ("foguete", "mariner", "rocket", "decol", "launch", "voo", "céu", "sky", "zigue"))

    if has_coding:
        env = "office_desk"
        sh["environment"] = env
        add_prop("computer_3d", [1.12, 0.98, -0.35], "bounce_in")

    if has_explosion:
        if is_space_story and env != "office_desk":
            env = "space_launch"
            sh["environment"] = env
        add_prop("explosion_smoke", [0.85, 1.35, -0.75], "bounce_in")
        props = [p for p in props if p.get("type") != "rocket"]
        existing_types.discard("rocket")
    elif (has_rocket and not has_coding and env != "office_desk") or env == "space_launch":
        if env == "office_desk":
            env = "space_launch"
            sh["environment"] = env
        anim = "launch_fly" if any(k in txt for k in ("decol", "launch", "rasga", "céu", "sky", "voo", "fly", "zigue", "espaço")) else "bounce_in"
        add_prop("rocket", [0.85, 0.32, -0.75], anim)

    # Sem tecnologia moderna em histórias anteriores a 1950 ou foguete dentro de escritório
    if is_historical or env != "office_desk":
        props = [p for p in props if p.get("type") != "computer_3d"]
        existing_types.discard("computer_3d")
    if env == "office_desk":
        props = [p for p in props if p.get("type") != "rocket"]
        existing_types.discard("rocket")
    if not re.search(r"\b(doce|doces|bolo|bolos|padaria|pastry|cake|croissant|baker)\b", ctx):
        props = [p for p in props if p.get("type") != "pastry_cake"]
        existing_types.discard("pastry_cake")
        for cp in chars:
            if cp.get("heldProp") == "pastry_cake":
                cp.pop("heldProp", None)
    if env == "battlefield" and not any(k in ctx for k in ("guerra", "batalha", "exército", "soldad", "canhão", "war", "battle", "army", "cannon")):
        env = "market_square" if is_historical else "street_plaza"
        sh["environment"] = env
    # v10.8: o guard anti-cenário-aleatório também considera o TEXTO DO BEAT (não só o
    # contexto geral) — "navios de guerra" num beat mantém o mar mesmo que o resto da
    # história fale de terra; substrings (não \b) para pegar plurais como "navios"
    if env == "ocean_harbor" and not re.search(r"\b(ilha|mar|oceano|navio|frota|barco|porto|island|ocean|sea|ship|fleet|harbor)\b", ctx) \
            and not any(k in txt for k in ("mar ", "mar,", "mar.", "oceano", "navio", "frot", "barco", "embarca", "ilha", "praia", "porto", "costa", "island", "ocean", "sea", "ship", "fleet", "harbor", "naval", "marinh")):
        env = "vault_room" if any(k in ctx for k in ("cofre", "caverna", "mina", "vault", "cave", "mine")) else "street_plaza"
        sh["environment"] = env
    if env == "bakery_shop" and not re.search(r"\b(doce|doces|bolo|bolos|padaria|pastry|cake|croissant|baker)\b", ctx):
        env = "market_square"
        sh["environment"] = env
    if env == "office_desk" and not any(k in txt for k in ("computador", "código", "teclado", "escritório", "contrato", "tratado", "documento", "assin", "acordo", "computer", "code", "office", "contract", "treaty")):
        env = "market_square" if is_market_beat else ("government_hall" if is_gov_beat else ("underground_mine" if is_mine_beat else ("vault_room" if any(k in ctx for k in ("cofre", "caverna", "mina", "vault", "cave")) else "street_plaza")))
        sh["environment"] = env

    # Objetos literais falados no beat!
    if re.search(r"\b(pilha|pilhas|até o teto|ate o teto|montanha|toneladas|estoque|estoques|stack|stacks|pile|piles|ceiling|tons|stockpile)\b", txt):
        if re.search(r"\b(queijo|queijos|cheese)\b", txt):
            add_prop("cheese_pile", [0.95, 0.0, -0.25], "bounce_in")
        else:
            add_prop("crate_stack", [0.95, 0.0, -0.25], "bounce_in")
    if re.search(r"\b(manteiga|butter|laticínio|laticínios|dairy)\b", txt):
        add_prop("butter_block", [0.78, 1.13 if env == "bank_counter" else 0.0, -0.35 if env == "bank_counter" else 0.25], "bounce_in")
    if re.search(r"\b(queijo|queijos|cheese)\b", txt) and "cheese_pile" not in existing_types:
        if chars and not chars[0].get("heldProp"):
            chars[0]["heldProp"] = "cheese_wheel"
            chars[0]["heldHand"] = "right"
            chars[0]["gesture"] = "present_object"
        else:
            add_prop("cheese_wheel", [0.75, 1.08 if env == "bank_counter" else 0.0, -0.35 if env == "bank_counter" else 0.15], "bounce_in")
    if any(k in txt for k in ("flor", "tulipa", "flower", "tulip", "semper")):
        if chars and not chars[0].get("heldProp"):
            chars[0]["heldProp"] = "flower_3d"
            chars[0]["heldHand"] = "right"
            chars[0]["gesture"] = "present_object"
        else:
            add_prop("flower_3d", [0.75, 1.08 if env == "bank_counter" else 0.0, -0.35 if env == "bank_counter" else 0.15], "bounce_in")
    if any(k in txt for k in ("bulbo", "cebola", "raiz", "bulb", "onion", "murcha")):
        if chars and not chars[0].get("heldProp"):
            chars[0]["heldProp"] = "bulb_3d"
            chars[0]["heldHand"] = "right"
            chars[0]["gesture"] = "inspect_lean"
        else:
            add_prop("bulb_3d", [0.75, 1.08 if env == "bank_counter" else 0.0, -0.35 if env == "bank_counter" else 0.15], "bounce_in")
    if re.search(r"\b(despenca\w*|cair?|caiu|caindo|afund\w*|desab\w*|desvalor\w*|crise\w*|pânico|panico|colapso|zero|perdeu|perde|crash\w*|panic|plummet\w*|worthless|inúteis|queda)\b", txt):
        add_prop("chart_down", [0.85, 0.0 if env != "bank_counter" else 1.13, -0.35 if env == "bank_counter" else -0.15], "bounce_in")
        if chars:
            chars[0]["expression"] = "shocked" if ("pânico" in txt or "panico" in txt) else "crying"
            chars[0]["gesture"] = "cry_hands" if ("perde" in txt or "murcha" in txt) else "shocked_hands"
    elif re.search(r"\b(loucura|auge|dispara\w*|sobe|subir|subindo|para cima|gráfico|grafico|lucro|lucros|estabiliz\w*|boom|skyrocket\w*|rara\w*|profit|profits|chart|graph|upward)\b", txt):
        add_prop("chart_up", [0.85, 0.0 if env != "bank_counter" else 1.13, -0.35 if env == "bank_counter" else -0.15], "bounce_in")
    if re.search(r"\b(caixa|caixas|caixote|madeira|crate|crates|box|boxes)\b", txt) and "crate_stack" not in existing_types:
        add_prop("wooden_crate", [0.82, 0.0, 0.12], "bounce_in")
    if any(k in txt for k in ("ouro", "gold")):
        add_prop("gold_bar", [0.75, 1.08 if env == "bank_counter" else 0.0, -0.35 if env == "bank_counter" else 0.15], "bounce_in")
    if any(k in txt for k in ("botão", "button", "apert", "pression", "autodestru", "destruct")):
        add_prop("red_button", [0.68, 0.0 if env != "office_desk" else 0.98, -0.25 if env == "office_desk" else 0.15], "bounce_in")
        if chars and chars[0].get("gesture") in ("idle", "talk", "hammer_tap"):
            chars[0]["gesture"] = "smash_attack"
    if any(k in txt for k in ("garrafa", "uísque", "whisky", "vinho", "bebida", "aguardente", "sinap", "schnapps", "licor", "cerveja", "álcool", "bottle", "drink")):
        if chars and not chars[0].get("heldProp"):
            chars[0]["heldProp"] = "bottle_3d"
            chars[0]["heldHand"] = "right"
            chars[0]["gesture"] = "present_object"
        else:
            add_prop("bottle_3d", [0.75, 0.0 if env != "office_desk" else 0.98, 0.15 if env != "office_desk" else -0.3], "bounce_in")
    if any(k in txt for k in ("bandeira", "hastea", "espeta", "flag", "plant")):
        add_prop("flag_3d", [0.85, 0.0, -0.35], "bounce_in")
    if re.search(r"\b(moeda|moedas|troca|pagar|pagam|coin|coins|currency|exchange)\b", txt):
        add_prop("coin_stack", [0.75, 1.08 if env == "bank_counter" else 0.0, -0.35 if env == "bank_counter" else 0.15], "bounce_in")
    # v10.24 (Fase 2): magnitude ("milhões/bilhões") só vira dinheiro por OCORRÊNCIA
    # classificada (src/monetary_context.py: E1 moeda explícita > E2 unidade vinculada >
    # E3 termo financeiro forte; E2 vence E3/E4; unknown nunca injeta). A antiga regra
    # substring ("milhõ") + lista de exclusão incompleta foi SUBSTITUÍDA por has_monetary
    # — falsos positivos eliminados ("5 milhões de habitantes/visualizações") e falsos
    # negativos consertados ("1,5 milhão de reais", texto sem acento). Literais intactos.
    is_money_mention = (
        any(k in txt for k in ("dólar", "gilder", "florin", "dinheiro", "preço", "dollar", "cash", "money", "debt", "compra", "comprando", "$"))
        or has_monetary(str(beat.get("text", "")))
    )
    if is_money_mention:
        if "rocket" not in existing_types and "explosion_smoke" not in existing_types and env != "mansion_exterior":
            add_prop("cash_bundle", [0.75, 1.08 if env == "bank_counter" else 0.0, -0.35 if env == "bank_counter" else 0.15], "bounce_in")
    if re.search(r"\b(doce|doces|bolo|bolos|padaria|pastry|cake|croissant|baker)\b", txt):
        add_prop("pastry_cake", [0.72, 1.13 if env == "bakery_shop" else 0.0, -0.35 if env == "bakery_shop" else 0.15], "bounce_in")
    if any(k in txt for k in ("navio", "frota", "barco", "mar", "atlantic", "atlântico", "ship", "fleet", "naval")):
        if env == "ocean_harbor":
            add_prop("warship_fleet", [0.0, 0.0, -2.2], "float")
    has_no_shot = any(k in txt for k in ("nenhum tiro", "sem tiro", "zero tiro", "sem disparos", "no shot", "without firing"))
    if not is_space_story and not has_no_shot and any(k in txt for k in ("canh", "artilha", "tiro", "batalha", "cannon", "artiller", "battle", "attack")):
        add_prop("cannon_3d", [0.88, 0.0, 0.12], "bounce_in")
    if is_space_story or has_no_shot:
        props = [p for p in props if p.get("type") != "cannon_3d"]
    if any(k in txt for k in ("jornal", "notícia", "newspaper", "headline")):
        add_prop("newspaper", [0.7, 0.0, 0.2], "spin")
    # v10.12: ANIMAL protagonista sempre visível — "gato" citado -> gato na cena
    # (Stubbs!); \b impede 'ação' casar 'cão' e 'catástrofe' casar 'cat'
    if re.search(r"(?i)\b(gato|gatinho|felino|cats?|kitten|tabby)\b", txt):
        add_prop("cat_3d", [0.85, 0.0, 0.15], "bounce_in")
    if re.search(r"(?i)\b(cachorro|cães|cão|dogs?|puppy)\b", txt):
        add_prop("dog_3d", [0.85, 0.0, 0.15], "bounce_in")
    if any(k in txt for k in ("contrato", "tratado", "documento", "assin", "acordo", "contract", "treaty", "paper")):
        if chars and not chars[0].get("heldProp"):
            chars[0]["heldProp"] = "contract_paper"
            chars[0]["heldHand"] = "right"
            chars[0]["gesture"] = "present_object"
        else:
            add_prop("contract_paper", [0.65, 1.08 if env in ("office_desk", "bank_counter") else 0.0, -0.25], "bounce_in")

    # v10.15 DENSIDADE: NENHUM shot vazio — kit ambiental coerente com o cenário
    # (só entra se a cena ficou pobre; o filtro literal já rodou, então nada aqui
    # sobrescreve o que a fala pediu — e kit é marcado como repositível)
    ENV_KIT = {
        "market_square": ["wooden_crate", "bread_loaf"],
        "bank_counter": ["coin_stack", "contract_paper"],
        "vault_room": ["coin_stack", "crate_stack"],
        "underground_mine": ["wooden_crate", "earth_layers"],
        "ocean_harbor": ["crate_stack", "wooden_crate"],
        "government_hall": ["flag_3d", "contract_paper"],
        "mansion_exterior": ["flower_3d", "wooden_crate"],
        "battlefield": ["sword_shield", "cannon_3d"],
        "palace_throne": ["trophy", "flower_3d"],
        "space_launch": ["crate_stack", "computer_3d"],
        "office_desk": ["computer_3d", "newspaper"],
        "city_rooftop": ["flag_3d", "bulb_3d"],
        "stage_spotlight": ["bulb_3d", "trophy"],
        "factory_floor": ["crate_stack", "wooden_crate"],
        "street_plaza": ["bread_loaf", "newspaper"],
        "bakery_shop": ["bread_loaf", "pastry_cake"],
    }
    kit_added = set(sh.get("_kit_props") or [])
    kit = [t for t in ENV_KIT.get(env, []) if t not in existing_types]
    if len(props) == 0 and kit:
        add_prop(kit[0], [0.6, 0.0, 0.35], "bounce_in")
        kit_added.add(kit[0])
        if len(kit) > 1:
            add_prop(kit[1], [-0.72, 0.0, 0.28], "bounce_in")
            kit_added.add(kit[1])
    elif len(props) == 1 and kit:
        add_prop(kit[0], [-0.72, 0.0, 0.28], "bounce_in")
        kit_added.add(kit[0])
    sh["_kit_props"] = sorted(kit_added)
    # v10.19 item 2: objeto de DOMÍNIO citado na fala e SEM case nativo (trem, vagão,
    # avião, emu, moinho) -> custom_3d com `parts` GARANTIDO, em destaque no chão
    if "custom_3d" not in existing_types:
        for pat, recipe in _DOMAIN_RECIPES.items():
            if re.search(pat, txt):
                entry = {
                    "type": "custom_3d",
                    "position": [-0.95, 0.0, -0.75],
                    "animate": "bounce_in",
                    "shape": str(recipe.get("archetype") or "monument"),
                    "finish": "bronze",
                    "label": "",
                    "scale": float(recipe.get("scale") or 1.35),
                    "_noun": pat,
                }
                if recipe.get("archetype"):
                    entry["color"] = recipe.get("color")
                else:
                    entry["parts"] = _sanitize_parts(recipe.get("parts"))
                props.append(entry)
                existing_types.add("custom_3d")
                break
    # v10.15 OBJETO ÚNICO paramétrico: o beat pode descrever o objeto exclusivo da
    # história (obelisco/urna/estátua... com nome gravado) — desenhado pelo motor
    co = beat.get("custom_object") or {}
    if isinstance(co, dict) and (co.get("shape") or co.get("parts")) and "custom_3d" not in existing_types:
        props.append({
            "type": "custom_3d",
            "position": [0.0, 0.0, -0.9],
            "animate": "bounce_in",
            "shape": str(co.get("shape", "monument")),
            "finish": str(co.get("finish", "marble")),
            "label": str(co.get("label", ""))[:14],
            "scale": min(2.0, max(0.6, float(co.get("scale") or 1.0))),
            "parts": _sanitize_parts(co.get("parts")),
        })
        existing_types.add("custom_3d")
    sh["props"] = props

    # Limpa infoProps vazios e evita placa duplicada entre metade 1/2 e metade 2/2 da mesma frase!
    full_low = str(beat.get("full_sentence") or beat.get("text") or "").lower()
    beat_has_digits = bool(re.search(r"\d", txt))
    beat_num = str(beat.get("number_callout") or "").strip().rstrip(".,;:!?")
    valid_info = [
        ip for ip in (sh.get("infoProps") or [])
        if isinstance(ip, dict) and str(ip.get("title") or "").strip().rstrip(".,;:!?")
    ]
    if beat.get("beat_part") in ("1/2", "2/2") and not beat_has_digits and not beat_num:
        valid_info = []
    for ip in valid_info:
        t_up = str(ip.get("title") or "").strip()
        m_dec = re.search(r"\banos\s*(\d{2})\b", txt)
        if m_dec and t_up == m_dec.group(1):
            ip["title"] = f"ANOS {m_dec.group(1)}"
            ip["style"] = "calendar_3d"
        elif re.fullmatch(r"\d+(?:[.,]\d+)?", t_up):
            if re.search(rf"\b{re.escape(t_up)}\s+anos?\b", full_low):
                ip["title"] = f"{t_up} ANOS"
            elif re.search(rf"\b{re.escape(t_up)}\s*(?:km|quil[oô]metros?)", full_low):
                ip["title"] = f"{t_up} KM²"
    if not valid_info:
        callout = beat_num
        m_dec = re.search(r"\banos\s*(\d{2})\b", txt)
        if m_dec:
            callout = f"ANOS {m_dec.group(1)}"
        elif not callout and (beat_has_digits or beat.get("beat_part") == "1/1"):
            m = re.search(r"(\$?\d[\d.,]*\s*(?:milhões|milhoes|bilhões|bilhoes|million|billion|anos|metros|km²|km2|km|mil|m|M|B|%|s)?)", beat.get("text", ""), re.I)
            if m and any(ch.isdigit() for ch in m.group(1)):
                cand = m.group(1).strip().rstrip(".,;:!?")
                if len(cand) >= 2 and cand not in ("1", "2"):
                    callout = cand[:14]
        if callout:
            if re.fullmatch(r"\d+(?:[.,]\d+)?", callout) and re.search(rf"\b{re.escape(callout)}\s*(?:km|quil[oô]metros?)", full_low):
                callout = f"{callout} KM²"
            elif re.fullmatch(r"\d+(?:[.,]\d+)?", callout) and re.search(rf"\b{re.escape(callout)}\s+anos?\b", full_low):
                callout = f"{callout} ANOS"
            is_year = bool(re.fullmatch(r"(1[0-9]{3}|20[0-9]{2}|ANOS \d{2})", callout, re.I))
            valid_info = [{
                "style": "calendar_3d" if is_year else (beat.get("callout_style") or ("counter_3d" if any(o.magnitude for o in find_monetary_occurrences(str(beat.get("text", "")))) else "sign_board")),
                "title": callout,
                "subtitle": "",
                "position": [0.0, 3.22, 0.25],
                "triggerSec": round(float(beat.get("startSec", 0.0)) + 0.12, 2),
                "accentColor": "#facc15",
            }]
    sh["infoProps"] = valid_info

    # Garante SFX dinâmico em momentos-chave para manter ritmo estilo Ricks Clips
    if not (sh.get("sfxEvents") or []):
        st = float(beat.get("startSec", 0.0))
        if sh.get("infoProps"):
            sh["sfxEvents"] = [{"type": "pop", "timeSec": round(st + 0.12, 2)}]
        elif any(p.get("type") in ("explosion_smoke", "cannon_3d") for p in props):
            sh["sfxEvents"] = [{"type": "thud", "timeSec": round(st + 0.15, 2)}]
        elif any(p.get("type") in ("cash_bundle", "coin_stack", "gold_bar") for p in props):
            sh["sfxEvents"] = [{"type": "cash_ding", "timeSec": round(st + 0.15, 2)}]
        elif int(beat.get("id", 1)) % 2 == 1:
            sh["sfxEvents"] = [{"type": "whoosh", "timeSec": round(st + 0.06, 2)}]


def build_scene_plan(
    channel: Channel3DConfig,
    script: Dict[str, Any],
    audio_rel_path: str,
    total_duration: float,
    word_timings: List[WordTiming],
    sentence_windows: List[SentenceWindow],
    llm: LLMClient,
    extra_guidance: str = "",
) -> Dict[str, Any]:
    protag = script.get("protagonist") or {}
    counterpart = script.get("counterpart") or {}

    p_acc = protag.get("accessories", ["beret", "scarf"])
    c_acc = counterpart.get("accessories", ["suit_tie", "glasses"])

    characters_catalog = [
        {
            "id": "hero",
            "role": protag.get("role", "protagonist"),
            "shirtColor": protag.get("shirtColor", "#16a34a"),
            "pantsColor": "#1e293b",
            "outfitStyle": _infer_outfit(str(protag.get("role", "")), p_acc),
            "accessories": p_acc,
        },
        {
            "id": "npc",
            "role": counterpart.get("role", "official"),
            "shirtColor": counterpart.get("shirtColor", "#334155"),
            "pantsColor": "#0f172a",
            "outfitStyle": _infer_outfit(str(counterpart.get("role", "")), c_acc),
            "accessories": c_acc,
        },
    ]

    beats = _split_into_visual_beats(sentence_windows, word_timings, script["sentences"])
    # v10.14: rebalanceia palavras órfãs — beats divididos às vezes colam a 1ª palavra
    # da PRÓXIMA frase no fim do beat ("...da água. Você"). Legendas são imunes (vêm do
    # áudio), mas o narrationText alimenta audits/callouts: fragmento vai para o beat certo.
    _rebalance_beat_text(beats)
    _postprocess_beats(beats, total_duration)
    # v10.9: payload ENXUTO para o LLM — os arrays `words` (timestamps palavra a palavra)
    # eram ~40% do prompt e NÃO são usados pelo diretor: o beat.text já contém as palavras
    # faladas e o pipeline reancora startSec/endSec dos shots no final. O payload gigante
    # dava HTTP 413 (Payload Too Large) nos modelos gpt-oss da Groq!
    beats_for_llm = [
        {
            "id": b["id"],
            "startSec": b["startSec"],
            "endSec": b["endSec"],
            "text": b["text"],
            "suggested_env": b.get("suggested_env"),
            "primary_props": b.get("primary_props") or [],
            "characters_in_scene": b.get("characters_in_scene") or [],
            "visual_action": b.get("visual_action", ""),
            "number_callout": b.get("number_callout", ""),
            "crowds": b.get("crowds") or [],
        }
        for b in beats
    ]

    sys_p = (
        "You are an elite Ricks-Clips 3D Visual Director. "
        "CRITICAL RULE — SCENE-FIRST VISUAL STORYTELLING (WHAT YOU HEAR IS WHAT YOU SEE): Every single beat (1.3s–2.3s) MUST visually match the EXACT words spoken in that beat's `text`! "
        "Respect `suggested_env`, `primary_props`, `characters_in_scene`, and `visual_action` from each beat, and NEVER repeat the same environment for more than 2–3 beats in a row! "
        "Environment matching rules: "
        "- `vault_room` + `vault_door` (`animate: door_open`) + `cameraMove: vault_reveal` when entering/opening a secret vault or giant safe! "
        "- `underground_mine` + `mine_cart` + `earth_layers` when talking about mines, limestone caves, tunnels, or depth below ground! "
        "- `government_hall` when government, president, congress, or officials make decisions! "
        "- `market_square` for farmers, milk/prices, crowds, panic, street buying! "
        "- `crate_stack` / `cheese_pile` for huge stacks, piles to the ceiling, or giant reserves; `butter_block` whenever butter is mentioned; `chart_up` whenever rising charts/profits/stabilization are mentioned; `chart_down` whenever crashes/drops are mentioned! "
        "- `coin_stack` + `cash_bundle` + `hand_off` (`give_item` / `receive_item`) for buying, paying, or trading currency! "
        "- `flower_3d` / `bulb_3d` for flowers/tulips/bulbs; `mansion_exterior` for mansions; `space_launch` + `rocket` (`launch_fly`) + `explosion_smoke` for rockets; `office_desk` + `computer_3d` for modern coding/typos; `bakery_shop` + `pastry_cake` for bakeries/cakes; `ocean_harbor` + `warship_fleet` for ships/fleets. "
        "NEVER put modern technology (`office_desk`, `computer_3d`, `rocket`) in historical stories before 1950! "
        "NEVER use unrelated filler props (NO `trophy` for war, NO `globe` for bills, NO `ship` on a street). "
        "v10.18 ENVIRONMENT = STORY DOMAIN: the environment set must match the story's world — a railway/village story uses street_plaza/market_square/government_hall/mansion_exterior (station, town, offices), NEVER vault_room/battlefield/space_launch/palace_throne unless the story actually involves them! "
        "v10.19 WORLD ENGINE: sky, ground and perimeter scenery are AUTO-GENERATED from the story domain (dynamic worldSpec per shot) — you do NOT choose sky/ground scenery; focus ONLY on props/characters/crowds/camera. "
        "v10.19 STORY OBJECTS ARE SACRED: `custom_object` now accepts `parts` primitives (max 8: box|cylinder|sphere|cone|torus with size/pos/rot/color) so ANY object the catalog lacks (train, wagon, plane, emu, windmill) is drawn LITERALLY — NEVER substitute a story object with wooden_crate/vault_door/cheese_wheel! "
        "v10.21 ANACHRONISM: stories before ~1650 have NO paper banknotes — NEVER use cash_bundle (green dollar bills) in coin/copper-plate/historical stories; money = coin_stack (metal coins) or gold_bar. "
        "v10.21 KEY OBJECT RULE: the sentence's key object (cavalo/horse, placas de cobre/copper plates, carrinho de mão/wheelbarrow, trem, navio, canhão, pão...) MUST exist as a prop in EVERY shot whose narration names it — NEVER omit it! Place key objects BESIDE the characters (x ±1.4, z 0.3-0.5) at visible scale, NEVER hidden behind them. Recipes: cavalo = sphere corpo alongado marrom #7a5230 + 4 cylinder pernas + cylinder pescoço inclinado + box cabeça + cone cauda; placa de cobre = box vertical achatado #B87333 + box dourado #facc15 gravado no centro; carrinho de mão = box caçamba inclinada + cylinder roda frontal + 2 cylinder cabos traseiros. "
        "v10.22 ARCHETYPES & ACTION: ready-made compound archetypes via custom_object (color+scale params): shape 'liquid_wave' (advancing flood — color '#1E90FF' water/tsunami, '#3E1C00' dark beer, '#FF4500' lava), 'giant_barrel' (2.7-4m wooden barrel with metal hoops), 'collapsible_building' (stacked blocks that COLLAPSE), 'quadruped_animal' (horses/cattle anatomy), 'wheeled_carriage' (carts/wheelbarrows with spinning wheels). When the narration describes MOVEMENT/DESTRUCTION (tsunami, onda, inundaç, rebentou, torrente, derrubou casas, desabou, explodiu, arrastou) you MUST use shape 'liquid_wave' + 'collapsible_building' (physics-registered) — NEVER a static street with a flag! NEVER include props whose words are not in that shot's text (no flag/mallet/trophy/money filler)! "
        "v10.17 DIREÇÃO DE ESCALA: grupos de pessoas usam a array `crowds` por shot (InstancedMesh: 8–120 bonecos em 2 draw calls) em vez de multiplicar characters! "
        "Objetos grandes (navios, mansões, monumentos) e grupos (count >= 5) EXIGEM cameraMove ABERTO (wide_establishing, crane_up ou dolly_out) para tudo caber no quadro! "
        "You can spawn up to 3 characters per shot (e.g. `hero` + `npc` + `npc`) for official/crowd/soldier scenes. Output valid JSON only."
    )
    user_p = f"""
Characters catalog: "hero" ({characters_catalog[0]['role']}) and "npc" ({characters_catalog[1]['role']}). (Include 2–3 characters whenever `characters_in_scene` or the spoken text implies officials, farmers, crowds, or exchanges!)
Valid environments: {sorted(VALID_ENVS)}
Valid cameraMove: {VALID_CAMERAS}
Valid gestures: {sorted(VALID_GESTURES)}
Valid expressions: {sorted(VALID_EXPRESSIONS)}
Valid face extras: ["none", "sweat_drop", "tear_drop", "anger_vein", "blush", "sparkle"]
Valid props / heldProp: {sorted(VALID_PROPS)}
Valid prop animate values: ["none", "bounce_in", "spin", "float", "launch_fly", "hand_off", "door_open"]

STRICT RULES:
1) Literal Sync: Match `environment`, `characters`, `gesture`, `heldProp`, and `props` DIRECTLY to the exact words in each beat's `text`, honoring `suggested_env` and `primary_props`!
2) Handheld props: Use `"heldProp"` + `"heldHand": "right"|"left"|"both"` ONLY for small hand-sized items (`cheese_wheel`, `butter_block`, `flower_3d`, `bulb_3d`, `pastry_cake`, `contract_paper`, `newspaper`, `cash_bundle`, `sword_shield`, `mallet`, `bottle_3d`). Put large props (`crate_stack`, `cheese_pile`, `earth_layers`, `mine_cart`, `vault_door`, `chart_up`, `chart_down`, `rocket`) in `"props"`, NEVER in `"heldProp"`!
3) Handover / Payment: Put `"npc"` (`give_item`) and `"hero"` (`receive_item`) facing each other + `"animate": "hand_off"` prop (`cash_bundle` or `coin_stack`).
4) InfoProps: Only attach an infoProp to a beat whose own `text` actually mentions that number/date (NEVER put the same number sign on both `1/2` and `2/2` halves of one sentence!). The pipeline auto-anchors each chip to a safe per-environment position, so `position` is OPTIONAL — just provide `style`, `title`, `subtitle` and `triggerSec`. `subtitle` MUST be in language `{channel.language}`!
5) TOTAL COVERAGE: every concrete noun, vehicle, object or GROUP OF PEOPLE in the beat's `text` MUST appear in that shot (`props`, `characters` or `crowds`) — the parametric `custom_object` covers anything outside the fixed catalog. NEVER leave a shot without the things its narration names!
6) SCALE & FRAMING: groups (crowd count >= 5, crew, army) and LARGE objects (warship_fleet, mansion_3d, rocket, custom monument) REQUIRE an open cameraMove ("wide_establishing", "crane_up" or "dolly_out") with a pulled-back `cameraTarget` so nothing is cut off.
7) CROWDS: represent groups via the optional `crowds` array per shot: {{"count": 50, "formation": "crowd|line|circle|on_prop", "anchorPropId": "p<1-based prop index in this shot> when people stand on/in the prop (e.g. ship deck crew)", "theme": "civilians|military|students|workers|animals"}}. Example: 'navio com tripulação' -> props: [{{"type": "warship_fleet", ...}}], crowds: [{{"count": 12, "formation": "on_prop", "anchorPropId": "p1", "theme": "military"}}].
8) STORY OBJECTS ARE SACRED: when the sentence cites an object/vehicle/animal NOT in the catalog (train, wagon, plane, emu, windmill, machine...), attach `custom_object` with `parts` primitives (max 8, each {{"shape": "box|cylinder|sphere|cone|torus", "size": [x,y,z], "pos": [x,y,z], "rot": [x,y,z] optional, "color": "#hex", "metal": true|false}}; cylinder size=[raioTopo,raioBase,altura]) describing its REAL shape. NEVER substitute a story object with generic props (wooden_crate, vault_door, cheese_wheel)! Named landmarks keep "shape": "monument|plaque" + "label".

Timed Visual Beats ({len(beats)} rapid cuts):
{json.dumps(beats_for_llm, ensure_ascii=False)}

Return ONLY JSON:
{{
  "shots": [
    {{
      "id": 1,
      "startSec": 0.0,
      "endSec": 1.8,
      "narrationText": "...",
      "environment": "vault_room",
      "lightingMood": "vault_gold",
      "cameraMove": "vault_reveal",
      "cameraTarget": [0.0, 1.4, -2.0],
      "characters": [
        {{"characterId": "hero", "position": [0.0, 0, 0.55], "rotationY": 0.0, "gesture": "shocked_hands", "gestureTriggerSec": 0.2, "expression": "shocked", "extra": "none"}}
      ],
      "props": [{{"type": "vault_door", "position": [0.0, 0.0, -1.8], "animate": "door_open"}}],
      "crowds": [],
      "infoProps": [],
      "sfxEvents": [{{"type": "pop", "timeSec": 0.5}}]
    }}
  ]
}}
"""
    if extra_guidance:
        user_p += (
            "\n\n## FEEDBACK DO QUALITY GATE DA TOMADA ANTERIOR (regra obrigatória)\n"
            "Esta é uma NOVA TOMADA do MESMO roteiro e áudio. Corrija TODOS os pontos abaixo, "
            "variando ângulos de câmera, enquadramento e coreografia entre os shots:\n"
            f"{extra_guidance}\n"
        )
    raw_plan = llm.chat_json(sys_p, user_p, temperature=0.45)
    shots = raw_plan if isinstance(raw_plan, list) else (raw_plan.get("shots") or [])
    while len(shots) < len(beats):
        # v10.20: DEEPCOPY — o raso compartilhava props/crowds/characters entre shots
        # preenchidos (mutação num shot aparecia nos seguintes — bug latente de aliasing)
        base = copy.deepcopy(shots[-1]) if shots else {
            "environment": "street_plaza",
            "lightingMood": "sunny_plaza",
            "cameraMove": "dolly_in",
            "cameraTarget": [0.0, 1.25, 0.0],
            "characters": [{"characterId": "hero", "position": [0.0, 0.0, 0.45], "gesture": "talk", "expression": "happy"}],
            "props": [],
            "infoProps": [],
            "sfxEvents": [],
        }
        shots.append(base)
    shots = shots[:len(beats)]
    story_ctx = f"{script.get('youtube_title', '')} " + " ".join(s.get("text", "") for s in script.get("sentences", []))
    # v10.21: ano mínimo da história — pré-1650 = sem papel-moeda (moedas metálicas!)
    _story_min_year = min([int(y) for y in re.findall(r"\b(1\d{3}|20\d\d)\b", story_ctx)] or [9999])
    # v10.22: cor da liquid_wave pelo CONTEXTO da história (consistência visual)
    _story_low = story_ctx.lower()
    _story_wave_color = (
        "#3E1C00" if any(k in _story_low for k in _ACTION_BEER_WORDS)
        else "#FF4500" if any(k in _story_low for k in _ACTION_LAVA_WORDS)
        else "#1E90FF"
    )
    for i, b in enumerate(beats):
        shots[i]["id"] = b["id"]
        shots[i]["startSec"] = b["startSec"]
        shots[i]["endSec"] = b["endSec"]
        shots[i]["narrationText"] = b["text"]
        if not shots[i].get("environment") or shots[i]["environment"] not in VALID_ENVS:
            shots[i]["environment"] = b.get("suggested_env", "street_plaza")
        # Garante que primary_props sugeridos pelo roteiro entrem na cena se ainda ausentes
        cur_ptypes = {p.get("type") for p in (shots[i].get("props") or []) if isinstance(p, dict)}
        for pp in (b.get("primary_props") or []):
            if pp in VALID_PROPS and pp not in cur_ptypes:
                if pp == "vault_door":
                    shots[i].setdefault("props", []).append({"type": "vault_door", "position": [0.0, 0.0, -1.8], "animate": "door_open"})
                else:
                    shots[i].setdefault("props", []).append({"type": pp, "position": [0.85, 0.0, -0.15], "animate": "bounce_in"})
                cur_ptypes.add(pp)
        # Garante múltiplos personagens se script pediu >1 personagem na cena
        req_chars = [c for c in (b.get("characters_in_scene") or []) if c in ("hero", "npc")]
        if len(req_chars) >= 2 and len(shots[i].get("characters") or []) < 2:
            cur_c = shots[i].get("characters") or [{"characterId": "hero", "position": [-0.78, 0.0, 0.45], "gesture": "talk", "expression": "happy"}]
            cur_c.append({"characterId": "npc", "position": [0.78, 0.0, 0.45], "rotationY": -0.35, "gesture": "talk", "expression": "determined"})
            shots[i]["characters"] = cur_c
        # v10.17: multidões do diretor + injetadas pela fala
        if b.get("crowds"):
            shots[i]["crowds"] = list(b["crowds"]) + list(shots[i].get("crowds") or [])

        valid_ip = [
            ip for ip in (shots[i].get("infoProps") or [])
            if isinstance(ip, dict) and str(ip.get("title") or "").strip().rstrip(".,;:!?")
        ]
        if not valid_ip and str(b.get("number_callout") or "").strip().rstrip(".,;:!?"):
            shots[i]["infoProps"] = [{
                "style": b.get("callout_style") or "sign_board",
                "title": str(b["number_callout"]).strip().rstrip(".,;:!?")[:14],
                "subtitle": "",
                "position": [0.0, 3.22, 0.25],
                "triggerSec": round(float(b["startSec"]) + 0.15, 2),
                "accentColor": "#facc15",
            }]
        _inject_literal_visuals(shots[i], b, story_ctx)
        _bind_prop_triggers(b, shots[i])
    shots = _diversify_fillers(shots)
    _cap_custom_hero(shots)
    # v10.17 ITEM 3/4 — FINALIZAÇÃO: ids de props, âncoras de multidão, saneamento
    # e enquadramento por escala (grupo grande/objeto grande -> câmera aberta)
    _prev_cam = None
    for s in shots:
        for pi, p in enumerate(s.get("props") or []):
            p.setdefault("id", f"p{pi + 1}")
        # v10.19 item 1: MUNDO DINÂMICO — céu/chão/perímetro derivados do domínio
        s["worldSpec"] = _build_world_spec(s)
        # v10.19 item 3: tema da multidão coerente com a fala (sanitiza o do LLM)
        _txt_low = str(s.get("narrationText", "")).lower()
        for c in (s.get("crowds") or []):
            if c.get("theme") not in ("civilians", "military", "students", "workers", "animals"):
                c["theme"] = _crowd_theme(_txt_low)
        # v10.20 (3): lightingMood sanitizado — clima escuro SOMENTE com noite/espaço citados
        _MOODS_OK = {"warm_studio", "dramatic_vault", "sunny_plaza", "cool_night"}
        _night_txt = bool(re.search(r"\b(noite|noturno|meia-noite|madrugada|estrela\w*|espaço|espaco|space|galáxia|galaxia)\b", _txt_low))
        _env0 = str(s.get("environment") or "")
        if _night_txt:
            s["lightingMood"] = "cool_night"
        elif s.get("lightingMood") not in _MOODS_OK or s.get("lightingMood") in ("cool_night", "dramatic_vault"):
            s["lightingMood"] = (
                "dramatic_vault" if _env0 == "vault_room"
                else "sunny_plaza" if _env0 in ("street_plaza", "market_square", "mansion_exterior", "ocean_harbor", "battlefield", "city_rooftop", "space_launch")
                else "warm_studio"
            )
        # v10.20 (2) + v10.21: dinheiro/caixas APENAS com citação literal + ANACRONISMO —
        # antes de ~1650 não existia papel-moeda: maço de notas VERDES vira MOEDA metálica
        # v10.24 (Fase 2): "milhões|milhoes" REMOVIDOS da _MONEY_RE — magnitude pura não
        # retém dinheiro; retenção numérica passa por has_monetary() (ocorrência E1/E3).
        # Literais (dinheiro/notas/moedas/pagar/cash/money/...) preservados integralmente.
        _MONEY_RE = re.compile(r"(?i)\b(dinheiro|notas|cédulas|cedulas|moedas?|pagar|pagou|pagam|pagamento|comprar|compra|comprou|comprando|vender|vendeu|vendendo|salário|salario|fortuna|tesouro|riqueza|money|cash|paid|coins?|treasure|fortune)\b")
        _CRATE_RE = re.compile(r"(?i)\b(caixas?|caixote|encomendas?|papelão|papelao|cardboard|crates?|boxes?|package)\b")
        s["props"] = [
            p for p in (s.get("props") or []) if not isinstance(p, dict)
            or p.get("type") not in ("cash_bundle", "coin_stack", "gold_bar", "wooden_crate", "crate_stack")
            or (p.get("type") in ("cash_bundle", "coin_stack", "gold_bar") and (_MONEY_RE.search(_txt_low) or has_monetary(str(s.get("narrationText", "")))))
            or (p.get("type") in ("wooden_crate", "crate_stack") and _CRATE_RE.search(_txt_low))
        ]
        # v10.22 (2): REGRA DE AÇÃO — onda + prédio derrubável em cenas de destruição
        _ensure_action_scene(s, [0], _story_wave_color)
        # v10.22 (2): props DESCONEXOS saem se a palavra não é literal no texto do shot
        s["props"] = [
            p for p in (s.get("props") or []) if not isinstance(p, dict)
            or p.get("type") not in _DISCONNECT_RE
            or _DISCONNECT_RE[p.get("type")].search(_txt_low)
        ]
        if _story_min_year < 1650:
            for p in (s.get("props") or []):
                if isinstance(p, dict) and p.get("type") == "cash_bundle":
                    p["type"] = "coin_stack"
                    print(f"[v10.21] shot {s.get('id')}: cash_bundle -> coin_stack (história pré-1650: sem papel-moeda)")
        # v10.21: dedupe (type, _noun) — kit do ambiente + anacronismo podiam duplicar
        _seen_pt = set()
        _dedup = []
        for p in (s.get("props") or []):
            _key = (p.get("type") if isinstance(p, dict) else p, p.get("_noun") if isinstance(p, dict) else None)
            if _key in _seen_pt:
                continue
            _seen_pt.add(_key)
            _dedup.append(p)
        s["props"] = _dedup
        # v10.21 (1): VALIDAÇÃO DE SUBSTANTIVOS-CHAVE — cavalo citado SEM cavalo na cena
        # é omissão proibida: injeta prop nativo ou custom_3d da receita, em destaque
        _cov_state = [0]
        _ensure_noun_coverage(s, _cov_state)
        # v10.21 (3) + v10.22: objeto-CHAVE AO LADO dos bonecos (x ±1.55, z 0.35),
        # escala visível — NUNCA atrás das pernas. liquid_wave/collapsible_building
        # têm coreografia PRÓPRIA (onda avança, prédio desaba) e ficam fora disso.
        _HERO_ARCH = {"quadruped_animal", "wheeled_carriage", "giant_barrel"}
        for p in (s.get("props") or []):
            if not isinstance(p, dict) or p.get("type") != "custom_3d":
                continue
            _is_hero = bool(p.get("parts")) or p.get("shape") in _HERO_ARCH
            if not _is_hero:
                continue
            pos = p.get("position") or [0.0, 0.0, 0.0]
            try:
                if abs(float(pos[0])) < 1.2 or abs(float(pos[2])) > 0.9:
                    p["position"] = _front_slot(s, _cov_state)
                p["scale"] = max(1.05, float(p.get("scale") or 1.2))
            except (TypeError, ValueError):
                continue
        # v10.20 (4): props GRANDES passivos ATRÁS do boneco — custom_3d com `parts` é
        # objeto-herói (fica ao lado, regra acima) e NÃO entra nesta regra
        _BIG_PROPS = {"vault_door", "mansion_3d", "warship_fleet", "rocket", "crate_stack", "cheese_pile", "earth_layers", "submarine", "ship", "mine_cart"}
        for p in (s.get("props") or []):
            if not isinstance(p, dict) or not p.get("position") or p.get("type") == "custom_3d":
                continue
            try:
                _is_big = p.get("type") in _BIG_PROPS or float(p.get("scale") or 1.0) >= 1.2
                if _is_big:
                    p["position"][2] = min(float(p["position"][2]), -1.6)
            except (TypeError, ValueError):
                continue
        for c in (s.get("crowds") or []):
            try:
                c["count"] = int(min(120, max(4, int(c.get("count") or 12))))
            except (TypeError, ValueError):
                c["count"] = 12
            if c.get("formation") not in ("crowd", "line", "circle", "on_prop"):
                c["formation"] = "crowd"
            aid = str(c.get("anchorPropId") or "")
            if aid and c.get("formation") == "on_prop":
                props_s = s.get("props") or []
                target = next((p for p in props_s if p.get("id") == aid), None)
                if target is None and aid[1:].isdigit():
                    idx0 = int(aid[1:]) - 1
                    target = props_s[idx0] if 0 <= idx0 < len(props_s) else None
                if target is not None:
                    tp = target.get("position") or [0.0, 0.0, 0.0]
                    c["position"] = [tp[0], tp[1] + 0.5, tp[2]]
            if not c.get("position"):
                c["position"] = [0.0, 0.0, -1.9]
            c.setdefault("triggerSec", float(s.get("startSec", 0.0)))
        # v10.18 (3): ESCALA REAL de veículos/construções — nunca miniatura nos pés
        BIG_SCALE = {"mansion_3d": 2.3, "warship_fleet": 2.0, "rocket": 1.6, "car_3d": 1.9, "submarine": 1.9}
        for p in (s.get("props") or []):
            bs = BIG_SCALE.get(p.get("type"))
            if bs:
                p["scale"] = max(float(p.get("scale") or 1.0), bs)
                pos = p.get("position") or [0.0, 0.0, 0.0]
                pos[1] = 0.0
                pos[2] = min(float(pos[2]), -2.4)
        # v10.18 (3): placa do ano — o ANO é o título (bug 'Ano' com ano no sublinhado)
        for ip in (s.get("infoProps") or []):
            t = str(ip.get("title", "")).strip()
            sub = str(ip.get("subtitle", "")).strip()
            if t.lower() in ("ano", "anos", "year", "año") and sub:
                ip["title"], ip["subtitle"] = sub, ""
            elif t.lower().startswith(("ano ", "anos ")) and re.search(r"\d", t):
                ip["title"] = re.sub(r"(?i)^a[nñ]os?\s+", "", t).strip() or t
        # v10.18 (2): bonecos CONVERSAM entre si, não para a câmera
        chars_s = s.get("characters") or []
        if len(chars_s) >= 2:
            _conv = {"talk", "present_object", "give_item", "receive_item", "shocked_hands", "point_up", "point_command", "inspect_lean"}
            if all(c.get("gesture") in _conv for c in chars_s[:2]):
                chars_s[0]["rotationY"] = 1.05
                chars_s[1]["rotationY"] = -1.05
        # v10.18 (2): sem enquadramento repetido em shots consecutivos
        if s.get("cameraMove") not in VALID_CAMERAS or s.get("cameraMove") == _prev_cam:
            _CAM_CYCLE = ("dolly_in", "wide_establishing", "orbit_left", "over_shoulder", "crane_up", "pan_right", "dolly_out", "orbit_right")
            s["cameraMove"] = next(c for c in _CAM_CYCLE if c != _prev_cam)
        n_people = sum(int(c.get("count") or 0) for c in (s.get("crowds") or []))
        # v10.19 item 4: planos ABERTOS para multidões/objetos grandes/cenografia densa;
        # personagens principais vão para os TERÇOS (centro livre para a ação citada)
        big_scale = max([float(p.get("scale") or 1.0) for p in (s.get("props") or []) if isinstance(p, dict)] or [1.0])
        scatter_n = sum(int(i.get("count") or 0) for i in ((s.get("worldSpec") or {}).get("perimeterScatter") or []))
        open_needed = n_people > 0 or big_scale >= 1.5 or scatter_n >= 24 or any(
            p.get("type") in ("warship_fleet", "mansion_3d", "rocket", "crate_stack", "cheese_pile")
            for p in (s.get("props") or []) if isinstance(p, dict)
        )
        _OPEN_CAMS = ("wide_establishing", "crane_up", "dolly_out")
        if open_needed:
            if s.get("cameraMove") not in _OPEN_CAMS or s.get("cameraMove") == _prev_cam:
                s["cameraMove"] = next((c for c in _OPEN_CAMS if c != _prev_cam), "wide_establishing")
            _THIRDS = [-1.15, 1.15, -1.6]
            for ci, c in enumerate((s.get("characters") or [])[:3]):
                if isinstance(c, dict) and not c.get("walkEndPosition"):
                    c["position"] = [_THIRDS[ci % 3], 0.0, 0.45]
            for c in (s.get("crowds") or []):
                if isinstance(c, dict) and c.get("formation") != "on_prop" and not c.get("anchorPropId"):
                    # v10.23 (1): sobre o MAR a multidão fica em FILEIRA no convés —
                    # a formação 'crowd' espalha x ±6.8 / z −7 (cairia na água fora
                    # do deck); 'line' mantém todo mundo na madeira
                    if str(s.get("environment")) == "ocean_harbor" and c.get("formation") == "crowd":
                        c["formation"] = "line"
                    c["position"] = [0.0, 0.0, -0.9 if str(s.get("environment")) == "ocean_harbor" else -3.3]
        # v10.22 fix: _prev_cam só é atualizado no FIM do shot (depois das regras
        # v10.18 E v10.19) — atualizar no meio fazia a regra de câmera aberta
        # comparar com a câmera intermediária do PRÓPRIO shot e reescolher a
        # câmera do shot anterior (repetição 7→8 na bateria Dilúvio)
        _prev_cam = s.get("cameraMove")

    # v10.23 (4): CONTINUIDADE DE CENÁRIO — shots consecutivos da MESMA locação
    # compartilham o ground (fim do mar azul/areia/quadriculado alternando dentro
    # da mesma cena marítima: o _build_world_spec deriva o chão da fala de CADA
    # shot, então 'mar' e 'areia' em frases vizinhas trocavam o chão). A atmosphere
    # herda quando o mood sanitizado também coincide (preserva noite legítima).
    for _i in range(1, len(shots)):
        if str(shots[_i].get("environment")) != str(shots[_i - 1].get("environment")):
            continue
        _prev_ws = shots[_i - 1].get("worldSpec") or {}
        _cur_ws = shots[_i].setdefault("worldSpec", {})
        if _prev_ws.get("ground"):
            _cur_ws["ground"] = dict(_prev_ws["ground"])
        if _prev_ws.get("atmosphere") and shots[_i].get("lightingMood") == shots[_i - 1].get("lightingMood"):
            _cur_ws["atmosphere"] = dict(_prev_ws["atmosphere"])

    shots = _validate_and_fix_geometry(shots)
    # v10.8: equilíbrio de cenários — NENHUM ambiente pode dominar o vídeo (cap ~38%)
    # e nada de mais de 3 shots consecutivos no mesmo lugar. Beats LITERais (fala de
    # mar → mar, fala de cofre → cofre...) são protegidos e nunca realocados.
    from collections import Counter
    ALT_ENVS = {
        "ocean_harbor": ["government_hall", "bank_counter", "market_square"],
        "street_plaza": ["bank_counter", "government_hall", "market_square"],
        "market_square": ["street_plaza", "bank_counter", "government_hall"],
        "government_hall": ["market_square", "bank_counter", "street_plaza"],
        "bank_counter": ["government_hall", "market_square", "street_plaza"],
        "vault_room": ["bank_counter", "government_hall", "market_square"],
        "mansion_exterior": ["street_plaza", "bank_counter", "government_hall"],
        "underground_mine": ["vault_room", "bank_counter", "market_square"],
        "battlefield": ["government_hall", "ocean_harbor", "street_plaza"],
        "office_desk": ["bank_counter", "government_hall", "street_plaza"],
        "factory_floor": ["market_square", "street_plaza", "bank_counter"],
        "palace_throne": ["government_hall", "market_square", "street_plaza"],
        "bakery_shop": ["market_square", "street_plaza", "bank_counter"],
        "city_rooftop": ["street_plaza", "office_desk", "bank_counter"],
        "stage_spotlight": ["street_plaza", "market_square", "government_hall"],
        "space_launch": ["office_desk", "government_hall", "street_plaza"],
    }
    DOMAIN_WORDS = {
        "ocean_harbor": ("mar ", "mar,", "oceano", "navio", "frota", "barco", "embarca", "ilha", "praia", "porto", "costa", "sea ", "ocean", "ship", "fleet", "island", "harbor", "naval"),
        "government_hall": ("governo", "presidente", "congresso", "senado", "sultan", "reinado", "reino", "império", "imperio", "polític", "oficial", "govern", "president", "empire", "sultan"),
        "market_square": ("mercado", "preço", "preco", "feira", "vender", "comprar", "market", "barganha"),
        "bank_counter": ("pagar", "pagou", "pagam", "moeda", "banco", "contrato", "tratado", "dólar", "pagamento", "bank", "contract", "treaty", "payment"),
        "vault_room": ("cofre", "vault", "segur"), 
        "underground_mine": ("mina", "caverna", "túnel", "tunel", "subterrâ", "mine", "cave", "tunnel"),
        "mansion_exterior": ("mansão", "mansao", "palacete", "mansion", "palácio", "palacio", "palace"),
        "bakery_shop": ("padaria", "padeiro", "bolo", "pastry", "bakery"),
        "space_launch": ("foguete", "lançamento", "nasa", "rocket", "launch", "space"),
        "battlefield": ("batalha", "artilha", "soldados", "exército", "exercito", "trincheira", "battle", "army", "battlefield"),
        "office_desk": ("computador", "código", "codigo", "escritório", "computer", "code", "office"),
        "factory_floor": ("fábrica", "fabrica", "armazém", "armazem", "factory", "warehouse"),
        "palace_throne": ("rei ", "rainha", "trono", "palácio", "palacio", "king", "queen", "throne", "sultan"),
    }

    def _is_literal_env(env_name: str, idx: int) -> bool:
        words = DOMAIN_WORDS.get(env_name, ())
        if not words:
            return False
        t_i = str(shots[idx].get("narrationText", "")).lower()
        return any(w in t_i for w in words)

    counts = Counter(s.get("environment") for s in shots)
    share_cap = max(3, int(len(shots) * 0.38))
    # 1) cap de participação: se um cenário > 38% dos shots, realoca os NÃO-literais
    while True:
        over = [e for e, c in counts.items() if c > share_cap]
        if not over:
            break
        env = max(over, key=lambda e: counts[e])
        cands = [i for i, s in enumerate(shots) if s.get("environment") == env and not _is_literal_env(env, i) and i < len(shots) - 1]
        if not cands:
            break
        i = cands[len(cands) // 2]  # realoca do meio do bloco longo
        alts = [a for a in ALT_ENVS.get(env, ["street_plaza", "bank_counter", "government_hall"]) if a != env]
        if not alts:
            break
        alt = min(alts, key=lambda a: counts.get(a, 0))
        shots[i]["environment"] = alt
        counts[env] -= 1
        counts[alt] += 1
    # 2) consecutivos: máximo 3 no mesmo cenário
    consec = 1
    for i in range(1, len(shots)):
        if shots[i].get("environment") == shots[i - 1].get("environment"):
            consec += 1
            if consec > 3 and not _is_literal_env(shots[i]["environment"], i):
                alts = [a for a in ALT_ENVS.get(shots[i]["environment"], ["street_plaza"]) if a != shots[i]["environment"]]
                if alts:
                    alt = min(alts, key=lambda a: counts.get(a, 0))
                    counts[shots[i - 1]["environment"]] -= 1  # env antigo (igual ao anterior, pois consecutivo)
                    shots[i]["environment"] = alt
                    counts[alt] += 1
                    consec = 1
        else:
            consec = 1
    # v10: CTA automático de inscrição no end-card do último shot (após o validador,
    # para não ser reancorado para o "céu")
    inject_final_cta(shots, channel.language)
    return {
        "title": script.get("youtube_title", "3D Curiosity"),
        "language": channel.language,
        "fps": VIDEO_SPECS["fps"],
        "width": VIDEO_SPECS["width"],
        "height": VIDEO_SPECS["height"],
        "durationSec": round(total_duration + 0.25, 3),
        "audioFile": audio_rel_path,
        "wordTimings": [{"word": w.word, "start": round(w.start, 3), "end": round(w.end, 3)} for w in word_timings],
        "charactersCatalog": characters_catalog,
        "shots": shots,
    }
