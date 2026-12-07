"""Otimizador Semanal de Performance (domingo) — v10.

O que faz por canal:
 1. YouTube Analytics API -> views, retenção média (averageViewPercentage),
    likes, inscritos por vídeo (últimos 14 dias) — precisa do scope yt-analytics.readonly.
 2. Instagram Graph API -> views, alcance, compartilhamentos, likes, comentários
    dos Reels publicados (ids vêm de data/posted_history.json).
 3. TikTok (postagem manual) -> opcional: se você salvar data/tiktok_stats.csv
    (colunas: posted_at,title,views,likes,comments,shares), ele entra no relatório.
 4. Regras determinísticas de veredito (retenção/engajamento) + LLM que interpreta
    e devolve: winning_angles, mudanças recomendadas, duração ideal, estilo de hook.
 5. Escreve data/relatorio_semanal_YYYY-MM-DD.md (legível) e atualiza
    data/strategy_3d.json (que alimenta a escolha de tópicos no topic_engine).

Roda sem credenciais como no-op seguro (relatório diz "sem dados ainda").
"""
import argparse
import csv
import json
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

from config import (
    CHANNELS,
    POSTED_HISTORY_FILE,
    STRATEGY_FILE,
    Channel3DConfig,
)
from src.llm_client import LLMClient
from src.social_publishers import _channel_env

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
TIKTOK_STATS_CSV = DATA_DIR / "tiktok_stats.csv"

# Benchmarks de retenção para Shorts de 40–60s (fontes: guias 2025-2026 citados
# em ALGORITMO_PLATAFORMAS.md; calibrar com os próprios números após ~20 vídeos)
RETENTION_EXCELENTE = 75.0
RETENTION_OK = 60.0
RETENTION_ATENCAO = 50.0


@dataclass
class ChannelPerf:
    code: str
    youtube: List[Dict[str, Any]] = field(default_factory=list)
    instagram: List[Dict[str, Any]] = field(default_factory=list)
    tiktok: List[Dict[str, Any]] = field(default_factory=list)
    verdicts: List[str] = field(default_factory=list)
    data_ok: bool = False


# ─────────────────────────────────────────────────────────────────────────────
# YouTube
# ─────────────────────────────────────────────────────────────────────────────

def fetch_youtube_metrics(channel: Channel3DConfig) -> List[Dict[str, Any]]:
    client_id = os.getenv("YOUTUBE_CLIENT_ID", "").strip()
    client_secret = os.getenv("YOUTUBE_CLIENT_SECRET", "").strip()
    refresh_token = os.getenv(channel.youtube_token_env, "").strip()
    if not (client_id and client_secret and refresh_token):
        print(f"[Weekly:{channel.code}] YouTube OAuth ausente — pulando métricas YT.")
        return []
    try:
        # imports lazy: google libs só são necessárias com credenciais presentes
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from googleapiclient.discovery import build

        creds = Credentials(
            token=None,
            refresh_token=refresh_token,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=client_id,
            client_secret=client_secret,
            scopes=[
                "https://www.googleapis.com/auth/youtube.readonly",
                "https://www.googleapis.com/auth/yt-analytics.readonly",
            ],
        )
        creds.refresh(Request())
        yt = build("youtube", "v3", credentials=creds)
        yta = build("youtubeAnalytics", "v2", credentials=creds)

        end_d = datetime.now(timezone.utc).date()
        start_d = end_d - timedelta(days=14)
        res = yta.reports().query(
            ids="channel==MINE",
            startDate=start_d.isoformat(),
            endDate=end_d.isoformat(),
            metrics="views,averageViewPercentage,likes,comments,shares,subscribersGained",
            dimensions="video",
            sort="-views",
            maxResults=25,
        ).execute()
        rows = res.get("rows") or []
        vid_ids = [r[0] for r in rows]
        titles: Dict[str, str] = {}
        if vid_ids:
            vinfo = yt.videos().list(part="snippet,statistics", id=",".join(vid_ids)).execute()
            for it in vinfo.get("items", []):
                titles[it["id"]] = it["snippet"].get("title", it["id"])
        out = []
        for r in rows:
            # colunas na ordem pedida: video, views, avgViewPct, likes, comments, shares, subs
            out.append({
                "platform": "youtube",
                "video_id": r[0],
                "title": titles.get(r[0], r[0]),
                "views": r[1],
                "retention_pct": round(float(r[2]), 1) if len(r) > 2 else None,
                "likes": r[3] if len(r) > 3 else 0,
                "comments": r[4] if len(r) > 4 else 0,
                "shares": r[5] if len(r) > 5 else 0,
                "subs_gained": r[6] if len(r) > 6 else 0,
            })
        return out
    except Exception as exc:  # noqa: BLE001
        print(f"[Weekly:{channel.code}] YT erro: {exc}")
        return []


# ─────────────────────────────────────────────────────────────────────────────
# Instagram
# ─────────────────────────────────────────────────────────────────────────────

def fetch_instagram_metrics(channel: Channel3DConfig) -> List[Dict[str, Any]]:
    token = _channel_env(channel.code, "IG_ACCESS_TOKEN")
    ig_user = _channel_env(channel.code, "IG_USER_ID")
    if not (token and ig_user):
        print(f"[Weekly:{channel.code}] Instagram credenciais ausentes — pulando métricas IG.")
        return []
    cutoff = datetime.now(timezone.utc) - timedelta(days=14)
    # pega os ids dos Reels publicados nos últimos 14 dias pelo histórico
    posts = []
    if POSTED_HISTORY_FILE.exists():
        try:
            rows = json.loads(POSTED_HISTORY_FILE.read_text(encoding="utf-8"))
            posts = [
                r for r in rows
                if r.get("channel") == channel.code
                and r.get("instagram_post_id")
                and str(r.get("published_at", ""))[:10] >= cutoff.date().isoformat()
            ]
        except Exception:
            pass
    out: List[Dict[str, Any]] = []
    for p in posts[-20:]:
        mid = p["instagram_post_id"]
        try:
            m = requests.get(
                f"https://graph.facebook.com/v21.0/{mid}",
                params={"fields": "permalink,like_count,comments_count", "access_token": token},
                timeout=30,
            ).json()
            ins = requests.get(
                f"https://graph.facebook.com/v21.0/{mid}/insights",
                params={"metric": "views,reach,shares,saved,total_interactions", "access_token": token},
                timeout=30,
            ).json()
            metrics = {d["name"]: d["values"][0]["value"] for d in (ins.get("data") or []) if d.get("values")}
            out.append({
                "platform": "instagram",
                "post_id": mid,
                "title": p.get("title", "")[:60],
                "views": metrics.get("views", 0),
                "reach": metrics.get("reach", 0),
                "shares": metrics.get("shares", 0),
                "saves": metrics.get("saved", 0),
                "likes": m.get("like_count", 0),
                "comments": m.get("comments_count", 0),
                "url": m.get("permalink", ""),
            })
        except Exception as exc:  # noqa: BLE001
            print(f"[Weekly:{channel.code}] IG erro no post {mid}: {exc}")
    return out


# ─────────────────────────────────────────────────────────────────────────────
# TikTok (manual): CSV opcional que você pode exportar do TikTok Studio
# ─────────────────────────────────────────────────────────────────────────────

def fetch_tiktok_manual() -> List[Dict[str, Any]]:
    if not TIKTOK_STATS_CSV.exists():
        return []
    out: List[Dict[str, Any]] = []
    try:
        with TIKTOK_STATS_CSV.open(newline="", encoding="utf-8-sig") as f:
            for row in csv.DictReader(f):
                try:
                    out.append({
                        "platform": "tiktok",
                        "posted_at": row.get("posted_at", ""),
                        "title": (row.get("title") or "")[:60],
                        "views": int(float(row.get("views", 0) or 0)),
                        "likes": int(float(row.get("likes", 0) or 0)),
                        "comments": int(float(row.get("comments", 0) or 0)),
                        "shares": int(float(row.get("shares", 0) or 0)),
                    })
                except (ValueError, TypeError):
                    continue
    except Exception as exc:  # noqa: BLE001
        print(f"[Weekly] tiktok_stats.csv ilegível: {exc}")
    return out


# ─────────────────────────────────────────────────────────────────────────────
# Veredito determinístico + análise LLM
# ─────────────────────────────────────────────────────────────────────────────

def rule_verdicts(perf: ChannelPerf) -> List[str]:
    v: List[str] = []
    yt = [m for m in perf.youtube if m.get("retention_pct") is not None]
    if yt:
        rets = [m["retention_pct"] for m in yt]
        avg_ret = sum(rets) / len(rets)
        if avg_ret >= RETENTION_EXCELENTE:
            v.append(f"YT retenção média {avg_ret:.0f}% = EXCELENTE (>={RETENTION_EXCELENTE:.0f}%): abordagem validada, manter e escalar.")
        elif avg_ret >= RETENTION_OK:
            v.append(f"YT retenção média {avg_ret:.0f}% = OK ({RETENTION_OK:.0f}-{RETENTION_EXCELENTE:.0f}%): valida o formato; reforçar hook para passar de {RETENTION_EXCELENTE:.0f}%.")
        elif avg_ret >= RETENTION_ATENCAO:
            v.append(f"YT retenção média {avg_ret:.0f}% = ATENÇÃO: hooks primeiros 3s precisam ficar mais agressivos; variar estilo de abertura.")
        else:
            v.append(f"YT retenção média {avg_ret:.0f}% = CRÍTICO (<{RETENTION_ATENCAO:.0f}%): revisar roteiro (2ª pessoa, payoff mais cedo) antes de aumentar cadência.")
    best = max(perf.youtube, key=lambda m: m.get("views", 0)) if perf.youtube else None
    if best and best.get("views", 0) > 0:
        v.append(f"YT melhor vídeo: '{best['title'][:50]}' ({best['views']} views, retenção {best.get('retention_pct')}%) — gire novos tópicos nesse ângulo.")
    ig = perf.instagram
    if ig:
        sh = sum(m.get("shares", 0) for m in ig)
        vw = sum(m.get("views", 0) for m in ig)
        if vw:
            rate = sh / vw
            if rate >= 0.01:
                v.append(f"IG sends/views {rate:.1%} = forte (sinal nº1 do algoritmo IG) — conteúdo está 'compartilhável'.")
            else:
                v.append(f"IG sends/views {rate:.1%} = baixo — IG recompensa conteúdo que gera DM; considerar finais mais memoráveis.")
    if not (perf.youtube or perf.instagram or perf.tiktok):
        v.append("Sem dados neste período (canal novo ou credenciais ausentes) — nada a concluir ainda.")
    return v


def llm_analysis(perf: ChannelPerf, llm: LLMClient) -> Dict[str, Any]:
    payload = {
        "youtube": perf.youtube[:15],
        "instagram": perf.instagram[:15],
        "tiktok": perf.tiktok[:15],
        "rule_verdicts": perf.verdicts,
    }
    prompt = (
        f"You are a growth analyst for a faceless 3D cartoon Shorts channel (channel '{perf.code}'). "
        f"Metrics from the last 14 days: {json.dumps(payload, ensure_ascii=False)[:12000]}\n"
        "Return STRICT JSON with these keys:\n"
        '{"verdict": "APROVADO|AJUSTAR|CUIDADO", '
        '"what_works": ["2-4 concrete patterns that worked"], '
        '"what_change": ["1-4 concrete actionable changes for next week"], '
        '"winning_angles": ["3 story angles to reuse next week"], '
        '"recommended_duration_sec": "40-58 range suggestion", '
        '"hook_style": "suggested opening style"}'
    )
    try:
        out = llm.chat_json(
            "You are a data-driven YouTube/TikTok/Instagram Shorts strategist.",
            prompt, temperature=0.3,
        )
        return out if isinstance(out, dict) else {}
    except Exception as exc:  # noqa: BLE001
        print(f"[Weekly:{perf.code}] LLM erro: {exc}")
        return {}


# ─────────────────────────────────────────────────────────────────────────────
# Relatório
# ─────────────────────────────────────────────────────────────────────────────

def _fmt_table(rows: List[Dict[str, Any]], cols: List[tuple]) -> str:
    if not rows:
        return "_(sem dados)_\n"
    head = "| " + " | ".join(h for h, _ in cols) + " |"
    sep = "|" + "|".join("---" for _ in cols) + "|"
    lines = [head, sep]
    for r in rows[:12]:
        lines.append("| " + " | ".join(str(r.get(k, "-"))[:52] for _, k in cols) + " |")
    return "\n".join(lines) + "\n"


def build_report(perfs: List[ChannelPerf], analyses: Dict[str, Dict[str, Any]]) -> str:
    today = datetime.now(timezone.utc).date().isoformat()
    md = [f"# 📈 Relatório Semanal de Performance — {today}", ""]
    for perf in perfs:
        an = analyses.get(perf.code, {})
        md += [f"## Canal `{perf.code}`", ""]
        md += ["### YouTube (14 dias)", _fmt_table(perf.youtube, [("Título", "title"), ("Views", "views"), ("Retenção%", "retention_pct"), ("Likes", "likes"), ("Coment.", "comments"), ("Shares", "shares"), ("+Subs", "subs_gained")])]
        md += ["### Instagram (14 dias)", _fmt_table(perf.instagram, [("Título", "title"), ("Views", "views"), ("Alcance", "reach"), ("Shares", "shares"), ("Saves", "saves"), ("Likes", "likes")])]
        if perf.tiktok:
            md += ["### TikTok (CSV manual)", _fmt_table(perf.tiktok, [("Data", "posted_at"), ("Título", "title"), ("Views", "views"), ("Likes", "likes"), ("Shares", "shares")])]
        md += ["### Veredito das regras", *[f"- {v}" for v in perf.verdicts], ""]
        if an:
            md += [
                f"### Análise estratégica — veredito: **{an.get('verdict', '?')}**",
                f"**O que funciona:** {'; '.join(an.get('what_works', []) or [])}",
                f"**O que mudar:** {'; '.join(an.get('what_change', []) or [])}",
                f"**Ângulos vencedores p/ próxima semana:** {' · '.join(an.get('winning_angles', []) or [])}",
                f"**Duração sugerida:** {an.get('recommended_duration_sec', '-')}s · **Hook:** {an.get('hook_style', '-')}",
                "",
            ]
        md += ["---", ""]
    md += [
        "_Como usar: este relatório alimenta automaticamente a escolha de tópicos "
        "(`winning_angles` → topic_engine). Para TikTok, salve `data/tiktok_stats.csv` "
        "(posted_at,title,views,likes,comments,shares) exportado do TikTok Studio._",
    ]
    return "\n".join(md)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--channel", default="all")
    args = parser.parse_args()

    llm: Optional[LLMClient] = None  # lazy: só instancia quando há dados reais
    targets = list(CHANNELS.keys()) if args.channel == "all" else [args.channel]
    perfs: List[ChannelPerf] = []
    analyses: Dict[str, Dict[str, Any]] = {}
    strat = load_strategy_safe()
    strat["updated_at"] = datetime.now(timezone.utc).isoformat()
    strat.setdefault("channels", {})

    for code in targets:
        ch = CHANNELS[code]
        perf = ChannelPerf(code=code)
        perf.youtube = fetch_youtube_metrics(ch)
        perf.instagram = fetch_instagram_metrics(ch)
        perf.tiktok = [t for t in fetch_tiktok_manual() if t.get("title")]
        perf.data_ok = bool(perf.youtube or perf.instagram)
        if perf.data_ok:
            llm = llm or LLMClient()
            perf.verdicts = rule_verdicts(perf)
            an = llm_analysis(perf, llm)
        else:
            perf.verdicts = rule_verdicts(perf)
            an = {}
        analyses[code] = an
        if an:
            strat["channels"][code] = {
                "winning_angles": an.get("winning_angles", []),
                "verdict": an.get("verdict", ""),
                "what_works": an.get("what_works", []),
                "what_change": an.get("what_change", []),
                "recommended_duration_sec": an.get("recommended_duration_sec", ""),
                "hook_style": an.get("hook_style", ""),
                "updated_at": strat["updated_at"],
            }
        perfs.append(perf)

    STRATEGY_FILE.parent.mkdir(parents=True, exist_ok=True)
    STRATEGY_FILE.write_text(json.dumps(strat, indent=2, ensure_ascii=False), encoding="utf-8")

    report = build_report(perfs, analyses)
    rpath = DATA_DIR / f"relatorio_semanal_{datetime.now(timezone.utc).date().isoformat()}.md"
    rpath.write_text(report, encoding="utf-8")
    (DATA_DIR / "relatorio_semanal.md").write_text(report, encoding="utf-8")  # cópia estável p/ ler fácil
    print(f"[Weekly] Relatório: {rpath}")
    print("[Weekly] Estratégia atualizada (winning_angles -> topic_engine).")


def load_strategy_safe() -> Dict[str, Any]:
    if STRATEGY_FILE.exists():
        try:
            d = json.loads(STRATEGY_FILE.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return {"updated_at": "initial", "channels": {}}


if __name__ == "__main__":
    main()
