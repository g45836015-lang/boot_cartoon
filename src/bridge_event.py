"""EVENTO 2 — PONTE DE MADEIRA DESABANDO (plano DETERMINÍSTICO, sem LLM).

Sequência obrigatória (narrativa):
    ponte_intacta → estrutura_cedendo → ruptura → queda → impacto_na_agua → consequencia

O plano é UM shot contínuo (identidade da ponte mantida frame a frame). A
construção é uma "prova estrutural" do plano; a comprovação VISUAL vem do render
real (remotion render --props=...) — este módulo não simula evidência visual.

Validação do plano (determinística):
  - ordem/janelas dos steps;
  - cobertura do vídeo pelos shots consecutivos;
  - arquetipo suportado pelo motor (wood_bridge — engine_3d/src/Props3D.ts);
  - ausência de truncamento (cada step termina dentro do vídeo).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

# Passos na ordem exigida.
STEPS = (
    "ponte_intacta",
    "estrutura_cedendo",
    "ruptura",
    "queda",
    "impacto_na_agua",
    "consequencia",
)

STEP_INTENT = {
    "ponte_intacta": "whole bridge visible, supported, water below",
    "estrutura_cedendo": "visible instability — geometry changes, not whole-bridge motion",
    "ruptura": "planks/beams/supports detach — independent parts move",
    "queda": "independent parts fall toward the water",
    "impacto_na_agua": "parts reach the water surface — contact identifiable",
    "consequencia": "water reacts (splashes/ripples) — wood floats/drifts after impact",
}

# Archetype usado no plano (espelho do que existe em engine_3d/src/Props3D.ts)
BRIDGE_ARCHETYPE = "wood_bridge"

# Set espelhado de engine_3d/src/Props3D.ts ARCHETYPE_SHAPES
ARCHETYPES_SUPPORTED = (
    "liquid_wave",
    "giant_barrel",
    "collapsible_building",
    "quadruped_animal",
    "wheeled_carriage",
    "wood_bridge",
)

# Janelas narrativas — o QUEDA/IMPACTO ficam alinhadas com o builder real
# (instabilidade desde 2.4s; ruptura na 5.0s; quedas 5.06–6.2s; impactos 5.6–6.5s;
#  consequência persiste até o fim do vídeo).
STEP_WINDOWS = (
    ("ponte_intacta", 0.0, 2.4),
    ("estrutura_cedendo", 2.4, 5.0),
    ("ruptura", 5.0, 5.55),
    ("queda", 5.35, 6.45),
    ("impacto_na_agua", 6.2, 7.2),
    ("consequencia", 7.2, 11.6),
)

# worldSpec: rio com onda procedural, sem deck/harbor (surfaceType ≠ 'water'
# mantém o plano simples — a "water" do engine_3d acrescenta deck de harbor).
BRIDGE_WORLD_SPEC = {
    "atmosphere": {
        "skyColor": "#7ec3ee",
        "fogColor": "#cfe4f2",
        "fogDensity": 0.009,
        "ambientColor": "#fffaf0",
        "directionalColor": "#fff2d0",
        "isIndoor": False,
    },
    "ground": {
        "surfaceType": "river",
        "primaryColor": "#1a5b8f",
        "secondaryColor": "#2f7fb5",
        "pattern": "water_waves",
    },
    "perimeterScatter": [],
}


def build_bridge_event_plan(total_duration_sec: float = 12.0) -> Dict[str, Any]:
    """Constrói o plano do evento visual da ponte.

    UM shot contínuo (0 -> dur), com:
      - prop: ponte de madeira (wood_bridge) — animate='rupture', ruptureSec=5.0,
        visível desde o t=0 (ponte intacta);
      - mundo: rio de ondas (worldSpec) — a superfície de água abaixo da ponte.

    A janela de duração/ruptura é DETERMINÍSTICA — a coreografia é renderizada pelo
    builder wood_bridge (engine_3d/src/Props3D.ts), não por simulação física.
    """
    dur = float(total_duration_sec)
    rupture_at = 5.0
    steps = []
    for sid, t0, t1 in STEP_WINDOWS:
        steps.append({"id": sid, "startSec": t0, "endSec": min(t1, dur), "intent": STEP_INTENT[sid]})
    # cada step dentro do vídeo
    steps = [{**s, "endSec": min(s["endSec"], dur)} for s in steps]

    shots = [
        {
            "id": 1,
            "startSec": 0.0,
            "endSec": dur,
            "narrationText": "Uma ponte de madeira que desaba sobre um rio.",
            "environment": "ocean_harbor",
            "lightingMood": "sunny_plaza",
            "cameraMove": "wide_establishing",
            "cameraTarget": [0.0, 0.72, 0.0],
            "cameraStartPos": [0.55, 2.12, 6.35],
            "cameraEndPos": [0.38, 1.78, 5.55],
            "worldSpec": copy.deepcopy(BRIDGE_WORLD_SPEC),
            "props": [
                {
                    "type": "custom_3d",
                    "shape": BRIDGE_ARCHETYPE,
                    "position": [0.0, 0.0, 0.0],
                    "animate": "rupture",
                    "triggerSec": 0.0,
                    "ruptureSec": rupture_at,
                    "scale": 1.0,
                },
            ],
            "characters": [],
            "crowds": [],
            "infoProps": [],
            "sfxEvents": [],
        },
    ]
    return {
        "title": "Ponte de madeira desaba sobre um rio",
        "language": "pt",
        "fps": 30,
        "width": 1080,
        "height": 1920,
        "durationSec": dur,
        "audioFile": "",
        "wordTimings": [],
        "charactersCatalog": [],
        "shots": shots,
        "event": {
            "id": "wood_bridge_collapse",
            "steps": steps,
            "required_archetypes": [BRIDGE_ARCHETYPE],
            "timing_markers": {
                "instabilitySec": rupture_at - 2.6,
                "ruptureSec": rupture_at,
                "fallWindow": [rupture_at + 0.06, rupture_at + 1.2],
                "impactWindow": [rupture_at + 0.5, rupture_at + 1.6],
            },
        },
    }


def validate_bridge_event_plan(plan: Dict[str, Any]) -> Dict[str, Any]:
    """Validação DETERMINÍSTICA do plano (não evidência visual).

    Retorna:
      valid: bool (sem problemas)
      problems: [str] — problemas que invalidam o plano
      warnings: [str] — limitações conhecidas
    """
    problems: List[str] = []
    warnings: List[str] = []

    if not isinstance(plan, dict):
        return {"valid": False, "problems": ["plano não é um dict"], "warnings": []}

    total = float(plan.get("durationSec", 0.0) or 0.0)
    shots = plan.get("shots") or []
    steps = (plan.get("event") or {}).get("steps") or []

    if not steps:
        problems.append("plano sem steps do evento")
    else:
        present = {s.get("id") for s in steps}
        missing = [sid for sid in STEPS if sid not in present]
        if missing:
            problems.append("passos ausentes: " + ", ".join(missing))
    if not shots:
        problems.append("plano sem shots")

    # 1. Cada step dentro do vídeo + janela válida
    for step in steps:
        sid = step.get("id")
        t0 = float(step.get("startSec", -1.0))
        t1 = float(step.get("endSec", -1.0))
        if not (0.0 <= t0 < t1):
            problems.append(f"step {sid}: janela inválida [{t0}, {t1})")
        if t1 > total:
            problems.append(f"step {sid}: fim {t1:.1f}s além do vídeo ({total:.1f}s)")

    # 2. Ordem e dependência — ruptura após intacto; queda e impacto em sequência
    by_id = {s.get("id"): s for s in steps}
    intact = by_id.get("ponte_intacta")
    instability = by_id.get("estrutura_cedendo")
    rupture = by_id.get("ruptura")
    queda = by_id.get("queda")
    impact = by_id.get("impacto_na_agua")
    consequence = by_id.get("consequencia")

    if intact and instability and float(instability["startSec"]) < float(intact["startSec"]):
        problems.append("estrutura_cedendo começa antes de ponte_intacta")
    if intact and rupture and float(rupture["startSec"]) < float(intact["endSec"]) - 1.5:
        problems.append("ruptura começa antes da ponte intacta mostrar estabilidade")
    if instability and rupture and float(rupture["startSec"]) < float(instability["startSec"]):
        problems.append("ruptura começa antes de estrutura_cedendo")
    if rupture and queda and float(queda["startSec"]) < float(rupture["startSec"]) - 0.5:
        problems.append("queda começa antes da ruptura")
    if queda and impact and float(impact["startSec"]) < float(queda["startSec"]) + 0.5:
        problems.append("impacto_na_agua começa antes da queda")
    if impact and consequence and float(consequence["startSec"]) < float(impact["endSec"]) - 0.5:
        problems.append("consequencia começa antes de impacto_na_agua")

    # 3. Cobertura do plano: cada step coberto por shot(s) consecutivos
    def shot_coverage_ok(t0: float, t1: float) -> bool:
        current = t0
        for s in shots:
            s0 = float(s.get("startSec", 0.0))
            s1 = float(s.get("endSec", 0.0))
            if s1 <= current:
                continue
            if s0 > current + 0.05:
                return False
            current = max(current, s1)
            if current >= t1 - 1e-6:
                return True
        return current >= t1 - 1e-6

    for step in steps:
        sid = step.get("id")
        t0 = float(step.get("startSec", 0.0))
        t1 = float(step.get("endSec", 0.0))
        if not shot_coverage_ok(t0, t1):
            problems.append(f"step {sid}: janela não coberta pelos shots ([{t0}, {t1}))")

    # 4. Shots não sobrepostos e ordenados
    for i in range(1, len(shots)):
        prev = shots[i - 1]
        cur = shots[i]
        if float(cur.get("startSec", 0.0)) < float(prev.get("endSec", 0.0)) - 0.05:
            problems.append(f"shot id={cur.get('id')} começa antes do anterior terminar (sobreposição)")

    # 5. Archetypes usados são suportados pelo motor
    used = set()
    for s in shots:
        for p in s.get("props") or []:
            if isinstance(p, dict) and p.get("type"):
                used.add(p.get("shape"))
    for t in used:
        if t not in ARCHETYPES_SUPPORTED:
            warnings.append(f"archetype {t!r} não listado em ARCHETYPES_SUPPORTED (verifique antes de renderizar)")

    # 6. worldSpec obrigatório (céu claro + chão com padrão de água) — sem isso o
    # rio não é visível abaixo da ponte
    for s in shots:
        ws = s.get("worldSpec") or {}
        atm = ws.get("atmosphere") or {}
        gnd = ws.get("ground") or {}
        if not atm.get("skyColor"):
            problems.append("shot worldSpec sem atmosphere.skyColor — o céu não será definido")
        if (gnd.get("pattern") or "") != "water_waves":
            warnings.append("o mundo do shot não usa pattern water_waves — a água abaixo da ponte fica indistinguível")
        if not gnd.get("primaryColor"):
            problems.append("shot worldSpec sem ground.primaryColor — o chão não será definido")

    # 7. O validator é determinístico e estrutural — a comprovação visual REAL NÃO
    # vem deste módulo; requer render real (remotion render). Nunca simula frame.
    warnings.append(
        "plano validado em nível estrutural — a evidência visual REAL NÃO "
        "vem deste módulo; requer render real (remotion render)"
    )

    return {"valid": not problems, "problems": problems, "warnings": warnings}


def build_and_validate(total_duration_sec: float = 12.0) -> Dict[str, Any]:
    plan = build_bridge_event_plan(total_duration_sec=total_duration_sec)
    v = validate_bridge_event_plan(plan)
    return {"plan": plan, "validation": v}


# ----------------------------------------------------------------------------
# Render real — padrão de "ready / honest" (mesmo env do visual_event).
# ----------------------------------------------------------------------------
#
# Variáveis de ambiente:
#   REMOTION_BROWSER_EXECUTABLE  — caminho do chromium (ex.: /tmp/chromium)
#   REMOTION_AL2023_LIB          — dir com libnss/libnspr (ex.: /tmp/al2023/lib)
#   REMOTION_FONTS_PATH          — dir de fontes (ex.: /tmp/fonts)
#   REMOTION_RENDER              — '0' pula o render (valida + grava planos)
# ----------------------------------------------------------------------------


def render_bridge_event_video(
    out_mp4: Optional[Any] = None,
    browser_executable: Optional[str] = None,
    al2023_lib: Optional[str] = None,
    fonts_path: Optional[str] = None,
    quiet: bool = False,
) -> Dict[str, Any]:
    """Renderiza o vídeo do evento via Remotion. Retorna {"mp4": path, "plan": plan, "validation": v}."""
    import os
    import subprocess

    plan = build_bridge_event_plan()
    validation = validate_bridge_event_plan(plan)
    if not validation["valid"]:
        raise RuntimeError("Plano do evento inválido: " + "; ".join(validation["problems"]))

    root = Path(__file__).resolve().parent.parent
    engine_dir = root / "engine_3d"
    pub_dir = engine_dir / "public"
    pub_dir.mkdir(parents=True, exist_ok=True)
    props_file = pub_dir / "bridge_event_props.json"
    props_file.write_text(json.dumps({"plan": plan}, indent=2, ensure_ascii=False), encoding="utf-8")

    env = dict(os.environ)
    chromium = browser_executable or env.get("REMOTION_BROWSER_EXECUTABLE", "/tmp/chromium")
    lib_dir = al2023_lib or env.get("REMOTION_AL2023_LIB", "/tmp/al2023/lib")
    fonts = fonts_path or env.get("REMOTION_FONTS_PATH", "/tmp/fonts")
    env["LD_LIBRARY_PATH"] = lib_dir + (":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
    env["FONTCONFIG_PATH"] = fonts
    env.setdefault("HOME", "/tmp")

    out_mp4 = Path(out_mp4) if out_mp4 else (root / "output" / "event_wood_bridge_collapse.mp4")
    out_mp4.parent.mkdir(parents=True, exist_ok=True)

    remotion_bin = engine_dir / "node_modules" / ".bin" / "remotion"
    cmd = [
        str(remotion_bin),
        "render",
        "src/index.ts",
        "Cartoon3DShort",
        str(out_mp4.resolve()),
        "--gl=swangle",
        "--concurrency=2",
        "--image-format=jpeg",
        "--jpeg-quality=95",
        "--timeout=90000",
        "--log=error",
        f"--props={props_file}",
        f"--browser-executable={chromium}",
    ]
    if not quiet:
        print(f"[bridge_event] render -> {out_mp4}")
        print(f"[bridge_event] chromium: {chromium}")
        print(f"[bridge_event] props: {props_file}")
    subprocess.run(cmd, cwd=str(engine_dir), check=True, env=env)
    return {"mp4": out_mp4, "plan": plan, "validation": validation}


def main_cli(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Evento visual: ponte de madeira desaba sobre um rio")
    parser.add_argument("--skip-render", action="store_true", help="só valida o plano e grava o plano JSON")
    parser.add_argument("--out", default=None, help="caminho do MP4 de saída")
    parser.add_argument("--browser-executable", default=None, help="caminho do chromium")
    args = parser.parse_args(argv)

    plan = build_bridge_event_plan()
    validation = validate_bridge_event_plan(plan)
    print("PLANEJADO (estrutura):")
    for s in plan["event"]["steps"]:
        print(f"  {s['id']:<20} [{s['startSec']:5.1f}s–{s['endSec']:5.1f}s]  {s['intent']}")
    print(f"shots={len(plan['shots'])} | duration={plan['durationSec']}s | valid={validation['valid']}")
    for w in validation["warnings"]:
        print("  nota:", w)

    root = Path(__file__).resolve().parent.parent
    out = Path(args.out) if args.out else (root / "output" / "event_wood_bridge_collapse.mp4")

    if args.skip_render:
        out_dir = root / "evidence" / "event_bridge_collapse"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "scene_plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
        (out_dir / "validation.json").write_text(json.dumps(validation, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"plano + validação gravados em {out_dir}")
        print("render pulado (--skip-render)")
        return 0

    try:
        result = render_bridge_event_video(out_mp4=out, browser_executable=args.browser_executable)
    except RuntimeError as exc:
        print(f"[bridge_event] BLOQUEADO: {exc}")
        return 2
    except subprocess.CalledProcessError as exc:
        print(f"[bridge_event] RENDER FALHOU (código {exc.returncode})")
        return 2
    print(f"[bridge_event] MP4 gravado: {result['mp4']} ({result['mp4'].stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(main_cli())
