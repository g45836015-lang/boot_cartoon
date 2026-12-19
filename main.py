import argparse
import json
import os
import shutil
import subprocess
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from dotenv import load_dotenv

from config import (
    CHANNELS,
    ENGINE_DIR,
    MIN_PUBLISH_QUALITY_SCORE,
    OUTPUT_DIR,
    POSTED_HISTORY_FILE,
    TMP_DIR,
    Channel3DConfig,
)
from src.llm_client import LLMClient
from src.quality_gate_3d import evaluate_3d_short, record_leaderboard
from src.script_writer import generate_3d_script
from src.sfx_mixer import mix_voice_and_sfx
from src.scene_guard import audit_script_drawable, audit_scene_plan_coverage, phonetic_tts_overrides
from src.storyboard_director import VALID_CAMERAS, build_scene_plan, structural_lint
from src.topic_engine import pick_verified_3d_topic, record_attempted_topic
from src.voice_engine import synthesize_and_align_narration
from src.warmup import should_post_today
from src.youtube_uploader import upload_3d_short
from src.social_publishers import publish_to_social
from src.publication import (
    pick_publish_attempt,
    publish_decision_summary,
    sha256_file,
    bind_record,
    sanitize_report,
    final_publish_check,
)

load_dotenv()


def _render_with_remotion(scene_plan: Dict[str, Any], out_mp4: Path) -> None:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    pub_dir = ENGINE_DIR / "public"
    pub_dir.mkdir(parents=True, exist_ok=True)
    # v17: props carregadas via CLI (--props) — Root.tsx não faz import estático
    props_file = pub_dir / "scene_plan_props.json"
    props_file.write_text(json.dumps({"plan": scene_plan}, indent=2, ensure_ascii=False), encoding="utf-8")
    remotion_bin = ENGINE_DIR / "node_modules" / ".bin" / "remotion"
    # v10 perf: runner do Actions tem 4 vCPU -> concurrency=3 (deixa 1 núcleo p/ encode);
    # JPEG no framebuffer acelera o screenshot ~20-30% com diferença visual imperceptível.
    cmd = [
        str(remotion_bin), "render",
        "src/index.ts", "Cartoon3DShort", str(out_mp4.resolve()),
        "--gl=swiftshader",
        "--concurrency=3",
        "--image-format=jpeg",
        "--jpeg-quality=95",
        "--timeout=90000",
        "--log=error",
        f"--props={props_file}",
    ]
    subprocess.run(cmd, cwd=str(ENGINE_DIR), check=True)


def _patch_bad_shots(scene_plan: Dict[str, Any], bad_shot_ids: List[int]) -> bool:
    """Corrige automaticamente ângulos de câmera de tomadas reprovadas (como a cena do cofre!)."""
    if not bad_shot_ids:
        return False
    changed = False
    for sh in scene_plan.get("shots", []):
        if int(sh.get("id", -1)) in bad_shot_ids:
            cur_cam = sh.get("cameraMove", "dolly_in")
            idx = VALID_CAMERAS.index(cur_cam) if cur_cam in VALID_CAMERAS else 0
            sh["cameraMove"] = VALID_CAMERAS[(idx + 3) % len(VALID_CAMERAS)]
            # Afasta um pouco e sobe alvo para evitar bloqueio de personagem/parede
            tgt = list(sh.get("cameraTarget") or [0.0, 1.25, 0.0])
            sh["cameraTarget"] = [round(tgt[0], 2), round(max(1.2, tgt[1]), 2), round(tgt[2] - 0.35, 2)]
            changed = True
    return changed


def _audit_with_retries(out_mp4: Path, scene_plan: Dict[str, Any], channel_code: str, job_id: str):
    """Quality gate com retry de rede — o MP4 já existe, então NUNCA re-renderiza por falha de rede."""
    for gate_attempt in range(2):
        try:
            return evaluate_3d_short(out_mp4, scene_plan, channel_code, threshold=MIN_PUBLISH_QUALITY_SCORE)
        except Exception as gate_exc:
            print(f"[{job_id}] Quality gate tentativa {gate_attempt + 1}/2 falhou: {type(gate_exc).__name__}: {gate_exc}")
            if gate_attempt == 0:
                import time as _t
                _t.sleep(20)
    return None


def _audit_and_bind(out_mp4: Path, scene_plan: Dict[str, Any], channel_code: str, job_id: str, attempt: int) -> Dict[str, Any]:
    """Audita o artefato corrente e vincula o relatório ao hash do CONTEÚDO auditado.

    Garante que:
      - o relatório só entre em vigor quando for estruturalmente válido;
      - o hash de auditoria seja o hash do arquivo EFETIVAMENTE auditado — hash
        calculado ANTES e DEPOIS da auditoria; se o arquivo mudar durante a
        avaliação, o relatório é descartado (fail-closed, nunca reutilizado);
      - se a auditoria não produzir um relatório válido, o registro fica
        report=None e a tentativa permanece bloqueada.
    """
    mp4 = Path(out_mp4)
    try:
        before_sha = sha256_file(mp4)
    except Exception as hash_exc:
        print(f"[{job_id}] Aviso: impossível calcular sha256 antes da auditoria ({hash_exc}) — tomada bloqueada por falta de evidência de conteúdo.")
        return bind_record(attempt, mp4, None, invalidation_reason="hash_ausente")
    try:
        report = sanitize_report(_audit_with_retries(mp4, scene_plan, channel_code, job_id))
    except Exception as audit_exc:
        # Auditoria lançou exceção -> report=None (fail-closed). Nenhum caminho alternativo.
        print(f"[{job_id}] Auditoria lançou exceção ({type(audit_exc).__name__}: {audit_exc}) — sem evidência de aprovação.")
        return bind_record(attempt, mp4, None, invalidation_reason="auditoria_indisponivel")
    try:
        after_sha = sha256_file(mp4)
    except Exception as hash_exc:
        print(f"[{job_id}] Aviso: impossível calcular sha256 após a auditoria ({hash_exc}) — tomada bloqueada.")
        return bind_record(attempt, mp4, None, invalidation_reason="hash_ausente")
    if after_sha != before_sha:
        # Arquivo foi alterado durante a auditoria — relatório descartado.
        print(f"[{job_id}] Arquivo alterado DURANTE a auditoria (hash antes ≠ hash depois) — relatório descartado.")
        return bind_record(attempt, mp4, None, invalidation_reason="arquivo_alterado_durante_auditoria")
    if report is None:
        return bind_record(attempt, mp4, None, invalidation_reason="auditoria_indisponivel")
    return bind_record(attempt, mp4, report, audit_sha256=after_sha)


def _verify_snapshot_for_upload(snapshot_mp4: Path, expected_sha256: str, stage: str) -> Optional[str]:
    """Verifica a integridade do snapshot imediatamente antes de um upload.

    Retorna None se o snapshot estiver íntegro (mesmo hash do artefato aprovado);
    senão retorna o motivo do bloqueio. Rodado antes de CADA upload
    (YouTube e social) — a integridade nunca é assumida, sempre re-checada
    no instante do consumo pelo uploader.
    """
    mp4 = Path(snapshot_mp4)
    try:
        current = sha256_file(mp4)
    except Exception:
        return f"snapshot_ilegivel_antes_do_upload_{stage}"
    expected = str(expected_sha256 or "").strip().lower()
    if current != expected:
        return f"snapshot_alterado_antes_do_upload_{stage}"
    return None


def _build_gate_feedback(report) -> str:
    """Traduz o relatório do gate em instruções objetivas para re-coreografar a próxima tomada."""
    linhas: List[str] = []
    if report.deductions:
        for d in report.deductions[:8]:
            linhas.append(f"- Corrigir desconto do gate: {d}")
    if report.bad_shot_ids:
        linhas.append(
            f"- Shots {report.bad_shot_ids}: reenquadrar com câmera desobstruída, "
            "personagem centralizado e chip de texto legível"
        )
    pilares = report.pillar_scores or {}
    fracos = [f"{k} ({v:.0f})" for k, v in pilares.items() if v < 8.0]
    if fracos:
        linhas.append(f"- Pilares fracos nesta tomada: {', '.join(fracos)} — priorize corrigi-los")
    if not linhas:
        linhas.append(
            "- Elevar qualidade geral: variar ângulos entre shots, evitar câmera estática prolongada, "
            "garantir chip de texto legível, gesto antecipado e sem obstrução de personagem"
        )
    return "\n".join(linhas[:12])


def _record_history(entry: dict) -> None:
    rows = []
    if POSTED_HISTORY_FILE.exists():
        try:
            d = json.loads(POSTED_HISTORY_FILE.read_text(encoding="utf-8"))
            if isinstance(d, list):
                rows = d
        except Exception:
            pass
    rows.append(entry)
    POSTED_HISTORY_FILE.parent.mkdir(parents=True, exist_ok=True)
    POSTED_HISTORY_FILE.write_text(json.dumps(rows[-500:], indent=2, ensure_ascii=False), encoding="utf-8")


def produce_channel(channel: Channel3DConfig, force: bool = False) -> None:
    ok, msg = should_post_today(channel.code, force=force)
    print(f"\n=== WARM-UP === {msg}")
    if not ok:
        return

    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    job_id = f"{today}_{channel.code}"
    work_dir = TMP_DIR / job_id
    out_dir = OUTPUT_DIR / today / channel.code
    work_dir.mkdir(parents=True, exist_ok=True)
    out_dir.mkdir(parents=True, exist_ok=True)

    # v10.10: ORÇAMENTO DE TEMPO — o run inteiro (todas as tomadas, guardas e gates)
    # precisa caber no timeout de 90 min do Actions com folga para upload/commit.
    # Antes de cada fase cara checamos o relógio: se não cabe uma tomada completa
    # (~15 min), paramos e publicamos a MELHOR tomada já feita (ou registramos o tema).
    t_start = time.monotonic()
    budget_min = float(os.getenv("JOB_BUDGET_MINUTES", "72"))

    def min_left() -> float:
        return budget_min - (time.monotonic() - t_start) / 60.0

    llm = LLMClient()
    print(f"[{job_id}] 1/6 Buscando curiosidade verificada com potencial 3D...")
    topic = pick_verified_3d_topic(channel, llm)
    print(f"[{job_id}] Tema: {topic.get('title_en')} ({topic.get('topic_key')})")

    print(f"[{job_id}] 2/6 Escrevendo roteiro visual (Regras 1-3: gancho, 2ª pessoa, 1 cena/frase)...")
    script = generate_3d_script(channel, topic, llm)
    # v10.9 Camada 1: roteiro 100% desenhável — tudo que o narrador diz tem prop 3D
    # v10.14: fatos verificados entram na auditoria (caça de nomes próprios inventados)
    # v10.15: só orçamento decide (a guarda é benigna por si — nunca mais pula com 70 min de folga)
    if min_left() > 8.0:
        facts_text = f"{topic.get('title_en', '')} {topic.get('core_facts', '')} {str(topic.get('web_context', ''))[:400]}"
        script = audit_script_drawable(script, channel, llm, facts_text=facts_text)
    else:
        print(f"[{job_id}] Camada 1 pulada (tempo apertado: {min_left():.0f} min restantes).")

    print(f"[{job_id}] 3/6 Sintetizando voz + extraindo timestamps exatos palavra por palavra...")
    # v10.22 (4): nomes próprios estrangeiros transliterados FONETICAMENTE só no texto
    # do edge-tts (pronúncia certa); legendas/tela mantêm a grafia original
    tts_map = phonetic_tts_overrides(script["sentences"], llm)
    tts_texts = [tts_map.get(i, str(s.get("text", ""))) for i, s in enumerate(script["sentences"])]
    voice_mp3, total_dur, word_timings, sent_windows = synthesize_and_align_narration(
        channel, script["sentences"], work_dir, tts_texts=tts_texts
    )

    print(f"[{job_id}] 4/6 Coreografando cenas 3D, expressões e gestos antecipados...")
    audio_rel = f"audio_{job_id}.mp3"
    scene_plan = build_scene_plan(
        channel=channel,
        script=script,
        audio_rel_path=audio_rel,
        total_duration=total_dur,
        word_timings=word_timings,
        sentence_windows=sent_windows,
        llm=llm,
    )

    mix_mp3 = ENGINE_DIR / "public" / audio_rel
    mix_voice_and_sfx(voice_mp3, scene_plan, work_dir, mix_mp3)

    max_attempts = max(1, int(os.getenv("MAX_PUBLISH_ATTEMPTS", "3")))
    excellent_score = float(os.getenv("EXCELLENT_SCORE", "95.0"))
    attempt_records: List[Dict[str, Any]] = []  # {attempt, mp4, plan, report}
    repair_used = False  # v10.10: auto-reparo de câmera no máximo 1x por run
    audit_feedback = ""

    for attempt in range(1, max_attempts + 1):
        if attempt > 1 and min_left() < 15.0:
            # v10.10: sem tempo para uma tomada completa (render+gate) -> publica a melhor já feita
            print(f"[{job_id}] ORÇAMENTO DE TEMPO: {min_left():.0f} min restantes não bastam para a tomada {attempt}. Finalizando com a melhor tomada já produzida.")
            break
        if attempt > 1:
            print(f"[{job_id}] TOMADA {attempt}/{max_attempts}: re-coreografando com o feedback do Quality Gate...")
            try:
                scene_plan = build_scene_plan(
                    channel=channel,
                    script=script,
                    audio_rel_path=audio_rel,
                    total_duration=total_dur,
                    word_timings=word_timings,
                    sentence_windows=sent_windows,
                    llm=llm,
                    extra_guidance=audit_feedback,
                )
            except Exception as plan_exc:
                print(f"[{job_id}] Re-coreografia falhou ({type(plan_exc).__name__}: {plan_exc}); seguindo com a melhor tomada anterior.")
                break
            mix_mp3 = ENGINE_DIR / "public" / audio_rel
            mix_voice_and_sfx(voice_mp3, scene_plan, work_dir, mix_mp3)

        # v10.15 LINT estrutural (código puro): shot 0.0s, fala de 1 palavra, cena vazia,
        # prop dominante, narração duplicada, final cortado — o que o auditor visual não vê
        lint_probs = structural_lint(scene_plan, total_dur)
        if lint_probs:
            print(f"[{job_id}] LINT estrutural: {len(lint_probs)} problema(s) -> {'; '.join(lint_probs[:6])}")
        # v10.9 Camada 2: audit fala->cena SÓ-TEXTO + LINT -> UMA re-coreografia antes do render
        if attempt == 1 and min_left() > 10.0:
            pre_feedback = audit_scene_plan_coverage(scene_plan, llm)
            lint_feedback = "\n".join(f"- {p}" for p in lint_probs[:8])
            combined = "\n".join(x for x in (pre_feedback, f"PROBLEMAS ESTRUTURAIS no plano (corrija TODOS):\n{lint_feedback}" if lint_feedback else "") if x)
            if combined:
                try:
                    scene_plan = build_scene_plan(
                        channel=channel,
                        script=script,
                        audio_rel_path=audio_rel,
                        total_duration=total_dur,
                        word_timings=word_timings,
                        sentence_windows=sent_windows,
                        llm=llm,
                        extra_guidance=combined,
                    )
                    mix_mp3 = ENGINE_DIR / "public" / audio_rel
                    mix_voice_and_sfx(voice_mp3, scene_plan, work_dir, mix_mp3)
                except Exception as pre_exc:
                    print(f"[{job_id}] Re-coreografia pré-render falhou ({type(pre_exc).__name__}: {pre_exc}); seguindo com o plano atual.")

        attempt_mp4 = out_dir / (f"{job_id}_short_3d.mp4" if attempt == 1 else f"{job_id}_short_3d_a{attempt}.mp4")
        print(f"[{job_id}] 5/6 Renderizando 3D em Three.js + Remotion ({total_dur:.1f}s @ 30fps) [tomada {attempt}/{max_attempts}]...")
        _render_with_remotion(scene_plan, attempt_mp4)

        print(f"[{job_id}] 6/6 Executando Quality Gate 3D (> {MIN_PUBLISH_QUALITY_SCORE:.0f}) [tomada {attempt}/{max_attempts}]...")
        record = _audit_and_bind(attempt_mp4, scene_plan, channel.code, job_id, attempt)
        report = record["report"]
        if report is None:
            # Gate indisponível ou relatório inválido: sem evidência, a tentativa não
            # publishável — registramos sem relatório; decisão final só no tail.
            attempt_records.append({**record, "plan": scene_plan})
            print(f"[{job_id}] Gate indisponível na tomada {attempt} (relatório ausente/inválido) — tomada não publishável.")
            break  # não há gate válido para esta tomada; segue para a decisão final

        # Auto-reparo de câmera se reprovou por tomada obstruída (não consome nova tomada;
        # v10.10: no máximo 1 reparo por tomada — sem loop render+audit infinito)
        if not report.approved_to_publish and report.bad_shot_ids and not repair_used:
            repair_used = True
            print(f"[{job_id}] Auto-reparando ângulo de câmera das tomadas {report.bad_shot_ids}...")
            if _patch_bad_shots(scene_plan, report.bad_shot_ids):
                # Novo render SUBSTITUI o MP4 — o relatório antigo fica imediatamente
                # inválido. Não reutilizamos a aprovação anterior sob nenhuma hipótese.
                _render_with_remotion(scene_plan, attempt_mp4)
                report = None
                record = _audit_and_bind(attempt_mp4, scene_plan, channel.code, job_id, attempt)
                report = record["report"]
                if report is None:
                    # Auditoria pós-reparo não produziu evidência válida -> tentativa bloqueada
                    attempt_records.append({**record, "plan": scene_plan})
                    print(f"[{job_id}] Auditoria pós-reparo indisponível — tomada {attempt} bloqueada (relatório antigo descartado).")
                    break

        print(
            f"[{job_id}] QUALITY GATE 3D [tomada {attempt}/{max_attempts}]: {report.total_score:.2f}/100 "
            f"(Aprovado > {MIN_PUBLISH_QUALITY_SCORE:.0f}? {'SIM' if report.approved_to_publish else 'NÃO'}) | Pilares={report.pillar_scores}"
        )
        if report.fatal_issues:
            print(f"[{job_id}] FALHAS FATAIS: {report.fatal_issues}")
        if report.deductions:
            print(f"[{job_id}] DESCONTOS: {report.deductions}")

        (out_dir / f"quality_report_a{attempt}.json").write_text(json.dumps(asdict(report), indent=2, ensure_ascii=False), encoding="utf-8")
        (out_dir / f"scene_plan_a{attempt}.json").write_text(json.dumps(scene_plan, indent=2, ensure_ascii=False), encoding="utf-8")
        record_leaderboard(report, label=f"{job_id}_3d" if attempt == 1 else f"{job_id}_3d_a{attempt}")

        attempt_records.append({**record, "plan": scene_plan})
        # v10.6: tomada EXCELENTE (e APROVADA) -> para por aqui. Acima deste nível,
        # tentativas extras raramente superam a atual (retornos decrescentes).
        if report.approved_to_publish and report.total_score >= excellent_score:
            print(f"[{job_id}] Nota {report.total_score:.2f} >= {excellent_score:.0f} (excelente, aprovada): publicando esta tomada.")
            break
        audit_feedback = _build_gate_feedback(report)
        if attempt < max_attempts:
            print(f"[{job_id}] Nota {report.total_score:.2f}: gerando a tomada {attempt + 1}/{max_attempts} para buscar o melhor vídeo possível...")

    # Decisão de publicação — EXPLÍCITA e PURE. Nunca publicação incondicional.
    # Ninguém publica sem que exista um relatório válido vinculado ao artefato.
    chosen = pick_publish_attempt(attempt_records)
    decision_summary = publish_decision_summary(attempt_records)

    # Última verificação imediatamente antes da publicação (re-checagem independente),
    # seguida de um snapshot imutável do artefato aprovado. YouTube e redes sociais
    # recebem o MESMO arquivo (o snapshot) — a integridade é conferida antes do upload.
    final_check = None
    snapshot_mp4 = None
    snapshot_sha256 = None
    if chosen is not None:
        final_check = final_publish_check(chosen)
        if final_check["valid"]:
            # Snapshot imutável — copia o artefato aprovado e verifica o hash.
            # Dispensa a possibilidade de qualquer alteração entre a checagem e o upload.
            try:
                snapshot_mp4 = out_dir / f"{job_id}_approved_artifact.mp4"
                shutil.copyfile(Path(chosen["mp4"]), snapshot_mp4)
                # Proteção de best-effort contra alterações acidentais: o snapshot
                # não precisa ser reescrito pela publicação. Permissões não tornam
                # o arquivo absolutamente imutável (um processo com permissões de
                # gravação pode alterá-lo) — a garantia é a re-verificação de hash
                # imediatamente antes de CADA upload (ver _verify_snapshot_for_upload).
                try:
                    os.chmod(snapshot_mp4, 0o444)
                except Exception:
                    print(f"[{job_id}] Aviso: não foi possível aplicar permissões de somente leitura no snapshot (best-effort).")
                snapshot_sha256 = sha256_file(snapshot_mp4)
            except Exception as snap_exc:
                print(f"[{job_id}] Aviso: falhou ao criar snapshot do artefato aprovado ({snap_exc}) — bloqueando.")
                final_check = {"valid": False, "reason": "snapshot_falhou"}
                snapshot_mp4 = None
                snapshot_sha256 = None
            if final_check["valid"] and snapshot_sha256 != (str(chosen.get("audit_sha256") or "").strip().lower()):
                final_check = {"valid": False, "reason": "snapshot_hash_divergente"}
                snapshot_mp4 = None
                snapshot_sha256 = None
        if not final_check["valid"]:
            print(f"[{job_id}] Última verificação antes da publicação FALHOU: {final_check['reason']} — publicação bloqueada.")
            chosen = None

    def _block_and_return(reason: str, final: Optional[Dict[str, Any]], partial_uploads: Optional[List[str]] = None):
        print(f"[{job_id}] DECISÃO DE PUBLICAÇÃO: BLOQUEADO — {reason}.")
        for att in decision_summary["attempts"]:
            print(f"[{job_id}]   tomada {att['attempt']}: {'válida' if att['valid'] else 'BLOQUEADA'} — motivo: {att['reason']}")
        try:
            record_attempted_topic(str(topic.get("topic_key", "")), channel.code, 0.0, str(topic.get("title_en", "")))
        except Exception as att_exc:
            print(f"[{job_id}] Aviso: falhou ao registrar tema tentado: {att_exc}")
        try:
            (out_dir / "publication_decision.json").write_text(json.dumps({
                "job_id": job_id,
                "channel": channel.code,
                "decision": "blocked",
                "recorded_attempts": decision_summary["attempts"],
                "reason": reason,
                "final_check": final,
                "partial_uploads": partial_uploads or [],
                "recorded_at": datetime.now(timezone.utc).isoformat(),
            }, indent=2, ensure_ascii=False), encoding="utf-8")
        except Exception as exc:
            print(f"[{job_id}] Aviso: falhou ao gravar publication_decision.json: {exc}")
        mix_mp3.unlink(missing_ok=True)
        shutil.rmtree(work_dir, ignore_errors=True)
        print(f"[{job_id}] CONCLUÍDO (BLOQUEADO) -> {out_dir}")
        return

    if chosen is None:
        # reason: priorizar o motivo específico do registro de tentativa bloqueada
        # (ex.: auditoria_indisponivel, arquivo_alterado_durante_auditoria) ;
        # fallback para final_check (quando a verificação final falhou) ou o gate genérico.
        first_blocked = next((att for att in (decision_summary.get("attempts") or []) if not att.get("valid")), None)
        _block_and_return(
            str((final_check or {}).get("reason") or (first_blocked or {}).get("reason") or "nenhuma tomada passou com relatório válido e vinculado"),
            final_check,
        )
        return

    # Artefato publicado = snapshot imutável (conteúdo aprovado exato).
    chosen_report = chosen["report"]
    chosen_plan = chosen.get("plan") or scene_plan
    out_mp4 = Path(snapshot_mp4)
    out_mp4_sha256 = snapshot_sha256

    (out_dir / "scene_plan.json").write_text(json.dumps(chosen_plan, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "quality_report.json").write_text(json.dumps(asdict(chosen_report), indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "publication_decision.json").write_text(json.dumps({
        "job_id": job_id,
        "channel": channel.code,
        "decision": "published",
        "attempt": chosen["attempt"],
        "artifact": str(out_mp4),
        "artifact_sha256": out_mp4_sha256,
        "score": chosen_report.total_score,
        "binding_reason": chosen["binding"].get("reason"),
        "recorded_attempts": decision_summary["attempts"],
        "recorded_at": datetime.now(timezone.utc).isoformat(),
    }, indent=2, ensure_ascii=False), encoding="utf-8")

    # v10.5: artifact limpo — remove as outras tomadas (não-publicadas) para não subir "vídeo duplicado"
    # (o record da tomada publica fica intacto — é o artefato original avaliado; o snapshot é o publicado)
    chosen_mp4 = Path(chosen["mp4"])
    for rec in attempt_records:
        if Path(rec["mp4"]) != out_mp4 and Path(rec["mp4"]) != chosen_mp4:
            Path(rec["mp4"]).unlink(missing_ok=True)
            print(f"[{job_id}] Tomada não-publicada removida do artifact (nota {(rec.get('report').total_score if rec.get('report') else None)}): {Path(rec['mp4']).name}")

    # Integridade re-conferida imediatamente antes de CADA upload (YouTube + social).
    # Se a divergência for detectada, bloqueia o upload imediato e registra o motivo —
    # o artefato nunca é declarado publicado sem integridade garantida.
    snapshot_expected = str(chosen.get("audit_sha256") or "").strip().lower()
    integ_youtube = _verify_snapshot_for_upload(snapshot_mp4, snapshot_expected, "youtube")
    if integ_youtube:
        print(f"[{job_id}] Bloqueando upload YouTube: {integ_youtube}")
        _block_and_return(integ_youtube, {"valid": False, "reason": integ_youtube, "stage": "youtube"})
        return
    yt_id = ""
    social_ids: Dict[str, str] = {}
    yt_id = upload_3d_short(
        channel=channel,
        video_path=out_mp4,
        title=script.get("youtube_title", topic.get("title_en", "3D Story")),
        description=script.get("youtube_description", ""),
        tags=channel.default_hashtags,
    ) or ""
    integ_social = _verify_snapshot_for_upload(snapshot_mp4, snapshot_expected, "social")
    if integ_social:
        print(f"[{job_id}] Bloqueando upload social: {integ_social} (partial_uploads=[youtube])")
        _block_and_return(integ_social, {"valid": False, "reason": integ_social, "stage": "social"}, partial_uploads=["youtube"])
        return
    social_ids = {k: (v or "") for k, v in publish_to_social(
        channel.code,
        out_mp4,
        script.get("youtube_title", topic.get("title_en", "3D Story")),
        script.get("youtube_description", ""),
        channel.default_hashtags,
    ).items()}
    _record_history({
        "published_at": datetime.now(timezone.utc).isoformat(),
        "channel": channel.code,
        "topic_key": topic.get("topic_key", ""),
        "title": script.get("youtube_title", ""),
        "score": chosen_report.total_score,
        "fallback": not chosen_report.approved_to_publish,
        "yt_video_id": yt_id,
        "tiktok_publish_id": social_ids.get("tiktok", ""),
        "instagram_post_id": social_ids.get("instagram", ""),
    })
    # v10.11: tema registrado SEMPRE (publicado ou não) -> nunca se repete
    try:
        record_attempted_topic(str(topic.get("topic_key", "")), channel.code, float(chosen_report.total_score), str(topic.get("title_en", "")))
    except Exception as att_exc:
        print(f"[{job_id}] Aviso: falhou ao registrar tema tentado: {att_exc}")

    mix_mp3.unlink(missing_ok=True)
    shutil.rmtree(work_dir, ignore_errors=True)
    print(f"[{job_id}] CONCLUÍDO -> {out_mp4}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Cartoon 3D Auto Factory (Three.js + Remotion)")
    parser.add_argument("--channel", default="all", choices=["en", "pt", "all"])
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    targets = list(CHANNELS.keys()) if args.channel == "all" else [args.channel]
    for code in targets:
        produce_channel(CHANNELS[code], force=args.force)


if __name__ == "__main__":
    main()
