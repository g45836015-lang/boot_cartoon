import json
import re
from datetime import datetime, timezone
from typing import Any, Dict, List

import requests

from config import POSTED_HISTORY_FILE, Channel3DConfig, load_strategy
from src.llm_client import LLMClient

# Temas TENTADOS mas nunca publicados (bloqueados pelo gate / crash depois do render):
# entram aqui para o engine NUNCA repetir a mesma história em runs seguintes.
ATTEMPTED_TOPICS_FILE = POSTED_HISTORY_FILE.parent / "attempted_topics.json"

SEED_IDEAS = [
    "Why an Italian bank holds 400,000 wheels of Parmesan cheese in a giant vault as loan collateral",
    "How Liechtenstein accidentally rented out the entire country for $70,000 a night",
    "Why a tiny town in Alaska elected a cat as mayor for 20 years and boosted tourism",
    "How Pepsi briefly owned the 6th largest naval fleet in the world in 1989",
    "Why the shortest war in human history lasted only 38 minutes between Britain and Zanzibar",
    "How a man traded one red paperclip all the way up to a real house in 14 trades",
    "Why a Japanese railway company kept a remote train station open just for one high school student",
    "How a Dutch tulip bulb once cost more than a luxury mansion in Amsterdam",
    "Why the US government created a giant underground cheese cave holding 1.4 billion pounds",
    "How a single typo in 1962 destroyed an $18.5 million NASA rocket in 293 seconds",
    "Why Denmark and Canada fought a 50-year friendly border war using bottles of whisky",
    "How one French baker triggered a real international war over unpaid pastries in 1838",
]


def _load_past_topics() -> List[str]:
    if not POSTED_HISTORY_FILE.exists():
        return []
    try:
        items = json.loads(POSTED_HISTORY_FILE.read_text(encoding="utf-8"))
        return [str(x.get("topic_key", "")).lower() for x in items if isinstance(x, dict)]
    except Exception:
        return []


def _load_attempted_topics() -> List[str]:
    if not ATTEMPTED_TOPICS_FILE.exists():
        return []
    try:
        items = json.loads(ATTEMPTED_TOPICS_FILE.read_text(encoding="utf-8"))
        return [str(x.get("topic_key", "")).lower() for x in items if isinstance(x, dict)]
    except Exception:
        return []


def record_attempted_topic(topic_key: str, channel_code: str, best_score: float, title: str = "") -> None:
    """Marca um tema como TENTADO (run terminou sem publicar) para não repetir história amanhã."""
    tkey = str(topic_key or "").strip().lower()
    if not tkey:
        return
    items = []
    if ATTEMPTED_TOPICS_FILE.exists():
        try:
            items = json.loads(ATTEMPTED_TOPICS_FILE.read_text(encoding="utf-8"))
        except Exception:
            items = []
    items.append({
        "attempted_at": datetime.now(timezone.utc).isoformat(),
        "channel": channel_code,
        "topic_key": tkey,
        "title": str(title or ""),
        "best_score": round(float(best_score), 2),
        "status": "blocked",
    })
    ATTEMPTED_TOPICS_FILE.parent.mkdir(parents=True, exist_ok=True)
    ATTEMPTED_TOPICS_FILE.write_text(json.dumps(items[-500:], indent=2, ensure_ascii=False), encoding="utf-8")


# ── v10.4: dedup SEMÂNTICO de histórias ──────────────────────────────────────────────
# topic_key diferente NÃO garante história diferente (ex.: whisky_war_hans_island vs
# whisky_war_canada_denmark = a MESMA guerra do uísque!). Compara títulos por palavras
# significativas: 2+ palavras em comum OU >60% de sobreposição = história repetida.
_STOP_TITLES = {
    "the", "a", "an", "of", "in", "on", "for", "and", "why", "how", "what", "when",
    "over", "to", "from", "with", "by", "at", "is", "was", "that", "this", "it", "its",
    "his", "her", "their", "de", "da", "do", "dos", "das", "uma", "um", "que", "por",
    "para", "com", "como", "onde", "quando", "story", "historia", "história", "years",
}


def _load_past_story_titles() -> List[str]:
    titles: List[str] = []
    for f in (POSTED_HISTORY_FILE, ATTEMPTED_TOPICS_FILE):
        if not f.exists():
            continue
        try:
            items = json.loads(f.read_text(encoding="utf-8"))
            for x in (items if isinstance(items, list) else []):
                if not isinstance(x, dict):
                    continue
                t = str(x.get("title", "")).strip()
                if not t:
                    # attempted antigos não têm título: usa o topic_key como pseudo-título
                    t = str(x.get("topic_key", "")).replace("_", " ").strip()
                if t:
                    titles.append(t)
        except Exception:
            continue
    return titles


def _sig_tokens(text: str) -> set:
    return set(re.findall(r"[a-zà-ú]{3,}", text.lower())) - _STOP_TITLES


def _titles_overlap(a: str, b: str) -> bool:
    ta, tb = _sig_tokens(a), _sig_tokens(b)
    if not ta or not tb:
        return False
    common = ta & tb
    return len(common) >= 2 or (len(common) / min(len(ta), len(tb))) >= 0.6


def _ddg_fact_lookup(query: str) -> str:
    try:
        r = requests.get(
            "https://api.duckduckgo.com/",
            params={"q": query, "format": "json", "no_html": 1, "skip_disambig": 1},
            timeout=12,
        )
        if r.status_code == 200:
            d = r.json()
            parts = [d.get("AbstractText", "")]
            for t in (d.get("RelatedTopics") or [])[:4]:
                if isinstance(t, dict) and t.get("Text"):
                    parts.append(t["Text"])
            return "\n".join(p for p in parts if p)[:1200]
    except Exception:
        pass
    return ""


def pick_verified_3d_topic(channel: Channel3DConfig, llm: LLMClient) -> Dict[str, Any]:
    past = set(_load_past_topics()) | set(_load_attempted_topics())
    past_titles = _load_past_story_titles()
    strat = load_strategy().get("channels", {}).get(channel.code, {})
    winning_angles = strat.get("winning_angles") or ["weird economics & hidden vaults", "bizarre historical deals", "money & surprising records"]

    sys_p = (
        "You are a viral YouTube Shorts researcher specializing in animated 3D cartoon curiosity stories (like Ricks Clips). "
        "Pick ONLY real, verifiable historical/economic/social facts packed with concrete physical objects (banks, vaults, money, buildings, food, crowns, ships, contracts) "
        "and hard numbers (years, dollars, minutes, counts) that can be visualized as 3D props. Return valid JSON only."
    )
    user_p = f"""
Channel language: {channel.language_name}
Top performing angles: {winning_angles}
Already covered topics (NEVER repeat these): {list(past)[-30:]}
Previous story titles (pick a COMPLETELY DIFFERENT story — different event, country, era; NEVER a variation/remake of these):
{past_titles[-25:]}
Example inspiration pool (pick one unused or invent an equally strong real verifiable fact):
{SEED_IDEAS}

Return ONLY this JSON:
{{
  "topic_key": "short_snake_case_id_max_40_chars",
  "title_en": "Short factual English topic summary for research",
  "search_query": "3-6 word factual web search query to verify facts",
  "core_facts": ["fact 1 with exact number", "fact 2 with physical objects", "fact 3 with payoff twist"]
}}
"""
    picked: Dict[str, Any] = {}
    for pick_try in range(2):  # v10.4: se a história escolhida for parecida com uma anterior, sorteia de novo
        picked = llm.chat_json(sys_p, user_p, temperature=0.7)
        new_title = str(picked.get("title_en", ""))
        parecido = next((t for t in past_titles if _titles_overlap(new_title, t)), "")
        if not parecido:
            break
        if pick_try == 0:
            print(f"[topic] História '{new_title}' é parecida com '{parecido}'; sorteando outra...")
            user_p += (
                f"\n\nSTRICT: '{new_title}' is TOO SIMILAR to a previous story ('{parecido}'). "
                "Pick a COMPLETELY different event, country and era."
            )
    tkey = re.sub(r"[^a-z0-9_]+", "_", str(picked.get("topic_key", "curiosity")).lower()).strip("_")
    if tkey in past:
        tkey = f"{tkey}_v2"
    picked["topic_key"] = tkey

    web_ctx = _ddg_fact_lookup(str(picked.get("search_query", picked.get("title_en", ""))))
    picked["web_context"] = web_ctx
    return picked
