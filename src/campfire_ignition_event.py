"""EVENTO 4 — VIAJANTE ACENDE UMA FOGUEIRA (plano DETERMINÍSTICO, sem LLM).

Sequência obrigatória (narrativa):
    campfire_apagada → viajante_aproxima → posicionado_na_frente → acao_fogo_aceso →
    ignicao → madeira_que_pega → chamas_crescem → luz_aquecendo → estado_final_acesa

Narrativa em pré-clareza:
    - O fogo nasce EXTINTO (lenhas carbonizadas, cinza, sem luz) e termina ACESO — o estado
      é persistente (chamas lanterninas continuam vivas até o fim do vídeo).
    - O efeito visual (fagulhas/brasas/chamas/luz) acontece APENAS DEPOIS da ação do viajante
      (gesto de inclinação/poçonada na direção do fogo — `inspect_lean`).
    - Um espectador sem o roteiro lê a causa→efeito: viajante caminha → chega perto do fogo →
      se inclina/pogona → fagulhas → brasas → chamas crescem → luz quente ilumina pessoas + entorno.

O plano é UM shot de abordagem (caminhada) + UM shot de ação (ignição) — o mesmo esqueleto
multi-shot usado pelo evento da ponte. As posições nos bordes da junção são IDÊNTICAS
(transição contínua entre tomadas). A coreografia das chamas é renderizada pelo builder
campfire (engine_3d/src/Props3D.ts), não por física.

Validação (determinística): coerência estrutural do plano (ordem, janelas, cobertura, mundo,
archetypes, markers e continuidade de câmera/personagem na junção de shots).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

STEPS = (
    "campfire_apagada",
    "viajante_aproxima",
    "posicionado_na_frente",
    "acao_fogo_aceso",
    "ignicao",
    "madeira_que_pega",
    "chamas_crescem",
    "luz_aquecendo",
    "estado_final_acesa",
)

STEP_INTENT = {
    "campfire_apagada": "camping scene at night — campfire extinguished, logs charred, no light",
    "viajante_aproxima": "traveler approaches the dark campfire — legible walking stride",
    "posicionado_na_frente": "traveler arrives in front of the fire — arrival reads as stationary",
    "acao_fogo_aceso": "traveler performs the recognized action (lean/poke toward the fire)",
    "ignicao": "sparks burst from the logs — ignition effect tied to the action's moment",
    "madeira_que_pega": "charred wood catches flame — embers glow under the logs",
    "chamas_crescem": "flames grow gradually — slow visual build-up with flicker",
    "luz_aquecendo": "warm firelight illuminates the traveler and the surrounding environment",
    "estado_final_acesa": "traveler near a lit fire — firelight persists to the end of the video",
}

# Archetype usado no plano (espelho de Props3D.ts ARCHETYPE_SHAPES)
CAMPFIRE_ARCHETYPE = "campfire"
ARCHETYPES_SUPPORTED = (
    "liquid_wave",
    "giant_barrel",
    "collapsible_building",
    "quadruped_animal",
    "wheeled_carriage",
    "wood_bridge",
    "medieval_tower",
    "campfire",
)

# --------------------------------------------------------------------------
# Coreografia (tempo ABSOLUTO em segundos, no vídeo)
# --------------------------------------------------------------------------
ARRIVAL_TIME = 4.3          # viajante chega em frente ao fogo
LEAN_SEC = 5.0             # gesto de inclinação/poçonada (inspect_lean)
SPARK_SEC = 5.75            # rajada de fagulhas
EMBER_SEC = 6.10            # brasas sob a lenha
FLAME_START_SEC = 6.30     # chamas crescem
FLAME_FULL_SEC = 8.90      # chamas em intensidade plena
LIGHT_SEC = 6.10           # luz quente começa a crescer com as brasas
LIGHT_FULL_SEC = 8.90      # luz plena (persiste até o fim)

# Geometria da cena (world coordinates — a câmera já faz a 9:16 legibilidade)
FIRE_POS = [0.45, 0.0, 0.15]
TRAVELER_START = [-1.25, 0.0, 0.55]
TRAVELER_ARRIVAL = [-0.18, 0.0, 0.55]
TRAVELER_ROT_Y = 0.75       # 3/4 rosto→foće, legível p/ espectador
CAM_TARGET = [-0.40, 0.90, 0.10]

# worldSpec — floresta noturna (céu azul-marinho, névoa azul fria, chão verde-escuro, pinheiros)
NIGHT_FOREST_WORLD = {
    "atmosphere": {
        "skyColor": "#17243a",
        "fogColor": "#18243a",
        "fogDensity": 0.024,
        "ambientColor": "#45566f",
        "directionalColor": "#b6c8de",
        "isIndoor": True,
    },
    "ground": {
        "surfaceType": "grass",
        "primaryColor": "#222c1d",
        "secondaryColor": "#1c2517",
        "pattern": "plain",
    },
    "perimeterScatter": [
        {"shapeType": "pine_tree", "color": "#1f3023", "secondaryColor": "#18271c",
         "count": 9, "minScale": 1.0, "maxScale": 1.6, "distribution": "horizon_ring"},
        {"shapeType": "rock_formation", "color": "#3a4048", "secondaryColor": "#2c3138",
         "count": 4, "minScale": 0.7, "maxScale": 1.2, "distribution": "horizon_ring"},
    ],
}

# Janelas narrativas (ids como acima, na ordem obrigatória)
STEP_WINDOWS = (
    ("campfire_apagada", 0.0, 1.7),
    ("viajante_aproxima", 1.3, 4.3),
    ("posicionado_na_frente", 4.0, 5.0),
    ("acao_fogo_aceso", 4.9, 6.0),
    ("ignicao", 5.7, 6.5),
    ("madeira_que_pega", 6.2, 7.4),
    ("chamas_crescem", 6.9, 9.3),
    ("luz_aquecendo", 7.1, 10.3),
    ("estado_final_acesa", 9.3, 11.9),
)


def _fire_spec(shot_start: float) -> Dict[str, Any]:
    """O fogo é um prop com tempos LOCAIS ao shot (o motor os compara a tempo local do shot).

    Shot 1 (0 → 4.3s): choreography ocorre no shot 2 (os tempos locais = tempos absolutos,
    que estão todos depois do fim do shot) — o fogo é dormente, extinguido.
    Shot 2 (4.3 → 12.0s): tempos locais = tempos absolutos − 4.3s.
    """
    def lt(absolute: float) -> float:
        return round(absolute - shot_start, 3)

    return {
        "type": "custom_3d",
        "shape": CAMPFIRE_ARCHETYPE,
        "position": list(FIRE_POS),
        "animate": "none",
        "triggerSec": 0.0,
        "sparkSec": lt(SPARK_SEC),
        "emberSec": lt(EMBER_SEC),
        "flameStartSec": lt(FLAME_START_SEC),
        "flameFullSec": lt(FLAME_FULL_SEC),
        "scale": 1.0,
    }


def build_campfire_ignition_plan(total_duration_sec: float = 12.0) -> Dict[str, Any]:
    """Plano do evento: um shot de abordagem (caminhada) + um shot de ação/ignição.

    Shot 1 (0 → 4.3s): traveler caminha para a frente do fogo extinguido.
    Shot 2 (4.3 → 12.0s): traveler chega, se inclina (inspect_lean), fagulhas,
    brasas, chamas crescem e a luz quente persiste até o fim.

    A junção entre shots é CONTÍNUA: a posição do traveler e a câmera nos bordes
    são idênticas entre os dois shots.
    """
    dur = float(total_duration_sec)
    shot1_end = ARRIVAL_TIME

    shots = [
        {
            "id": 1,
            "startSec": 0.0,
            "endSec": shot1_end,
            "narrationText": "Um viajante chega a uma fogueira extinta à noite na floresta.",
            "environment": "battlefield",
            "lightingMood": "cool_night",
            "cameraMove": "wide_establishing",
            "cameraTarget": list(CAM_TARGET),
            "cameraStartPos": [0.85, 2.20, 6.45],
            "cameraEndPos": [0.70, 1.85, 5.70],
            "worldSpec": copy.deepcopy(NIGHT_FOREST_WORLD),
            "props": [_fire_spec(0.0)],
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
            "startSec": shot1_end,
            "endSec": dur,
            "narrationText": "O viajante pega a lenha, solta faíscas e a chama floresce.",
            "environment": "battlefield",
            "lightingMood": "cool_night",
            "cameraMove": "wide_establishing",
            "cameraTarget": list(CAM_TARGET),
            "cameraStartPos": [0.70, 1.85, 5.70],
            "cameraEndPos": [0.40, 1.50, 5.00],
            "worldSpec": copy.deepcopy(NIGHT_FOREST_WORLD),
            "props": [_fire_spec(shot1_end)],
            "characters": [
                {
                    "characterId": "traveler",
                    "position": list(TRAVELER_ARRIVAL),
                    "rotationY": TRAVELER_ROT_Y,
                    "gesture": "inspect_lean",
                    "gestureTriggerSec": LEAN_SEC,
                    "expression": "determined",
                    "expressionAlt": "happy",
                    "expressionAltSec": EMBER_SEC,
                },
            ],
            "crowds": [],
            "infoProps": [],
            "sfxEvents": [],
        },
    ]

    # Catálogo único de personagens (compartilhado pelos dois shots)
    catalog = [
        {
            "id": "traveler",
            "role": "traveler",
            "shirtColor": "#c29255",
            "pantsColor": "#3e3428",
            "skinColor": "#c8956c",
            "outfitStyle": "casual",
            "accessories": ["scarf", "cap"],
            "scale": 1.0,
        },
    ]

    steps = []
    for sid, t0, t1 in STEP_WINDOWS:
        steps.append({"id": sid, "startSec": t0, "endSec": min(t1, dur), "intent": STEP_INTENT[sid]})
    steps = [{**s, "endSec": min(s["endSec"], dur)} for s in steps]

    return {
        "title": "Viajante acende uma fogueira",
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
            "id": "campfire_ignition",
            "steps": steps,
            "required_archetypes": [CAMPFIRE_ARCHETYPE],
            "timing_markers": {
                "leanSec": LEAN_SEC,
                "sparkSec": SPARK_SEC,
                "emberSec": EMBER_SEC,
                "flameStartSec": FLAME_START_SEC,
                "flameFullSec": FLAME_FULL_SEC,
                "fireLightSec": LIGHT_SEC,
                "fireLightFullSec": LIGHT_FULL_SEC,
                "arrivalSec": ARRIVAL_TIME,
            },
        },
    }


def validate_campfire_ignition_plan(plan: Dict[str, Any]) -> Dict[str, Any]:
    """Validação DETERMINÍSTICA do plano (não evidência visual)."""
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

    # 2. Ordem e dependências narrativas
    by_id = {s.get("id"): s for s in steps}
    extinguished = by_id.get("campfire_apagada")
    walk = by_id.get("viajante_aproxima")
    arrival = by_id.get("posicionado_na_frente")
    action = by_id.get("acao_fogo_aceso")
    ignition = by_id.get("ignicao")
    wood = by_id.get("madeira_que_pega")
    flames = by_id.get("chamas_crescem")
    light = by_id.get("luz_aquecendo")
    final = by_id.get("estado_final_acesa")

    if extinguished and walk and float(walk["startSec"]) < float(extinguished["startSec"]):
        problems.append("viajante_aproxima começa antes de campfire_apagada")
    if walk and arrival and float(arrival["startSec"]) < float(walk["startSec"]):
        problems.append("posicionado_na_frente começa antes de viajante_aproxima")
    if arrival and action and float(action["startSec"]) < float(arrival["startSec"]) - 0.5:
        problems.append("acao_fogo_aceso começa antes da chegada")
    if action and ignition and float(ignition["startSec"]) < float(action["startSec"]):
        problems.append("ignicao começa antes da acao_fogo_aceso")
    if ignition and wood and float(wood["startSec"]) < float(ignition["startSec"]) - 0.3:
        problems.append("madeira_que_pega começa antes da ignicao")
    if wood and flames and float(flames["startSec"]) < float(wood["startSec"]) - 0.3:
        problems.append("chamas_crescem começa antes de madeira_que_pega")
    if flames and light and float(light["startSec"]) < float(flames["startSec"]) - 0.3:
        problems.append("luz_aquecendo começa antes das chamas crescer")
    if light and final and float(final["startSec"]) < float(light["startSec"]) - 0.3:
        problems.append("estado_final_acesa começa antes da luz_aquecendo")
    if flames and final and float(final["startSec"]) < float(flames["startSec"]) - 0.3:
        problems.append("estado_final_acesa começa antes das chamas crescerem")

    # 3. Cobertura do plano — cada step coberto pelos shots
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

    # 4. Shots ordenados e não sobrepostos
    for i in range(1, len(shots)):
        prev = shots[i - 1]
        cur = shots[i]
        if float(cur.get("startSec", 0.0)) < float(prev.get("endSec", 0.0)) - 0.05:
            problems.append(f"shot id={cur.get('id')} começa antes do anterior terminar (sobreposição)")

    # 5. Continuidade de câmera/personagem na junção de shots
    if len(shots) >= 2:
        s1, s2 = shots[0], shots[1]
        if (s1.get("cameraEndPos") or []) != (s2.get("cameraStartPos") or []):
            problems.append("câmera não contínua na junção de shots (cameraEndPos != cameraStartPos)")
        p1 = (s1.get("characters") or [{}])[0]
        p2 = (s2.get("characters") or [{}])[0]
        if p1.get("walkEndPosition") != p2.get("position"):
            problems.append("personagem não contínuo na junção de shots (walkEndPosition != position)")

    # 6. Archetype usado é suportado pelo motor
    used = set()
    for s in shots:
        for p in s.get("props") or []:
            if isinstance(p, dict) and p.get("type"):
                used.add(p.get("shape"))
    for t in used:
        if t not in ARCHETYPES_SUPPORTED:
            warnings.append(f"archetype {t!r} não listado em ARCHETYPES_SUPPORTED (verifique antes de renderizar)")

    # 7. worldSpec obrigatório — céu noturno + chão escuro (o céu não pode ser branco/preto puro)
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
        if not (gnd.get("primaryColor") or "").lower().startswith("#"):
            problems.append("shot worldSpec ground.primaryColor não é uma cor hex")

    # 8. Timing markers existem e respeitam a cadeia causal
    markers = (plan.get("event") or {}).get("timing_markers") or {}
    for k in ("leanSec", "sparkSec", "emberSec", "flameStartSec", "flameFullSec", "fireLightSec", "arrivalSec"):
        if markers.get(k) is None:
            problems.append(f"event.timing_markers sem {k}")
    lean = markers.get("leanSec")
    spark = markers.get("sparkSec")
    ember = markers.get("emberSec")
    flame_start = markers.get("flameStartSec")
    flame_full = markers.get("flameFullSec")
    light = markers.get("fireLightSec")
    if lean is not None and spark is not None and float(spark) < float(lean):
        problems.append("sparkSec deve ser >= leanSec (fagulhas antes da ação não são causais)")
    if spark is not None and ember is not None and float(ember) < float(spark):
        problems.append("emberSec deve ser >= sparkSec")
    if ember is not None and flame_start is not None and float(flame_start) < float(ember):
        problems.append("flameStartSec deve ser >= emberSec (chamas antes das brasas)")
    if flame_start is not None and flame_full is not None and float(flame_full) < float(flame_start):
        problems.append("flameFullSec deve ser >= flameStartSec")
    if light is not None and flame_start is not None and float(light) > float(flame_start) + 0.6:
        problems.append("fireLightSec deve ser ~<= flameStartSec (luz não pode nascer muito depois das chamas)")
    if lean is not None and float(lean) <= 0.0:
        problems.append("leanSec deve ser > 0")
    if flame_full is not None and float(flame_full) >= total:
        problems.append("flameFullSec deve ser < durationSec (chamas plenas antes do fim)")
    if markers.get("arrivalSec") is not None and float(markers["arrivalSec"]) >= total:
        problems.append("arrivalSec deve ser < durationSec")

    # 9. Os tempos dos props usam a referência LOCAL ao shot (na prática, compatível)
    for s in shots:
        shot_start = float(s.get("startSec", 0.0))
        for p in s.get("props") or []:
            if not isinstance(p, dict):
                continue
            if p.get("type") != "custom_3d":
                continue
            if p.get("shape") != CAMPFIRE_ARCHETYPE:
                continue
            for key in ("sparkSec", "emberSec", "flameStartSec", "flameFullSec"):
                v = p.get(key)
                if v is None:
                    problems.append(f"fire prop no shot {s.get('id')} sem {key}")
                    continue
                # tempo local ao shot não pode ser negativo; valores além do fim do
                # shot representam o fogo dormente naquele shot (aguardando o shot seguinte)
                if float(v) < 0.0:
                    problems.append(f"fire prop {key}={v} negativo (tempo local ao shot)")

    # 10. Personagem: arco de um único humanoid (humanoid animado) — walk → inspect_lean
    for s in shots:
        for cp in s.get("characters") or []:
            if not isinstance(cp, dict):
                continue
            cid = cp.get("characterId")
            if cid != "traveler":
                continue
            spec = next((c for c in plan.get("charactersCatalog") or [] if c.get("id") == cid), None)
            if spec is None:
                problems.append(f"personagem {cid!r} ausente de charactersCatalog")
    p_walk = next((cp for s in shots for cp in (s.get("characters") or []) if cp.get("characterId") == "traveler"), None)
    if p_walk and p_walk.get("gesture") not in ("walk", "inspect_lean"):
        problems.append(f"traveler no shot inicial deve caminhar ou inclinar (gesture={p_walk.get('gesture')!r})")

    # 11. O validator é determinístico e estrutural — a comprovação visual REAL NÃO
    # vem deste módulo; requer render real (remotion render).
    warnings.append(
        "plano validado em nível estrutural — a evidência visual REAL NÃO "
        "vem deste módulo; requer render real (remotion render)"
    )

    return {"valid": not problems, "problems": problems, "warnings": warnings}


def build_and_validate(total_duration_sec: float = 12.0) -> Dict[str, Any]:
    plan = build_campfire_ignition_plan(total_duration_sec=total_duration_sec)
    v = validate_campfire_ignition_plan(plan)
    return {"plan": plan, "validation": v}


# ----------------------------------------------------------------------------
# Render real — padrão de "ready / honest" (mesmo env do lightning_tower).
# ----------------------------------------------------------------------------


def render_campfire_ignition_video(
    out_mp4: Optional[Any] = None,
    browser_executable: Optional[str] = None,
    al2023_lib: Optional[str] = None,
    fonts_path: Optional[str] = None,
    quiet: bool = False,
) -> Dict[str, Any]:
    """Renderiza o vídeo do evento via Remotion. Retorna {"mp4": path, "plan": plan, "validation": v}."""
    import os
    import subprocess

    plan = build_campfire_ignition_plan()
    validation = validate_campfire_ignition_plan(plan)
    if not validation["valid"]:
        raise RuntimeError("Plano do evento inválido: " + "; ".join(validation["problems"]))

    root = Path(__file__).resolve().parent.parent
    engine_dir = root / "engine_3d"
    pub_dir = engine_dir / "public"
    pub_dir.mkdir(parents=True, exist_ok=True)
    props_file = pub_dir / "campfire_ignition_event_props.json"
    props_file.write_text(json.dumps({"plan": plan}, indent=2, ensure_ascii=False), encoding="utf-8")

    env = dict(os.environ)
    chromium = browser_executable or env.get("REMOTION_BROWSER_EXECUTABLE", "/tmp/chromium")
    lib_dir = al2023_lib or env.get("REMOTION_AL2023_LIB", "/tmp/al2023/lib")
    fonts = fonts_path or env.get("REMOTION_FONTS_PATH", "/tmp/fonts")
    env["LD_LIBRARY_PATH"] = lib_dir + (":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
    env["FONTCONFIG_PATH"] = fonts
    env.setdefault("HOME", "/tmp")

    out_mp4 = Path(out_mp4) if out_mp4 else (root / "output" / "event_campfire_ignition.mp4")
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
        print(f"[campfire_ignition_event] render -> {out_mp4}")
        print(f"[campfire_ignition_event] chromium: {chromium}")
        print(f"[campfire_ignition_event] props: {props_file}")
    subprocess.run(cmd, cwd=str(engine_dir), check=True, env=env)
    return {"mp4": out_mp4, "plan": plan, "validation": validation}


def capture_evidence_frames(
    timestamp_sec: List[float],
    out_dir: Optional[Path] = None,
    browser_executable: Optional[str] = None,
    quiet: bool = False,
) -> List[Path]:
    """Captura frames de evidência via `remotion still` — tempo absoluto por frame."""
    import os
    import subprocess

    plan = build_campfire_ignition_plan()
    root = Path(__file__).resolve().parent.parent
    engine_dir = root / "engine_3d"
    out_dir = Path(out_dir) if out_dir else (root / "evidence" / "event_campfire_ignition" / "frames")
    out_dir.mkdir(parents=True, exist_ok=True)
    props_file = engine_dir / "public" / "campfire_ignition_event_props.json"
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
            str(remotion_bin),
            "still",
            "src/index.ts",
            "Cartoon3DShort",
            str(out_png.resolve()),
            f"--frame={frame_idx}",
            "--gl=swangle",
            "--log=error",
            f"--props={props_file}",
            f"--browser-executable={chromium}",
        ]
        if not quiet:
            print(f"[campfire_ignition_event] frame {frame_idx} ({ts}s) -> {out_png}")
        subprocess.run(cmd, cwd=str(engine_dir), check=True, env=env)
        written.append(out_png)
    return written


def main_cli(argv=None) -> int:
    import argparse

    parser = argparse.ArgumentParser(description="Evento visual: viajante acende uma fogueira")
    parser.add_argument("--skip-render", action="store_true", help="só valida o plano e grava o plano JSON")
    parser.add_argument("--out", default=None, help="caminho do MP4 de saída")
    parser.add_argument("--browser-executable", default=None, help="caminho do chromium")
    args = parser.parse_args(argv)

    plan = build_campfire_ignition_plan()
    validation = validate_campfire_ignition_plan(plan)
    print("PLANEJADO (estrutura):")
    for s in plan["event"]["steps"]:
        print(f"  {s['id']:<28} [{s['startSec']:5.1f}s–{s['endSec']:5.1f}s]  {s['intent']}")
    print(f"shots={len(plan['shots'])} | duration={plan['durationSec']}s | valid={validation['valid']}")
    for w in validation["warnings"]:
        print("  nota:", w)

    root = Path(__file__).resolve().parent.parent
    out = Path(args.out) if args.out else (root / "output" / "event_campfire_ignition.mp4")

    # Grava o props file que o remotion render/still consome.
    props_file = root / "engine_3d" / "public" / "campfire_ignition_event_props.json"
    props_file.parent.mkdir(parents=True, exist_ok=True)
    props_file.write_text(json.dumps({"plan": plan}, indent=2, ensure_ascii=False), encoding="utf-8")

    if args.skip_render:
        out_dir = root / "evidence" / "event_campfire_ignition"
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "scene_plan.json").write_text(json.dumps(plan, indent=2, ensure_ascii=False), encoding="utf-8")
        (out_dir / "validation.json").write_text(json.dumps(validation, indent=2, ensure_ascii=False), encoding="utf-8")
        print(f"plano + validação gravados em {out_dir}")
        print("render pulado (--skip-render)")
        return 0

    try:
        result = render_campfire_ignition_video(out_mp4=out, browser_executable=args.browser_executable)
    except RuntimeError as exc:
        print(f"[campfire_ignition_event] BLOQUEADO: {exc}")
        return 2
    except subprocess.CalledProcessError as exc:
        print(f"[campfire_ignition_event] RENDER FALHOU (código {exc.returncode})")
        return 2
    print(f"[campfire_ignition_event] MP4 gravado: {result['mp4']} ({result['mp4'].stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    import subprocess
    import sys

    sys.exit(main_cli())
