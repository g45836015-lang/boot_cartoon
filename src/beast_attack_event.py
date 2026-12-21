"""EVENTO 8 — BESTA ATACAR/ASSUSTAR O VIAJANTE (plano DETERMINÍSTICO, sem LLM).

Sequência obrigatória (narrativa):
    viajante_repouso → besta_aproxima → viajante_atraido → besta_prepara →
    besta_investe → viajante_desfalece → besta_recupera → estado_final_inseguro

Narrativa:
    - Um viajante pacificamente caminha/permanece em campo à noite; a besta espreita pela
      escuridão, aproxima-se em ponta de dedos, para diante do viajante e prepara a
      investida (corpo abaixa, cauda se enrosca, cabeça baixa).
    - Quando a besta investe, o viajante contrai o choque e desfalece (queda).
    - A besta recupera e fica olhando calmamente — o final fica suspenso nesse desgaste.

Estrutura: UM shot de aproximação + UM shot de ataque — junção com posições/câmera iguais
(repeats heavy_gate/training_arrow pattern). Timing markers: approachEnd, prep, lunge, recover.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

STEPS = (
    "viajante_repouso",
    "besta_aproxima",
    "viajante_atraido",
    "besta_prepara",
    "besta_investe",
    "viajante_desfalece",
    "besta_recupera",
    "estado_final_inseguro",
)

STEP_INTENT = {
    "viajante_repouso": "traveler calm in the field, beast unseen in the dark",
    "besta_aproxima": "beast slides in from the shadows, head down, legs tripod",
    "viajante_atraido": "traveler notices the silhouette, freezes, shock expression",
    "besta_prepara": "beast drops to a crouch, tail curls, head descends — tension",
    "besta_investe": "beast lunges toward the traveler",
    "viajante_desfalece": "traveler takes the brunt of the lunge and falls",
    "besta_recupera": "beast recovers, breaths, head rises slowly",
    "estado_final_inseguro": "traveler flat on the ground, beast breathing calmly — ominous still",
}

# Archetypes usados no plano (espelha Props3D.ts)
CREATURE_ARCHETYPE = "creature_beast"
ARCHETYPES_SUPPORTED = (
    "liquid_wave", "giant_barrel", "collapsible_building", "quadruped_animal",
    "wheeled_carriage", "wood_bridge", "medieval_tower", "campfire",
    "anvil_forge", "heavy_gate", "training_arrow", "training_target", "creature_beast",
)

# --------------------------------------------------------------------------
# Coreografia (tempo ABSOLUTO em segundos, no vídeo)
# --------------------------------------------------------------------------
SHOT2_START = 2.55                 # shot 2 começa — o viajante já parou
APPROACH_END = 2.00                # besta chega a âncora (shot 1)
PREP_LOCAL = 0.35                  # crouch começa (local shot 2)
LUNGE_LOCAL = 1.05                 # lunge (local shot 2)
LUNGE_EXT = 0.18                   # extensão do lunge (world offsets)
RECOVER_END_LOCAL = 1.05 + 0.24 + 0.30 + 0.72  # lunge + hold + recover (local shot 2)
LUNGE_ABS = SHOT2_START + LUNGE_LOCAL
FALL_ABS = SHOT2_START + 1.32      # viajante cai (knockdown fall)

# Geometria da cena (world coordinates)
CREATURE_POS = [-0.75, 0.0, 0.10]
TRAVELER_START = [1.50, 0.0, 0.55]
TRAVELER_ARRIVAL = [1.15, 0.0, 0.40]
TRAVELER_ROT_Y = -1.5708           # frente para a besta (world −x)
CAM_TARGET = [-0.15, 0.85, 0.10]

# Mundo — campo noturno (céu de lua, chão frio, pinheiros ao fundo)
FIELD_WORLD = {
    "atmosphere": {
        "skyColor": "#0c0f1a",
        "fogColor": "#12161f",
        "fogDensity": 0.022,
        "ambientColor": "#3a4458",
        "directionalColor": "#b9c8e0",
        "isIndoor": True,
    },
    "ground": {
        "surfaceType": "dirt",
        "primaryColor": "#26251f",
        "secondaryColor": "#1e1d18",
        "pattern": "plain",
    },
    "perimeterScatter": [
        {"shapeType": "pine_tree", "color": "#16241c", "secondaryColor": "#101a14",
         "count": 7, "minScale": 0.8, "maxScale": 1.35, "distribution": "horizon_ring"},
        {"shapeType": "rock_formation", "color": "#282c33", "secondaryColor": "#1f232a",
         "count": 4, "minScale": 0.7, "maxScale": 1.2, "distribution": "both_sides"},
    ],
}

# Janelas narrativas (ids na ordem obrigatória)
STEP_WINDOWS = (
    ("viajante_repouso", 0.0, 1.30),
    ("besta_aproxima", 1.15, 2.55),
    ("viajante_atraido", 2.40, 3.55),
    ("besta_prepara", 2.85, 3.55),
    ("besta_investe", 3.50, 4.05),
    ("viajante_desfalece", 3.55, 4.90),
    ("besta_recupera", 3.90, 4.95),
    ("estado_final_inseguro", 4.80, 11.95),
)


def _creature_spec(shot_start: float, with_approach: bool) -> Dict[str, Any]:
    spec: Dict[str, Any] = {
        "type": "custom_3d",
        "shape": CREATURE_ARCHETYPE,
        "position": list(CREATURE_POS),
        "rotationY": 0.0,
        "animate": "none",
        "triggerSec": -1.0,
        "prepSec": PREP_LOCAL,
        "lungeSec": LUNGE_LOCAL,
        "lungeExt": LUNGE_EXT,
        "scale": 0.85,
    }
    if with_approach:
        # shot 1: besta chega à âncora (aproximação)
        spec["approachEndSec"] = APPROACH_END
        spec["approachStartOffset"] = 2.9
    else:
        # shot 2: besta já ancorada — approachLength instantânea
        spec["approachEndSec"] = 0.001
        spec["approachStartOffset"] = 0.0
    return spec


def build_beast_attack_plan(total_duration_sec: float = 12.0) -> Dict[str, Any]:
    dur = float(total_duration_sec)

    shots = [
        {
            "id": 1,
            "startSec": 0.0,
            "endSec": SHOT2_START,
            "narrationText": "O viajante percorre o campo à noite — a besta se aproxima na escuridão.",
            "environment": "battlefield",
            "lightingMood": "cool_night",
            "cameraMove": "wide_establishing",
            "cameraTarget": list(CAM_TARGET),
            "cameraStartPos": [-0.15, 2.15, 8.70],
            "cameraEndPos": [-0.15, 2.05, 8.42],
            "worldSpec": copy.deepcopy(FIELD_WORLD),
            "props": [_creature_spec(0.0, with_approach=True)],
            "characters": [
                {
                    "characterId": "traveler",
                    "position": list(TRAVELER_START),
                    "walkEndPosition": list(TRAVELER_ARRIVAL),
                    "rotationY": TRAVELER_ROT_Y,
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
            "startSec": SHOT2_START,
            "endSec": dur,
            "narrationText": "A besta se aproxima, prepara a investida e ataca o viajante.",
            "environment": "battlefield",
            "lightingMood": "cool_night",
            "cameraMove": "wide_establishing",
            "cameraTarget": list(CAM_TARGET),
            "cameraStartPos": [-0.15, 2.05, 8.42],
            "cameraEndPos": [-0.15, 1.92, 7.98],
            "worldSpec": copy.deepcopy(FIELD_WORLD),
            "props": [_creature_spec(SHOT2_START, with_approach=False)],
            "characters": [
                {
                    "characterId": "traveler",
                    "position": list(TRAVELER_ARRIVAL),
                    "rotationY": TRAVELER_ROT_Y,
                    "gesture": "knockdown_victim",
                    "expression": "determined",
                    "expressionAlt": "shocked",
                    "expressionAltSec": 3.79,
                },
            ],
            "crowds": [],
            "infoProps": [],
            "sfxEvents": [],
        },
    ]

    catalog = [
        {
            "id": "traveler",
            "role": "traveler",
            "shirtColor": "#4a4035",
            "pantsColor": "#2a2620",
            "skinColor": "#c8956c",
            "outfitStyle": "casual",
            "accessories": ["scarf"],
            "scale": 0.85,
        },
    ]

    steps = []
    for sid, t0, t1 in STEP_WINDOWS:
        steps.append({"id": sid, "startSec": t0, "endSec": min(t1, dur), "intent": STEP_INTENT[sid]})

    return {
        "title": "Besta assalta o viajante",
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
            "id": "beast_attack",
            "steps": steps,
            "required_archetypes": [CREATURE_ARCHETYPE],
            "timing_markers": {
                "shot2StartSec": SHOT2_START,
                "approachEndSec": APPROACH_END,
                "prepLocalSec": PREP_LOCAL,
                "lungeSec": LUNGE_ABS,
                "lungeExt": LUNGE_EXT,
                "fallSec": FALL_ABS,
                "recoverEndSec": SHOT2_START + RECOVER_END_LOCAL,
                "totalPhases": 3,
            },
        },
    }


def validate_beast_attack_plan(plan: Dict[str, Any]) -> Dict[str, Any]:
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
    if event.get("id") != "beast_attack":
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
    approach_end = float(markers.get("approachEndSec") or 0.0)
    lunge = float(markers.get("lungeSec") or 0.0)
    fall = float(markers.get("fallSec") or 0.0)
    if not (approach_end < SHOT2_START):
        problems.append("approachEndSec deve terminar antes do shot 2 (2.55s)")
    if not (lunge > 2.0):
        problems.append("lungeSec deve sair após a aproximação")
    if not (fall > lunge):
        problems.append("fallSec deve ocorrer depois do lunge")
    if not (fall < total):
        problems.append("fallSec deve ser < durationSec")

    # 3. Archetypes
    required = event.get("required_archetypes") or []
    if CREATURE_ARCHETYPE not in required:
        problems.append(f"required_archetypes deve incluir {CREATURE_ARCHETYPE}")
    if any(a not in ARCHETYPES_SUPPORTED for a in required):
        problems.append("archetype não suportado no preview")

    # 4. Shots/junção
    shots = plan.get("shots") or []
    if len(shots) != 2:
        problems.append(f"esperado 2 shots, encontrado {len(shots)}")
    else:
        if shots[0].get("endSec") != shots[1].get("startSec"):
            problems.append("shots 1→2 não são contínuos (endSec != startSec)")
        if shots[0].get("id") != 1:
            problems.append("primeiro shot deve ser o id 1")
        if abs(float(shots[0].get("startSec") or 0) - 0.0) > 1e-6:
            problems.append("shot 1 deve começar em 0")
        if abs(float(shots[1].get("endSec") or 0) - total) > 1e-6:
            problems.append("último shot não alcança a duração total")
        cam0 = shots[0].get("cameraEndPos")
        cam1 = shots[1].get("cameraStartPos")
        if cam0 and cam1 and [round(v, 3) for v in cam0] != [round(v, 3) for v in cam1]:
            problems.append("câmera na junção 1→2 deve ser idêntica")
        c_walk = shots[0].get("characters") or []
        c_strike = shots[1].get("characters") or []
        if not c_walk or not c_strike:
            problems.append("shots 1 e 2 devem ter o viajante")
        else:
            cp0, cp1 = c_walk[0], c_strike[0]
            if cp0.get("characterId") != "traveler" or cp1.get("characterId") != "traveler":
                problems.append("viajante deve usar id 'traveler' nos dois shots")
            if cp0.get("gesture") != "walk":
                problems.append("shot 1 deve caminhar")
            if cp1.get("gesture") != "knockdown_victim":
                problems.append("shot 2 deve ser knockdown_victim (viajante desfalece na investida)")
            pos1 = cp1.get("position")
            if cp0.get("walkEndPosition") and pos1 and [round(v, 3) for v in cp0["walkEndPosition"]] != [round(v, 3) for v in pos1]:
                problems.append("posição do viajante não contínua na junção 1→2")

    # 5. Creature specs (creature_beast) em todos os shots
    for s in shots:
        has_beast = False
        for p in s.get("props") or []:
            if p.get("shape") == CREATURE_ARCHETYPE:
                has_beast = True
                prep = p.get("prepSec")
                lunge = p.get("lungeSec")
                lunge_ext = p.get("lungeExt")
                if prep is None or lunge is None or lunge_ext is None:
                    problems.append(f"creature spec shot {s.get('id')}: prep/lunge/lungeExt ausentes")
                else:
                    if float(prep) < 0.0 or float(lunge) < 0.0:
                        problems.append("creature spec: prep/lunge não podem ser negativos")
                    if float(lunge) <= float(prep):
                        problems.append("creature spec: lunge deve ocorrer depois da prep")
                    if float(lunge_ext) <= 0.0:
                        problems.append("creature spec: lungeExt deve ser > 0")
        if not has_beast:
            problems.append(f"shot {s.get('id')} deve ter prop {CREATURE_ARCHETYPE}")

    # 6. Cobertura das janelas
    if steps and float(steps[0].get("startSec", 0)) > 0.5:
        problems.append("primeiro passo deve começar perto de 0")
    if not steps or float(steps[-1].get("endSec", 0)) < total - 0.2:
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
    plan = build_beast_attack_plan(total_duration_sec=total_duration_sec)
    v = validate_beast_attack_plan(plan)
    return {"plan": plan, "validation": v}


def render_beast_attack_video(
    out_mp4=None,
    browser_executable=None,
    al2023_lib=None,
    fonts_path=None,
    quiet: bool = False,
):
    import os
    import subprocess

    plan = build_beast_attack_plan()
    validation = validate_beast_attack_plan(plan)
    if not validation["valid"]:
        raise RuntimeError("Plano do evento inválido: " + "; ".join(validation["problems"]))

    root = Path(__file__).resolve().parent.parent
    engine_dir = root / "engine_3d"
    pub_dir = engine_dir / "public"
    pub_dir.mkdir(parents=True, exist_ok=True)
    props_file = pub_dir / "beast_attack_event_props.json"
    props_file.write_text(json.dumps({"plan": plan}, indent=2, ensure_ascii=False), encoding="utf-8")

    env = dict(os.environ)
    chromium = browser_executable or env.get("REMOTION_BROWSER_EXECUTABLE", "/tmp/chromium")
    lib_dir = al2023_lib or env.get("REMOTION_AL2023_LIB", "/tmp/al2023/lib")
    fonts = fonts_path or env.get("REMOTION_FONTS_PATH", "/tmp/fonts")
    env["LD_LIBRARY_PATH"] = lib_dir + (":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
    env["FONTCONFIG_PATH"] = fonts
    env.setdefault("HOME", "/tmp")

    out_mp4 = Path(out_mp4) if out_mp4 else (root / "output" / "event_beast_attack.mp4")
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
        print(f"[beast_attack_event] render -> {out_mp4}")
    subprocess.run(cmd, cwd=str(engine_dir), check=True, env=env)
    return {"mp4": out_mp4, "plan": plan, "validation": validation}


def capture_evidence_frames(timestamp_sec: List[float], out_dir=None, browser_executable=None, quiet: bool = False):
    import os
    import subprocess

    plan = build_beast_attack_plan()
    root = Path(__file__).resolve().parent.parent
    engine_dir = root / "engine_3d"
    out_dir = Path(out_dir) if out_dir else (root / "evidence" / "event_beast_attack" / "frames")
    out_dir.mkdir(parents=True, exist_ok=True)
    props_file = engine_dir / "public" / "beast_attack_event_props.json"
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
            print(f"[beast_attack_event] frame {frame_idx} ({ts}s) -> {out_png}")
        subprocess.run(cmd, cwd=str(engine_dir), check=True, env=env)
        written.append(out_png)
    return written


def main_cli(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Evento visual: besta ataca o viajante")
    parser.add_argument("--skip-render", action="store_true", help="só valida o plano e grava o plano JSON")
    parser.add_argument("--out", default=None, help="caminho do MP4 de saída")
    parser.add_argument("--browser-executable", default=None)
    args = parser.parse_args(argv)

    if args.skip_render:
        res = build_and_validate()
        plan = res["plan"]
        root = Path(__file__).resolve().parent.parent
        evidence = root / "evidence" / "event_beast_attack"
        evidence.mkdir(parents=True, exist_ok=True)
        (evidence / "scene_plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
        (evidence / "validation.json").write_text(json.dumps(res["validation"], indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"[beast_attack_event] valid: {res['validation']['valid']}")
        for p in res["validation"]["problems"]:
            print(f"  - {p}")
        return 0 if res["validation"]["valid"] else 1

    out = render_beast_attack_video(out_mp4=args.out, browser_executable=args.browser_executable)
    print(f"[beast_attack_event] done -> {out['mp4']}")
    return 0


if __name__ == "__main__":
    import sys
    raise SystemExit(main_cli(sys.argv[1:]))
