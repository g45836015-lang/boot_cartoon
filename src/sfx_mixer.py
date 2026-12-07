import math
import random
import struct
import subprocess
import wave
from pathlib import Path
from typing import Any, Dict, List


def _build_groovy_bgm(out_wav: Path, duration_sec: float) -> None:
    """
    Gera trilha instrumental animada e calorosa estilo Ricks Clips (marimba + baixo pizzicato + pulso rítmico)
    em Python puro (sem depender de download externo, 100% determinístico e $0).
    """
    sr = 44100
    n_samples = int(sr * (duration_sec + 1.5))
    bpm = 114.0
    step_sec = 60.0 / bpm / 2.0  # colcheia (~0.263s)
    step_len = int(sr * step_sec)

    # Progressão cativante Am - F - C - G (frequências em Hz)
    chords = [
        (220.00, [440.00, 523.25, 659.25, 523.25]),  # Am
        (174.61, [349.23, 440.00, 523.25, 440.00]),  # F
        (261.63, [392.00, 523.25, 659.25, 523.25]),  # C
        (196.00, [392.00, 493.88, 587.33, 493.88]),  # G
    ]

    buf = [0.0] * n_samples
    rng = random.Random(42)

    total_steps = n_samples // step_len + 1
    for st in range(total_steps):
        bar = (st // 8) % len(chords)
        bass_f, arp = chords[bar]
        note_f = arp[st % len(arp)]
        t0 = st * step_len

        # 1) Marimba / Pluck melódico quente (fundamental + 2ª harmônica)
        pluck_dur = min(int(sr * 0.24), n_samples - t0)
        for i in range(pluck_dur):
            dt = i / sr
            env = math.exp(-dt * 14.0) * (1.0 - math.exp(-dt * 180.0))
            val = 0.20 * env * (math.sin(2 * math.pi * note_f * dt) + 0.22 * math.sin(2 * math.pi * note_f * 2.0 * dt))
            buf[t0 + i] += val

        # 2) Baixo pizzicato nos tempos fortes (0 e 4 de cada compasso)
        if st % 4 == 0:
            bass_dur = min(int(sr * 0.32), n_samples - t0)
            for i in range(bass_dur):
                dt = i / sr
                env = math.exp(-dt * 9.0) * (1.0 - math.exp(-dt * 120.0))
                val = 0.26 * env * math.sin(2 * math.pi * (bass_f * 0.5) * dt)
                buf[t0 + i] += val

        # 3) Snap / Shaker leve nos contratempo (2 e 6)
        if st % 4 == 2:
            shk_dur = min(int(sr * 0.05), n_samples - t0)
            for i in range(shk_dur):
                dt = i / sr
                env = math.exp(-dt * 70.0)
                buf[t0 + i] += 0.06 * env * (rng.random() * 2.0 - 1.0)

    out_wav.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(out_wav), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        frames = bytearray()
        for s in buf:
            v = max(-1.0, min(1.0, s))
            frames.extend(struct.pack("<h", int(v * 32767)))
        wf.writeframes(bytes(frames))


def _ensure_sfx_files(sfx_dir: Path) -> Dict[str, Path]:
    sfx_dir.mkdir(parents=True, exist_ok=True)
    specs = {
        "thud": "aevalsrc=0.85*sin(2*PI*(120*exp(-4*t)+44)*t)*exp(-7*t):s=44100:d=0.35",
        "hammer_tap": "aevalsrc=(0.75*sin(2*PI*1180*t)+0.45*sin(2*PI*2350*t))*exp(-36*t):s=44100:d=0.14",
        "pop": "aevalsrc=0.78*sin(2*PI*(540+950*exp(-55*t))*t)*exp(-46*t):s=44100:d=0.12",
        "vault_open": "aevalsrc=0.6*sin(2*PI*(95+35*t)*t)*exp(-1.7*t)+0.25*sin(2*PI*420*t)*exp(-3.5*t):s=44100:d=0.90",
        "whoosh": "anoisesrc=d=0.22:c=pink:r=44100",
        "cash_ding": "aevalsrc=(0.7*sin(2*PI*1396.9*t)+0.45*sin(2*PI*2093.0*t))*exp(-5.0*t):s=44100:d=0.55",
    }
    paths: Dict[str, Path] = {}
    for name, src_expr in specs.items():
        p = sfx_dir / f"{name}.wav"
        paths[name] = p
        if p.exists():
            continue
        af = (
            "bandpass=f=950:width_type=h:w=650,afade=t=in:st=0:d=0.05,afade=t=out:st=0.10:d=0.12,volume=0.95"
            if name == "whoosh"
            else "afade=t=out:st=0.07:d=0.05"
        )
        subprocess.run(
            ["ffmpeg", "-y", "-f", "lavfi", "-i", src_expr, "-af", af, str(p)],
            check=True,
            capture_output=True,
        )
    return paths


def mix_voice_and_sfx(
    voice_mp3: Path,
    scene_plan: Dict[str, Any],
    work_dir: Path,
    out_mp3: Path,
) -> Path:
    """Mixa narração limpa + trilha marimba audível (-19dB com sidechain) + SFX em cortes e ações."""
    sfx_map = _ensure_sfx_files(work_dir / "sfx")
    dur = float(scene_plan.get("durationSec", 45.0))

    events: List[tuple] = []
    prev_env = None
    for i, sh in enumerate(scene_plan.get("shots", [])):
        cur_env = sh.get("environment")
        if i > 0 and cur_env != prev_env:
            # Whoosh apenas nas trocas reais de cenário (evita excesso em cortes de 1.5s)
            events.append((sfx_map["whoosh"], max(0, int(float(sh["startSec"]) * 1000) - 60)))
        prev_env = cur_env
        for ev in (sh.get("sfxEvents") or []):
            tp = str(ev.get("type", ""))
            if tp in sfx_map:
                events.append((sfx_map[tp], max(0, int(float(ev.get("timeSec", sh["startSec"])) * 1000))))
        for info in (sh.get("infoProps") or []):
            events.append((sfx_map["pop"], max(0, int(float(info.get("triggerSec", sh["startSec"])) * 1000))))

    events = events[:24]

    bgm_wav = work_dir / "bgm_groovy.wav"
    _build_groovy_bgm(bgm_wav, dur)

    cmd = ["ffmpeg", "-y", "-i", str(voice_mp3), "-i", str(bgm_wav)]
    fparts = [
        "[0:a]aresample=44100,volume=1.18,asplit=2[vo][vo_sc]",
        "[1:a]aresample=44100,lowpass=f=2900,volume=0.25[bm_raw]",
        "[bm_raw][vo_sc]sidechaincompress=threshold=0.018:ratio=5.2:attack=6:release=180[bm]",
    ]
    labels = ["[vo]", "[bm]"]

    for idx, (sp, ms) in enumerate(events, start=2):
        cmd.extend(["-i", str(sp)])
        vol = "0.24" if sp.name == "whoosh.wav" else "0.48"
        fparts.append(f"[{idx}:a]aresample=44100,adelay={ms}|{ms},volume={vol}[sx{idx}]")
        labels.append(f"[sx{idx}]")

    fstr = (
        ";".join(fparts)
        + f";{''.join(labels)}amix=inputs={len(labels)}:duration=first:dropout_transition=1:normalize=0,"
        f"apad=whole_dur={dur:.3f},alimiter=limit=0.95[aout]"
    )
    out_mp3.parent.mkdir(parents=True, exist_ok=True)
    cmd.extend(["-filter_complex", fstr, "-map", "[aout]", "-t", f"{dur:.3f}", "-c:a", "libmp3lame", "-b:a", "192k", str(out_mp3)])
    subprocess.run(cmd, check=True, capture_output=True)
    return out_mp3
