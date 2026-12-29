from __future__ 
import annotations
import json
import unicodedata
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional

import pandas as pd

LIBRARY_PATH = Path(__file__).resolve().parent / "team_library.json"

UTR_MIN, UTR_MAX = 7.5, 14.5
WTN_WORST, WTN_BEST = 30.0, 5.0
DEFAULT_UTR_WEIGHT = 0.62
DEFAULT_WTN_WEIGHT = 0.38


@dataclass
class LibraryLoadResult:
    data: dict[str, Any]
    error: Optional[str] = None


def normalize_name_key(name: Any) -> str:
    text = unicodedata.normalize("NFKD", str(name or ""))
    ascii_only = "".join(ch for ch in text if not unicodedata.combining(ch))
    return " ".join(ascii_only.lower().split())


def num_or_none(value: Any) -> Optional[float]:
    if value in (None, "", "NPC", "Unrated", "None", "-"):
        return None
    try:
        num = float(value)
        if pd.isna(num) or num <= 0.0:
            return None
        return round(num, 2)
    except (TypeError, ValueError):
        return None


def clamp_0_10(value: float) -> float:
    return round(max(0.0, min(10.0, value)), 2)


def compute_cc_score(
    utr: Optional[float],
    wtn: Optional[float],
    utr_weight: float = DEFAULT_UTR_WEIGHT,
) -> tuple[Optional[float], str]:
    """0-10 College Corner Score (default 62% UTR / 38% WTN)."""
    u_score = (
        clamp_0_10(((utr - UTR_MIN) / (UTR_MAX - UTR_MIN)) * 10.0)
        if utr is not None
        else None
    )
    w_score = (
        clamp_0_10(((WTN_WORST - wtn) / (WTN_WORST - WTN_BEST)) * 10.0)
        if wtn is not None
        else None
    )

    if u_score is not None and w_score is not None:
        w_weight = max(0.0, min(1.0, 1.0 - utr_weight))
        return round((utr_weight * u_score) + (w_weight * w_score), 2), "UTR+WTN"
    if u_score is not None:
        return u_score, "UTR-only"
    if w_score is not None:
        return w_score, "WTN-only"
    return None, "NPC"


def load_team_library_with_status(path: Path = LIBRARY_PATH) -> LibraryLoadResult:
    if not path.exists():
        return LibraryLoadResult(data={}, error=f"Missing file: {path.name}")
    try:
        raw = path.read_text(encoding="utf-8")
        parsed = json.loads(raw)
        if not isinstance(parsed, dict):
            return LibraryLoadResult(data={}, error="team_library.json root must be a JSON object.")
        return LibraryLoadResult(data=parsed, error=None)
    except json.JSONDecodeError as exc:
        return LibraryLoadResult(
            data={},
            error=f"JSON syntax error at line {exc.lineno}, col {exc.colno}: {exc.msg}",
        )
    except OSError as exc:
        return LibraryLoadResult(data={}, error=f"Could not read {path.name}: {exc}")


def load_team_library(path: Path = LIBRARY_PATH) -> dict[str, Any]:
    return load_team_library_with_status(path).data


def save_team_library(library: dict[str, Any], path: Path = LIBRARY_PATH) -> tuple[bool, Optional[str]]:
    try:
        payload = json.dumps(library, indent=2, ensure_ascii=False)
        temp_path = path.with_suffix(".json.tmp")
        temp_path.write_text(payload, encoding="utf-8")
        temp_path.replace(path)
        return True, None
    except OSError as exc:
        return False, f"Failed to save {path.name}: {exc}"


def normalize_player_row(
    player: dict[str, Any],
    utr_weight: float = DEFAULT_UTR_WEIGHT,
) -> dict[str, Any]:
    name = str(player.get("Name") or player.get("name") or "").strip()
    country = str(
        player.get("Nationality")
        or player.get("Country")
        or player.get("nationality")
        or player.get("country")
        or ""
    ).strip()
    video = str(
        player.get("Video URL")
        or player.get("YouTube URL")
        or player.get("video_url")
        or ""
    ).strip()

    utr = num_or_none(player.get("Singles UTR") if "Singles UTR" in player else player.get("UTR"))
    wtn = num_or_none(player.get("Singles WTN") if "Singles WTN" in player else player.get("WTN"))
    score, basis = compute_cc_score(utr, wtn, utr_weight=utr_weight)

    return {
        "Name": name,
        "Country": country or None,
        "UTR": utr,
        "WTN": wtn,
        "CC Score": score,
        "Basis": basis,
        "Video": video or None,
        "Strengths": str(player.get("Strengths") or player.get("Strengths (3 bullets)") or ""),
        "Weaknesses": str(player.get("Weaknesses") or player.get("Weaknesses (3 bullets)") or ""),
    }
