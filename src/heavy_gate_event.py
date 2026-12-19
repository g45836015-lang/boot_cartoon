"""EVENTO 6 — GUARDA ABRE UMA PORTA PESADA (plano DETERMINÍSTICO, sem LLM).

Sequência obrigatória (narrativa):
    porta_fechada → personagem_aproxima → posicionado_na_porta → resistencia →
    raspa_lento → abertura_progressiva → porta_aberta → estado_final_aberto

Narrativa em pré-clareza:
    - A porta começa FECHADA, como portões de castelo — o guarda chegou e plantou as mãos.
    - O guarda empurra: resistência (0%), raspa lento (1.5→3.1s locais), abertura
      progressiva (3.1→7.0s locais, aceleração quadrática) e repouso final (7.0s+).
    - Cada fase é legível pela câmera: as mãos seguem a face da porta até o fim.
    - Ao final, a porta está aberta com luz quente da passagem atrás — o estado dura
      até o fim do vídeo (sem fechamento).

O plano é UM shot de abordagem (caminhada) + UM shot de ação (empurrão) — mesmo esqueleto
multshot dos demais eventos. As posições nos bordes da junção são IDÊNTICAS.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

STEPS = (
    "porta_fechada",
    "personagem_aproxima",
    "posicionado_na_porta",
    "resistencia",
    "raspa_lento",
    "abertura_progressiva",
    "porta_aberta",
    "estado_final_aberto",
)

STEP_INTENT = {
    "porta_fechada": "castle gate sealed — dark passage behind, gate completely closed",
    "personagem_aproxima": "guard walks toward the heavy gate — legible stride",
    "posicionado_na_porta": "guard plants both hands on the gate — arrival reads as stationary",
    "resistencia": "guard pushes against resistance — the gate does not move",
    "raspa_lento": "the gate scrapes forward slowly — resistance breaking",
    "abertura_progressiva": "the gate opens faster and faster — accelerating swing",
    "porta_aberta": "the gate rests at full angle — warm light spills from the passage",
    "estado_final_aberto": "guard beside an open gate with warm light persisting to the end",
}

# Archetype usado no plano (espelho de Props3D.ts ARCHETYPE_SHAPES)
HEAVY_GATE_ARCHETYPE = "heavy_gate"
ARCHETYPES_SUPPORTED = (
    "liquid_wave", "giant_barrel", "collapsible_building", "quadruped_animal",
    "wheeled_carriage", "wood_bridge", "medieval_tower", "campfire",
    "anvil_forge", "heavy_gate", "training_arrow", "training_target", "creature_beast",
)

# --------------------------------------------------------------------------
# Coreografia (tempo ABSOLUTO em segundos, no vídeo)
# --------------------------------------------------------------------------
ARRIVAL_TIME = 2.5                  # guarda chega na porta
# fases LOCAIS ao shot 2 (o motor compara ao tempo do shot)
LOCAL_RESIST_END = 1.5
LOCAL_SLOW_END = 3.1
LOCAL_OPEN_END = 7.0
REST_ANGLE = 2.05                    # ângulo final aberto (radianos)

# Geometria da cena (world coordinates)
GATE_POS = [0.0, 0.0, 0.0]
GUARD_START = [-1.05, 0.0, 1.20]
GUARD_ARRIVAL = [0.0, 0.0, 0.63]
GUARD_ROT_Y = 3.14159265            # frente da porta (olha para −z world)
CAM_TARGET = [0.0, 1.12, 0.30]

# mundo — castelo desértico (céu frio escuro, névoa fria, chão de pedra, blocos nas bordas)
CASTLE_WORLD = {
    "atmosphere": {
        "skyColor": "#0d1017",
        "fogColor": "#12161f",
        "fogDensity": 0.023,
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
         "count": 5, "minScale": 0.7, "maxScale": 1.25, "distribution": "horizon_ring"},
    ],
}

# Janelas narrativas (ids na ordem obrigatória)
STEP_WINDOWS = (
    ("porta_fechada", 0.0, 1.3),
    ("personagem_aproxima", 1.1, 2.6),
    ("posicionado_na_porta", 2.3, 3.2),
    ("resistencia", 2.5, 4.1),
    ("raspa_lento", 4.0, 5.6),
    ("abertura_progressiva", 5.5, 9.6),
    ("porta_aberta", 9.5, 10.8),
    ("estado_final_aberto", 10.4, 11.9),
)


def _gate_spec(shot_start: float) -> Dict[str, Any]:
    """Gate é um prop com tempos LOCAIS ao shot (o motor compara ao tempo local do shot)."""
    def lt(absolute: float) -> float:
        return round(absolute - shot_start, 3)

    return {
        "type": "custom_3d",
        "shape": HEAVY_GATE_ARCHETYPE,
        "position": list(GATE_POS),
        "animate": "none",
        "triggerSec": -1.0,  # sem pop-in — a porta já existe desde o start
        "gateResistEndSec": lt(ARRIVAL_TIME + LOCAL_RESIST_END),
        "gateSlowEndSec": lt(ARRIVAL_TIME + LOCAL_SLOW_END),
        "gateOpenEndSec": lt(ARRIVAL_TIME + LOCAL_OPEN_END),
        "gateRestAngle": REST_ANGLE,
        "scale": 1.0,
    }


def build_heavy_gate_plan(total_duration_sec: float = 12.0) -> Dict[str, Any]:
    """Plano: shot 1 (walk) + shot 2 (push). Junção contínua (posição/câmera nos bordes idênticas)."""
    dur = float(total_duration_sec)
    shot1_end = ARRIVAL_TIME

    shots = [
        {
            "id": 1,
            "startSec": 0.0,
            "endSec": shot1_end,
            "narrationText": "Um guarda se aproxima da porta pesada.",
            "environment": "battlefield",
            "lightingMood": "cool_night",
            "cameraMove": "wide_establishing",
            "cameraTarget": [-0.42, 1.10, 0.40],
            "cameraStartPos": [2.80, 1.85, 5.50],
            "cameraEndPos": [2.90, 1.72, 4.20],
            "worldSpec": copy.deepcopy(CASTLE_WORLD),
            "props": [_gate_spec(0.0)],
            "characters": [
                {
                    "characterId": "guard",
                    "position": list(GUARD_START),
                    "walkEndPosition": list(GUARD_ARRIVAL),
                    "rotationY": GUARD_ROT_Y,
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
            "narrationText": "O guarda empurra a porta pesada — resistência, raspa lento e aberturas progressivas.",
            "environment": "battlefield",
            "lightingMood": "cool_night",
            "cameraMove": "wide_establishing",
            "cameraTarget": list(CAM_TARGET),
            "cameraStartPos": [2.90, 1.72, 4.20],
            "cameraEndPos": [3.00, 1.62, 3.35],
            "worldSpec": copy.deepcopy(CASTLE_WORLD),
            "props": [_gate_spec(shot1_end)],
            "characters": [
                {
                    "characterId": "guard",
                    "position": list(GUARD_ARRIVAL),
                    "rotationY": GUARD_ROT_Y,
                    "gesture": "push_gate",
                    "expression": "determined",
                    "expressionAlt": "happy",
                    "expressionAltSec": 8.2,
                },
            ],
            "crowds": [],
            "infoProps": [],
            "sfxEvents": [],
        },
    ]

    catalog = [
        {
            "id": "guard",
            "role": "castle gatekeeper",
            "shirtColor": "#3d4654",
            "pantsColor": "#2a2d33",
            "skinColor": "#c8956c",
            "outfitStyle": "guard",
            "accessories": ["scarf"],
            "scale": 1.0,
        },
    ]

    steps = []
    for sid, t0, t1 in STEP_WINDOWS:
        steps.append({"id": sid, "startSec": t0, "endSec": min(t1, dur), "intent": STEP_INTENT[sid]})

    return {
        "title": "Guarda abre uma porta pesada",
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
            "id": "heavy_gate",
            "steps": steps,
            "required_archetypes": [HEAVY_GATE_ARCHETYPE],
            "timing_markers": {
                "arrivalSec": ARRIVAL_TIME,
                "resistanceEndSec": ARRIVAL_TIME + LOCAL_RESIST_END,
                "slowEndSec": ARRIVAL_TIME + LOCAL_SLOW_END,
                "openEndSec": ARRIVAL_TIME + LOCAL_OPEN_END,
                "restAngle": REST_ANGLE,
                "totalPhases": 3,
            },
        },
    }


def validate_heavy_gate_plan(plan: Dict[str, Any]) -> Dict[str, Any]:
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
    if event.get("id") != "heavy_gate":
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
    resEnd = float(markers.get("resistanceEndSec") or 0.0)
    slowEnd = float(markers.get("slowEndSec") or 0.0)
    openEnd = float(markers.get("openEndSec") or 0.0)
    if not (resEnd > arrival):
        problems.append("resistência deve começar depois da chegada")
    if not (slowEnd > resEnd):
        problems.append("raspa lento deve vir DEPOIS da fase de resistência")
    if not (openEnd > slowEnd):
        problems.append("abertura progressiva deve vir DEPOIS do raspa lento")
    if not (arrival < total):
        problems.append("arrivalSec deve ser < durationSec")
    if not (openEnd < total):
        problems.append("openEndSec deve ser < durationSec")

    # 3. Archetypes
    required = event.get("required_archetypes") or []
    if HEAVY_GATE_ARCHETYPE not in required:
        problems.append("required_archetypes deve incluir heavy_gate")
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
            problems.append("shots 1 e 2 devem ter o guarda")
        else:
            cp0 = c_walk[0]
            cp1 = c_push[0]
            if cp0.get("characterId") != "guard" or cp1.get("characterId") != "guard":
                problems.append("guarda deve usar id 'guard' nos dois shots")
            if cp0.get("gesture") != "walk":
                problems.append("guarda shot 1 deve caminhar")
            if cp1.get("gesture") != "push_gate":
                problems.append("guarda shot 2 deve empurrar a porta (push_gate)")
            pos1 = cp1.get("position")
            if cp0.get("walkEndPosition") and pos1 and [round(v, 3) for v in cp0["walkEndPosition"]] != [round(v, 3) for v in pos1]:
                problems.append("posição do guarda não contínua na junção 1→2")

    # 5. Gate spec
    for s in shots:
        for p in s.get("props") or []:
            if p.get("shape") != HEAVY_GATE_ARCHETYPE:
                continue
            resist = p.get("gateResistEndSec")
            slow = p.get("gateSlowEndSec")
            open_ = p.get("gateOpenEndSec")
            if resist is None or slow is None or open_ is None:
                problems.append(f"gate prop shot {s.get('id')}: tempos de fase ausentes")
                continue
            if not (float(resist) < float(slow) < float(open_)):
                problems.append(f"gate prop shot {s.get('id')}: fases devem ser crescentes")
            if float(resist) < 0.0 or float(slow) < 0.0 or float(open_) < 0.0:
                problems.append("gate fases temporárias negativas (tempo local ao shot)")
            if float(p.get("gateRestAngle") or 0) <= 0:
                problems.append("gateRestAngle deve ser > 0")
            if p.get("triggerSec") is not None and float(p.get("triggerSec")) < -1.0:
                problems.append("gate prop triggerSec muito negativo")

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
    plan = build_heavy_gate_plan(total_duration_sec=total_duration_sec)
    v = validate_heavy_gate_plan(plan)
    return {"plan": plan, "validation": v}


def render_heavy_gate_video(
    out_mp4=None,
    browser_executable=None,
    al2023_lib=None,
    fonts_path=None,
    quiet: bool = False,
):
    import os
    import subprocess

    plan = build_heavy_gate_plan()
    validation = validate_heavy_gate_plan(plan)
    if not validation["valid"]:
        raise RuntimeError("Plano do evento inválido: " + "; ".join(validation["problems"]))

    root = Path(__file__).resolve().parent.parent
    engine_dir = root / "engine_3d"
    pub_dir = engine_dir / "public"
    pub_dir.mkdir(parents=True, exist_ok=True)
    props_file = pub_dir / "heavy_gate_event_props.json"
    props_file.write_text(json.dumps({"plan": plan}, indent=2, ensure_ascii=False), encoding="utf-8")

    env = dict(os.environ)
    chromium = browser_executable or env.get("REMOTION_BROWSER_EXECUTABLE", "/tmp/chromium")
    lib_dir = al2023_lib or env.get("REMOTION_AL2023_LIB", "/tmp/al2023/lib")
    fonts = fonts_path or env.get("REMOTION_FONTS_PATH", "/tmp/fonts")
    env["LD_LIBRARY_PATH"] = lib_dir + (":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
    env["FONTCONFIG_PATH"] = fonts
    env.setdefault("HOME", "/tmp")

    out_mp4 = Path(out_mp4) if out_mp4 else (root / "output" / "event_heavy_gate.mp4")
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
        print(f"[heavy_gate_event] render -> {out_mp4}")
    subprocess.run(cmd, cwd=str(engine_dir), check=True, env=env)
    return {"mp4": out_mp4, "plan": plan, "validation": validation}


def capture_evidence_frames(timestamp_sec: List[float], out_dir=None, browser_executable=None, quiet: bool = False):
    import os
    import subprocess

    plan = build_heavy_gate_plan()
    root = Path(__file__).resolve().parent.parent
    engine_dir = root / "engine_3d"
    out_dir = Path(out_dir) if out_dir else (root / "evidence" / "event_heavy_gate" / "frames")
    out_dir.mkdir(parents=True, exist_ok=True)
    props_file = engine_dir / "public" / "heavy_gate_event_props.json"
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
            print(f"[heavy_gate_event] frame {frame_idx} ({ts}s) -> {out_png}")
        subprocess.run(cmd, cwd=str(engine_dir), check=True, env=env)
        written.append(out_png)
    return written


def main_cli(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Evento visual: guarda abre uma porta pesada")
    parser.add_argument("--skip-render", action="store_true", help="só valida o plano e grava o plano JSON")
    parser.add_argument("--out", default=None, help="caminho do MP4 de saída")
    parser.add_argument("--browser-executable", default=None)
    args = parser.parse_args(argv)

    plan = build_heavy_gate_plan()
    validation = validate_heavy_gate_plan(plan)
    print("PLANEJADO (estrutura):")
    for s in plan["event"]["steps"]:
        print(f"  {s['id']:<28} [{s['startSec']:5.1f}s–{s['endSec']:5.1f}s]  {s['intent']}")
    print(f"shots={len(plan['shots'])} | duration={plan['durationSec']}s | valid={validation['valid']}")
    for w in validation["warnings"]:
        print("  nota:", w)

    root = Path(__file__).resolve().parent.parent
    out = Path(args.out) if args.out else (root / "output" / "event_heavy_gate.mp4")

    props_file = root / "engine_3d" / "public" / "heavy_gate_event_props.json"
    props_file.parent.mkdir(parents=True, exist_ok=True)
    props_file.write_text(json.dumps({"plan": plan}, indent=2, ensure_ascii=False), encoding="utf-8")

    if args.skip_render:
        out_dir = root / "evidence" / "event_heavy_gate"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "scene_plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
        (out_dir / "validation.json").write_text(json.dumps(validation, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"plano + validação gravados em {out_dir}")
        print("render pulado (--skip-render)")
        return 0

    try:
        result = render_heavy_gate_video(out_mp4=out, browser_executable=args.browser_executable)
    except RuntimeError as exc:
        print(f"[heavy_gate_event] BLOQUEADO: {exc}")
        return 2
    except subprocess.CalledProcessError as exc:
        print(f"[heavy_gate_event] RENDER FALHOU (código {exc.returncode})")
        return 2
    print(f"[heavy_gate_event] MP4 gravado: {result['mp4']} ({result['mp4'].stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    import subprocess
    import sys

    sys.exit(main_cli())
