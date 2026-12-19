"""EVENTO 5 — FERREIRO TRABALHANDO METAL SOBRE A BIGORNA (plano DETERMINÍSTICO).

Sequência obrigatória (narrativa):
    ferreiro_ausente → ferreiro_aproxima → posicionado_na_bigorna → primeira_pancada →
    metal_reagindo → metal_deformado_progressivo → varredura_final → estado_final_bronzeado

Narrativa em pré-clareza:
    - O ferreiro chega com a marreta, posiciona-se diante da bigorna e martelaria.
    - A metalada é incandescente (ligada) ANTES da primeira pancada? NÃO — o metal é
      inicialmente opaco/escuro e ganha incandescência com cada pancada (causa→efeito).
    - Cada pancada: o martelo sobe, cai, o metal reage (squash + faíscas no ponto de contato),
      o metal DEFORMATA progressivamente (mais larga/fina) e brilha mais.
    - Ao final, o ferreiro levanta o martelo (parado) e inspeciona o metal deformado.

O plano é UM shot de abordagem (caminhada) + UM shot de ação (ferragem) — mesmo esqueleto
multshot do evento da fogueira. As posições nos bordes da junção são IDÊNTICAS.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

STEPS = (
    "ferreiro_ausente",
    "ferreiro_aproxima",
    "posicionado_na_bigorna",
    "primeira_pancada",
    "metal_reagindo",
    "metal_deformado_progressivo",
    "ferreiro_inspeciona",
    "estado_final_deformado",
)

STEP_INTENT = {
    "ferreiro_ausente": "forge workshop at night — anvil present, metal piece dark and cold",
    "ferreiro_aproxima": "blacksmith walks toward the anvil — legible walking stride",
    "posicionado_na_bigorna": "blacksmith reaches the anvil — arrival reads as stationary",
    "primeira_pancada": "hammer rises and strikes the metal — sparks at contact",
    "metal_reagindo": "metal reacts to the blow — visible deformation pulse and heat",
    "metal_deformado_progressivo": "repeated blows — metal progressively flattens and glows",
    "ferreiro_inspeciona": "hammer stops; blacksmith inspects the transformed piece",
    "estado_final_deformado": "blacksmith near an anvil with deformed incandescent metal",
}

# Archetypes usados no plano (espelha Props3D.ts)
ANVIL_ARCHETYPE = "anvil_forge"
ARCHETYPES_SUPPORTED = (
    "liquid_wave", "giant_barrel", "collapsible_building", "quadruped_animal",
    "wheeled_carriage", "wood_bridge", "medieval_tower", "campfire",
    "anvil_forge", "heavy_gate", "training_arrow", "training_target", "creature_beast",
)

# --------------------------------------------------------------------------
# Coreografia (tempo ABSOLUTO em segundos, no vídeo)
# --------------------------------------------------------------------------
ARRIVAL_TIME = 2.0          # ferreiro chega na bigorna
STRIKES_LOCAL = [1.0, 2.9, 4.8, 6.7, 8.6]     # pancadas locais ao shot 2 (0 → 10.0s do shot)
STRIKES_SEC = [ARRIVAL_TIME + s for s in STRIKES_LOCAL]   # absoluto
INSPECT_SEC = 11.0          # fim das pancadas → ferreiro inspeciona

# Geometria da cena (world coordinates)
ANVIL_POS = [0.42, 0.0, 0.30]
SMITH_START = [-1.60, 0.0, 0.30]
SMITH_ARRIVAL = [-0.42, 0.0, 0.30]
SMITH_ROT_Y = 1.5708        # frente da bigorna (olha para +x)
CAM_TARGET = [-0.15, 0.80, 0.25]

# mundo — oficina escura e quente (céu marrom-escuro, névoa quente, chão de terra)
FORGE_WORLD = {
    "atmosphere": {
        "skyColor": "#0d0906",
        "fogColor": "#120c07",
        "fogDensity": 0.021,
        "ambientColor": "#5a4433",
        "directionalColor": "#ffd9a0",
        "isIndoor": True,
    },
    "ground": {
        "surfaceType": "dirt",
        "primaryColor": "#17110c",
        "secondaryColor": "#100c08",
        "pattern": "plain",
    },
    "perimeterScatter": [
        {"shapeType": "rock_formation", "color": "#211d18", "secondaryColor": "#181510",
         "count": 5, "minScale": 0.7, "maxScale": 1.3, "distribution": "horizon_ring"},
    ],
}

# Janelas narrativas (ids na ordem obrigatória)
STEP_WINDOWS = (
    ("ferreiro_ausente", 0.0, 1.5),
    ("ferreiro_aproxima", 1.1, 2.2),
    ("posicionado_na_bigorna", 2.0, 2.9),
    ("primeira_pancada", 2.95, 3.85),
    ("metal_reagindo", 3.5, 4.9),
    ("metal_deformado_progressivo", 4.4, 9.6),
    ("ferreiro_inspeciona", 9.8, 11.2),
    ("estado_final_deformado", 10.4, 11.95),
)


def _anvil_spec(shot_start: float) -> Dict[str, Any]:
    """A bigorna é um prop com tempos LOCAIS ao shot (o motor os compara a tempo local)."""
    def lt(absolute: float) -> float:
        return round(absolute - shot_start, 3)

    return {
        "type": "custom_3d",
        "shape": ANVIL_ARCHETYPE,
        "position": list(ANVIL_POS),
        "animate": "none",
        "triggerSec": -1.0,  # sem pop-in — a bigorna já existe desde o start
        "forgeStrikeTimes": [lt(s) for s in STRIKES_SEC],
        "forgeTotalStrikes": len(STRIKES_SEC),
        "scale": 1.0,
    }


def build_blacksmith_forging_plan(total_duration_sec: float = 12.0) -> Dict[str, Any]:
    """Plano: shot 1 (walk) + shot 2 (ferragem). Junção contínua (posição/câmera nos bordes idênticas)."""
    dur = float(total_duration_sec)
    shot1_end = ARRIVAL_TIME

    shots = [
        {
            "id": 1,
            "startSec": 0.0,
            "endSec": shot1_end,
            "narrationText": "Um ferreiro chega a sua bigorna.",
            "environment": "street_plaza",
            "lightingMood": "cool_night",
            "cameraMove": "wide_establishing",
            "cameraTarget": list(CAM_TARGET),
            "cameraStartPos": [0.75, 2.45, 6.40],
            "cameraEndPos": [0.55, 2.10, 5.85],
            "worldSpec": copy.deepcopy(FORGE_WORLD),
            "props": [_anvil_spec(0.0)],
            "characters": [
                {
                    "characterId": "smith",
                    "position": list(SMITH_START),
                    "walkEndPosition": list(SMITH_ARRIVAL),
                    "rotationY": SMITH_ROT_Y,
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
            "narrationText": "O ferreiro martelaria, deforma a metalada e inspeciona o resultado.",
            "environment": "street_plaza",
            "lightingMood": "cool_night",
            "cameraMove": "wide_establishing",
            "cameraTarget": list(CAM_TARGET),
            "cameraStartPos": [0.55, 2.10, 5.85],
            "cameraEndPos": [0.38, 1.80, 5.55],
            "worldSpec": copy.deepcopy(FORGE_WORLD),
            "props": [_anvil_spec(shot1_end)],
            "characters": [
                {
                    "characterId": "smith",
                    "position": list(SMITH_ARRIVAL),
                    "rotationY": SMITH_ROT_Y,
                    "gesture": "forge_strike",
                    "expression": "determined",
                    "expressionAlt": "happy",
                    "expressionAltSec": INSPECT_SEC,
                    "heldProp": "mallet",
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
            "id": "smith",
            "role": "blacksmith",
            "shirtColor": "#7a5a3a",
            "pantsColor": "#3a3428",
            "skinColor": "#c8956c",
            "outfitStyle": "overalls",
            "accessories": ["cap"],
            "scale": 1.0,
        },
    ]

    steps = []
    for sid, t0, t1 in STEP_WINDOWS:
        steps.append({"id": sid, "startSec": t0, "endSec": min(t1, dur), "intent": STEP_INTENT[sid]})

    return {
        "title": "Ferreiro trabalha sobre metal",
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
            "id": "blacksmith_forging",
            "steps": steps,
            "required_archetypes": [ANVIL_ARCHETYPE],
            "timing_markers": {
                "arrivalSec": ARRIVAL_TIME,
                "strikeSec": [s for s in STRIKES_SEC],
                "inspectSec": INSPECT_SEC,
                "totalStrikes": len(STRIKES_SEC),
            },
        },
    }


def validate_blacksmith_forging_plan(plan: Dict[str, Any]) -> Dict[str, Any]:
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
    if event.get("id") != "blacksmith_forging":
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
    strikes = markers.get("strikeSec")
    if not isinstance(strikes, list) or len(strikes) != len(STRIKES_SEC):
        problems.append("timing_markers.strikeSec deve ter 5 pancadas")
    else:
        for i in range(1, len(strikes)):
            if float(strikes[i]) <= float(strikes[i - 1]):
                problems.append("pancadas fora de ordem crescente")
        if float(strikes[0]) <= float(markers.get("arrivalSec") or 0):
            problems.append("primeira pancada deve ser DOPO da chegada")
        if float(strikes[-1]) >= total:
            problems.append("última pancada deve ser < durationSec")
        if not (float(markers.get("inspectSec") or 0) > float(strikes[-1])):
            problems.append("inspectSec deve vir DEPOIS da última pancada")
        if float(markers["inspectSec"]) >= total:
            problems.append("inspectSec deve ser < durationSec")

    # 3. Archetypes
    required = event.get("required_archetypes") or []
    if ANVIL_ARCHETYPE not in required:
        problems.append("required_archetypes deve incluir anvil_forge")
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
        # câmera contínua na junção
        cam0 = shots[0].get("cameraEndPos")
        cam1 = shots[1].get("cameraStartPos")
        if cam0 and cam1 and [round(v, 3) for v in cam0] != [round(v, 3) for v in cam1]:
            warnings.append("câmera na junção 1→2 não idêntica (transição suavizada)")
        # smith: shot 1 walk, shot 2 forge_strike
        c_walk = shots[0].get("characters") or []
        c_forge = shots[1].get("characters") or []
        if not c_walk or not c_forge:
            problems.append("shots 1 e 2 devem ter o ferreiro")
        else:
            cp0 = c_walk[0]
            cp1 = c_forge[0]
            if cp0.get("characterId") != "smith" or cp1.get("characterId") != "smith":
                problems.append("ferreiro deve usar id 'smith' nos dois shots")
            if cp0.get("gesture") != "walk":
                problems.append("ferreiro shot 1 deve caminhar")
            if cp1.get("gesture") != "forge_strike":
                problems.append("ferreiro shot 2 deve fazer forge_strike")
            # heldProp: marreta, mão esquerda
            if cp1.get("heldProp") != "mallet":
                problems.append("ferreiro shot 2 deve segurar marreta (mallet)")
            if cp1.get("heldHand") != "left":
                problems.append("ferreiro deve segurar na mão esquerda")
            # posição contínua na junção
            pos1 = cp1.get("position")
            if cp0.get("walkEndPosition") and pos1 and [round(v, 3) for v in cp0["walkEndPosition"]] != [round(v, 3) for v in pos1]:
                problems.append("posição do ferreiro não contínua na junção 1→2")

    # 5. Anvil spec
    for s in shots:
        for p in s.get("props") or []:
            if p.get("shape") != ANVIL_ARCHETYPE:
                continue
            starts = [lt for lt in (p.get("forgeStrikeTimes") or [])]
            if len(starts) != len(STRIKES_SEC):
                problems.append(f"anvil spec shot {s.get('id')}: forgeStrikeTimes deve ter {len(STRIKES_SEC)}")
                continue
            for key in starts:
                if key < 0.0:
                    problems.append(f"anvil prop {key} negativo (tempo local ao shot)")
            if p.get("forgeTotalStrikes") != len(STRIKES_SEC):
                problems.append("forgeTotalStrikes deve ser 5")
            if p.get("triggerSec") is not None and float(p.get("triggerSec")) < -1.0:
                problems.append("anvil prop triggerSec muito negativo")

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
    plan = build_blacksmith_forging_plan(total_duration_sec=total_duration_sec)
    v = validate_blacksmith_forging_plan(plan)
    return {"plan": plan, "validation": v}


def render_blacksmith_forging_video(
    out_mp4=None,
    browser_executable=None,
    al2023_lib=None,
    fonts_path=None,
    quiet: bool = False,
):
    import os
    import subprocess

    plan = build_blacksmith_forging_plan()
    validation = validate_blacksmith_forging_plan(plan)
    if not validation["valid"]:
        raise RuntimeError("Plano do evento inválido: " + "; ".join(validation["problems"]))

    root = Path(__file__).resolve().parent.parent
    engine_dir = root / "engine_3d"
    pub_dir = engine_dir / "public"
    pub_dir.mkdir(parents=True, exist_ok=True)
    props_file = pub_dir / "blacksmith_forging_event_props.json"
    props_file.write_text(json.dumps({"plan": plan}, indent=2, ensure_ascii=False), encoding="utf-8")

    env = dict(os.environ)
    chromium = browser_executable or env.get("REMOTION_BROWSER_EXECUTABLE", "/tmp/chromium")
    lib_dir = al2023_lib or env.get("REMOTION_AL2023_LIB", "/tmp/al2023/lib")
    fonts = fonts_path or env.get("REMOTION_FONTS_PATH", "/tmp/fonts")
    env["LD_LIBRARY_PATH"] = lib_dir + (":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
    env["FONTCONFIG_PATH"] = fonts
    env.setdefault("HOME", "/tmp")

    out_mp4 = Path(out_mp4) if out_mp4 else (root / "output" / "event_blacksmith_forging.mp4")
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
        print(f"[blacksmith_forging_event] render -> {out_mp4}")
    subprocess.run(cmd, cwd=str(engine_dir), check=True, env=env)
    return {"mp4": out_mp4, "plan": plan, "validation": validation}


def capture_evidence_frames(timestamp_sec: List[float], out_dir=None, browser_executable=None, quiet: bool = False):
    import os
    import subprocess

    plan = build_blacksmith_forging_plan()
    root = Path(__file__).resolve().parent.parent
    engine_dir = root / "engine_3d"
    out_dir = Path(out_dir) if out_dir else (root / "evidence" / "event_blacksmith_forging" / "frames")
    out_dir.mkdir(parents=True, exist_ok=True)
    props_file = engine_dir / "public" / "blacksmith_forging_event_props.json"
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
            print(f"[blacksmith_forging_event] frame {frame_idx} ({ts}s) -> {out_png}")
        subprocess.run(cmd, cwd=str(engine_dir), check=True, env=env)
        written.append(out_png)
    return written


def main_cli(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Evento visual: ferreiro trabalhando metal")
    parser.add_argument("--skip-render", action="store_true", help="só valida o plano e grava o plano JSON")
    parser.add_argument("--out", default=None, help="caminho do MP4 de saída")
    parser.add_argument("--browser-executable", default=None)
    args = parser.parse_args(argv)

    plan = build_blacksmith_forging_plan()
    validation = validate_blacksmith_forging_plan(plan)
    print("PLANEJADO (estrutura):")
    for s in plan["event"]["steps"]:
        print(f"  {s['id']:<28} [{s['startSec']:5.1f}s–{s['endSec']:5.1f}s]  {s['intent']}")
    print(f"shots={len(plan['shots'])} | duration={plan['durationSec']}s | valid={validation['valid']}")
    for w in validation["warnings"]:
        print("  nota:", w)

    root = Path(__file__).resolve().parent.parent
    out = Path(args.out) if args.out else (root / "output" / "event_blacksmith_forging.mp4")

    props_file = root / "engine_3d" / "public" / "blacksmith_forging_event_props.json"
    props_file.parent.mkdir(parents=True, exist_ok=True)
    props_file.write_text(json.dumps({"plan": plan}, indent=2, ensure_ascii=False), encoding="utf-8")

    if args.skip_render:
        out_dir = root / "evidence" / "event_blacksmith_forging"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "scene_plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
        (out_dir / "validation.json").write_text(json.dumps(validation, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"plano + validação gravados em {out_dir}")
        print("render pulado (--skip-render)")
        return 0

    try:
        result = render_blacksmith_forging_video(out_mp4=out, browser_executable=args.browser_executable)
    except RuntimeError as exc:
        print(f"[blacksmith_forging_event] BLOQUEADO: {exc}")
        return 2
    except subprocess.CalledProcessError as exc:
        print(f"[blacksmith_forging_event] RENDER FALHOU (código {exc.returncode})")
        return 2
    print(f"[blacksmith_forging_event] MP4 gravado: {result['mp4']} ({result['mp4'].stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    import subprocess
    import sys

    sys.exit(main_cli())
