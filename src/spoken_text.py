"""v10.11: FONTE ÚNICA do texto FALADO — IDs de prop NUNCA chegam ao TTS.

Lição dos runs 2026-12-08: mesmo com prompt proibindo, os modelos fracos (flash-lite)
colam IDs do catálogo no texto ("gold_underline_bar" -> TTS diz "gold underline bar").
E a Camada 1 reescrevia frases DEPOIS do scrub, reintroduzindo a doença.
Aqui a defesa é DETERMINÍSTICA e vale para TODO texto que entra no pipeline:
1. remove a palavra "underline" e underscores;
2. troca qualquer menção a um prop do catálogo pela frase PT correspondente;
3. conserta artigo/contração antes da frase trocada (um/uma/o/a/do/da/no/na).
"""
import re
from typing import Dict, List, Tuple

# prop_id -> (substantivo PT sem artigo, gênero) — usado por roteirista, guardas e TTS
PROP_PT: Dict[str, Tuple[str, str]] = {
    "cheese_wheel": ("roda de queijo", "f"), "cheese_pile": ("pilha de queijos", "f"),
    "butter_block": ("bloco de manteiga", "m"), "mallet": ("marreta", "f"),
    "vault_door": ("porta do cofre", "f"), "coin_stack": ("pilha de moedas", "f"),
    "cash_bundle": ("trouxa de dinheiro", "f"), "wooden_crate": ("caixote de madeira", "m"),
    "crate_stack": ("pilha de caixotes", "f"), "earth_layers": ("camadas da terra", "f"),
    "mine_cart": ("carrinho de mina", "m"), "gold_bar": ("barra de ouro", "f"),
    "briefcase": ("maleta", "f"), "bread_loaf": ("pão", "m"), "pastry_cake": ("bolo", "m"),
    "trophy": ("troféu", "m"), "hourglass": ("ampulheta", "f"),
    "contract_paper": ("contrato", "m"), "newspaper": ("jornal", "m"),
    "stamp_seal": ("carimbo", "m"), "globe": ("globo", "m"),
    "crown_pedestal": ("pedestal com coroa", "m"), "soda_can": ("lata de refrigerante", "f"),
    "submarine": ("submarino", "m"), "ship": ("navio", "m"),
    "warship_fleet": ("esquadra de guerra", "f"), "cannon_3d": ("canhão", "m"),
    "explosion_smoke": ("explosão de fumaça", "f"), "sword_shield": ("espada com escudo", "f"),
    "treasure_chest": ("baú do tesouro", "m"), "document_scroll": ("pergaminho", "m"),
    "car_3d": ("carro", "m"), "rocket": ("foguete", "m"), "computer_3d": ("computador", "m"),
    "red_button": ("botão vermelho", "m"), "bottle_3d": ("garrafa", "f"),
    "cat_3d": ("gato", "m"), "dog_3d": ("cachorro", "m"),
    "flag_3d": ("bandeira", "f"), "flower_3d": ("flor", "f"), "bulb_3d": ("lâmpada", "f"),
    "mansion_3d": ("mansão", "f"), "chart_up": ("gráfico subindo", "m"),
    "chart_down": ("gráfico caindo", "m"),
}

_ARTICLE_M = {"um": "um", "o": "o", "do": "do", "no": "no"}
_ARTICLE_F = {"um": "uma", "o": "a", "do": "da", "no": "na"}
_BEFORE_ART = re.compile(r"(um|uma|o|a|do|da|no|na)\s+$", re.I)

# padrões por prop: aceita o id com underscores e a forma falada com espaços;
# do MAIS LONGO para o MENOR para nunca casar sub-palavra de outro prop.
# \b nas duas pontas: "ship" NÃO pode casar dentro de "fellowship".
_PATTERNS: List[Tuple[re.Pattern, str, str]] = []
for _pid, (_noun, _g) in sorted(PROP_PT.items(), key=lambda kv: -len(kv[0])):
    _words = r"\s+".join(re.escape(w) for w in _pid.split("_"))
    _PATTERNS.append((re.compile(r"\b" + _words + r"\b", re.I), _noun, _g))

_EXTRA_FIXES = [(re.compile(r"(?i)\b3\s?d\b"), ""), (re.compile(r"(?i)\bmansión\b"), "mansão"), (re.compile(r"(?i)\bscroll\b"), "pergaminho")]
_UNDER_RE = re.compile(r"(?i)underline")


def scrub_spoken(text: str) -> str:
    """Texto cru -> texto natural falável em PT. Determinístico, sem LLM."""
    t = _UNDER_RE.sub(" ", str(text))
    t = t.replace("_", " ")
    for pat, noun, gender in _PATTERNS:
        parts: List[str] = []
        last = 0
        changed = False
        for m in pat.finditer(t):
            before = t[last:m.start()]
            noun_here = noun
            # dedupe: "espada sword_shield" -> não repetir "espada espada com escudo";
            # se a palavra anterior já é o 1º substantivo da frase PT, emite só o resto
            prev_words = before.rstrip().split()
            noun_words = noun.split()
            if prev_words and noun_words and prev_words[-1].lower() == noun_words[0].lower():
                noun_here = " ".join(noun_words[1:])
                if not noun_here:
                    last = m.end()
                    continue
            art = None
            am = _BEFORE_ART.search(before)
            if am:
                art_word = am.group(1).lower()
                art = (_ARTICLE_F if gender == "f" else _ARTICLE_M).get(art_word, art_word)
                before = before[: am.start()]
            parts.append(before)
            parts.append(f"{art} {noun_here}" if art else noun_here)
            last = m.end()
            changed = True
        if changed:
            parts.append(t[last:])
            t = "".join(parts)
    for pat, rep in _EXTRA_FIXES:
        t = pat.sub(rep, t)
    return re.sub(r"\s{2,}", " ", t).strip()


def unnatural_reason(text: str) -> str:
    """Motivo pelo qual o texto NÃO é falável (ou '' se limpo)."""
    t = str(text)
    if "_" in t:
        return "contém underscore (código técnico)"
    if _UNDER_RE.search(t):
        return "contém a palavra 'underline'"
    low = " " + re.sub(r"\s+", " ", t.lower()) + " "
    for pid in PROP_PT:
        if f" {pid.replace('_', ' ')} " in low:
            return f"contém o código de prop '{pid}' literalmente"
    return ""


def pt_catalog_phrase() -> str:
    """Catálogo em PT natural para prompts de LLM (nunca mostrar IDs crus)."""
    return ", ".join(noun for noun, _g in PROP_PT.values())
