import base64
import json
import os
import re
import subprocess
import tempfile
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.llm_client import gemini_text_from_response
from src.monetary_context import MAGNITUDE_TOKENS, spoken_window_occurrence

import requests
from PIL import Image, ImageChops, ImageStat

from config import LEADERBOARD_FILE, MIN_PUBLISH_QUALITY_SCORE


@dataclass
class Quality3DReport:
    video_path: str
    title: str
    channel_code: str
    total_score: float
    approved_to_publish: bool
    threshold: float
    pillar_scores: Dict[str, float]
    fatal_issues: List[str] = field(default_factory=list)
    deductions: List[str] = field(default_factory=list)
    bad_shot_ids: List[int] = field(default_factory=list)
    metrics: Dict[str, Any] = field(default_factory=dict)
    evaluated_at: str = ""


def _ffprobe(video_path: Path) -> Dict[str, Any]:
    out = subprocess.check_output(
        ["ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", str(video_path)],
        text=True, timeout=15,
    )
    return json.loads(out)


def _extract_frame(video_path: Path, ts: float, out_jpg: Path) -> Optional[Path]:
    subprocess.run(
        ["ffmpeg", "-y", "-ss", f"{max(0.0, ts):.3f}", "-i", str(video_path), "-frames:v", "1", "-q:v", "3", str(out_jpg)],
        capture_output=True,
    )
    return out_jpg if out_jpg.exists() and out_jpg.stat().st_size > 0 else None


def build_3d_contact_sheet(video_path: Path, duration: float, out_jpg: Path, cols: int = 4, rows: int = 5) -> Path:
    total = cols * rows
    fps_val = max(0.05, (total - 0.85) / max(1.0, duration))
    vf = (
        f"fps={fps_val:.4f},scale=360:640,"
        "drawtext=text='%{pts\\:hms}':x=8:y=8:fontsize=18:fontcolor=white:box=1:boxcolor=black@0.7,"
        f"tile={cols}x{rows}"
    )
    subprocess.run(
        ["ffmpeg", "-y", "-i", str(video_path), "-vf", vf, "-frames:v", "1", "-update", "1", "-q:v", "2", str(out_jpg)],
        check=True, capture_output=True,
    )
    return out_jpg


def _acoustics(video_path: Path, out_mp3: Path) -> Dict[str, Any]:
    subprocess.run(["ffmpeg", "-y", "-i", str(video_path), "-vn", "-b:a", "96k", str(out_mp3)], check=True, capture_output=True)
    vol = subprocess.run(["ffmpeg", "-i", str(out_mp3), "-af", "volumedetect", "-f", "null", "-"], capture_output=True, text=True)
    sil = subprocess.run(["ffmpeg", "-i", str(out_mp3), "-af", "silencedetect=noise=-40dB:d=0.45", "-f", "null", "-"], capture_output=True, text=True)
    mean_db, max_db = -18.0, -1.0
    m1 = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", vol.stderr)
    m2 = re.search(r"max_volume:\s*([-\d.]+)\s*dB", vol.stderr)
    if m1:
        mean_db = float(m1.group(1))
    if m2:
        max_db = float(m2.group(1))
    silences = [float(x) for x in re.findall(r"silence_duration:\s*([\d.]+)", sil.stderr)]
    return {
        "mean_volume_db": round(mean_db, 2),
        "max_volume_db": round(max_db, 2),
        "max_silence_sec": round(max(silences) if silences else 0.0, 3),
        "dead_silence_count": sum(1 for s in silences if s > 0.65),
    }


GEMINI_MODELS = ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite", "gemini-3.8-flash", "gemini-flash-latest")
AUDIT_TIMEOUT = 90  # v10.10: 120s x 4 modelos x 3 tentativas devorava o orçamento de 90 min do job


def _post_audit_with_retries(prompt: str, payload_builder) -> Dict[str, Any]:
    """POST do audit com retry/backoff: 2 tentativas por modelo Gemini, depois Groq Vision.
    Lança a última exceção somente depois de esgotar tudo (o caller decide)."""
    import time as _t
    last_err: Any = None
    key = os.getenv("GEMINI_API_KEY", "").strip()
    if key:
        for model in GEMINI_MODELS:
            for attempt in range(2):
                try:
                    r = requests.post(
                        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}",
                        json=payload_builder(), timeout=AUDIT_TIMEOUT,
                    )
                    if r.status_code == 200:
                        # v10.13: extração robusta (parts de pensamento/vazias não derrubam o audit)
                        return json.loads(gemini_text_from_response(r.json()))
                    last_err = RuntimeError(f"Gemini {model}: HTTP {r.status_code} {r.text[:120]}")
                    # 4xx de conteúdo (400/403) não melhora com retry -> próximo modelo
                    if r.status_code in (400, 401, 403):
                        break
                    _t.sleep(5 * (attempt + 1))  # 429/5xx: backoff e tenta de novo
                except (requests.Timeout, requests.ConnectionError) as exc:
                    last_err = exc
                    _t.sleep(5 * (attempt + 1))
    # Fallback Groq Vision (llama-4-scout) com retry
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if groq_key:
        for attempt in range(2):
            try:
                img_b64 = _payload_builder_image_b64()
                rg = requests.post(
                    "https://api.groq.com/openai/v1/chat/completions",
                    headers={"Authorization": f"Bearer {groq_key}"},
                    json={
                        # v10.7: llama-4-scout foi DESLIGADO pela Groq (17/07/2026);
                        # qwen3.8-27b é o multimodal de produção atual
                        "model": "qwen/qwen3.8-27b",
                        "messages": [{"role": "user", "content": [
                            {"type": "text", "text": prompt},
                            {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_b64}"}},
                        ]}],
                        "response_format": {"type": "json_object"},
                        "temperature": 0.0,
                    },
                    timeout=AUDIT_TIMEOUT,
                )
                if rg.status_code == 200:
                    return json.loads(rg.json()["choices"][0]["message"]["content"])
                last_err = RuntimeError(f"Groq Vision: HTTP {rg.status_code} {rg.text[:120]}")
                _t.sleep(8)
            except (requests.Timeout, requests.ConnectionError) as exc:
                last_err = exc
                _t.sleep(8)
        # v10.7 último recurso: auditoria SÓ-TEXTO (sem imagem) — melhor degradar
        # a nota do que perder o vídeo renderizado
        try:
            rg = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {groq_key}"},
                json={
                    "model": "openai/gpt-oss-120b",
                    "messages": [{"role": "user", "content": prompt + (
                        "\n\nATENÇÃO: a imagem do contact sheet NÃO está disponível nesta tentativa. "
                        "Audite apenas o que for avaliável pela timeline de shots do prompt "
                        "(sincronia texto-cena, consistência de cenários, ritmo). Para o que exigir a "
                        "imagem, inclua em \"issues\" itens com o prefixo 'image_unavailable:'."
                    )}],
                    "response_format": {"type": "json_object"},
                    "temperature": 0.0,
                },
                timeout=AUDIT_TIMEOUT,
            )
            if rg.status_code == 200:
                return json.loads(rg.json()["choices"][0]["message"]["content"])
            last_err = RuntimeError(f"Groq text-only: HTTP {rg.status_code} {rg.text[:120]}")
        except (requests.Timeout, requests.ConnectionError) as exc:
            last_err = exc
    raise last_err or RuntimeError("Audit sem provedor configurado (GEMINI_API_KEY/GROQ_API_KEY ausentes).")


_AUDIT_IMAGE_B64 = ""  # cache do contact sheet para o fallback Groq


def _payload_builder_image_b64() -> str:
    return _AUDIT_IMAGE_B64


def _gemini_audit_3d(
    contact_sheet: Path,
    audio_mp3: Path,
    title: str,
    shots_summary: List[Dict[str, Any]],
    language: str,
) -> Dict[str, Any]:
    global _AUDIT_IMAGE_B64
    key = os.getenv("GEMINI_API_KEY", "").strip()
    groq_key = os.getenv("GROQ_API_KEY", "").strip()
    if not (key or groq_key):
        raise RuntimeError("GEMINI_API_KEY ausente para Quality Gate 3D.")

    img_b64 = base64.b64encode(contact_sheet.read_bytes()).decode("ascii")
    _AUDIT_IMAGE_B64 = img_b64
    aud_b64 = base64.b64encode(audio_mp3.read_bytes()).decode("ascii")

    prompt = f"""You are an automated Quality Gate Auditor for a 3D Cartoon Curiosity Short (Three.js + Remotion, Ricks Clips style).
Title: "{title}" | Language: {language}
Shots timeline: {json.dumps(shots_summary, ensure_ascii=False)[:15000]}

Inspect the 20-frame contact sheet (keyframes sampled evenly across the video) AND listen to the actual MP3 narration + SFX.
Evaluate against these strict rules:
STRICT story_props enforcement (pillar 5) — WYHIWYS AUDIT: if the narration of a shot mentions a concrete object (ships, cannons, crowds, buildings, food, money) that is ABSENT from that shot's props, or mentions several people (crowd/soldiers/crew/a number like "500 people") while the shot has fewer than 2 characters, you MUST deduct story_props HEAVILY and record it in BOTH `issues` and `deductions` as "falta_visual:shot{{ID}}:{{spoken object}}". Also deduct heavily when one environment covers more than ~35% of the shots (record as "cenario_repetitivo:{{env}}({{n}}/{{total}})").
1. Stylized 3D characters (rounded sphere heads, expressive faces) + non-empty warm/lit environments (never blank gray void).
2. Unobstructed camera framing: characters/props never clip weirdly, camera is never blocked behind a wall or stuck on the back of a head.
3. Safe zones: kinetic captions sit comfortably above the bottom 27% UI zone and remain crisp & readable.
4. Natural narration flow + clean SFX without jarring dead air or robotic cadence.
5. Strong opening hook, clear 3D visual storytelling & readable floating 3D info signs/calendar popups above the character's head (these floating HUD signs are an intentional Ricks Clips style convention).
6. Strict Literal Narration-to-Visual Sync & Scene Variety: compare `spoken` vs `env`, `props`, `held`, and `info` for EVERY shot.
   - Deduct heavily (<= 7.5 on `story_hook_and_props_score`) if ANY shot has a historical anachronism (e.g., modern `office_desk`/computer in a pre-1950 story), misses a concrete spoken object (says mansion/flower/bulb/rocket/cake/butter/cheese/chart/stacks/mine/vault_door with no matching prop/env), uses unrelated filler props (`wooden_crate`, `explosion_smoke` when no explosion/crate is mentioned), or repeats the same `env` for >3 consecutive shots / >55% of the video.
   - Specifically verify rich literal staging: mines/limestone/caves use `underground_mine`; officials/government use `government_hall`; entering/opening a vault uses `vault_door`; rising profit graphs use `chart_up`; tall piles/stacks use `crate_stack`/`cheese_pile`; butter uses `butter_block`.
   - Score 9.5-10.0 on `story_hook_and_props_score` (and 9.5+ on `visual_3d_quality` / `camera_framing_unobstructed` / `audio_narration_sfx_score`) when every beat matches its spoken setting and objects cleanly, with expressive rounded-head toon characters, varied environments, clear framing, clean TTS + SFX, and zero defects.
   - Note: if a short shot happens between two contact-sheet timestamps, do not penalize it just for falling between sampled frames unless a sampled frame in that shot clearly omits a listed prop. Fast cut transitions between relevant story locations (e.g., island -> signing counter) are expected in Ricks Clips style.

Return STRICT JSON ONLY:
{{
  "visual_3d_quality": number 0.0-10.0,
  "camera_framing_unobstructed": number 0.0-10.0,
  "no_clipping_or_broken_mesh": true or false,
  "safe_zone_captions_score": number 0.0-10.0,
  "audio_narration_sfx_score": number 0.0-10.0,
  "story_hook_and_props_score": number 0.0-10.0,
  "bad_shot_ids": [list of integer shot ids with obstructed camera or framing issues, empty if all good],
  "issues": ["specific actionable defect if any, empty list if spotless"]
}}"""

    payload = {
        "contents": [{
            "parts": [
                {"text": prompt},
                {"inline_data": {"mime_type": "image/jpeg", "data": img_b64}},
                {"inline_data": {"mime_type": "audio/mpeg", "data": aud_b64}},
            ]
        }],
        "generationConfig": {"temperature": 0.0, "response_mime_type": "application/json"},
    }
    # Retry/backoff em todos os modelos Gemini + fallback Groq Vision (a fábrica
    # não deve morrer por timeout transiente DEPOIS de renderizar!)
    return _post_audit_with_retries(prompt, lambda: payload)


def evaluate_3d_short(
    video_path: Path,
    scene_plan: Dict[str, Any],
    channel_code: str,
    threshold: float = MIN_PUBLISH_QUALITY_SCORE,
) -> Quality3DReport:
    video_path = Path(video_path)
    fatal_issues: List[str] = []
    deductions: List[str] = []

    if not video_path.exists():
        return Quality3DReport(
            video_path=str(video_path),
            title=scene_plan.get("title", ""),
            channel_code=channel_code,
            total_score=0.0,
            approved_to_publish=False,
            threshold=threshold,
            pillar_scores={"technical": 0.0, "visual_3d": 0.0, "safe_zones": 0.0, "audio": 0.0, "story_props": 0.0},
            fatal_issues=["video_nao_encontrado"],
            evaluated_at=datetime.now(timezone.utc).isoformat(),
        )

    probe = _ffprobe(video_path)
    vs = next((s for s in probe.get("streams", []) if s.get("codec_type") == "video"), {})
    as_ = next((s for s in probe.get("streams", []) if s.get("codec_type") == "audio"), {})
    dur = float(probe.get("format", {}).get("duration") or vs.get("duration") or 0.0)
    w, h = int(vs.get("width") or 0), int(vs.get("height") or 0)
    fps_p = str(vs.get("r_frame_rate") or "30/1").split("/")
    fps = float(fps_p[0]) / max(1.0, float(fps_p[1])) if len(fps_p) == 2 else 30.0

    # Pilar 1: Técnico (0..25)
    p1 = 25.0
    if w != 1080 or h != 1920:
        p1 -= 10.0
        fatal_issues.append(f"resolucao_invalida:{w}x{h}")
    if fps < 28.0:
        p1 -= 5.0
        deductions.append(f"fps_baixo:{fps:.1f}")
    if not as_:
        p1 = 0.0
        fatal_issues.append("sem_audio")
    if dur < 15.0 or dur > 62.0:
        p1 -= 4.0
        deductions.append(f"duracao:{dur:.1f}s")

    with tempfile.TemporaryDirectory() as tmpd:
        tmp = Path(tmpd)
        pts = [0.25] + [dur * (i / 8.0) for i in range(1, 8)] + [max(0.3, dur - 0.35)]
        prev_g = None
        min_luma = 255.0
        deltas = []
        for idx, ts in enumerate(pts):
            fp = _extract_frame(video_path, ts, tmp / f"f{idx}.jpg")
            if fp:
                with Image.open(fp) as im:
                    gr = im.convert("L")
                    min_luma = min(min_luma, float(ImageStat.Stat(gr).mean[0]))
                    if prev_g is not None:
                        deltas.append(float(ImageStat.Stat(ImageChops.difference(prev_g, gr)).mean[0]))
                    prev_g = gr.copy()
        if min_luma < 18.0:
            p1 = 0.0
            fatal_issues.append(f"frame_preto:min_luma={min_luma:.1f}")
        if deltas and max(deltas) < 1.2:
            p1 = 0.0
            fatal_issues.append("cena_congelada")
        p1 = max(0.0, round(p1, 2))

        cs = build_3d_contact_sheet(video_path, dur, tmp / "cs.jpg")
        aud = tmp / "aud.mp3"
        ac = _acoustics(video_path, aud)

        shots_summary = [
            {
                "id": s["id"],
                "t": f"{s['startSec']:.1f}-{s['endSec']:.1f}s",
                "spoken": s.get("narrationText", ""),
                "env": s["environment"],
                "props": [p.get("type") for p in (s.get("props") or [])],
                "held": [c.get("heldProp") for c in (s.get("characters") or []) if c.get("heldProp")],
                "info": [ip["title"] for ip in (s.get("infoProps") or [])],
            }
            for s in scene_plan.get("shots", [])
        ]
        audit = _gemini_audit_3d(cs, aud, scene_plan.get("title", ""), shots_summary, scene_plan.get("language", "en"))

    # Pilar 2: Visual 3D & Enquadramento (0..25)
    v3d = float(audit.get("visual_3d_quality", 8.0))
    cam_s = float(audit.get("camera_framing_unobstructed", 8.0))
    mesh_ok = bool(audit.get("no_clipping_or_broken_mesh", True))
    p2 = (v3d * 1.25) + (cam_s * 1.25)
    if not mesh_ok:
        p2 = min(p2, 12.0)
        fatal_issues.append("colisao_ou_malha_quebrada")
    p2 = max(0.0, min(25.0, round(p2, 2)))

    # Pilar 3: Safe Zones & Legendas (0..15)
    sz = float(audit.get("safe_zone_captions_score", 8.5))
    p3 = max(0.0, min(15.0, round((sz / 10.0) * 15.0, 2)))

    # Pilar 4: Áudio & Ritmo (0..15)
    aud_s = float(audit.get("audio_narration_sfx_score", 8.5))
    p4 = (aud_s / 10.0) * 15.0
    if ac["dead_silence_count"] > 0:
        p4 -= min(5.0, ac["dead_silence_count"] * 2.5)
        deductions.append(f"silencio_morto:{ac['max_silence_sec']}s")
    if ac["max_volume_db"] > 0.0:
        p4 -= 2.0
        deductions.append("clipping_audio")
    p4 = max(0.0, min(15.0, round(p4, 2)))

    # Pilar 5: Story, Hook & InfoProps 3D (0..20)
    st_s = float(audit.get("story_hook_and_props_score", 8.5))
    p5 = max(0.0, min(20.0, round((st_s / 10.0) * 20.0, 2)))

    # Verificações determinísticas de variedade de cenário & placas duplicadas (v6 Scene-First)
    shots_list = scene_plan.get("shots", []) or []
    if len(shots_list) >= 6:
        from collections import Counter
        env_counts = Counter(s.get("environment") for s in shots_list)
        top_env, top_cnt = env_counts.most_common(1)[0]
        if top_cnt / len(shots_list) > 0.55:
            p5 = max(0.0, round(p5 - 2.5, 2))
            deductions.append(f"cenario_repetitivo:{top_env}({top_cnt}/{len(shots_list)})")
        consec = 1
        max_consec = 1
        for i in range(1, len(shots_list)):
            if shots_list[i].get("environment") == shots_list[i - 1].get("environment"):
                consec += 1
                max_consec = max(max_consec, consec)
            else:
                consec = 1
        if max_consec > 3:
            p5 = max(0.0, round(p5 - 2.0, 2))
            deductions.append(f"sequencia_longa_mesmo_cenario:{max_consec}")
        for i in range(1, len(shots_list)):
            t_prev = [str(ip.get("title", "")).strip().lower() for ip in (shots_list[i - 1].get("infoProps") or [])]
            t_cur = [str(ip.get("title", "")).strip().lower() for ip in (shots_list[i].get("infoProps") or [])]
            if t_prev and t_cur and set(t_prev) == set(t_cur):
                p5 = max(0.0, round(p5 - 1.5, 2))
                deductions.append(f"placa_duplicada_consecutiva:{t_cur[0]}")
                break

    # v10: checagem determinística WYHIWYS (narração x visual) — lição do v9 (gaps passaram com 95.37)
    wyhiwys = check_wyhiwys_gaps(scene_plan)
    if wyhiwys:
        p5 = max(0.0, round(p5 - min(4.5, 1.5 * len(wyhiwys)), 2))
        for g in wyhiwys[:8]:
            deductions.append(f"gap_visual:shot{g['shot_id']}:'{g['word']}'({g['timeSec']:.1f}s)")
    if shots_list and not _has_final_cta(shots_list[-1]):
        p5 = max(0.0, round(p5 - 1.0, 2))
        deductions.append("sem_cta_final")

    for iss in (audit.get("issues") or []):
        s = str(iss).strip()
        if s and s not in deductions:
            deductions.append(s)

    bad_shots = [int(x) for x in (audit.get("bad_shot_ids") or []) if str(x).isdigit()]
    total = round(p1 + p2 + p3 + p4 + p5, 2)
    approved = (total > threshold) and (len(fatal_issues) == 0)

    return Quality3DReport(
        video_path=str(video_path),
        title=scene_plan.get("title", ""),
        channel_code=channel_code,
        total_score=total,
        approved_to_publish=approved,
        threshold=threshold,
        pillar_scores={"technical": p1, "visual_3d": p2, "safe_zones": p3, "audio": p4, "story_props": p5},
        fatal_issues=fatal_issues,
        deductions=deductions,
        bad_shot_ids=bad_shots,
        metrics={"duration_sec": round(dur, 2), "resolution": f"{w}x{h}", "fps": round(fps, 1), "min_luma": round(min_luma, 1), "wyhiwys_gaps": wyhiwys, "has_final_cta": bool(shots_list and _has_final_cta(shots_list[-1])), **ac, "gemini_raw": audit},
        evaluated_at=datetime.now(timezone.utc).isoformat(),
    )


# ── v10: verificação determinística WYHIWYS (What You Hear Is What You See) ────────────────
# Lição do v9: o gate deixou passar (95.37) narração citando "placas/vinho/castelo/príncipe"
# sem visual correspondente. Esta checagem é 100% local (sem LLM) e roda antes do publish.
_WYHIWYS_HINTS: Dict[str, Any] = {
    # token normalizado -> (props que satisfazem, envs que satisfazem, exige infoProp)
    "cheese": (("cheese_wheel", "cheese_pile"), (), False),
    "queijo": (("cheese_wheel", "cheese_pile"), (), False),
    "butter": (("butter_block",), (), False),
    "manteiga": (("butter_block",), (), False),
    "graph": (("chart_up", "chart_down"), (), False),
    "chart": (("chart_up", "chart_down"), (), False),
    "grafico": (("chart_up", "chart_down"), (), False),
    "money": (("cash_bundle", "coin_stack", "gold_bar"), (), False),
    "dinheiro": (("cash_bundle", "coin_stack", "gold_bar"), (), False),
    "dolar": (("cash_bundle", "coin_stack", "gold_bar"), (), False),
    "dollar": (("cash_bundle", "coin_stack", "gold_bar"), (), False),
    # v10.24 (Fase 2): "milhoes"/"millions" REMOVIDOS do mapa — magnitude falada não é
    # mais demanda monetária direta (falso positivo: "5 milhões de habitantes" era
    # penalizado). Cada token de magnitude é resolvido por OCORRÊNCIA INDIVIDUAL
    # alinhada (spoken_window_occurrence, src/monetary_context.py) no loop abaixo.
    "cofre": (("vault_door",), ("vault_room",), False),
    "vault": (("vault_door",), ("vault_room",), False),
    "mina": ((), ("underground_mine",), False),
    "mine": ((), ("underground_mine",), False),
    "caverna": ((), ("underground_mine",), False),
    "mansao": (("mansion_3d",), ("mansion_exterior",), False),
    "mansion": (("mansion_3d",), ("mansion_exterior",), False),
    "castelo": (("crown_pedestal",), ("palace_throne",), False),
    "castle": (("crown_pedestal",), ("palace_throne",), False),
    "coroa": (("crown_pedestal",), (), False),
    "crown": (("crown_pedestal",), (), False),
    "rei": (("crown_pedestal",), ("palace_throne",), False),
    "king": (("crown_pedestal",), ("palace_throne",), False),
    "principe": (("crown_pedestal",), ("palace_throne",), False),
    "prince": (("crown_pedestal",), ("palace_throne",), False),
    "vinho": (("bottle_3d",), (), False),
    "wine": (("bottle_3d",), (), False),
    "garrafa": (("bottle_3d",), (), False),
    "bottle": (("bottle_3d",), (), False),
    "foguete": (("rocket",), ("space_launch",), False),
    "rocket": (("rocket",), ("space_launch",), False),
    "navio": (("ship", "warship_fleet", "submarine"), ("ocean_harbor",), False),
    "ship": (("ship", "warship_fleet", "submarine"), ("ocean_harbor",), False),
    "tesouro": (("treasure_chest", "gold_bar"), (), False),
    "treasure": (("treasure_chest", "gold_bar"), (), False),
    "contrato": (("contract_paper", "document_scroll", "stamp_seal"), (), False),
    "contract": (("contract_paper", "document_scroll", "stamp_seal"), (), False),
    "placas": (("flag_3d",), (), True),   # sinalização na rua: chip informativo serve
    "sign": (("flag_3d",), (), True),
    "carro": (("car_3d",), (), False),
    "car": (("car_3d",), (), False),
    "flor": (("flower_3d",), (), False),
    "flower": (("flower_3d",), (), False),
    "tulipa": (("flower_3d", "bulb_3d"), (), False),
    "bulb": (("bulb_3d",), (), False),
    "bolo": (("pastry_cake",), ("bakery_shop",), False),
    "cake": (("pastry_cake",), ("bakery_shop",), False),
    "bandeira": (("flag_3d",), (), False),
    "flag": (("flag_3d",), (), False),
    "turismo": (("chart_up", "chart_down"), (), False),
    "tourism": (("chart_up", "chart_down"), (), False),
    "globo": (("globe",), (), False),
    "globe": (("globe",), (), False),
    "mapa": (("globe",), (), False),
    "map": (("globe",), (), False),
}


def _norm_token(w: str) -> str:
    s = str(w).lower().strip().rstrip(".,;:!?\u2026\"'()[]")
    return "".join(c for c in s if not unicodedata.combining(c))


def _shot_visual_tokens(sh: Dict[str, Any]) -> str:
    parts = [str(sh.get("environment", ""))]
    for p in (sh.get("props") or []):
        if isinstance(p, dict):
            parts.append(str(p.get("type", "")))
    for c in (sh.get("characters") or []):
        if isinstance(c, dict) and c.get("heldProp"):
            parts.append(str(c["heldProp"]))
    for ip in (sh.get("infoProps") or []):
        if isinstance(ip, dict):
            parts.append(str(ip.get("title", "")))
            parts.append(str(ip.get("subtitle", "")))
    return _norm_token(" ".join(parts))


def _has_final_cta(shot: Dict[str, Any]) -> bool:
    return any(
        any(k in str(ip.get("title", "")).lower() for k in ("inscreva", "subscribe"))
        for ip in (shot.get("infoProps") or [])
    )


def check_wyhiwys_gaps(scene_plan: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Cruza wordTimings com os shots: palavra que pede visual + shot sem suporte = gap.

    v10.24 (Fase 2): tokens de MAGNITUDE ("milhoes", "bilhoes", "mil", "bi", ...) não são
    mais hints monetários diretos. A exigência só existe se a OCORRÊNCIA INDIVIDUAL
    alinhada à palavra falada for classificada "monetary" (src/monetary_context.py).
    Alinhamento (P3-2/P3-3): a sequência FALADA da janela do shot (window_tokens_by_shot,
    construída dos MESMOS wordTimings usados no covering ±0.5s) é alinhada por runs
    verbatim-contíguos EXATOS e monotônicos à sequência ESCRITA do narrationText —
    a associação usa o contexto inteiro, não a contagem de palavras iguais. Só vale
    com prova de UNICIDADE (mesma posição escrita em TODOS os alinhamentos de
    cardinalidade máxima) e run verbatim >= 3 tokens (T17a/T17b: ocorrência escrita
    única NÃO prova proveniência — palavra isolada ou bigrama do shot vizinho
    associaria igualmente; na dúvida => None).
    AJUSTE 1 (obrigatório): associação ausente/divergente/NÃO demonstrável => None
    => NÃO exigir; NUNCA usar classificação do texto inteiro como fallback — uma
    ocorrência quantity NÃO herda a classificação monetária de outra ocorrência."""
    shots = scene_plan.get("shots", []) or []
    if not shots:
        return []
    visuals = {sh.get("id"): (_shot_visual_tokens(sh), bool(sh.get("infoProps"))) for sh in shots}
    timings = scene_plan.get("wordTimings") or []
    gaps: List[Dict[str, Any]] = []
    seen: set = set()
    # JANELA FALADA de cada shot (ordem cronológica, mesma janela ±0.5s do covering):
    # a sequência inteira é alinhada ao narrationText por blocos exatos
    # (spoken_window_occurrence) — cada palavra mantém sua posição na janela.
    window_tokens_by_shot: Dict[Any, List[str]] = {}
    window_pos_by_word: Dict[Tuple[Any, int], int] = {}
    for sh in shots:
        s0 = float(sh.get("startSec", 0.0)) - 0.5
        e0 = float(sh.get("endSec", 0.0)) + 0.5
        toks: List[str] = []
        for wi2, wt2 in enumerate(timings):
            mw2 = (float(wt2.get("start", 0.0)) + float(wt2.get("end", 0.0))) / 2.0
            if s0 <= mw2 <= e0:
                window_pos_by_word[(sh.get("id"), wi2)] = len(toks)
                toks.append(str(wt2.get("word", "")))
        window_tokens_by_shot[sh.get("id")] = toks
    for wi, w in enumerate(timings):
        tok = _norm_token(w.get("word", ""))
        hint = _WYHIWYS_HINTS.get(tok)
        is_magnitude = hint is None and tok in MAGNITUDE_TOKENS
        if not hint and not is_magnitude:
            continue
        wm = (float(w.get("start", 0.0)) + float(w.get("end", 0.0))) / 2.0
        covering = [
            sh for sh in shots
            if float(sh.get("startSec", 0.0)) - 0.5 <= wm <= float(sh.get("endSec", 0.0)) + 0.5
        ]
        if not covering:
            covering = [min(shots, key=lambda s: abs(wm - float(s.get("startSec", 0.0))))]
        if hint:
            props_ok, envs_ok, wants_info = hint
        else:
            props_ok, envs_ok, wants_info = (("cash_bundle", "coin_stack", "gold_bar"), (), False)
        for sh in covering:
            if is_magnitude:
                # AJUSTE 1: exigência somente com associação INDIVIDUAL demonstrável.
                lpos = window_pos_by_word.get((sh.get("id"), wi))
                if lpos is None:
                    continue  # palavra fora da janela do shot => sem exigência
                occ = spoken_window_occurrence(
                    str(sh.get("narrationText", "")),
                    window_tokens_by_shot[sh.get("id")],
                    lpos,
                )
                if occ is None or occ.classification != "monetary":
                    continue  # None (associação não demonstrável) / quantity / unknown => sem exigência
            vtok, has_info = visuals.get(sh.get("id"), ("", False))
            stem = tok[: max(4, len(tok) - 1)]
            supported = (
                stem in vtok
                or any(_norm_token(p) in vtok for p in props_ok)
                or any(_norm_token(e) in vtok for e in envs_ok)
                or (wants_info and has_info)
            )
            if not supported:
                key = (sh.get("id"), tok)
                if key in seen:
                    continue
                seen.add(key)
                gaps.append({
                    "shot_id": sh.get("id"),
                    "word": str(w.get("word", tok)).strip(),
                    "timeSec": round(wm, 2),
                })
    return gaps


def record_leaderboard(report: Quality3DReport, label: str = "") -> None:
    rows = []
    if LEADERBOARD_FILE.exists():
        try:
            d = json.loads(LEADERBOARD_FILE.read_text(encoding="utf-8"))
            if isinstance(d, list):
                rows = d
        except Exception:
            pass
    row = asdict(report)
    row["label"] = label or Path(report.video_path).name
    rows = [r for r in rows if not (r.get("video_path") == row["video_path"] and r.get("label") == row["label"])]
    rows.append(row)
    rows.sort(key=lambda x: float(x.get("total_score", 0.0)), reverse=True)
    LEADERBOARD_FILE.parent.mkdir(parents=True, exist_ok=True)
    LEADERBOARD_FILE.write_text(json.dumps(rows, indent=2, ensure_ascii=False), encoding="utf-8")
