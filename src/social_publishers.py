"""Publicação multi-plataforma para os Shorts 3D (v10 do pipeline).

Seguir o mesmo contrato do youtube_uploader: funções com gate por env,
nunca lançam exceção para o pipeline (retornam Optional[str] com o id/URL),
e log claro do que foi feito ou do motivo de pular.

Plataformas:
- YouTube  -> src/youtube_uploader.py (já existente)
- TikTok   -> Content Posting API (direct post). App não auditado só posta
              PRIVADO/draft; após auditoria, posta público.
- Instagram-> Graph API (Reels). Exige conta Business/Creator vinculada a
              página do Facebook + permissão instagram_content_publish
              (app review). Requer video_url PUBLICAMENTE acessível.

Para obter a URL pública do vídeo (Instagram), usamos assets de Release
do próprio repositório GitHub (custo $0, estável) quando GITHUB_TOKEN +
GITHUB_PUBLISH_REPO estiverem definidos.
"""
import json
import os
import time
from pathlib import Path
from typing import Dict, List, Optional

import requests


def _channel_env(channel_code: str, base: str) -> str:
    """Ex.: _channel_env('pt', 'TIKTOK_ACCESS_TOKEN') -> TIKTOK_ACCESS_TOKEN_PT."""
    return os.getenv(f"{base}_{channel_code.upper()}", os.getenv(base, "")).strip()


def _publish_history_note(platform: str, channel_code: str, ok: bool, detail: str) -> None:
    tag = "OK" if ok else "SKIP"
    print(f"[{platform}:{channel_code}] {tag} {detail}")


# ─────────────────────────────────────────────────────────────────────────────
# URL pública do vídeo (para APIs que exigem video_url acessível)
# ─────────────────────────────────────────────────────────────────────────────

def ensure_public_video_url(video_path: Path, label: str) -> Optional[str]:
    """Sobe o MP4 como asset de Release do repositório e devolve a URL pública.

    Env necessárias: GITHUB_TOKEN (com scope repo) e GITHUB_PUBLISH_REPO
    (ex.: 'usuario/cartoon-3d-factory'). Repositório precisa ser público.
    """
    token = os.getenv("GITHUB_TOKEN", "").strip()
    repo = os.getenv("GITHUB_PUBLISH_REPO", "").strip()
    if not (token and repo):
        _publish_history_note("ReleaseAsset", label, False, "GITHUB_TOKEN/GITHUB_PUBLISH_REPO ausentes")
        return None
    api = f"https://api.github.com/repos/{repo}"
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    try:
        tag = f"shorts/{time.strftime('%Y%m%d')}-{int(time.time())}"
        r = requests.post(
            f"{api}/releases",
            headers=headers,
            json={
                "tag_name": tag,
                "name": f"Short 3D {label} {time.strftime('%Y-%m-%d %H:%M')}",
                "body": "Artefato para publicação multi-plataforma (Instagram Reels).",
                "draft": False,
                "prerelease": False,
            },
            timeout=30,
        )
        if r.status_code not in (201, 422):  # 422 = tag já existe, segue com ela
            _publish_history_note("ReleaseAsset", label, False, f"criar release HTTP {r.status_code}")
            return None
        rel = r.json() if r.status_code == 201 else requests.get(f"{api}/releases/tags/{tag}", headers=headers, timeout=30).json()
        upload_url = rel["upload_url"].split("{")[0]
        ru = requests.post(
            f"{upload_url}?name={video_path.name}",
            headers={**headers, "Content-Type": "video/mp4"},
            data=video_path.read_bytes(),
            timeout=600,
        )
        if ru.status_code != 201:
            _publish_history_note("ReleaseAsset", label, False, f"upload asset HTTP {ru.status_code}")
            return None
        url = ru.json().get("browser_download_url")
        _publish_history_note("ReleaseAsset", label, True, url)
        return url
    except Exception as exc:  # noqa: BLE001
        _publish_history_note("ReleaseAsset", label, False, f"erro {exc}")
        return None


# ─────────────────────────────────────────────────────────────────────────────
# TikTok — fila de postagem MANUAL (v10: usuário posta à mão; API fica para
# o futuro pós-auditoria). O vídeo é salvo como asset de Release do repo
# (link permanente, sem custo) + legenda pronta em data/tiktok_queue.md.
# Por que manual: app não auditado só posta SELF_ONLY com conta privada e
# sem endpoint de agendamento — postar à mão é mais simples e seguro.
# ─────────────────────────────────────────────────────────────────────────────

def stage_tiktok_video(channel_code: str, video_path: Path, title: str, tags: List[str]) -> Optional[str]:
    """Salva o vídeo na fila do TikTok (Release do repo) e registra a legenda.
    Nunca publica nada no TikTok. Retorna a URL pública de download (ou o caminho local)."""
    caption = f"{title[:1400]} {' '.join(tags)[:200]}".strip()
    url = ensure_public_video_url(video_path, f"tiktok-{channel_code}")
    try:
        qpath = Path("data/tiktok_queue.json")
        queue = []
        if qpath.exists():
            try:
                queue = json.loads(qpath.read_text(encoding="utf-8"))
                if not isinstance(queue, list):
                    queue = []
            except Exception:
                queue = []
        queue.append({
            "staged_at": time.strftime("%Y-%m-%d %H:%M"),
            "channel": channel_code,
            "video_url": url or "",
            "local_path": str(video_path),
            "caption": caption,
            "posted": False,  # marcar true após postar manualmente
        })
        qpath.parent.mkdir(parents=True, exist_ok=True)
        qpath.write_text(json.dumps(queue, ensure_ascii=False, indent=1), encoding="utf-8")

        # Checklist humano para postar à mão
        md = qpath.with_suffix(".md")
        lines = ["# 📱 Fila de postagem manual — TikTok", ""]
        for i, item in enumerate(queue, 1):
            status = "✅" if item.get("posted") else "⬜"
            lines += [
                f"## {status} {i}. [{item['staged_at']}] canal `{item['channel']}`",
                f"- Vídeo: {item.get('video_url') or item['local_path']}",
                f"- **Legenda (copiar/colar):**",
                "```",
                item["caption"],
                "```",
                f"- Dica: postar em horários variados (nunca no exato minuto de outros dias), 1-2/dia no início.",
                "",
            ]
        md.write_text("\n".join(lines), encoding="utf-8")
        _publish_history_note("TikTok", channel_code, True, f"STAGING: vídeo na fila ({url or video_path}) — postar manualmente")
        return url
    except Exception as exc:  # noqa: BLE001
        _publish_history_note("TikTok", channel_code, False, f"staging erro {exc}")
        return None


def publish_tiktok(channel_code: str, video_path: Path, title: str, tags: List[str]) -> Optional[str]:
    """Direct Post no TikTok. Fluxo compliance (obrigatório pela API):
    1) query creator_info -> privacy_level_options reais da conta;
    2) valida a privacidade escolhida contra as opções (hardcode = 403 privacy_level_option_mismatch);
    3) init + upload + status.
    Pré-auditoria: só SELF_ONLY e a CONTA precisa estar PRIVADA (403
    unaudited_client_can_only_post_to_private_accounts se estiver pública).
    Agendamento: a API não tem campo de horário — o "agendamento" é o cron
    do workflow (mesmo modelo de Buffer/Hootsuite)."""
    if os.getenv("ENABLE_TIKTOK_UPLOAD", "").strip().lower() != "true":
        _publish_history_note("TikTok", channel_code, False, "desativado (ENABLE_TIKTOK_UPLOAD != true)")
        return None
    token = _channel_env(channel_code, "TIKTOK_ACCESS_TOKEN")
    if not token:
        _publish_history_note("TikTok", channel_code, False, "TIKTOK_ACCESS_TOKEN ausente")
        return None
    if video_path.stat().st_size > 64 * 1024 * 1024:
        _publish_history_note("TikTok", channel_code, False, "vídeo > 64MB (usar chunked upload)")
        return None
    hdrs = {"Authorization": f"Bearer {token}", "Content-Type": "application/json; charset=UTF-8"}
    try:
        # 1) Compliance: creator_info primeiro (opções de privacidade variam por conta)
        ci = requests.post(
            "https://open.tiktokapis.com/v2/post/publish/creator_info/query/",
            headers=hdrs, json={}, timeout=45,
        )
        ci.raise_for_status()
        creator = ci.json().get("data", {})
        options = creator.get("privacy_level_options") or []
        desired = os.getenv("TIKTOK_PRIVACY_LEVEL", "SELF_ONLY")
        if options and desired not in options:
            fallback = "SELF_ONLY" if "SELF_ONLY" in options else (options[0] if options else desired)
            _publish_history_note("TikTok", channel_code, False, f"'{desired}' não disponível nesta conta; usando '{fallback}' (opções: {options})")
            desired = fallback
        caption = f"{title[:1400]} {' '.join(tags)[:200]}".strip()
        # 2) init
        init = requests.post(
            "https://open.tiktokapis.com/v2/post/publish/video/init/",
            headers=hdrs,
            json={
                "post_info": {
                    "title": caption,
                    "privacy_level": desired,
                    "disable_duet": False,
                    "disable_comment": False,
                    "disable_stitch": False,
                },
                "source_info": {
                    "source": "FILE_UPLOAD",
                    "video_size": video_path.stat().st_size,
                    "chunk_size": video_path.stat().st_size,
                    "total_chunk_count": 1,
                },
            },
            timeout=45,
        )
        if init.status_code == 403:
            _publish_history_note("TikTok", channel_code, False, f"403 {init.text[:160]} — pré-auditoria: conta deve estar PRIVADA + privacy=SELF_ONLY (após auditoria, conta pública + PUBLIC_TO_EVERYONE)")
            return None
        init.raise_for_status()
        d = init.json()["data"]
        upload_url = d["upload_url"]
        pub_id = d["publish_id"]
        # 3) upload do arquivo
        up = requests.put(
            upload_url,
            headers={"Content-Type": "video/mp4", "Content-Range": f"bytes 0-{video_path.stat().st_size - 1}/{video_path.stat().st_size}"},
            data=video_path.read_bytes(),
            timeout=600,
        )
        if up.status_code not in (200, 201, 206):
            _publish_history_note("TikTok", channel_code, False, f"upload HTTP {up.status_code}")
            return None
        # 4) status assíncrono (publish é ACK, não conclusão)
        final = "pending"
        for _ in range(12):
            st = requests.post(
                "https://open.tiktokapis.com/v2/post/publish/status/fetch/",
                headers=hdrs, json={"publish_id": pub_id}, timeout=30,
            )
            if st.status_code == 200:
                final = (st.json().get("data", {}) or {}).get("status", final)
                if final in ("PUBLISHED", "PUBLISH_FAILED"):
                    break
            time.sleep(10)
        _publish_history_note("TikTok", channel_code, final == "PUBLISHED", f"publish_id={pub_id} status={final} privacy={desired}")
        return pub_id
    except Exception as exc:  # noqa: BLE001
        _publish_history_note("TikTok", channel_code, False, f"erro {exc}")
        return None


# ─────────────────────────────────────────────────────────────────────────────
# Instagram (Reels)
# ─────────────────────────────────────────────────────────────────────────────

def publish_instagram(channel_code: str, video_path: Path, title: str, tags: List[str]) -> Optional[str]:
    if os.getenv("ENABLE_INSTAGRAM_UPLOAD", "").strip().lower() != "true":
        _publish_history_note("Instagram", channel_code, False, "desativado (ENABLE_INSTAGRAM_UPLOAD != true)")
        return None
    token = _channel_env(channel_code, "IG_ACCESS_TOKEN")
    ig_user_id = _channel_env(channel_code, "IG_USER_ID")
    if not (token and ig_user_id):
        _publish_history_note("Instagram", channel_code, False, "IG_ACCESS_TOKEN/IG_USER_ID ausentes")
        return None
    video_url = ensure_public_video_url(video_path, channel_code)
    if not video_url:
        return None
    caption = f"{title[:1900]} {' '.join(tags)[:300]}".strip()
    try:
        c = requests.post(
            f"https://graph.facebook.com/v21.0/{ig_user_id}/media",
            data={
                "media_type": "REELS",
                "video_url": video_url,
                "caption": caption,
                "share_to_feed": "true",
                "access_token": token,
            },
            timeout=60,
        )
        c.raise_for_status()
        container_id = c.json()["id"]
        for _ in range(60):  # processamento do Reels (até ~5 min)
            st = requests.get(
                f"https://graph.facebook.com/v21.0/{container_id}",
                params={"fields": "status_code", "access_token": token},
                timeout=30,
            ).json()
            code = st.get("status_code")
            if code == "FINISHED":
                break
            if code == "ERROR":
                _publish_history_note("Instagram", channel_code, False, f"container erro: {st}")
                return None
            time.sleep(5)
        else:
            _publish_history_note("Instagram", channel_code, False, "container timeout")
            return None
        p = requests.post(
            f"https://graph.facebook.com/v21.0/{ig_user_id}/media_publish",
            data={"creation_id": container_id, "access_token": token},
            timeout=60,
        )
        p.raise_for_status()
        post_id = p.json().get("id")
        _publish_history_note("Instagram", channel_code, True, f"post_id={post_id}")
        return post_id
    except Exception as exc:  # noqa: BLE001
        _publish_history_note("Instagram", channel_code, False, f"erro {exc}")
        return None


# ─────────────────────────────────────────────────────────────────────────────
# Entrada unificada usada pelo main.py
# ─────────────────────────────────────────────────────────────────────────────

def publish_to_social(channel_code: str, video_path: Path, title: str, description: str, tags: List[str]) -> Dict[str, Optional[str]]:
    """Canais do main.py: TikTok = fila manual (stage) + Instagram = auto.
    (publish_tiktok via API fica disponível para o futuro pós-auditoria.)"""
    results: Dict[str, Optional[str]] = {}
    results["tiktok"] = stage_tiktok_video(channel_code, video_path, title, tags)
    results["instagram"] = publish_instagram(channel_code, video_path, title, tags)
    return results
