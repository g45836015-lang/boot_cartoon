import argparse
import json
import os
import shutil
import subprocess
import time
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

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

load_dotenv()


def _render_with_remotion(scene_plan: Dict[str, Any], out_mp4: Path) -> None:
    pub_dir = ENGINE_DIR / "public"
    pub_dir.mkdir(parents=True, exist_ok=True)
    (pub_dir / "scene_plan.json").write_text(
        json.dumps(scene_plan, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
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
    fallback_floor = float(os.getenv("MIN_FALLBACK_PUBLISH_SCORE", "88.0"))
    excellent_score = float(os.getenv("EXCELLENT_SCORE", "95.0"))
    attempt_scores: Dict[str, float] = {}
    repair_used = False  # v10.10: auto-reparo de câmera no máximo 1x por run
    best_report, best_mp4, best_plan, audit_feedback = None, None, None, ""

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
        report = _audit_with_retries(attempt_mp4, scene_plan, channel.code, job_id)
        if report is None:
            if best_report is not None:
                print(f"[{job_id}] Gate indisponível na tomada {attempt}; usando a melhor tomada anterior.")
                break
            raise RuntimeError(f"[{job_id}] Quality gate indisponível após 2 tentativas. O MP4 deste run está salvo no artifact 'short-3d-{channel.code}' — nada perdido.")

        # Auto-reparo de câmera se reprovou por tomada obstruída (não consome nova tomada;
        # v10.10: no máximo 1 reparo por tomada — sem loop render+audit infinito)
        if not report.approved_to_publish and report.bad_shot_ids and not repair_used:
            repair_used = True
            print(f"[{job_id}] Auto-reparando ângulo de câmera das tomadas {report.bad_shot_ids}...")
            if _patch_bad_shots(scene_plan, report.bad_shot_ids):
                _render_with_remotion(scene_plan, attempt_mp4)
                report2 = _audit_with_retries(attempt_mp4, scene_plan, channel.code, job_id)
                if report2 is not None:
                    report = report2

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

        attempt_scores[str(attempt_mp4)] = report.total_score
        if best_report is None or report.total_score > best_report.total_score:
            best_report, best_mp4, best_plan = report, attempt_mp4, scene_plan
        if report.total_score >= excellent_score:
            # v10.6: tomada EXCELENTE -> para por aqui. Acima deste nível, tentativas
            # extras raramente superam a atual (retornos decrescentes); economiza ~11 min cada.
            print(f"[{job_id}] Nota {report.total_score:.2f} >= {excellent_score:.0f} (excelente): publicando esta tomada.")
            break
        audit_feedback = _build_gate_feedback(report)
        if attempt < max_attempts:
            print(f"[{job_id}] Nota {report.total_score:.2f} < {excellent_score:.0f}: gerando a tomada {attempt + 1}/{max_attempts} para buscar o melhor vídeo possível...")

    if best_report is None or best_mp4 is None:
        raise RuntimeError(f"[{job_id}] Nenhuma tomada foi auditada com sucesso.")
    report, scene_plan, out_mp4 = best_report, best_plan, best_mp4

    (out_dir / "scene_plan.json").write_text(json.dumps(scene_plan, indent=2, ensure_ascii=False), encoding="utf-8")
    (out_dir / "quality_report.json").write_text(json.dumps(asdict(report), indent=2, ensure_ascii=False), encoding="utf-8")

    # Política v10.11 — SEMPRE PUBLICA: todo run termina com o melhor vídeo publicado
    # (pedido explícito do dono: "sempre que o programa rodar precisa obrigatoriamente
    # postar um vídeo"). Meta 92/piso 88 viram CLASSIFICAÇÃO no histórico, nunca bloqueio.
    publicar = True
    if not report.approved_to_publish:
        print(f"[{job_id}] NOTA ABAIXO DA META ({report.total_score:.2f} < meta {MIN_PUBLISH_QUALITY_SCORE:.0f}; piso {fallback_floor:.0f}) — publicando MESMO ASSIM: todo run publica o melhor vídeo produzido.")

    # v10.5: artifact limpo — quando uma tomada é publicada, remove os MP4s rejeitados
    # (abaixo do piso) para não subir "vídeo duplicado" junto. Se NADA for publicado,
    # mantém todos os MP4s no artifact para revisão manual.
    if publicar:
        for mp4_path, sc in list(attempt_scores.items()):
            if mp4_path != str(out_mp4):
                Path(mp4_path).unlink(missing_ok=True)
                print(f"[{job_id}] Tomada não-publicada removida do artifact (nota {sc:.2f}): {Path(mp4_path).name}")

    yt_id = ""
    social_ids: Dict[str, str] = {}
    if publicar:
        yt_id = upload_3d_short(
            channel=channel,
            video_path=out_mp4,
            title=script.get("youtube_title", topic.get("title_en", "3D Story")),
            description=script.get("youtube_description", ""),
            tags=channel.default_hashtags,
        ) or ""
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
            "score": report.total_score,
            "fallback": not report.approved_to_publish,
            "yt_video_id": yt_id,
            "tiktok_publish_id": social_ids.get("tiktok", ""),
            "instagram_post_id": social_ids.get("instagram", ""),
        })
        # v10.11: tema registrado SEMPRE (publicado ou não) -> nunca se repete,
        # e o dedupe encontra em ambas as fontes (posted_history + attempted_topics)
        try:
            record_attempted_topic(str(topic.get("topic_key", "")), channel.code, float(report.total_score), str(topic.get("title_en", "")))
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
