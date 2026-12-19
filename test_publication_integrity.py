#!/usr/bin/env python3
"""Regressão P0 — publicação vinculada ao CONTEÚDO exato do MP4.

Cenários (Task P0 — publicação):
  1. Render alterado após aprovação  -> BLOQUEADO
  2. Nova auditoria retorna None      -> BLOQUEADO (o caso crítico da auditoria anterior)
  3. Auditoria retorna exceção        -> BLOQUEADO
  4. Hash diferente                   -> BLOQUEADO
  5. Relatório de outra tentativa     -> BLOQUEADO
  6. Arquivo alterado entre auditoria e publicação -> BLOQUEADO pela verificação final
  7. Caminho inexistente               -> BLOQUEADO
  8. Publicação válida                 -> APROVADO
+ bônus: relatório malformado -> BLOQUEADO
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from src.quality_gate_3d import Quality3DReport
import main as pipeline
from src.publication import (
    attempt_binding,
    bind_record,
    final_publish_check,
    pick_publish_attempt,
    sanitize_report,
    sha256_file,
)


def _report(video_path, score: float = 95.0, approved: bool = True, fatal=None):
    return Quality3DReport(
        video_path=str(video_path),
        title="t",
        channel_code="pt",
        total_score=score,
        approved_to_publish=approved,
        threshold=92.0,
        pillar_scores={"technical": 25.0, "visual_3d": 25.0, "safe_zones": 15.0, "audio": 15.0, "story_props": 20.0},
        fatal_issues=list(fatal or []),
        deductions=[],
        bad_shot_ids=[],
        metrics={},
        evaluated_at="2026-12-19T00:00:00+00:00",
    )


# ---------- helpers ----------

def _audit_and_bind_pipeline(pipeline_fn, mp, scene_plan=None, channel_code="pt", job_id="job_t", attempt=1):
    """Auditor + binder do pipeline (no nível unitário, com o audit injetado)."""
    return pipeline_fn(mp, scene_plan or {}, channel_code, job_id, attempt)


def _approve_and_bind(tmp_path, content=b"v1-content", score=95.0, name="clip.mp4"):
    mp = tmp_path / name
    mp.write_bytes(content)
    rep = _report(mp, score=score)
    return bind_record(1, mp, rep)


# ---------- TESTE 1 — Render alterado após aprovação ----------

def test_render_altered_after_approval(tmp_path):
    rec = _approve_and_bind(tmp_path)
    mp = Path(rec["mp4"])
    mp.write_bytes(b"v2-content-changed-after-approval")

    b = attempt_binding(rec["attempt"], mp, rec["report"], rec["audit_sha256"])
    assert b["valid"] is False
    assert b["reason"] == "hash_divergente"

    chosen = pick_publish_attempt([rec])
    assert chosen is None


# ---------- TESTE 2 — Nova auditoria retorna None ----------

def test_new_audit_returns_none_blocks_publish(tmp_path, monkeypatch):
    calls = {"n": 0}

    def fake_audit(out_mp4, *a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            return _report(out_mp4, score=95.0)   # 1ª auditoria aprovada
        return None                                # 2ª auditoria (pós-reparo) nao produz nada

    monkeypatch.setattr(pipeline, "_audit_with_retries", fake_audit)

    mp = tmp_path / "clip.mp4"
    mp.write_bytes(b"v1-content")

    rec_approve = _audit_and_bind_pipeline(pipeline._audit_and_bind, mp)
    assert rec_approve["report"] is not None

    # novo render substitui o artefato
    mp.write_bytes(b"v2-content-changed-after-approve")

    rec_fails = _audit_and_bind_pipeline(pipeline._audit_and_bind, mp)
    assert rec_fails["report"] is None
    assert rec_fails["audit_sha256"] is None

    # a aprovação anterior não pode ser reutilizada para o novo conteúdo
    assertion = attempt_binding(rec_approve["attempt"], mp, rec_approve["report"], rec_approve["audit_sha256"])
    assert assertion["valid"] is False
    assert assertion["reason"] == "hash_divergente"
    assert pick_publish_attempt([rec_approve]) is None
    assert pick_publish_attempt([rec_fails]) is None


# ---------- TESTE 3 — Auditoria retorna exceção ----------

def test_audit_raises_exception_blocks_publish(tmp_path, monkeypatch):
    calls = {"n": 0}

    def raising_audit(out_mp4, *a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            return _report(out_mp4, score=95.0)
        raise RuntimeError("gate explodiu")

    monkeypatch.setattr(pipeline, "_audit_with_retries", raising_audit)

    mp = tmp_path / "clip.mp4"
    mp.write_bytes(b"v1")

    rec_approve = _audit_and_bind_pipeline(pipeline._audit_and_bind, mp)
    assert rec_approve["report"] is not None

    mp.write_bytes(b"v2-content")

    rec_fails = _audit_and_bind_pipeline(pipeline._audit_and_bind, mp)
    assert rec_fails["report"] is None
    assert rec_fails["audit_sha256"] is None
    assert pick_publish_attempt([rec_fails]) is None

    # a aprovação antiga permanece inválida para o novo conteúdo
    assertion = attempt_binding(rec_approve["attempt"], mp, rec_approve["report"], rec_approve["audit_sha256"])
    assert assertion["valid"] is False
    assert assertion["reason"] == "hash_divergente"
    assert pick_publish_attempt([rec_approve]) is None


# ---------- TESTE 4 — Hash diferente ----------

def test_hash_mismatch_blocks(tmp_path):
    rec = _approve_and_bind(tmp_path, content=b"v1")
    mp = Path(rec["mp4"])
    mp.write_bytes(b"v2-different-content")

    assertion = attempt_binding(rec["attempt"], mp, rec["report"], rec["audit_sha256"])
    assert assertion["valid"] is False
    assert assertion["reason"] == "hash_divergente"
    assert pick_publish_attempt([rec]) is None


# ---------- TESTE 5 — Relatório de outra tentativa ----------

def test_report_from_other_attempt_blocks(tmp_path):
    mp_1 = tmp_path / "attempt-1.mp4"
    mp_1.write_bytes(b"content-of-attempt-1")
    mp_2 = tmp_path / "attempt-2.mp4"
    mp_2.write_bytes(b"content-of-attempt-2")

    report_of_attempt_1 = _report(mp_1, score=99.0)
    record_of_attempt_2 = bind_record(2, mp_2, report_of_attempt_1,
                                      audit_sha256=sha256_file(mp_2))

    assertion = attempt_binding(2, mp_2, record_of_attempt_2["report"],
                                record_of_attempt_2["audit_sha256"])
    assert assertion["valid"] is False
    assert assertion["reason"] == "relatorio_de_outra_tentativa"
    assert summary_attempt_blocked(record_of_attempt_2)


def summary_attempt_blocked(rec):
    return pick_publish_attempt([rec]) is None


# ---------- TESTE 6 — Arquivo alterado entre auditoria e publicação ----------

def test_file_changed_between_audit_and_publish(tmp_path):
    rec = _approve_and_bind(tmp_path)
    mp = Path(rec["mp4"])

    assert final_publish_check(rec)["valid"] is True

    mp.write_bytes(b"modified-after-audit-before-publish")

    after = final_publish_check(rec)
    assert after["valid"] is False
    assert after["reason"] == "hash_divergente"
    assert pick_publish_attempt([rec]) is None


# ---------- TESTE 7 — Caminho inexistente ----------

def test_nonexistent_path_blocks(tmp_path):
    ghost = tmp_path / "ghost.mp4"
    report_of_ghost = _report(ghost)
    record = {"attempt": 1, "mp4": str(ghost), "report": report_of_ghost, "audit_sha256": "0" * 64}

    assertion = attempt_binding(1, ghost, report_of_ghost, record["audit_sha256"])
    assert assertion["valid"] is False
    assert assertion["reason"] == "mp4_ausente"
    assert pick_publish_attempt([record]) is None


# ---------- TESTE 8 — Publicação válida continua funcionando ----------

def test_valid_publish_flow_still_approved(tmp_path):
    rec = _approve_and_bind(tmp_path, content=b"clean-video-bytes", score=97.0)

    final = final_publish_check(rec)
    assert final["valid"] is True
    assert final["reason"] == "ok"
    assert len(final["sha256"]) == 64

    chosen = pick_publish_attempt([rec])
    assert chosen is not None
    assert chosen["decision"] == "published"
    assert chosen["binding"]["reason"] == "ok"
    assert chosen["binding"]["score"] == 97.0
    assert chosen["binding"]["sha256"] == sha256_file(Path(rec["mp4"]))


# ---------- Bônus — relatório malformado ----------

def test_malformed_report_blocks(tmp_path):
    mp = tmp_path / "clip.mp4"
    mp.write_bytes(b"content")
    record = {"attempt": 1, "mp4": str(mp), "report": "not-a-report-object",
              "audit_sha256": sha256_file(mp)}

    assertion = attempt_binding(1, mp, record["report"], record["audit_sha256"])
    assert assertion["valid"] is False
    assert assertion["reason"] in ("relatorio_malformado", "quality_gate_indisponivel")
    assert pick_publish_attempt([record]) is None


# ---------- TESTE: alteração durante a auditoria (janela hash antes/depois) ----------

def test_content_changes_during_audit_blocks(tmp_path, monkeypatch):
    """Hash inicial e final diferem durante a auditoria — relatório descartado."""
    def changing_audit(out_mp4, *a, **k):
        Path(out_mp4).write_bytes(b"mutated-during-audit")
        return _report(out_mp4, score=99.0)

    monkeypatch.setattr(pipeline, "_audit_with_retries", changing_audit)

    mp = tmp_path / "clip.mp4"
    mp.write_bytes(b"v1-initial")

    rec = pipeline._audit_and_bind(mp, {}, "pt", "job_hash_window", 1)

    assert rec["report"] is None
    assert rec["audit_sha256"] is None
    assert rec["invalidation_reason"] == "arquivo_alterado_durante_auditoria"
    assert pick_publish_attempt([rec]) is None

    b = attempt_binding(1, mp, rec["report"], rec["audit_sha256"])
    assert b["valid"] is False


def test_stable_audit_hash_window_approves(tmp_path, monkeypatch):
    """Arquivo estável durante a auditoria — relatório aceito, hash estável."""
    def stable_audit(out_mp4, *a, **k):
        return _report(out_mp4, score=99.0)

    monkeypatch.setattr(pipeline, "_audit_with_retries", stable_audit)

    mp = tmp_path / "clip.mp4"
    mp.write_bytes(b"v1")

    rec = pipeline._audit_and_bind(mp, {}, "pt", "job_hash_window_stable", 1)

    assert rec["report"] is not None
    assert rec["audit_sha256"] == sha256_file(mp)
    assert rec["invalidation_reason"] is None
    chosen = pick_publish_attempt([rec])
    assert chosen is not None
    assert chosen["binding"]["reason"] == "ok"
