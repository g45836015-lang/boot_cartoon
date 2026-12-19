"""EVENTO 3 — TORRE MEDIEVAL ATINGIDA POR UM RAIO (plano DETERMINÍSTICO, sem LLM).

Sequência obrigatória (narrativa):
    torre_intacta → tempestade → raio_atingindo → impacto →
    danos_localizados → queda_fragmentos → estado_final_danificado

O plano é UM shot contínuo (torre medieval de pedra, identidade mantida frame a frame).
A construção do builder é uma "prova estrutural" do plano; a comprovação VISUAL vem
do render real (remotion render --props=...) — este módulo não simula evidência visual.

Nenhum dano estrutural real (nem física) é simulado: écoregrafia determinística de
quantidade de caída/rachaduras/impact neste arquivo — ver engine_3d/src/Props3D.ts
(function buildMedievalTower). A persistência é visual, não física.

Validação do plano (determinística):
  - ordem/janelas dos steps;
  - cobertura do vídeo pelos shots consecutivos;
  - arquetipo suportado pelo motor (medieval_tower — engine_3d/src/Props3D.ts);
  - ausência de truncamento (cada step termina dentro do vídeo).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

# Passos na ordem exigida.
STEPS = (
    "torre_intacta",
    "tempestade",
    "raio_atingindo",
    "impacto",
    "danos_localizados",
    "queda_fragmentos",
    "estado_final_danificado",
)

STEP_INTENT = {
    "torre_intacta": "intact medieval stone tower, storm brewing, distant flashes",
    "tempestade": "rain visible, lightning flashes lighting the storm — tower still intact",
    "raio_atingindo": "lightning bolt descends toward the tower — trajectory legible",
    "impacto": "bolt hits the tower at one specific region — impact glow at the point of hit",
    "danos_localizados": "local damage appears — cracks, dent, loose stones at the hit region",
    "queda_fragmentos": "stone fragments detach from the hit region, fall to the ground and rest",
    "estado_final_danificado": "tower still standing but visibly damaged — cracks, dent and fallen fragments persist",
}

# Archetype usado no plano (espelho do que existe em engine_3d/src/Props3D.ts)
TOWER_ARCHETYPE = "medieval_tower"

# Set espelhado de engine_3d/src/Props3D.ts ARCHETYPE_SHAPES
ARCHETYPES_SUPPORTED = (
    "liquid_wave",
    "giant_barrel",
    "collapsible_building",
    "quadruped_animal",
    "wheeled_carriage",
    "wood_bridge",
    "medieval_tower",
)

# Janelas narrativas — alinhadas com o builder real (instabilidade/tempestade desde
# 1.8s; raio começa 4.0s, atinge 5.0s; danos 5.6s; fragmentos desprendem 5.9s, repousam
# até ~8.6s; estado final persiste até o fim do vídeo).
STEP_WINDOWS = (
    ("torre_intacta", 0.0, 1.8),
    ("tempestade", 1.8, 4.0),
    ("raio_atingindo", 4.0, 5.0),
    ("impacto", 4.9, 6.2),
    ("danos_localizados", 5.6, 7.8),
    ("queda_fragmentos", 6.4, 9.4),
    ("estado_final_danificado", 9.4, 11.6),
)

# worldSpec: crepúsculo tempestuoso de pedra (céu escuro + chão de terra escuro).
# Obs: céu escuro é proposital (storm) — normalizeWorldSpec só reidrata pretos
# puros (#000000/#0b0b14...), este valor sobrevive.
TOWER_WORLD_SPEC = {
    "atmosphere": {
        "skyColor": "#1b2536",
        "fogColor": "#2c3a4e",
        "fogDensity": 0.024,
        "ambientColor": "#6a7c97",
        "directionalColor": "#93a1b8",
        "isIndoor": False,
    },
    "ground": {
        "surfaceType": "dirt",
        "primaryColor": "#47413c",
        "secondaryColor": "#38322d",
        "pattern": "plain",
    },
    "perimeterScatter": [
        {"shapeType": "rock_formation", "color": "#454a52", "secondaryColor": "#393e45", "count": 5, "minScale": 0.9, "maxScale": 1.5, "distribution": "horizon_ring"},
        {"shapeType": "pine_tree", "color": "#2b3a2e", "secondaryColor": "#223024", "count": 4, "minScale": 0.8, "maxScale": 1.3, "distribution": "horizon_ring"},
    ],
}


def build_lightning_tower_plan(total_duration_sec: float = 12.0) -> Dict[str, Any]:
    """Constrói o plano do evento visual da torre

    UM shot contínuo (0 -> dur), com:
      - prop: torre medieval (medieval_tower) — animate='none', impactSec=5.0,
        visível desde o t=0 (torre intacta);
      - mundo: tempestade crepuscular (worldSpec) — céu escuro + chão de terra +
        perímetro com rochas e pinheiros;
      - câmera: enquadramento frontal ligeiramente alto (torre como protagonista).

    A coreografia (raio, danos, quedas) é renderizada pelo builder medieval_tower
    (engine_3d/src/Props3D.ts), não por simulação física.
    """
    dur = float(total_duration_sec)
    impact_at = 5.0
    steps = []
    for sid, t0, t1 in STEP_WINDOWS:
        steps.append({"id": sid, "startSec": t0, "endSec": min(t1, dur), "intent": STEP_INTENT[sid]})
    steps = [{**s, "endSec": min(s["endSec"], dur)} for s in steps]

    shots = [
        {
            "id": 1,
            "startSec": 0.0,
            "endSec": dur,
            "narrationText": "Uma torre medieval atingida por um raio durante uma tempestade.",
            "environment": "battlefield",
            "lightingMood": "cool_night",
            "cameraMove": "wide_establishing",
            "cameraTarget": [0.0, 2.0, 0.0],
            "cameraStartPos": [1.55, 2.7, 6.55],
            "cameraEndPos": [1.05, 2.4, 6.05],
            "worldSpec": copy.deepcopy(TOWER_WORLD_SPEC),
            "props": [
                {
                    "type": "custom_3d",
                    "shape": TOWER_ARCHETYPE,
                    "position": [0.0, 0.0, 0.0],
                    "animate": "none",
                    "triggerSec": 0.0,
                    "impactSec": impact_at,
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
        "title": "Torre medieval atingida por um raio",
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
            "id": "lightning_tower_strike",
            "steps": steps,
            "required_archetypes": [TOWER_ARCHETYPE],
            "timing_markers": {
                "rainStartSec": 1.5,
                "boltStartSec": 4.0,
                "impactSec": impact_at,
                "damageSec": 5.6,
                "fragmentDetachSec": 5.9,
                "fragmentRestSec": 8.6,
            },
        },
    }


def validate_lightning_tower_plan(plan: Dict[str, Any]) -> Dict[str, Any]:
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

    # 2. Ordem e dependência — raio depois da tempestade; danos depois do impacto;
    #    queda dos fragmentos depois do impacto; estado final depois da queda
    by_id = {s.get("id"): s for s in steps}
    intact = by_id.get("torre_intacta")
    storm = by_id.get("tempestade")
    strike = by_id.get("raio_atingindo")
    impact = by_id.get("impacto")
    damage = by_id.get("danos_localizados")
    fragments = by_id.get("queda_fragmentos")
    final = by_id.get("estado_final_danificado")

    if intact and storm and float(storm["startSec"]) < float(intact["startSec"]):
        problems.append("tempestade começa antes de torre_intacta")
    if storm and strike and float(strike["startSec"]) < float(storm["startSec"]):
        problems.append("raio_atingindo começa antes de tempestade")
    if intact and strike and float(strike["startSec"]) < float(intact["endSec"]) - 1.5:
        problems.append("raio_atingindo começa antes da torre mostrar estabilidade")
    if strike and impact and float(impact["startSec"]) < float(strike["startSec"]):
        problems.append("impacto começa antes de raio_atingindo")
    if impact and damage and float(damage["startSec"]) < float(impact["startSec"]):
        problems.append("danos_localizados começam antes do impacto")
    if impact and fragments and float(fragments["startSec"]) < float(impact["startSec"]) - 0.3:
        problems.append("queda_fragmentos começa antes do impacto")
    if damage and fragments and float(fragments["startSec"]) < float(damage["startSec"]) - 0.5:
        problems.append("queda_fragmentos começa antes dos danos se formarem")
    if fragments and final and float(final["startSec"]) < float(fragments["startSec"]):
        problems.append("estado_final_danificado começa antes da queda_fragmentos")
    if impact and final and float(final["startSec"]) < float(impact["endSec"]) - 0.5:
        problems.append("estado_final_danificado começa antes do impacto terminar")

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

    # 6. worldSpec obrigatório (céu escuro de tempestade + chão de terra) — sem
    # isso o céu/chão da tempestade não serão definidos
    for s in shots:
        ws = s.get("worldSpec") or {}
        atm = ws.get("atmosphere") or {}
        gnd = ws.get("ground") or {}
        if not atm.get("skyColor"):
            problems.append("shot worldSpec sem atmosphere.skyColor — o céu não será definido")
        if not atm.get("fogColor"):
            problems.append("shot worldSpec sem atmosphere.fogColor — a névoa não será definida")
        if not gnd.get("primaryColor"):
            problems.append("shot worldSpec sem ground.primaryColor — o chão não será definido")

    # 7. Timing markers devem existir e ser ordenados corretamente
    markers = (plan.get("event") or {}).get("timing_markers") or {}
    impact_at = markers.get("impactSec")
    if impact_at is None:
        problems.append("event.timing_markers sem impactSec")
    else:
        if not (0.0 < float(markers.get("boltStartSec", -1.0)) < float(impact_at)):
            problems.append("timing_markers.boltStartSec deve ser < impactSec e > 0")
        if not (float(impact_at) < float(markers.get("damageSec", -1.0))):
            problems.append("timing_markers.damageSec deve ser > impactSec")
        if not (float(impact_at) < float(markers.get("fragmentDetachSec", -1.0))):
            problems.append("timing_markers.fragmentDetachSec deve ser > impactSec")

    # 8. O validator é determinístico e estrutural — a comprovação visual REAL NÃO
    # vem deste módulo; requer render real (remotion render). Nunca simula frame.
    warnings.append(
        "plano validado em nível estrutural — a evidência visual REAL NÃO "
        "vem deste módulo; requer render real (remotion render)"
    )

    return {"valid": not problems, "problems": problems, "warnings": warnings}


def build_and_validate(total_duration_sec: float = 12.0) -> Dict[str, Any]:
    plan = build_lightning_tower_plan(total_duration_sec=total_duration_sec)
    v = validate_lightning_tower_plan(plan)
    return {"plan": plan, "validation": v}


# ----------------------------------------------------------------------------
# Render real — padrão de "ready / honest" (mesmo env do visual_event/bridge_event).
# ----------------------------------------------------------------------------
#
# Variáveis de ambiente:
#   REMOTION_BROWSER_EXECUTABLE  — caminho do chromium (ex.: /tmp/chromium)
#   REMOTION_AL2023_LIB          — dir com libnss/libnspr (ex.: /tmp/al2023/lib)
#   REMOTION_FONTS_PATH          — dir de fontes (ex.: /tmp/fonts)
# ----------------------------------------------------------------------------


def render_lightning_tower_video(
    out_mp4: Optional[Any] = None,
    browser_executable: Optional[str] = None,
    al2023_lib: Optional[str] = None,
    fonts_path: Optional[str] = None,
    quiet: bool = False,
) -> Dict[str, Any]:
    """Renderiza o vídeo do evento via Remotion. Retorna {"mp4": path, "plan": plan, "validation": v}."""
    import os
    import subprocess

    plan = build_lightning_tower_plan()
    validation = validate_lightning_tower_plan(plan)
    if not validation["valid"]:
        raise RuntimeError("Plano do evento inválido: " + "; ".join(validation["problems"]))

    root = Path(__file__).resolve().parent.parent
    engine_dir = root / "engine_3d"
    pub_dir = engine_dir / "public"
    pub_dir.mkdir(parents=True, exist_ok=True)
    props_file = pub_dir / "lightning_tower_event_props.json"
    props_file.write_text(json.dumps({"plan": plan}, indent=2, ensure_ascii=False), encoding="utf-8")

    env = dict(os.environ)
    chromium = browser_executable or env.get("REMOTION_BROWSER_EXECUTABLE", "/tmp/chromium")
    lib_dir = al2023_lib or env.get("REMOTION_AL2023_LIB", "/tmp/al2023/lib")
    fonts = fonts_path or env.get("REMOTION_FONTS_PATH", "/tmp/fonts")
    env["LD_LIBRARY_PATH"] = lib_dir + (":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
    env["FONTCONFIG_PATH"] = fonts
    env.setdefault("HOME", "/tmp")

    out_mp4 = Path(out_mp4) if out_mp4 else (root / "output" / "event_lightning_tower.mp4")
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
        print(f"[lightning_tower_event] render -> {out_mp4}")
        print(f"[lightning_tower_event] chromium: {chromium}")
        print(f"[lightning_tower_event] props: {props_file}")
    subprocess.run(cmd, cwd=str(engine_dir), check=True, env=env)
    return {"mp4": out_mp4, "plan": plan, "validation": validation}


def main_cli(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Evento visual: torre medieval atingida por um raio")
    parser.add_argument("--skip-render", action="store_true", help="só valida o plano e grava o plano JSON")
    parser.add_argument("--out", default=None, help="caminho do MP4 de saída")
    parser.add_argument("--browser-executable", default=None, help="caminho do chromium")
    args = parser.parse_args(argv)

    plan = build_lightning_tower_plan()
    validation = validate_lightning_tower_plan(plan)
    print("PLANEJADO (estrutura):")
    for s in plan["event"]["steps"]:
        print(f"  {s['id']:<28} [{s['startSec']:5.1f}s–{s['endSec']:5.1f}s]  {s['intent']}")
    print(f"shots={len(plan['shots'])} | duration={plan['durationSec']}s | valid={validation['valid']}")
    for w in validation["warnings"]:
        print("  nota:", w)

    root = Path(__file__).resolve().parent.parent
    out = Path(args.out) if args.out else (root / "output" / "event_lightning_tower.mp4")

    if args.skip_render:
        out_dir = root / "evidence" / "event_lightning_tower"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "scene_plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
        (out_dir / "validation.json").write_text(json.dumps(validation, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"plano + validação gravados em {out_dir}")
        print("render pulado (--skip-render)")
        return 0

    try:
        result = render_lightning_tower_video(out_mp4=out, browser_executable=args.browser_executable)
    except RuntimeError as exc:
        print(f"[lightning_tower_event] BLOQUEADO: {exc}")
        return 2
    except subprocess.CalledProcessError as exc:
        print(f"[lightning_tower_event] RENDER FALHOU (código {exc.returncode})")
        return 2
    print(f"[lightning_tower_event] MP4 gravado: {result['mp4']} ({result['mp4'].stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    import sys

    sys.exit(main_cli())
