"""EVENTO 7 — ARQUEIRO ACERTA NO ALVO DISTANTE (plano DETERMINÍSTICO, sem LLM).

Sequência obrigatória (narrativa):
    alvo_em_repouso → arqueiro_aproxima → posicionado_na_mira → mira_carregando →
    arco_lançado → impacto_no_alvo → arqueiro_respira → estado_final_acertado

Narrativa em pré-clareza:
    - O alvo fica de pé ao fundo na plantação de treino; o arqueiro entra caminhando.
    - O arqueiro posiciona-se a uma distância segura, carrega o arco (mão do arco
      estendida, mão da corda puxando) e dispara.
    - A flecha viaja da mão do arco até o centro do alvo; o alvo reage (ressalto +
      oscilação decaindo + brilho no impacto).
    - Ao final, a flecha permanece EMBUTIDA no alvo e o arqueiro relaxa — o estado
      final dura até o fim do vídeo.

O plano é UM shot de abordagem (caminhada) + UM shot de ação (mira/lançamento) — mesmo
esqueleto multshot dos demais eventos. As posições nos bordes da junção são IDÊNTICAS.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

STEPS = (
    "alvo_em_repouso",
    "arqueiro_aproxima",
    "posicionado_na_mira",
    "mira_carregada",
    "arco_lançado",
    "impacto_no_alvo",
    "arqueiro_respira",
    "estado_final_acertado",
)

STEP_INTENT = {
    "alvo_em_repouso": "target standing on the shooting lane at night — arrow not yet present",
    "arqueiro_aproxima": "archer walks toward the shooting position — legible stride",
    "posicionado_na_mira": "archer arrives at the shooting position — arrival reads as stationary",
    "mira_carregada": "archer draws the bow — left arm extended, string pulled — anticipation",
    "arco_lançado": "the arrow flies from the string to the target — flight legible",
    "impacto_no_alvo": "the arrow lands in the target — sway, flash, visible impact",
    "arqueiro_respira": "archer relaxes the bow — string slack, embedded arrow still in target",
    "estado_final_acertado": "archer at rest with embedded arrow — warm light, steady state",
}

# Archetypes usados no plano (espelha Props3D.ts)
ARROW_ARCHETYPE = "training_arrow"
TARGET_ARCHETYPE = "training_target"
ARCHETYPES_SUPPORTED = (
    "liquid_wave", "giant_barrel", "collapsible_building", "quadruped_animal",
    "wheeled_carriage", "wood_bridge", "medieval_tower", "campfire",
    "anvil_forge", "heavy_gate", "training_arrow", "training_target", "creature_beast",
)

# --------------------------------------------------------------------------
# Coreografia (tempo ABSOLUTO em segundos, no vídeo)
# --------------------------------------------------------------------------
ARRIVAL_TIME = 2.0                   # arqueiro chega na mira
ARROW_LAUNCH_LOCAL = 1.45            # lançamento local ao shot 2
ARROW_FLIGHT = 1.45                   # duração do voo — segundos (voo percetível)
TARGET_HIT_LOCAL = ARROW_LAUNCH_LOCAL + ARROW_FLIGHT   # impacto local ao shot 2
ARROW_LAUNCH_SEC = ARRIVAL_TIME + ARROW_LAUNCH_LOCAL   # absoluto
TARGET_HIT_SEC = ARRIVAL_TIME + TARGET_HIT_LOCAL       # absoluto

# Geometria da cena (world coordinates)
TARGET_POS = [0.0, 0.0, -0.45]
ARCHER_START = [-1.10, 0.0, 1.30]
ARCHER_ARRIVAL = [0.0, 0.0, 1.10]
ARCHER_ROT_Y = 3.14159265            # frente do alvo (olha para −z world)
CAM_TARGET = [0.0, 1.12, 0.20]

# Mundo — campo de tiro à noite (escurecido, cercada, luz fria de lua)
TRAINING_WORLD = {
    "atmosphere": {
        "skyColor": "#0d1017",
        "fogColor": "#12161f",
        "fogDensity": 0.022,
        "ambientColor": "#404a56",
        "directionalColor": "#cdd7e6",
        "isIndoor": True,
    },
    "ground": {
        "surfaceType": "stone",
        "primaryColor": "#22262d",
        "secondaryColor": "#1a1e24",
        "pattern": "stone_floor",
    },
    "perimeterScatter": [
        {"shapeType": "building_block", "color": "#2e333c", "secondaryColor": "#242932",
         "count": 4, "minScale": 0.9, "maxScale": 1.5, "distribution": "both_sides"},
        {"shapeType": "rock_formation", "color": "#282c33", "secondaryColor": "#1f232a",
         "count": 6, "minScale": 0.9, "maxScale": 1.15, "distribution": "both_sides"},
    ],
}

# Janelas narrativas (ids na ordem obrigatória)
STEP_WINDOWS = (
    ("alvo_em_repouso", 0.0, 1.3),
    ("arqueiro_aproxima", 1.1, 2.25),
    ("posicionado_na_mira", 1.95, 2.75),
    ("mira_carregada", 2.6, 3.7),
    ("arco_lançado", 3.35, 5.0),
    ("impacto_no_alvo", 4.75, 5.8),
    ("arqueiro_respira", 5.6, 7.6),
    ("estado_final_acertado", 6.8, 11.95),
)


def _arrow_spec(shot_start: float) -> Dict[str, Any]:
    """Arqueiro spawn da flecha na string do arco — alvo no centro do disco."""
    def lt(absolute: float) -> float:
        return round(absolute - shot_start, 3)

    # spawn na mão/corda do arco: altura do alvo-mas não — na altura da MÃO do arco
    arrow_spawn = [0.51, 1.32, 0.52]
    target_center = [0.0, 1.18, TARGET_POS[2]]
    delta = [round(target_center[0] - arrow_spawn[0], 3),
             round(target_center[1] - arrow_spawn[1], 3),
             round(target_center[2] - arrow_spawn[2], 3)]
    return {
        "type": "custom_3d",
        "shape": ARROW_ARCHETYPE,
        "position": arrow_spawn,
        "animate": "none",
        "triggerSec": -1.0,
        "arrowStartSec": lt(ARROW_LAUNCH_SEC),
        "arrowFlightSec": ARROW_FLIGHT,
        "arrowDelta": delta,
        "scale": 1.0,
    }


def _target_spec(shot_start: float) -> Dict[str, Any]:
    def lt(absolute: float) -> float:
        return round(absolute - shot_start, 3)

    return {
        "type": "custom_3d",
        "shape": TARGET_ARCHETYPE,
        "position": list(TARGET_POS),
        "animate": "none",
        "triggerSec": -1.0,
        "targetHitSec": lt(TARGET_HIT_SEC),
        "scale": 1.0,
    }


def build_training_arrow_target_plan(total_duration_sec: float = 12.0) -> Dict[str, Any]:
    """Plano: shot 1 (walk) + shot 2 (mira/lançamento). Junção contínua (posição/câmera nos bordes idênticas)."""
    dur = float(total_duration_sec)
    shot1_end = ARRIVAL_TIME

    shots = [
        {
            "id": 1,
            "startSec": 0.0,
            "endSec": shot1_end,
            "narrationText": "Um arqueiro se aproxima do alvo de treino.",
            "environment": "battlefield",
            "lightingMood": "cool_night",
            "cameraMove": "wide_establishing",
            "cameraTarget": list(CAM_TARGET),
            "cameraStartPos": [6.15, 2.75, 3.00],
            "cameraEndPos": [5.35, 2.45, 2.45],
            "worldSpec": copy.deepcopy(TRAINING_WORLD),
            "props": [_target_spec(0.0), _arrow_spec(0.0)],
            "characters": [
                {
                    "characterId": "archer",
                    "position": list(ARCHER_START),
                    "walkEndPosition": list(ARCHER_ARRIVAL),
                    "rotationY": ARCHER_ROT_Y,
                    "gesture": "walk",
                    "expression": "determined",
                },
            ],
            "crowds": [],
            "infoProps": [],
            "sfxEvents": [],
        },
        {
            "id": 2,
            "startSec": shot1_end,
            "endSec": dur,
            "narrationText": "O arqueiro carrega o arco, dispara e acertá o alvo.",
            "environment": "battlefield",
            "lightingMood": "cool_night",
            "cameraMove": "wide_establishing",
            "cameraTarget": list(CAM_TARGET),
            "cameraStartPos": [5.35, 2.45, 2.45],
            "cameraEndPos": [4.70, 2.10, 1.45],
            "worldSpec": copy.deepcopy(TRAINING_WORLD),
            "props": [_target_spec(shot1_end), _arrow_spec(shot1_end)],
            "characters": [
                {
                    "characterId": "archer",
                    "position": list(ARCHER_ARRIVAL),
                    "rotationY": ARCHER_ROT_Y,
                    "gesture": "aim_arrow",
                    "expression": "determined",
                    "expressionAlt": "happy",
                    "expressionAltSec": 5.3,
                    "heldProp": "bow",
                    "heldHand": "left",
                },
            ],
            "crowds": [],
            "infoProps": [],
            "sfxEvents": [],
        },
    ]

    catalog = [
        {
            "id": "archer",
            "role": "archer",
            "shirtColor": "#4a5d3a",
            "pantsColor": "#2e2b22",
            "skinColor": "#caa07a",
            "outfitStyle": "casual",
            "accessories": ["cap"],
            "scale": 1.0,
        },
    ]

    steps = []
    for sid, t0, t1 in STEP_WINDOWS:
        steps.append({"id": sid, "startSec": t0, "endSec": min(t1, dur), "intent": STEP_INTENT[sid]})

    return {
        "title": "Arqueiro acerta no alvo",
        "language": "pt",
        "fps": 30,
        "width": 1080,
        "height": 1920,
        "durationSec": dur,
        "audioFile": "",
        "wordTimings": [],
        "charactersCatalog": catalog,
        "shots": shots,
        "event": {
            "id": "training_arrow_target",
            "steps": steps,
            "required_archetypes": [ARROW_ARCHETYPE, TARGET_ARCHETYPE],
            "timing_markers": {
                "arrivalSec": ARRIVAL_TIME,
                "launchSec": ARROW_LAUNCH_SEC,
                "flightSec": ARROW_FLIGHT,
                "hitSec": TARGET_HIT_SEC,
                "totalPhases": 3,
            },
        },
    }


def validate_training_arrow_target_plan(plan: Dict[str, Any]) -> Dict[str, Any]:
    problems: List[str] = []
    warnings: List[str] = []

    if not isinstance(plan, dict):
        return {"valid": False, "problems": ["plano não é um dict"], "warnings": warnings}
    event = plan.get("event") or {}
    markers = event.get("timing_markers") or {}
    steps = event.get("steps") or []
    total = float(plan.get("durationSec") or 0.0)

    # 1. Estrutura
    if not isinstance(event.get("id"), str) or not event.get("id"):
        problems.append("event.id ausente")
    if event.get("id") != "training_arrow_target":
        problems.append(f"event.id inesperado: {event.get('id')!r}")
    if not isinstance(steps, list) or len(steps) != len(STEPS):
        problems.append(f"event.steps deve ter {len(STEPS)} etapas: {len(steps)} encontrada(s)")
    else:
        for i, (sid, _) in enumerate(zip(STEPS, steps)):
            if steps[i].get("id") != sid:
                problems.append(f"etapa {i}: id {steps[i].get('id')!r} != esperado {sid!r}")
        for s in steps:
            if float(s.get("startSec", 0)) >= float(s.get("endSec", 0)):
                problems.append(f"etapa {s.get('id')}: startSec > endSec")
        for i in range(1, len(steps)):
            if float(steps[i]["startSec"]) < float(steps[i - 1]["startSec"]):
                problems.append("janelas de passos fora de ordem (crescente)")

    # 2. Timing markers
    arrival = float(markers.get("arrivalSec") or 0.0)
    launch = float(markers.get("launchSec") or 0.0)
    hit = float(markers.get("hitSec") or 0.0)
    flight = float(markers.get("flightSec") or 0.0)
    if not (launch > arrival):
        problems.append("lançamento deve ocorrer depois da chegada")
    if not (flight > 0.0):
        problems.append("flightSec deve ser > 0")
    if abs((launch + flight) - hit) > 0.01:
        problems.append("hitSec deve coincidir com launchSec + flightSec")
    if not (hit < total):
        problems.append("hitSec deve ser < durationSec")
    if not (arrival < total):
        problems.append("arrivalSec deve ser < durationSec")

    # 3. Archetypes
    required = event.get("required_archetypes") or []
    for arch in (ARROW_ARCHETYPE, TARGET_ARCHETYPE):
        if arch not in required:
            problems.append(f"required_archetypes deve incluir {arch}")
    if any(a not in ARCHETYPES_SUPPORTED for a in required):
        problems.append("archetype não suportado no preview")

    # 4. Shots/junção
    shots = plan.get("shots") or []
    if len(shots) != 2:
        problems.append(f"esperado 2 shots, encontrado {len(shots)}")
    else:
        if shots[0].get("endSec") != shots[1].get("startSec"):
            problems.append("shots 1→2 não são contínuos (endSec != startSec)")
        if float(shots[0].get("startSec") or 0) > 0.0:
            problems.append("shot 1 deve começar em 0")
        if float(shots[-1].get("endSec") or 0) != total:
            problems.append("último shot não alcança a duração total")
        cam0 = shots[0].get("cameraEndPos")
        cam1 = shots[1].get("cameraStartPos")
        if cam0 and cam1 and [round(v, 3) for v in cam0] != [round(v, 3) for v in cam1]:
            warnings.append("câmera na junção 1→2 não idêntica (transição suavizada)")
        c_walk = shots[0].get("characters") or []
        c_push = shots[1].get("characters") or []
        if not c_walk or not c_push:
            problems.append("shots 1 e 2 devem ter o arqueiro")
        else:
            cp0 = c_walk[0]
            cp1 = c_push[0]
            if cp0.get("characterId") != "archer" or cp1.get("characterId") != "archer":
                problems.append("arqueiro deve usar id 'archer' nos dois shots")
            if cp0.get("gesture") != "walk":
                problems.append("arqueiro shot 1 deve caminhar")
            if cp1.get("gesture") != "aim_arrow":
                problems.append("arqueiro shot 2 deve mirar/disparar (aim_arrow)")
            pos1 = cp1.get("position")
            if cp0.get("walkEndPosition") and pos1 and [round(v, 3) for v in cp0["walkEndPosition"]] != [round(v, 3) for v in pos1]:
                problems.append("posição do arqueiro não contínua na junção 1→2")

    # 5. Arrow/target specs
    for s in shots:
        has_arrow = False
        has_target = False
        for p in s.get("props") or []:
            if p.get("shape") == ARROW_ARCHETYPE:
                has_arrow = True
                launch = p.get("arrowStartSec")
                flight = p.get("arrowFlightSec")
                delta = p.get("arrowDelta")
                if launch is None or flight is None or delta is None:
                    problems.append(f"arrow spec shot {s.get('id')}: tempos/deslocamento ausentes")
                    continue
                if not (float(launch) >= 0.0):
                    problems.append("arrowStartSec deve ser >= 0")
                if not (float(flight) > 0.0):
                    problems.append("arrowFlightSec deve ser > 0")
                if len(delta) != 3:
                    problems.append("arrowDelta deve ter 3 componentes")
            if p.get("shape") == TARGET_ARCHETYPE:
                has_target = True
                hit = p.get("targetHitSec")
                if hit is None:
                    problems.append(f"target spec shot {s.get('id')}: targetHitSec ausente")
                elif float(hit) < 0:
                    problems.append("targetHitSec deve ser >= 0")
        if not has_arrow:
            problems.append(f"shot {s.get('id')} deve ter prop training_arrow")
        if not has_target:
            problems.append(f"shot {s.get('id')} deve ter prop training_target")

    # 6. Cobertura das janelas (total)
    for s in steps:
        if s.get("endSec") is None or s.get("startSec") is None:
            problems.append(f"etapa {s.get('id')} sem janelas")
    if not steps or float(steps[0].get("startSec", 0)) > 0.5:
        problems.append("primeiro passo deve começar perto de 0")
    if steps and float(steps[-1].get("endSec", 0)) < total - 0.1:
        warnings.append("último passo não chega ao fim do vídeo (estado final truncamento)")

    # 7. Mundo verificado
    for s in shots:
        atm = (s.get("worldSpec") or {}).get("atmosphere") or {}
        if not atm.get("skyColor"):
            problems.append("worldSpec.atmosphere.skyColor ausente")
        gnd = (s.get("worldSpec") or {}).get("ground") or {}
        if not gnd.get("primaryColor"):
            problems.append("worldSpec.ground.primaryColor ausente")

    warnings.append("plano validado em nível estrutural — evidência visual REAL requer render (remotion render)")
    return {"valid": not problems, "problems": problems, "warnings": warnings}


def build_and_validate(total_duration_sec: float = 12.0) -> Dict[str, Any]:
    plan = build_training_arrow_target_plan(total_duration_sec=total_duration_sec)
    v = validate_training_arrow_target_plan(plan)
    return {"plan": plan, "validation": v}


def render_training_arrow_target_video(
    out_mp4=None,
    browser_executable=None,
    al2023_lib=None,
    fonts_path=None,
    quiet: bool = False,
):
    import os
    import subprocess

    plan = build_training_arrow_target_plan()
    validation = validate_training_arrow_target_plan(plan)
    if not validation["valid"]:
        raise RuntimeError("Plano do evento inválido: " + "; ".join(validation["problems"]))

    root = Path(__file__).resolve().parent.parent
    engine_dir = root / "engine_3d"
    pub_dir = engine_dir / "public"
    pub_dir.mkdir(parents=True, exist_ok=True)
    props_file = pub_dir / "training_arrow_target_event_props.json"
    props_file.write_text(json.dumps({"plan": plan}, indent=2, ensure_ascii=False), encoding="utf-8")

    env = dict(os.environ)
    chromium = browser_executable or env.get("REMOTION_BROWSER_EXECUTABLE", "/tmp/chromium")
    lib_dir = al2023_lib or env.get("REMOTION_AL2023_LIB", "/tmp/al2023/lib")
    fonts = fonts_path or env.get("REMOTION_FONTS_PATH", "/tmp/fonts")
    env["LD_LIBRARY_PATH"] = lib_dir + (":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
    env["FONTCONFIG_PATH"] = fonts
    env.setdefault("HOME", "/tmp")

    out_mp4 = Path(out_mp4) if out_mp4 else (root / "output" / "event_training_arrow_target.mp4")
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    remotion_bin = engine_dir / "node_modules" / ".bin" / "remotion"
    cmd = [
        str(remotion_bin), "render", "src/index.ts", "Cartoon3DShort",
        str(out_mp4.resolve()),
        "--gl=swangle", "--concurrency=2", "--image-format=jpeg", "--jpeg-quality=95",
        "--timeout=90000", "--log=error", f"--props={props_file}",
        f"--browser-executable={chromium}",
    ]
    if not quiet:
        print(f"[training_arrow_target_event] render -> {out_mp4}")
    subprocess.run(cmd, cwd=str(engine_dir), check=True, env=env)
    return {"mp4": out_mp4, "plan": plan, "validation": validation}


def capture_evidence_frames(timestamp_sec: List[float], out_dir=None, browser_executable=None, quiet: bool = False):
    import os
    import subprocess

    plan = build_training_arrow_target_plan()
    root = Path(__file__).resolve().parent.parent
    engine_dir = root / "engine_3d"
    out_dir = Path(out_dir) if out_dir else (root / "evidence" / "event_training_arrow_target" / "frames")
    out_dir.mkdir(parents=True, exist_ok=True)
    props_file = engine_dir / "public" / "training_arrow_target_event_props.json"
    props_file.write_text(json.dumps({"plan": plan}, indent=2, ensure_ascii=False), encoding="utf-8")

    env = dict(os.environ)
    chromium = browser_executable or env.get("REMOTION_BROWSER_EXECUTABLE", "/tmp/chromium")
    lib_dir = env.get("REMOTION_AL2023_LIB", "/tmp/al2023/lib")
    fonts = env.get("REMOTION_FONTS_PATH", "/tmp/fonts")
    env["LD_LIBRARY_PATH"] = lib_dir + (":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
    env["FONTCONFIG_PATH"] = fonts
    env.setdefault("HOME", "/tmp")

    remotion_bin = engine_dir / "node_modules" / ".bin" / "remotion"
    written: List[Path] = []
    for ts in timestamp_sec:
        frame_idx = int(round(ts * 30))
        out_png = out_dir / f"frame_{ts:.1f}s.png"
        cmd = [
            str(remotion_bin), "still", "src/index.ts", "Cartoon3DShort",
            str(out_png.resolve()), f"--frame={frame_idx}", "--gl=swangle",
            "--log=error", f"--props={props_file}", f"--browser-executable={chromium}",
        ]
        if not quiet:
            print(f"[training_arrow_target_event] frame {frame_idx} ({ts}s) -> {out_png}")
        subprocess.run(cmd, cwd=str(engine_dir), check=True, env=env)
        written.append(out_png)
    return written


def main_cli(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Evento visual: arqueiro acerta no alvo")
    parser.add_argument("--skip-render", action="store_true", help="só valida o plano e grava o plano JSON")
    parser.add_argument("--out", default=None, help="caminho do MP4 de saída")
    parser.add_argument("--browser-executable", default=None)
    args = parser.parse_args(argv)

    if args.skip_render:
        res = build_and_validate()
        plan = res["plan"]
        root = Path(__file__).resolve().parent.parent
        evidence = root / "evidence" / "event_training_arrow_target"
        evidence.mkdir(parents=True, exist_ok=True)
        (evidence / "scene_plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
        (evidence / "validation.json").write_text(json.dumps(res["validation"], indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[training_arrow_target_event] valid: {res['validation']['valid']}")
        for p in res["validation"]["problems"]:
            print(f"  - {p}")
        return 0 if res["validation"]["valid"] else 1

    out = render_training_arrow_target_video(out_mp4=args.out, browser_executable=args.browser_executable)
    print(f"[training_arrow_target_event] done -> {out['mp4']}")
    return 0


if __name__ == "__main__":
    import sys
    raise SystemExit(main_cli(sys.argv[1:]))
