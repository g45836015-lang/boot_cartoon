#!/usr/bin/env python3
"""Testes da política de publicação (P0 — decisão explícita, fail-safe).

Cobre: aprovação; reprovação por score; gate indisponível; relatório de outra
tentativa; tentativa anterior com relatório inválido; score alto com fatal issue;
missão de artefato; vínculo sha256.

(Novo contrato P0: o binding exige o hash do conteúdo efetivamente auditado —
`audit_sha256` — e recusa aprovação sem ele. Os testes preservam o conteúdo
original, apenas alimentam o contrato novo com o hash do arquivo.)
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from src.quality_gate_3d import Quality3DReport
from src.publication import attempt_binding, pick_publish_attempt, sha256_file


def _report(video_path: Path, score: float = 90.0, approved: bool = True,
            fatal=None, threshold: float = 92.0):
    return Quality3DReport(
        video_path=str(video_path),
        title="t",
        channel_code="pt",
        total_score=score,
        approved_to_publish=approved,
        threshold=threshold,
        pillar_scores={"technical": 25.0, "visual_3d": 25.0, "safe_zones": 15.0, "audio": 15.0, "story_props": 20.0},
        fatal_issues=list(fatal or []),
        deductions=[],
        bad_shot_ids=[],
        metrics={},
        evaluated_at="2026-12-18T00:00:00+00:00",
    )


@pytest.fixture
def mp4(tmp_path):
    mp = tmp_path / "clip.mp4"
    mp.write_bytes(b"fake-video-bytes")
    return mp


def _record(mp4: Path, score: float, attempt: int = 1, approved: bool = True, fatal=None):
    mp4 = Path(mp4)
    audit_sha256 = sha256_file(mp4) if mp4.exists() else None
    return {"attempt": attempt, "mp4": str(mp4),
            "report": _report(mp4, score=score, approved=approved, fatal=fatal),
            "audit_sha256": audit_sha256}


def _binding(rec):
    """Liga o record ao conteúdo efetivamente auditado (novo contrato P0)."""
    return attempt_binding(
        int(rec["attempt"]),
        Path(rec["mp4"]),
        rec.get("report"),
        rec.get("audit_sha256"),
    )


def test_binding_valid_ok(mp4):
    rec = _record(mp4, 95.0)
    b = _binding(rec)
    assert b["valid"] is True
    assert b["reason"] == "ok"
    assert b["score"] == 95.0
    assert len(b["sha256"]) == 64


def test_binding_report_none_blocks(mp4):
    b = attempt_binding(1, mp4, None)
    assert b["valid"] is False
    assert b["reason"] == "quality_gate_indisponivel"


def test_binding_missing_mp4_blocks(tmp_path):
    mp = tmp_path / "ghost.mp4"
    b = attempt_binding(1, mp, _report(mp), None)
    assert b["valid"] is False
    assert b["reason"] == "mp4_ausente"


def test_binding_report_wrong_path_blocks(tmp_path, mp4):
    other = tmp_path / "other.mp4"
    other.write_bytes(b"other")
    # report binds to `other`, mas o registro aponta para `mp4` — risco de mistura
    rec = _record(other, 99.0)
    rec["mp4"] = str(mp4)  # record points at the correct target, with its hash
    rec["audit_sha256"] = sha256_file(mp4)
    b = _binding(rec)
    assert b["valid"] is False
    assert b["reason"] == "relatorio_de_outra_tentativa"


def test_binding_fatal_issues_block(mp4):
    rec = _record(mp4, 99.0, fatal=["frame_preto:min_luma=3.0"])
    b = _binding(rec)
    assert b["valid"] is False
    assert b["reason"].startswith("fatal_issues")


def test_binding_not_approved_block(mp4):
    rec = _record(mp4, 80.0, approved=False)
    b = _binding(rec)
    assert b["valid"] is False
    assert b["reason"] == "gate_reprovou"


def test_pick_best_valid_attempt(mp4):
    rec1 = _record(mp4, 88.0, attempt=1)
    rec2 = _record(mp4, 92.0, attempt=2)  # mesmo artefato/relatório, score maior
    chosen = pick_publish_attempt([rec1, rec2])
    assert chosen is not None
    assert chosen["attempt"] == 2
    assert chosen["decision"] == "published"


def test_pick_skips_invalid_even_if_higher_score(tmp_path):
    mp4 = tmp_path / "a.mp4"
    mp4.write_bytes(b"valid")
    good = {"attempt": 1, "mp4": str(mp4), "report": _report(mp4, 99.0), "audit_sha256": sha256_file(mp4)}
    bad = {"attempt": 2, "mp4": str(mp4), "report": _report(mp4, 120.0, approved=False), "audit_sha256": sha256_file(mp4)}
    chosen = pick_publish_attempt([good, bad])
    assert chosen is not None
    assert chosen["attempt"] == 1  # a tentativa com score maior foi rejeitada pelo gate


def test_publish_attempt_none_when_all_unavailable(tmp_path):
    mp4 = tmp_path / "x.mp4"
    mp4.write_bytes(b"x")
    rec = {"attempt": 1, "mp4": str(mp4), "report": None, "audit_sha256": None}
    assert pick_publish_attempt([rec]) is None


def test_publish_attempt_report_of_another_attempt_ignored(tmp_path):
    mp_good = tmp_path / "good.mp4"
    mp_good.write_bytes(b"good")
    mp_other = tmp_path / "other.mp4"
    mp_other.write_bytes(b"other")
    # report fala do `mp_good` mas tentativa 2 carrega um artefato diferente
    rec = {"attempt": 2, "mp4": str(mp_other), "report": _report(mp_good, 90.0),
           "audit_sha256": sha256_file(mp_other)}
    assert pick_publish_attempt([rec]) is None


def test_high_score_with_fatal_blocks():
    # alta nota não compensa fatal issues
    mp = Path("/nonexistent.mp4")
    rec = _record(mp, 99.0, fatal=["cena_congelada"])
    b = _binding(rec)
    assert b["valid"] is False
