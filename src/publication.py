"""Política de publicação — decisão explícita, fail-safe, sem caminho alternativo.

Regras (P0 — nenhuma publicação sem gate explícito válido):

- Uma publicação só é autorizada quando existe um artefato validado (MP4 presente)
  e UM relatório do gate válido (``approved_to_publish=True``) vinculado EXATAMENTE
  a esse artefato/tentativa.
- Erro, timeout ou indisponibilidade do avaliador → bloqueio (o report é None).
- Relatório ausente → bloqueio.
- Relatório de outra tentativa (video_path != o MP4 em questão) → bloqueio.
- Tentativa anterior só pode ser publicada se seu artefato e relatório forem da
 quela mesma tentativa e continuarem válidos.
- Um score alto NUNCA compensa falha fatal/ausência de relatório.
- Nenhum caminho alternativo (exceptions/fallbacks) pode ignorar estas regras:
  toda decisão de publicação passa por ``pick_publish_attempt``.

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


def attempt_binding(attempt_no: int, mp4: Path, report: Optional[Quality3DReport]) -> Dict[str, Any]:
    """Verificação explícita de binding relatório<->tentativa.

    Retorna um dict com:
      valid: bool
      reason: str  (mensagem enxuta para logs/publish decision)
      score: float | None
      sha256: str | None
    """
    binding: Dict[str, Any] = {
        "valid": False,
        "reason": "indefinido",
        "score": None,
        "sha256": None,
        "attempt": attempt_no,
    }
    mp4 = Path(mp4)

    if report is None:
        binding["reason"] = "quality_gate_indisponivel"
        return binding
    if not mp4.exists() or mp4.stat().st_size == 0:
        binding["reason"] = "mp4_ausente"
        return binding
    try:
        same = str(report.video_path) == str(mp4)
    except Exception:
        same = False
    if not same:
        binding["reason"] = "relatorio_de_outra_tentativa"
        return binding
    if report.fatal_issues:
        binding["reason"] = "fatal_issues:" + "|".join(str(i) for i in report.fatal_issues)
        return binding
    if not bool(report.approved_to_publish):
        binding["reason"] = "gate_reprovou"
        return binding

    binding["valid"] = True
    binding["reason"] = "ok"
    binding["score"] = float(report.total_score)
    binding["sha256"] = sha256_file(mp4)
    return binding


def pick_publish_attempt(records: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """Seleciona a tentativa a publicar, validando binding de todas.

    Cada registro: {"attempt": int, "mp4": str, "report": Quality3DReport | None}.
    Retorna o registro anotado com:
      binding (dict de attempt_binding), valid=True, sha256, decision="published"
    ou None se nenhuma tentativa for válida (bloqueio).
    """
    best: Optional[Tuple[float, Dict[str, Any]]] = None
    for rec in records:
        binding = attempt_binding(int(rec["attempt"]), Path(rec["mp4"]), rec.get("report"))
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
        })
    return {"decision": "published" if any(a["valid"] for a in attempts) else "blocked",
            "attempts": attempts}
