"""Política de publicação — decisão explícita, fail-safe, sem caminho alternativo.

Regras (P0 — nenhuma publicação sem gate explícito válido):

- Uma publicação só é autorizada quando existe um artefato validado (MP4 presente) e
  UM relatório do gate válido vinculado EXATAMENTE a esse artefato/tentativa.
- A vinculação é ao CONTEÚDO do arquivo (SHA-256 calculado no instante da auditoria),
  não apenas ao caminho: se o conteúdo mudar, a aprovação anterior deixa de ser válida.
- Erro, timeout ou indisponibilidade do avaliador → bloqueio (o report é None).
- Relatório ausente/malformado → bloqueio.
- Relatório de outra tentativa (video_path != o MP4 avaliado) → bloqueio.
- Tentativa anterior só pode ser publicada se seu artefato, seu relatório e o seu
  hash de auditoria ainda forem válidos.
- Um score alto NUNCA compensa falha fatal/ausência de relatório.
- Nenhum caminho alternativo (exceptions/fallbacks) pode ignorar estas regras:
  toda decisão de publicação passa por ``pick_publish_attempt`` + ``final_publish_check``.

Este módulo é deliberadamente puro (sem I/O fora de verificação de arquivos) para
ser 100% testável sem renderizar vídeo.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.quality_gate_3d import Quality3DReport


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sanitize_report(report: Any) -> Optional[Quality3DReport]:
    """Garante que o relatório do gate é estruturalmente válido.

    Retorna o report se estruturado e utilizável; None caso contrário.
    Nenhum report é aceito sem campos essenciais verificáveis.
    """
    if report is None:
        return None
    try:
        if not isinstance(report, Quality3DReport):
            return None
        if not isinstance(report.video_path, str) or not report.video_path.strip():
            return None
        try:
            float(report.total_score)
        except Exception:
            return None
        if not isinstance(report.approved_to_publish, bool):
            return None
        if not isinstance(report.fatal_issues, (list, tuple)):
            return None
        if not isinstance(report.bad_shot_ids, (list, tuple)):
            return None
        return report
    except Exception:
        return None


def bind_record(
    attempt_no: int,
    mp4: Path,
    report: Any,
    audit_sha256: Optional[str] = None,
    invalidation_reason: Optional[str] = None,
) -> Dict[str, Any]:
    """Cria um registro de tentativa vinculado ao conteúdo efetivamente auditado.

    - report inválido (malformado ou None) -> report=None, audit_sha256=None,
      invalidation_reason preenchido (motivo específico do fail-closed, se houver).
    - report válido -> audit_sha256 obtido do argumento ou recalculado do arquivo.
      Se o arquivo não existe/não é legível, o registro fica report=None,
      audit_sha256=None (sem evidência de conteúdo, jamais passa).
    """
    mp4 = Path(mp4)
    report = sanitize_report(report)
    if report is None:
        return {
            "attempt": int(attempt_no),
            "mp4": str(mp4),
            "report": None,
            "audit_sha256": None,
            "invalidation_reason": str(invalidation_reason) if invalidation_reason else None,
        }
    if audit_sha256:
        audit_sha256 = str(audit_sha256).strip().lower()
    else:
        try:
            audit_sha256 = sha256_file(mp4)
        except Exception:
            return {
                "attempt": int(attempt_no),
                "mp4": str(mp4),
                "report": None,
                "audit_sha256": None,
                "invalidation_reason": str(invalidation_reason) if invalidation_reason else "hash_ausente",
            }
    return {
        "attempt": int(attempt_no),
        "mp4": str(mp4),
        "report": report,
        "audit_sha256": audit_sha256,
        "invalidation_reason": None,
    }


def _record_reason(rec: Dict[str, Any], fallback: str) -> str:
    """Motivo de bloqueio do registro — prioriza invalidação explícita (fail-closed)."""
    reason = str(rec.get("invalidation_reason") or "").strip()
    return reason if reason else str(fallback)


def attempt_binding(
    attempt_no: int,
    mp4: Path,
    report: Optional[Quality3DReport],
    audit_sha256: Optional[str] = None,
) -> Dict[str, Any]:
    """Verificação explícita de binding relatório<->tentativa<->conteúdo do MP4.

    Retorna um dict com:
      valid: bool
      reason: str  (mensagem enxuta para logs/publish decision)
      score: float | None
      sha256: str | None  (hash do conteúdo ATUAL do arquivo — ou None)
      attempt: int
      audit_sha256: str | None  (hash registrado no instante da auditoria)

    A aprovação é vinculada ao hash do conteúdo efetivamente auditado:
    se o conteúdo do arquivo mudar, o vínculo anterior deixa de ser válido
    automaticamente (reason="hash_divergente").
    """
    binding: Dict[str, Any] = {
        "valid": False,
        "reason": "indefinido",
        "score": None,
        "sha256": None,
        "attempt": int(attempt_no),
        "audit_sha256": None,
    }
    mp4 = Path(mp4)
    binding["audit_sha256"] = audit_sha256

    if report is None:
        binding["reason"] = "quality_gate_indisponivel"
        return binding
    if not isinstance(report, Quality3DReport):
        binding["reason"] = "relatorio_malformado"
        return binding

    if not mp4.exists() or mp4.stat().st_size == 0:
        binding["reason"] = "mp4_ausente"
        return binding
    if not audit_sha256 or not str(audit_sha256).strip():
        binding["reason"] = "hash_ausente"
        return binding

    try:
        current_sha = sha256_file(mp4)
    except Exception:
        binding["reason"] = "mp4_ausente"
        return binding

    if str(audit_sha256).strip().lower() != current_sha.lower():
        binding["reason"] = "hash_divergente"
        binding["sha256"] = current_sha
        return binding

    try:
        same = str(report.video_path) == str(mp4)
    except Exception:
        same = False
    if not same:
        binding["reason"] = "relatorio_de_outra_tentativa"
        binding["sha256"] = current_sha
        return binding

    if report.fatal_issues:
        binding["reason"] = "fatal_issues:" + "|".join(str(i) for i in report.fatal_issues)
        binding["sha256"] = current_sha
        return binding

    if not bool(report.approved_to_publish):
        binding["reason"] = "gate_reprovou"
        binding["sha256"] = current_sha
        return binding

    # sanity: campos essenciais estruturalmente válidos
    if not sanitize_report(report):
        binding["reason"] = "relatorio_malformado"
        binding["sha256"] = current_sha
        return binding

    binding["valid"] = True
    binding["reason"] = "ok"
    binding["score"] = float(report.total_score)
    binding["sha256"] = current_sha
    return binding


def final_publish_check(record: Dict[str, Any]) -> Dict[str, Any]:
    """Última verificação imediatamente antes da publicação.

    Re-verifica:
      1. MP4 existe (e não é vazio);
      2. hash atual recalculado;
      3. hash atual == hash de auditoria registrado (conteúdo inalterado);
      4. a tentativa é a da decisão;
      5. o relatório continua válido e aprovado;
      6. sem falha de auditoria pendente (report não-None).
    """
    rec = record or {}
    mp4 = Path(str(rec.get("mp4", "")))
    binding = attempt_binding(
        int(rec.get("attempt", -1)),
        mp4,
        rec.get("report"),
        rec.get("audit_sha256"),
    )
    if not binding["valid"]:
        binding["reason"] = _record_reason(rec, binding.get("reason", "indefinido"))
    return {
        "valid": bool(binding["valid"]),
        "reason": str(binding.get("reason", "indefinido")),
        "attempt": int(rec.get("attempt", -1)),
        "mp4": str(mp4),
        "sha256": binding.get("sha256"),
        "audit_sha256": binding.get("audit_sha256"),
        "report_video_path": getattr(rec.get("report"), "video_path", None),
    }


def pick_publish_attempt(records: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Seleciona a tentativa a publicar, validando binding de todas.

    Cada registro: {"attempt": int, "mp4": str, "report": Quality3DReport | None,
                    "audit_sha256": str | None}.
    Retorna o registro anotado com:
      binding (dict de attempt_binding), valid=True, sha256, decision="published",
      final_check (dict de final_publish_check)
    ou None se nenhuma tentativa for válida (bloqueio).
    """
    best: Optional[Tuple[float, Dict[str, Any]]] = None
    for rec in records:
        binding = attempt_binding(
            int(rec["attempt"]),
            Path(rec["mp4"]),
            rec.get("report"),
            rec.get("audit_sha256"),
        )
        if not binding["valid"]:
            binding["reason"] = _record_reason(rec, binding.get("reason", "indefinido"))
        rec["binding"] = binding
        rec["valid"] = bool(binding["valid"])
        if binding["valid"]:
            score = float(binding["score"] or 0.0)
            if best is None or score > best[0]:
                best = (score, rec)
    if best is None:
        return None
    chosen = best[1]
    chosen["decision"] = "published"
    chosen["final_check"] = final_publish_check(chosen)
    if not chosen["final_check"]["valid"]:
        return None
    return chosen


def publish_decision_summary(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Resumo de todas as tentativas — o que foi publicado e o que foi bloqueado."""
    attempts: List[Dict[str, Any]] = []
    for rec in records:
        attempts.append({
            "attempt": int(rec.get("attempt", -1)),
            "valid": bool(rec.get("valid")),
            "reason": (rec.get("binding") or {}).get("reason", "indefinido"),
            "score": (rec.get("binding") or {}).get("score"),
            "sha256": (rec.get("binding") or {}).get("sha256"),
            "audit_sha256": rec.get("audit_sha256"),
        })
    return {"decision": "published" if any(a["valid"] for a in attempts) else "blocked",
            "attempts": attempts}
