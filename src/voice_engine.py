import asyncio
import json
import os
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Tuple

import edge_tts
import requests

from config import Channel3DConfig


@dataclass
class WordTiming:
    word: str
    start: float
    end: float


@dataclass
class SentenceWindow:
    id: int
    text: str
    start_sec: float
    end_sec: float


def _probe_duration(path: Path) -> float:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1", str(path),
        ],
        text=True,
        timeout=10,
    ).strip()
    return float(out)


def _sentence_prosody(idx: int, total: int, text: str, base_rate: str) -> Tuple[str, str, float]:
    """
    Modulação prosódica por frase estilo contador de histórias (Ricks Clips):
    - Gancho (#0): enérgico (+8%, +2Hz) com pausa rápida de impacto (0.10s)
    - Pergunta / Suspense: levemente mais grave e curioso (+4%, -2Hz, 0.14s)
    - Clímax / Exclamação: ritmo rápido empolgado (+11%, +3Hz, 0.10s)
    - Desfecho final: firme e satisfatório (+6%, +1Hz)
    """
    t_low = text.lower()
    if idx == 0:
        return "+9%", "+2Hz", 0.10
    if idx == total - 1:
        return "+6%", "+1Hz", 0.05
    if "?" in text or any(k in t_low for k in ("mas", "porém", "só que", "but", "however", "então", "so")):
        return "+5%", "-2Hz", 0.16
    if "!" in text or any(k in t_low for k in ("milhões", "bilhões", "million", "billion", "incrível", "crazy", "insane")):
        return "+11%", "+3Hz", 0.15
    return base_rate if base_rate != "+3%" else "+8%", "+0Hz", 0.12


async def _synth_sentences_async(
    sentences: List[Dict[str, Any]],
    voice: str,
    base_rate: str,
    work_dir: Path,
    tts_texts: List[str] | None = None,
) -> List[Tuple[Path, float, List[Tuple[str, float, float]]]]:
    results: List[Tuple[Path, float, List[Tuple[str, float, float]]]] = []
    n = len(sentences)
    for idx, s in enumerate(sentences):
        # v10.22 (4): texto FONÉTICO (transliteração dos nomes próprios) vai SÓ ao
        # edge-tts — a grafia original fica nas legendas/tela (SentenceWindow usa s["text"])
        txt = str((tts_texts[idx] if tts_texts and idx < len(tts_texts) and tts_texts[idx] else s.get("text", ""))).strip()
        if not txt:
            continue
        rate, pitch, pause_after = _sentence_prosody(idx, n, txt, base_rate)
        out_p = work_dir / f"sent_{idx:02d}.mp3"
        last_err: Exception | None = None
        wb_words: List[Tuple[str, float, float]] = []
        for attempt in range(4):
            try:
                v_use = voice if attempt < 3 else ("pt-BR-AntonioNeural" if voice.startswith("pt-") else "en-US-AndrewMultilingualNeural")
                comm = edge_tts.Communicate(text=txt, voice=v_use, rate=rate, pitch=pitch, boundary="WordBoundary")
                wb_words = []
                audio_chunks = bytearray()
                async for ch in comm.stream():
                    if ch["type"] == "audio":
                        audio_chunks.extend(ch["data"])
                    elif ch["type"] == "WordBoundary":
                        w_txt = str(ch.get("text", "")).strip()
                        if w_txt:
                            st_w = ch["offset"] / 1e7
                            dur_w = max(0.06, ch["duration"] / 1e7)
                            wb_words.append((w_txt, st_w, st_w + dur_w))
                out_p.write_bytes(bytes(audio_chunks))
                last_err = None
                break
            except Exception as exc:
                last_err = exc
                await asyncio.sleep(0.6 * (attempt + 1))
        if last_err is not None:
            raise last_err
        await asyncio.sleep(0.25)
        results.append((out_p, pause_after, wb_words))
    return results


def _groq_word_timestamps(mp3_path: Path, language: str) -> List[WordTiming]:
    api_key = os.getenv("GROQ_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GROQ_API_KEY necessária para extrair timestamps exatos palavra por palavra.")

    with open(mp3_path, "rb") as f:
        r = requests.post(
            "https://api.groq.com/openai/v1/audio/transcriptions",
            headers={"Authorization": f"Bearer {api_key}"},
            files={"file": (mp3_path.name, f, "audio/mpeg")},
            data=[
                ("model", "whisper-large-v3-turbo"),
                ("language", language),
                ("response_format", "verbose_json"),
                ("timestamp_granularities[]", "word"),
            ],
            timeout=90,
        )
    r.raise_for_status()
    data = r.json()
    words_raw = data.get("words") or []
    out: List[WordTiming] = []
    for w in words_raw:
        txt = str(w.get("word", "")).strip()
        if not txt:
            continue
        st = float(w.get("start", 0.0))
        en = max(st + 0.06, float(w.get("end", st + 0.15)))
        out.append(WordTiming(word=txt, start=st, end=en))
    return out


def synthesize_and_align_narration(
    channel: Channel3DConfig,
    sentences: List[Dict[str, Any]],
    work_dir: Path,
    tts_texts: List[str] | None = None,
) -> Tuple[Path, float, List[WordTiming], List[SentenceWindow]]:
    """
    1) Sintetiza frase por frase com variação prosódica de contador de histórias.
    2) Junta tudo com micro-pausas limpas (0.09-0.13s) + apara apenas silêncios mortos > 0.35s nas pontas.
    3) Aplica EQ suave de estúdio sem achatamento robótico.
    4) Extrai timestamps palavra-por-palavra via Groq Whisper.
    """
    work_dir.mkdir(parents=True, exist_ok=True)
    seg_pairs = asyncio.run(_synth_sentences_async(sentences, channel.voice, channel.voice_rate, work_dir, tts_texts=tts_texts))

    # Concatena convertendo para WAV 44.1kHz com trim suave nas bordas de cada frase + micro-pausa intencional
    trimmed_wavs: List[Path] = []
    fallback_word_timings: List[WordTiming] = []
    exact_sent_windows: List[SentenceWindow] = []
    t_offset = 0.0
    for i, (mp3_p, pause_s, wb_words) in enumerate(seg_pairs):
        w_p = work_dir / f"seg_{i:02d}.wav"
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", str(mp3_p),
                "-af", (
                    "aresample=44100,"
                    "silenceremove=start_periods=1:start_silence=0.03:start_threshold=-45dB,"
                    "areverse,silenceremove=start_periods=1:start_silence=0.04:start_threshold=-45dB,areverse,"
                    f"apad=pad_dur={pause_s:.2f}"
                ),
                str(w_p),
            ],
            check=True,
            capture_output=True,
        )
        seg_dur = _probe_duration(w_p)
        first_wb_start = wb_words[0][1] if wb_words else 0.0
        trim_shift = max(0.0, first_wb_start - 0.02)
        for w_txt, st_w, en_w in wb_words:
            st_abs = t_offset + max(0.0, st_w - trim_shift)
            en_abs = t_offset + max(st_w - trim_shift + 0.06, en_w - trim_shift)
            fallback_word_timings.append(WordTiming(word=w_txt, start=round(st_abs, 3), end=round(en_abs, 3)))
        s_obj = sentences[i] if i < len(sentences) else {"id": i + 1, "text": ""}
        exact_sent_windows.append(SentenceWindow(
            id=int(s_obj.get("id", i + 1)),
            text=str(s_obj.get("text", "")).strip(),
            start_sec=round(t_offset, 3),
            end_sec=round(t_offset + seg_dur, 3),
        ))
        t_offset += seg_dur
        trimmed_wavs.append(w_p)

    concat_txt = work_dir / "voice_concat.txt"
    concat_txt.write_text("\n".join(f"file '{p.resolve()}'" for p in trimmed_wavs), encoding="utf-8")

    clean_mp3 = work_dir / "voice_clean.mp3"
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(concat_txt),
            "-af", (
                "equalizer=f=170:width_type=h:w=140:g=2.2,"
                "equalizer=f=3600:width_type=h:w=1500:g=1.8,"
                "loudnorm=I=-15:TP=-1.5:LRA=8"
            ),
            "-c:a", "libmp3lame", "-b:a", "192k", str(clean_mp3),
        ],
        check=True,
        capture_output=True,
    )

    total_dur = _probe_duration(clean_mp3)
    used_groq = False
    if os.getenv("GROQ_API_KEY", "").strip():
        try:
            word_timings = _groq_word_timestamps(clean_mp3, channel.language)
            used_groq = bool(word_timings)
        except Exception:
            word_timings = fallback_word_timings
    else:
        word_timings = fallback_word_timings
    if not word_timings:
        raise RuntimeError("Falha ao extrair word_timings via Whisper/EdgeTTS.")

    if not used_groq and len(exact_sent_windows) == len(sentences):
        exact_sent_windows[-1].end_sec = round(total_dur, 3)
        return clean_mp3, total_dur, word_timings, exact_sent_windows

    sent_windows: List[SentenceWindow] = []
    w_cursor = 0
    n_words = len(word_timings)
    for idx, s in enumerate(sentences):
        stxt = str(s["text"]).strip()
        toks = re.findall(r"\S+", stxt)
        count = max(1, len(toks))
        s_idx = min(w_cursor, n_words - 1)
        e_idx = min(n_words - 1, w_cursor + count - 1)
        if idx == len(sentences) - 1:
            e_idx = n_words - 1
        start_s = 0.0 if idx == 0 else word_timings[s_idx].start
        end_s = total_dur if idx == len(sentences) - 1 else word_timings[e_idx].end
        if end_s <= start_s + 0.35:
            end_s = min(total_dur, start_s + 1.2)
        sent_windows.append(SentenceWindow(id=int(s.get("id", idx + 1)), text=stxt, start_sec=round(start_s, 3), end_sec=round(end_s, 3)))
        w_cursor = min(n_words - 1, e_idx + 1)

    for i in range(len(sent_windows) - 1):
        mid = round((sent_windows[i].end_sec + sent_windows[i + 1].start_sec) * 0.5, 3)
        sent_windows[i].end_sec = mid
        sent_windows[i + 1].start_sec = mid

    return clean_mp3, total_dur, word_timings, sent_windows
