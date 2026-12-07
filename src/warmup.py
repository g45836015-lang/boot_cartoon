"""Ramp-up de publicação (v10) — evita padrão de spam no canal novo.

Cadência progressiva baseada no tamanho do histórico do canal
(mesma curva usada pelo dono em canais dark anteriores):
    posts 0-5   -> 1 vídeo a cada 48h      (aquecimento)
    posts 6-15  -> 1 vídeo/dia
    posts 16-35 -> 2 vídeos/dia
    posts 36+   -> 3 vídeos/dia (teto)
A pesquisa de algoritmos (ver ALGORITMO_PLATAFORMAS.md) mostra que o sinal
de spam é VOLUME ALTO + SIMILARIDADE no início; ramp-up lento e conteúdo
variado evitam o flag. `--force` sobrescreve tudo (uso manual consciente).
"""
import json
from datetime import date, datetime, timezone
from typing import Tuple

from config import POSTED_HISTORY_FILE


def _channel_stage(total_posts: int) -> Tuple[int, str]:
    """(limite de vídeos por dia, nome do estágio)."""
    if total_posts <= 5:
        return 1, "aquecimento (1 vídeo a cada 48h)"
    if total_posts <= 15:
        return 1, "crescimento (1 vídeo/dia)"
    if total_posts <= 35:
        return 2, "expansão (2 vídeos/dia)"
    return 3, "steady (3 vídeos/dia — teto)"


def should_post_today(channel_code: str, force: bool = False) -> Tuple[bool, str]:
    if force:
        return True, f"[{channel_code}] --force ativo."
    if not POSTED_HISTORY_FILE.exists():
        return True, f"[{channel_code}] Primeiro post liberado (estágio de aquecimento)."
    try:
        rows = json.loads(POSTED_HISTORY_FILE.read_text(encoding="utf-8"))
    except Exception:
        return True, f"[{channel_code}] Histórico ilegível; liberado com cautela."

    mine = [r for r in rows if r.get("channel") == channel_code]
    total = len(mine)
    daily_cap, stage = _channel_stage(total)

    today = date.today()
    today_str = today.isoformat()
    today_posts = [r for r in mine if str(r.get("published_at", ""))[:10] == today_str]

    # Estágio 1: 1 vídeo a cada 48h, medido pela data do último post
    if total <= 5:
        if today_posts:
            return False, f"[{channel_code}] {stage}: já postou hoje ({total} posts no histórico)."
        last_dates = []
        for r in mine:
            try:
                last_dates.append(date.fromisoformat(str(r.get("published_at", ""))[:10]))
            except ValueError:
                continue
        if last_dates:
            hours_since = (datetime.now(timezone.utc) - datetime.fromisoformat(
                max(str(r.get("published_at", "")) for r in mine).replace("Z", "+00:00")
            )).total_seconds() / 3600.0
            if hours_since < 47.0:
                return False, f"[{channel_code}] {stage}: último post há {hours_since:.0f}h — aguarde 48h."
        return True, f"[{channel_code}] {stage}: liberado ({total} posts no histórico)."

    if len(today_posts) >= daily_cap:
        return False, f"[{channel_code}] {stage}: limite diário de {daily_cap} atingido hoje."
    return True, f"[{channel_code}] {stage}: liberado ({len(today_posts)}/{daily_cap} posts hoje, {total} no histórico)."
