"""Demonstração visual do evento: recipiente rompendo e líquido se espalhando.

Plano DETERMINÍSTICO (sem LLM) que descreve a sequência, em ordem total:

    recipient_idle → rupture → opening_visible → flow_out → flow_continuity
                  → surface_contact → spread

O plano é um ÚNICO shot contínuo (identdade do recipiente e do líquido mantida
frame a frame). A construção é uma "prova estrutural" do plano; a comprovação
visual vem do render real (remotion render --props=...) — este módulo não
simula evidência visual.

Validação do plano (determinística):
  - janela/ordem/organização dos steps;
  - cobertura do vídeo por shots consecutivos;
  - arquetipos suportados pelo motor (engine_3d/src/Props3D.ts ARCHETYPE_SHAPES);
  - ausência de truncamento (cada step termina dentro do vídeo).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional

# Passos na ordem, em ordem.
STEPS = (
    "recipient_idle",
    "rupture",
    "opening_visible",
    "flow_out",
    "flow_continuity",
    "surface_contact",
    "spread",
)

STEP_INTENT = {
    "recipient_idle": "recipient appears intact on the scene",
    "rupture": "recipient visibly ruptures",
    "opening_visible": "the opening remains visible after rupture",
    "flow_out": "liquid actually exits through the opening",
    "flow_continuity": "the flow presents visual continuity across frames",
    "surface_contact": "liquid reaches a surface (the floor)",
    "spread": "liquid spreads across the surface",
}

# Archetypes usados no plano. A verificação contra o motor real usa o set
# ARCHETYPES_SUPPORTED abaixo (espelho do que existe em engine_3d/src/Props3D.ts).
RECIPIENT_ARCHETYPE = "giant_barrel"
LIQUID_ARCHETYPE = "liquid_wave"

# Set espelhado de engine_3d/src/Props3D.ts ARCHETYPE_SHAPES
ARCHETYPES_SUPPORTED = (
    "liquid_wave",
    "giant_barrel",
    "collapsible_building",
    "quadruped_animal",
    "wheeled_carriage",
)


def build_container_event_plan(total_duration_sec: float = 12.0) -> Dict[str, Any]:
    """Constrói o plano do evento visual de recipiente.

    UM shot contínuo (0 -> dur), com:
      - prop 1: cuba (giant_barrel) — animate='rupture', ruptureSec=3.0, visível desde 0
      - prop 2: líquido (liquid_wave) — animate='flow', triggerSec=4.6 (aparece após a abertura)

    A abertura da cuba (ruptura + crack + abertura) e o comportamento visível do
    líquido são RENDER entre os dois props — o plano descreve apenas os marcos
    temporais (a sequência estável 0..dur).

    Escala real: o tonel tem altura ~2.6m (2.55) e o líquido sai da abertura (y=1.5).
    Câmera enquadra o evento (dolly_in com cameraStart/cameraEndPos).
    """
    dur = float(total_duration_sec)
    rupture_at = 3.0   # 3.0s: o tonel rachar
    flow_at = 4.6      # 4.6s: líquido sai da abertura (> 3.0 + 0.55 necessário à abertura)
    steps = [
        {"id": "recipient_idle", "startSec": 0.0, "endSec": 3.0},
        {"id": "rupture", "startSec": 3.0, "endSec": 3.55},
        {"id": "opening_visible", "startSec": 3.55, "endSec": 4.6},
        {"id": "flow_out", "startSec": 4.6, "endSec": 6.0},
        {"id": "flow_continuity", "startSec": 5.8, "endSec": 6.8},
        {"id": "surface_contact", "startSec": 6.8, "endSec": 8.4},
        {"id": "spread", "startSec": 8.4, "endSec": min(11.6, dur)},
    ]
    # todos os passos dentro do vídeo
    steps = [{**s, "endSec": min(s["endSec"], dur)} for s in steps]
    shots = [
        {
            "id": 1,
            "startSec": 0.0,
            "endSec": dur,
            "narrationText": "Uma cuba de água, uma rachadura e uma enchente de líquido.",
            "environment": "street_plaza",
            "lightingMood": "warm_studio",
            "cameraMove": "wide_establishing",
            "cameraTarget": [0.0, 1.05, 0.0],
            "cameraStartPos": [0.55, 2.55, 6.75],
            "cameraEndPos": [0.5, 2.2, 5.85],
            "props": [
                # (1) recipiente intacto
                {
                    "type": "custom_3d",
                    "shape": RECIPIENT_ARCHETYPE,
                    "position": [0.0, 0.0, 0.0],
                    "animate": "rupture",
                    "triggerSec": 0.0,
                    "ruptureSec": rupture_at,
                    "scale": 1.0,
                },
                # (4) líquido saindo da abertura (só aparece no triggerSec)
                {
                    "type": "custom_3d",
                    "shape": LIQUID_ARCHETYPE,
                    "position": [0.0, 0.0, 0.0],
                    "animate": "flow",
                    "triggerSec": flow_at,
                    "color": "#38bdf8",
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
        "title": "Recipiente quebra e líquido se espalha",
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
            "id": "container_fracture_spread",
            "steps": [
                {"id": s["id"], "startSec": s["startSec"], "endSec": s["endSec"], "intent": STEP_INTENT[s["id"]]}
                for s in steps
            ],
            "required_archetypes": [RECIPIENT_ARCHETYPE, LIQUID_ARCHETYPE],
            "timing_markers": {
                "ruptureSec": rupture_at,
                "openingSec": rupture_at + 0.55,
                "flowSec": flow_at,
            },
        },
    }


def validate_container_event_plan(plan: Dict[str, Any]) -> Dict[str, Any]:
    """Validação DETERMINÍSTICA do plano (não evidência visual).

    Retorna:
      valid: bool (sem problemas)
      problems: [str]  — problemas que invalidam o plano
      warnings: [str]  — limitações conhecidas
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

    # 2. Ordem e dependência (ruptura após recipient_idle, abertura após ruptura,
    #    fluxo após abertura, continuidade após fluxo, contato após fluxo, espalhamento após contato)
    by_id = {s.get("id"): s for s in steps}
    idle = by_id.get("recipient_idle")
    rup = by_id.get("rupture")
    op = by_id.get("opening_visible")
    fl = by_id.get("flow_out")
    fc = by_id.get("flow_continuity")
    sc = by_id.get("surface_contact")
    sp = by_id.get("spread")

    if idle and rup and float(rup["startSec"]) < float(idle["endSec"]) - 0.5:
        problems.append("rupture começa antes de recipient_idle terminar")
    if rup and op and float(op["startSec"]) < float(rup["startSec"]):
        problems.append("opening_visible começa antes da ruptura")
    if op and fl and float(fl["startSec"]) < float(op["startSec"]):
        problems.append("flow_out começa antes do opening_visible (líquido não pode sair antes da abertura existir)")
    if fl and fc and float(fc["startSec"]) < float(fl["startSec"]):
        problems.append("flow_continuity começa antes do flow_out")
    if fc and sc and float(fc["endSec"]) > float(sc["startSec"]) + 2.0:
        problems.append("surface_contact começa muito depois do fluxo (>2.0s de gap)")
    if sc and sp and float(sp["startSec"]) < float(sc["startSec"]):
        problems.append("spread começa antes do surface_contact")
    if sc and float(sc["endSec"]) > float(sc["startSec"]) + 6.0:
        problems.append("surface_contact tem duração suspeita (>6.0s)")

    # 3. Cobertura do plano: cada step é coberto por shot(s) consecutivos
    def shot_coverage_ok(t0: float, t1: float) -> bool:
        current = t0
        for s in shots:
            s0 = float(s.get("startSec", 0.0))
            s1 = float(s.get("endSec", 0.0))
            if s1 <= current:
                continue
            if s0 > current + 0.05:
                return False  # gap antes de cobrir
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
                used.add(p.get("type"))
    for t in used:
        if t not in ARCHETYPES_SUPPORTED:
            warnings.append(f"prop {t!r} não listado em ARCHETYPES_SUPPORTED (verifique antes de renderizar)")

    # 6. Este validator é determinístico e estrutural — a comprovação visual da
    # sequência vem do render real (remotion render --props=<arquivo>), que é
    # evidência SEPARADA deste módulo (ver render_event_video). Nunca simula frame.
    warnings.append(
        "plano validado em nível estrutural — a evidência visual REAL NÃO "
        "vem deste módulo; requer render real (remotion render)"
    )

    return {"valid": not problems, "problems": problems, "warnings": warnings}


def build_and_validate(total_duration_sec: float = 12.0) -> Dict[str, Any]:
    plan = build_container_event_plan(total_duration_sec=total_duration_sec)
    v = validate_container_event_plan(plan)
    return {"plan": plan, "validation": v}


# ----------------------------------------------------------------------------
# Render real (vertical test) — padrão de "ready / honest"
# ----------------------------------------------------------------------------
#
# Gera o MP4 do evento via Remotion, usando as mesmas flags de produção de
# main.py. Este módulo NÃO executa LLM, não faz upload e não decide publicação.
#
# Variáveis de ambiente:
#   REMOTION_BROWSER_EXECUTABLE  — caminho do chromium (ex.: /tmp/chromium)
#   REMOTION_AL2023_LIB          — dir com libnss/libnspr (ex.: /tmp/al2023/lib)
#   REMOTION_FONTS_PATH          — dir de fontes (ex.: /tmp/fonts)
#   REMOTION_RENDER              — '1' (default): executa render; '0': só valida e gera o plano JSON
#
# Uso:
#   python3 -m src.visual_event                       # valida + renderiza (com env vars)
#   python3 -m src.visual_event --skip-render         # valida o plano e grava o plano + validação
# ----------------------------------------------------------------------------


def render_event_video(
    out_mp4: Optional[Any] = None,
    browser_executable: Optional[str] = None,
    al2023_lib: Optional[str] = None,
    fonts_path: Optional[str] = None,
    quiet: bool = False,
) -> Dict[str, Any]:
    """Renderiza o vídeo do evento via Remotion. Retorna {"mp4": path, "plan": plan, "validation": v}."""
    import os
    import subprocess

    plan = build_container_event_plan()
    validation = validate_container_event_plan(plan)
    if not validation["valid"]:
        raise RuntimeError("Plano do evento inválido: " + "; ".join(validation["problems"]))

    root = Path(__file__).resolve().parent.parent
    engine_dir = root / "engine_3d"
    pub_dir = engine_dir / "public"
    pub_dir.mkdir(parents=True, exist_ok=True)
    props_file = pub_dir / "scene_plan_props.json"
    props_file.write_text(json.dumps({"plan": plan}, indent=2, ensure_ascii=False), encoding="utf-8")

    env = dict(os.environ)
    chromium = browser_executable or env.get("REMOTION_BROWSER_EXECUTABLE", "/tmp/chromium")
    lib_dir = al2023_lib or env.get("REMOTION_AL2023_LIB", "/tmp/al2023/lib")
    fonts = fonts_path or env.get("REMOTION_FONTS_PATH", "/tmp/fonts")
    env["LD_LIBRARY_PATH"] = lib_dir + (":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
    env["FONTCONFIG_PATH"] = fonts
    env.setdefault("HOME", "/tmp")

    out_mp4 = Path(out_mp4) if out_mp4 else (root / "output" / "event_container_fracture.mp4")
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
        print(f"[visual_event] render -> {out_mp4}")
        print(f"[visual_event] chromium: {chromium}")
        print(f"[visual_event] props: {props_file}")
    subprocess.run(cmd, cwd=str(engine_dir), check=True, env=env)
    return {"mp4": out_mp4, "plan": plan, "validation": validation}


def main_cli(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Evento visual: cuba rompe e líquido se espalha")
    parser.add_argument("--skip-render", action="store_true", help="só valida o plano e grava o plano JSON")
    parser.add_argument("--out", default=None, help="caminho do MP4 de saída")
    parser.add_argument("--browser-executable", default=None, help="caminho do chromium (default: env REMOTION_BROWSER_EXECUTABLE ou /tmp/chromium)")
    parser.add_argument("--no-quarantine", action="store_true", help="(sem efeito hoje) mantém compatibilidade flags do CLI")
    args = parser.parse_args(argv)

    plan = build_container_event_plan()
    validation = validate_container_event_plan(plan)
    print("PLANEJADO (estrutura):")
    for s in plan["event"]["steps"]:
        print(f"  {s['id']:<20} [{s['startSec']:5.1f}s–{s['endSec']:5.1f}s]  {s['intent']}")
    print(f"shots={len(plan['shots'])} | duration={plan['durationSec']}s | valid={validation['valid']}")
    for w in validation["warnings"]:
        print("  nota:", w)

    root = Path(__file__).resolve().parent.parent
    out = Path(args.out) if args.out else (root / "output" / "event_container_fracture.mp4")

    if args.skip_render:
        out_dir = root / "evidence" / "event_visual"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "scene_plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
        (out_dir / "validation.json").write_text(json.dumps(validation, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"plano + validação gravados em {out_dir}")
        print("render pulado (--skip-render)")
        return 0

    try:
        result = render_event_video(out_mp4=out, browser_executable=args.browser_executable)
    except RuntimeError as exc:
        print(f"[visual_event] BLOQUEADO: {exc}")
        return 2
    except subprocess.CalledProcessError as exc:
        print(f"[visual_event] RENDER FALHOU (código {exc.returncode})")
        return 2
    print(f"[visual_event] MP4 gravado: {result['mp4']} ({result['mp4'].stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(main_cli())
