import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List

BASE_DIR = Path(__file__).resolve().parent
ENGINE_DIR = BASE_DIR / "engine_3d"
DATA_DIR = BASE_DIR / "data"
OUTPUT_DIR = BASE_DIR / "output"
TMP_DIR = BASE_DIR / "tmp"

POSTED_HISTORY_FILE = DATA_DIR / "posted_history.json"
STRATEGY_FILE = DATA_DIR / "strategy_3d.json"
LEADERBOARD_FILE = DATA_DIR / "quality_leaderboard.json"

MIN_PUBLISH_QUALITY_SCORE = float(os.getenv("MIN_PUBLISH_QUALITY_SCORE", "95.0"))


@dataclass
class Channel3DConfig:
    code: str
    language: str  # "en" | "pt"
    language_name: str
    voice: str
    voice_rate: str
    youtube_token_env: str
    default_hashtags: List[str] = field(default_factory=list)


CHANNELS: Dict[str, Channel3DConfig] = {
    "en": Channel3DConfig(
        code="en",
        language="en",
        language_name="English",
        voice=os.getenv("VOICE_3D_EN", "en-US-AndrewMultilingualNeural"),
        voice_rate="+5%",
        youtube_token_env="YOUTUBE_REFRESH_TOKEN_EN",
        default_hashtags=["#shorts", "#3danimation", "#facts", "#curiosity", "#storytime"],
    ),
    "pt": Channel3DConfig(
        code="pt",
        language="pt",
        language_name="Brazilian Portuguese",
        voice=os.getenv("VOICE_3D_PT", "pt-BR-ThalitaMultilingualNeural"),
        voice_rate="+3%",
        youtube_token_env="YOUTUBE_REFRESH_TOKEN_PT",
        default_hashtags=["#shorts", "#animacao3d", "#curiosidades", "#fatos", "#historia"],
    ),
}

VIDEO_SPECS = {
    "width": 1080,
    "height": 1920,
    "fps": 30,
    "target_duration": (40, 58),
}


def load_strategy() -> Dict[str, Any]:
    if STRATEGY_FILE.exists():
        try:
            d = json.loads(STRATEGY_FILE.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return {"updated_at": "initial", "channels": {}}
