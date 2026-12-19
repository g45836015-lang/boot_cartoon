#!/usr/bin/env python3
"""Integração — reparo real via produce_channel() (mocks só externos/render).

Cenário:
  1ª tomada renderiza (FIRST_RENDER_CONTENT) -> auditoria retorna relatório reprovado
  com bad_shot_ids (auto-reparo);
  _patch_bad_shots() (REAL) altera o plano (cameraMove) -> RE-RENDER substitui o MP4
  (SECOND_RENDER_CONTENT);
  2ª auditoria (pós-reparo) retorna None -> tomada BLOQUEADA -> publish BLOQUEADO.

Invariantes verificadas:
  - o conteúdo final é DIFERENTE do primeiro render;
  - a aprovação/relatório da 1ª auditoria NÃO é reutilizado após o re-render;
  - a tomada NÃO é considerada válida;
  - nenhuma função de upload (YouTube/social) é chamada;
  - publication_decision.json grava "decision": "blocked";
  - nenhum snapshot aprovado é criado.

Testes adjacentes (snapshot + upload):
  - test_snapshot_flow_happy_path_publishes (happy path — snapshot criado e usado);
  - test_snapshot_altered_before_first_upload_blocks (YouTube-stage — snapshot alterado);
  - test_snapshot_altered_between_youtube_and_social_blocks (social-stage — snapshot alterado).
"""
import json
import sys
from pathlib import Path
from typing import Any, Dict, List
from unittest.mock import patch

import pytest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

import main as pipeline
from config import Channel3DConfig
from src.quality_gate_3d import Quality3DReport


def _channel():
    return Channel3DConfig(
        code="pt",
        language="pt",
        language_name="Brazilian Portuguese",
        voice="pt-BR-AntonioNeural",
        voice_rate="+3%",
        youtube_token_env="YOUTUBE_REFRESH_TOKEN_PT",
        default_hashtags=["#shorts"],
    )


class _Recorder:
    def __init__(self):
        self.uploads: List[str] = []
        self.social = False

    def upload(self, *a, **k):
        self.uploads.append("youtube")
        return "yt-id-fake"

    def social_pub(self, *a, **k):
        self.social = True
        return {"tiktok": "", "instagram": ""}


def _audit_reports_factory(tmp_path, calls):
    def factory(out_mp4, *a, **k):
        calls.append("audit")
        attempt = len(calls)
        # 1ª auditoria: reprovada (bad_shot_ids) -> auto-reparo de câmera
        if attempt == 1:
            return Quality3DReport(
                video_path=str(out_mp4), title="t", channel_code="pt",
                total_score=95.0, approved_to_publish=False, threshold=92.0,
                pillar_scores={"technical": 25.0, "visual_3d": 25.0, "safe_zones": 15.0, "audio": 15.0, "story_props": 20.0},
                fatal_issues=[], deductions=[], bad_shot_ids=[1, 2],
                metrics={}, evaluated_at="2026-12-19T00:00:00+00:00",
            )
        # 2ª auditoria (pós-reparo): indisponível -> None
        return None
    return factory


def test_repair_flow_blocks_publish_and_skips_uploads(tmp_path, monkeypatch):
    monkeypatch.setenv("MAX_PUBLISH_ATTEMPTS", "2")
    monkeypatch.setenv("EXCELLENT_SCORE", "99.9")  # impede break cedo no loop

    out_dir_root = tmp_path / "output"
    work_dir_root = tmp_path / "tmp"
    monkeypatch.setattr(pipeline, "TMP_DIR", work_dir_root)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", out_dir_root)
    # artefato publicado fica isolado no tmp_path do teste
    monkeypatch.setattr(pipeline, "ENGINE_DIR", tmp_path / "engine")

    calls: List[str] = []
    renders: List[bytes] = []
    recorder = _Recorder()

    # 1) Render mockado: primeiro render grava FIRST_RENDER_CONTENT,
    #    o reparo re-renderiza com SECOND_RENDER_CONTENT (substituicao)
    def fake_render(scene_plan, out_mp4):
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        n = len(renders) + 1
        content = b"FIRST_RENDER_CONTENT" if n == 1 else b"SECOND_RENDER_CONTENT"
        renders.append(content)
        out_mp4.write_bytes(content)
    monkeypatch.setattr(pipeline, "_render_with_remotion", fake_render)

    # 2) Auditoria real via _audit_with_retries — mas mockada na função de gate (external service)
    monkeypatch.setattr(pipeline, "_audit_with_retries", _audit_reports_factory(tmp_path, calls))

    # 3) Serviços externos: upload/social/TTS/topic/LLM todos mockados
    monkeypatch.setattr(pipeline, "should_post_today", lambda *a, **k: (True, "ok"))
    monkeypatch.setattr(pipeline, "LLMClient", lambda: object())
    monkeypatch.setattr(pipeline, "pick_verified_3d_topic", lambda *a, **k: {
        "topic_key": "topic_x", "title_en": "T", "core_facts": "", "web_context": "",
    })
    monkeypatch.setattr(pipeline, "generate_3d_script", lambda *a, **k: {
        "sentences": [{"text": "Olá mundo", "start": 0.0, "end": 1.0}],
        "youtube_title": "T", "youtube_description": "D",
    })
    monkeypatch.setattr(pipeline, "audit_script_drawable", lambda script, *a, **k: script)
    monkeypatch.setattr(pipeline, "phonetic_tts_overrides", lambda *a, **k: {})
    monkeypatch.setattr(pipeline, "synthesize_and_align_narration", lambda *a, **k: (
        tmp_path / "voice.mp3", 1.5, [], [{"start": 0.0, "end": 1.0}],
    ))
    monkeypatch.setattr(pipeline, "build_scene_plan", lambda **k: {
        "shots": [
            {"id": 1, "cameraMove": "dolly_in", "cameraTarget": [0.0, 1.25, 0.0]},
            {"id": 2, "cameraMove": "orbit", "cameraTarget": [0.0, 1.25, 0.0]},
        ],
        "durationSec": 1.5,
    })
    monkeypatch.setattr(pipeline, "mix_voice_and_sfx", lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "structural_lint", lambda *a, **k: [])
    monkeypatch.setattr(pipeline, "audit_scene_plan_coverage", lambda *a, **k: "")
    monkeypatch.setattr(pipeline, "upload_3d_short", recorder.upload)
    monkeypatch.setattr(pipeline, "publish_to_social", recorder.social_pub)
    monkeypatch.setattr(pipeline, "record_leaderboard", lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "record_attempted_topic", lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "_record_history", lambda *a, **k: None)

    # IMPORTANTE: o reparo (_patch_bad_shots) é o REAL do main.py — não mockado
    # (é o "repair flow" real do pipeline; só o render/audit são mockados)
    assert pipeline._patch_bad_shots is not None

    pipeline.produce_channel(_channel(), force=True)

    # --- Invariantes ------------------------------------------------------------
    assert len(calls) == 2, f"esperado 2 auditorias (1ª reprovada + 2ª pós-reparo), got {len(calls)}"
    assert recorder.uploads == [], "upload_3d_short NÃO pode ser chamado no fluxo de reparo bloqueado"
    assert recorder.social is False, "publish_to_social NÃO pode ser chamado no fluxo de reparo bloqueado"

    # decisão gravada
    decision_files = list(out_dir_root.rglob("publication_decision.json"))
    assert len(decision_files) == 1
    decision = json.loads(decision_files[0].read_text())
    assert decision["decision"] == "blocked"
    assert decision["reason"] == "auditoria_indisponivel"
    # nenhuma tomada reportada como válida
    assert all(not a["valid"] for a in decision["recorded_attempts"])
    # o relatório da 1ª auditoria NÃO é reutilizado — a tentativa invalida antes da decisão
    assert decision["recorded_attempts"][0]["score"] is None
    assert decision["recorded_attempts"][0]["audit_sha256"] is None

    # o MP4 final é o do RE-RENDER — conteúdo DIFERENTE do primeiro render
    assert renders == [b"FIRST_RENDER_CONTENT", b"SECOND_RENDER_CONTENT"]
    mp4s = list(out_dir_root.rglob("*.mp4"))
    assert mp4s, "não encontrou artefato pós-reparo"
    final_bytes = b""
    for p in mp4s:
        if p.name != "" and not p.name.endswith("_approved_artifact.mp4"):
            final_bytes = p.read_bytes()
    assert final_bytes == b"SECOND_RENDER_CONTENT", f"conteudo final incorreto: {final_bytes!r}"
    assert b"FIRST_RENDER_CONTENT" != final_bytes

    # o snapshot imutável NÃO foi criado — nenhuma publicação ocorreu
    assert not list(out_dir_root.rglob("*_approved_artifact.mp4")), \
        "snapshot não pode existir em um fluxo bloqueado"


def test_snapshot_flow_happy_path_publishes(tmp_path, monkeypatch):
    """Publish path (score >= threshold + 100% approved) — snapshot imutável criado
    e usado no upload; YouTube + social recebem o MESMO arquivo (snapshot)."""
    monkeypatch.setenv("MAX_PUBLISH_ATTEMPTS", "2")
    monkeypatch.setenv("EXCELLENT_SCORE", "99.0")  # permite o break cedo (aprovado >= 99)

    out_dir_root = tmp_path / "output"
    work_dir_root = tmp_path / "tmp"
    monkeypatch.setattr(pipeline, "TMP_DIR", work_dir_root)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", out_dir_root)
    monkeypatch.setattr(pipeline, "ENGINE_DIR", tmp_path / "engine")

    uploads: List[Path] = []

    def fake_render(scene_plan, out_mp4):
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        out_mp4.write_bytes(b"FINAL-BY-PUBLISH-FLOW")
    monkeypatch.setattr(pipeline, "_render_with_remotion", fake_render)

    def approve_audit(out_mp4, *a, **k):
        return Quality3DReport(
            video_path=str(out_mp4), title="t", channel_code="pt",
            total_score=99.0, approved_to_publish=True, threshold=92.0,
            pillar_scores={"technical": 25.0, "visual_3d": 25.0, "safe_zones": 15.0, "audio": 15.0, "story_props": 20.0},
            fatal_issues=[], deductions=[], bad_shot_ids=[],
            metrics={}, evaluated_at="2026-12-19T00:00:00+00:00",
        )
    monkeypatch.setattr(pipeline, "_audit_with_retries", approve_audit)

    monkeypatch.setattr(pipeline, "should_post_today", lambda *a, **k: (True, "ok"))
    monkeypatch.setattr(pipeline, "LLMClient", lambda: object())
    monkeypatch.setattr(pipeline, "pick_verified_3d_topic", lambda *a, **k: {
        "topic_key": "topic_h", "title_en": "T", "core_facts": "", "web_context": "",
    })
    monkeypatch.setattr(pipeline, "generate_3d_script", lambda *a, **k: {
        "sentences": [{"text": "Olá mundo", "start": 0.0, "end": 1.0}],
        "youtube_title": "T", "youtube_description": "D",
    })
    monkeypatch.setattr(pipeline, "audit_script_drawable", lambda script, *a, **k: script)
    monkeypatch.setattr(pipeline, "phonetic_tts_overrides", lambda *a, **k: {})
    monkeypatch.setattr(pipeline, "synthesize_and_align_narration", lambda *a, **k: (
        tmp_path / "voice.mp3", 1.5, [], [{"start": 0.0, "end": 1.0}],
    ))
    monkeypatch.setattr(pipeline, "build_scene_plan", lambda **k: {"shots": [], "durationSec": 1.5})
    monkeypatch.setattr(pipeline, "mix_voice_and_sfx", lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "structural_lint", lambda *a, **k: [])
    monkeypatch.setattr(pipeline, "audit_scene_plan_coverage", lambda *a, **k: "")

    def fake_upload(channel, video_path, *a, **k):
        uploads.append(Path(video_path))
        return "yt-happy-fake"

    def fake_social(channel_code, video_path, *a, **k):
        uploads.append(Path(video_path))
        return {"tiktok": "tt-x", "instagram": "ig-x"}

    monkeypatch.setattr(pipeline, "upload_3d_short", fake_upload)
    monkeypatch.setattr(pipeline, "publish_to_social", fake_social)
    monkeypatch.setattr(pipeline, "record_leaderboard", lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "record_attempted_topic", lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "_record_history", lambda *a, **k: None)

    pipeline.produce_channel(_channel(), force=True)

    # upload chamou o snapshot (mesmo arquivo p/ YouTube e socials)
    assert len(uploads) == 2, f"esperadas 2 chamadas de upload (yt + social), got {len(uploads)}"
    assert uploads[0] == uploads[1]
    assert uploads[0].name.endswith("_approved_artifact.mp4")
    assert uploads[0].exists()

    # o artefato original fica intacto (decisão/planos) e o snapshot é publicado
    decision_files = list(out_dir_root.rglob("publication_decision.json"))
    assert len(decision_files) == 1
    decision = json.loads(decision_files[0].read_text())
    assert decision["decision"] == "published"
    assert decision["attempt"] == 1
    assert decision["artifact_sha256"] == pipeline.sha256_file(uploads[0])
    # o artefato publicado tem o MESMO conteúdo do MP4 avaliado (hash estável)
    assert decision["artifact"].endswith("_approved_artifact.mp4")
    assert uploads[0].read_bytes() == b"FINAL-BY-PUBLISH-FLOW"


def _happy_path_infra(tmp_path, monkeypatch, out_dir_root, work_dir_root, upload_hook=None, social_hook=None):
    """Infra compartilhada dos fluxos de snapshot (mocks externos + render)."""
    monkeypatch.setenv("MAX_PUBLISH_ATTEMPTS", "2")
    monkeypatch.setenv("EXCELLENT_SCORE", "99.0")
    monkeypatch.setattr(pipeline, "TMP_DIR", work_dir_root)
    monkeypatch.setattr(pipeline, "OUTPUT_DIR", out_dir_root)
    monkeypatch.setattr(pipeline, "ENGINE_DIR", tmp_path / "engine")

    def fake_render(scene_plan, out_mp4):
        out_mp4.parent.mkdir(parents=True, exist_ok=True)
        out_mp4.write_bytes(b"FINAL-BY-PUBLISH-FLOW")
    monkeypatch.setattr(pipeline, "_render_with_remotion", fake_render)

    def approve_audit(out_mp4, *a, **k):
        return Quality3DReport(
            video_path=str(out_mp4), title="t", channel_code="pt",
            total_score=99.0, approved_to_publish=True, threshold=92.0,
            pillar_scores={"technical": 25.0, "visual_3d": 25.0, "safe_zones": 15.0, "audio": 15.0, "story_props": 20.0},
            fatal_issues=[], deductions=[], bad_shot_ids=[],
            metrics={}, evaluated_at="2026-12-19T00:00:00+00:00",
        )
    monkeypatch.setattr(pipeline, "_audit_with_retries", approve_audit)

    monkeypatch.setattr(pipeline, "should_post_today", lambda *a, **k: (True, "ok"))
    monkeypatch.setattr(pipeline, "LLMClient", lambda: object())
    monkeypatch.setattr(pipeline, "pick_verified_3d_topic", lambda *a, **k: {
        "topic_key": "topic_h", "title_en": "T", "core_facts": "", "web_context": "",
    })
    monkeypatch.setattr(pipeline, "generate_3d_script", lambda *a, **k: {
        "sentences": [{"text": "Olá mundo", "start": 0.0, "end": 1.0}],
        "youtube_title": "T", "youtube_description": "D",
    })
    monkeypatch.setattr(pipeline, "audit_script_drawable", lambda script, *a, **k: script)
    monkeypatch.setattr(pipeline, "phonetic_tts_overrides", lambda *a, **k: {})
    monkeypatch.setattr(pipeline, "synthesize_and_align_narration", lambda *a, **k: (
        tmp_path / "voice.mp3", 1.5, [], [{"start": 0.0, "end": 1.0}],
    ))
    monkeypatch.setattr(pipeline, "build_scene_plan", lambda **k: {"shots": [], "durationSec": 1.5})
    monkeypatch.setattr(pipeline, "mix_voice_and_sfx", lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "structural_lint", lambda *a, **k: [])
    monkeypatch.setattr(pipeline, "audit_scene_plan_coverage", lambda *a, **k: "")

    if upload_hook is not None:
        monkeypatch.setattr(pipeline, "upload_3d_short", upload_hook)
    if social_hook is not None:
        monkeypatch.setattr(pipeline, "publish_to_social", social_hook)
    monkeypatch.setattr(pipeline, "record_leaderboard", lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "record_attempted_topic", lambda *a, **k: None)
    monkeypatch.setattr(pipeline, "_record_history", lambda *a, **k: None)


def test_snapshot_altered_before_first_upload_blocks(tmp_path, monkeypatch):
    """Snapshot alterado/garimpado antes do 1º upload -> verificação de integridade bloqueia.

    Estratégia de injeção (honesta): o teste atua DOIS pontos do pipeline reais:
      1. cria o snapshot REAL (produce_channel) — código de produção intacto;
      2. injeta, imediatamente no instante da verificação pre-upload
         (_verify_snapshot_for_upload, chamado com stage="youtube"), um hash
         falsificado para o arquivo do snapshot — equivalente a um snapshot
         adulterado entre sua criação e a leitura pelo uploader.

    Requisitos provados:
      - a verificação de integridade detecta a divergência;
      - o bloqueio ocorre e o uploader (YouTube) NÃO é chamado;
      - nenhuma publicação declarada (decision=blocked).
    """
    import sys as _sys

    out_dir_root = tmp_path / "output"
    work_dir_root = tmp_path / "tmp"

    uploads: List[str] = []

    def fake_upload(channel=None, video_path=None, *a, **k):
        uploads.append("youtube")
        return "yt-never-expected-fake"

    def injected_sha256(path):
        h = _real_sha256(path)
        caller = _sys._getframe(1)
        if caller.f_code.co_name == "_verify_snapshot_for_upload" and caller.f_locals.get("stage") == "youtube":
            return "0" * 64  # snapshot alterado entre a criação e o consumo
        return h

    _real_sha256 = pipeline.sha256_file
    monkeypatch.setattr(pipeline, "sha256_file", injected_sha256)

    def fake_social(channel_code=None, video_path=None, *a, **k):
        raise AssertionError("publish_to_social NÃO pode ser chamado na alteração do snapshot antes do 1º upload")

    _happy_path_infra(
        tmp_path, monkeypatch, out_dir_root, work_dir_root,
        upload_hook=fake_upload, social_hook=fake_social,
    )
    pipeline.produce_channel(_channel(), force=True)

    # o upload NÃO foi chamado (snapshot alterado antes do primeiro upload)
    assert uploads == [], f"upload_3d_short NÃO pode ser chamado: {uploads}"

    decision_files = list(out_dir_root.rglob("publication_decision.json"))
    assert len(decision_files) == 1
    decision = json.loads(decision_files[0].read_text())
    assert decision["decision"] == "blocked"
    assert decision["reason"] == "snapshot_alterado_antes_do_upload_youtube"
    assert decision["final_check"]["stage"] == "youtube"
    assert decision["partial_uploads"] == []


def test_snapshot_altered_between_youtube_and_social_blocks(tmp_path, monkeypatch):
    """Snapshot alterado entre o upload do YouTube e o social -> 2º upload bloqueado.

    Estratégia: o fake_upload (YouTube) é chamado DENTRO do fluxo real e, antes de
    retornar, altera o snapshot de verdade (chmod(0o644) + rewrite). O fluxo então
    executa a verificação pre-upload social — que DEVE detectar a divergência e
    bloquear publish_to_social, sem marcar o artefato como publicado.
    """
    import os

    out_dir_root = tmp_path / "output"
    work_dir_root = tmp_path / "tmp"

    uploads: List[Path] = []
    social_called = {"v": False}

    def fake_upload(channel=None, video_path=None, *a, **k):
        uploads.append(Path(video_path))
        # tamper REAL do snapshot entre o upload de YouTube e o do social
        p = Path(video_path)
        os.chmod(p, 0o644)
        p.write_bytes(b"TAMPERED-SNAPSHOT-BY-TEST")
        return "yt-tampered-fake"

    def fake_social(channel_code=None, video_path=None, *a, **k):
        social_called["v"] = True
        return {"tiktok": "", "instagram": ""}

    _happy_path_infra(
        tmp_path, monkeypatch, out_dir_root, work_dir_root,
        upload_hook=fake_upload, social_hook=fake_social,
    )
    pipeline.produce_channel(_channel(), force=True)

    # YouTube foi chamado uma vez (snapshot entregue ao uploader)
    assert len(uploads) == 1, f"upload YouTube deve ter sido chamado: {uploads}"
    # o segundo upload (social) foi BLOQUEADO
    assert social_called["v"] is False, "publish_to_social NÃO pode ser chamado após divergência"

    decision_files = list(out_dir_root.rglob("publication_decision.json"))
    assert len(decision_files) == 1
    decision = json.loads(decision_files[0].read_text())
    assert decision["decision"] == "blocked"
    assert decision["reason"] == "snapshot_alterado_antes_do_upload_social"
    assert decision["final_check"]["stage"] == "social"
    # o YouTube foi chamado — o histórico registra a parcialidade honesta
    assert decision["partial_uploads"] == ["youtube"]
    # o artefato NÃO é declarado publicado — a decisão gravada é blocked, não published
    assert "published" not in decision.get("decision", "")
    assert decision["decision"] == "blocked"
