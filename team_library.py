import csv
import io
import json
from datetime import date
from pathlib import Path
from typing import Optional

import pandas as pd
import streamlit as st
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

DEFAULT_LIBRARY_PATH = Path("team_library.json")

VALID_DIVISIONS = ["Men's Tennis", "Women's Tennis", "All"]
VALID_METRICS = ["Singles UTR", "Singles WTN"]

# All 35 verified teams (17 Men's + 18 Women's). Mar 15, 16, and 18 left open until booked.
STARTER_TEAMS: dict[str, dict] = {
    # --- Men's Tennis (17 teams: FDU + 16 opponents) ---
    "FDU (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/FairleighDickinsonUnivM/Team/Roster",
        "team_wtn": 12.29,
        "power_6": 66.70,
        "last_updated": "2026-12-29",
        "players": [],
    },
    "St. John's (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/SaintJohnsUniversityNYM/Team",
        "team_wtn": 7.74,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "St. Bonaventure (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/SaintBonaventureUniversityM/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Army West Point (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/USMilitaryAcademyM/Team",
        "team_wtn": 9.84,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Lafayette (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/LafayetteCollegeM/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "NJIT (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/NewJerseyInstOfTechM/Team/Roster",
        "team_wtn": 8.42,
        "power_6": 73.84,
        "last_updated": "2026-12-29",
        "players": [],
    },
    "Lehigh (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/LehighUniversityM/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "STAC (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/SaintThomasAquinasCollegeM/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Monmouth (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/MonmouthUniversityM/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "LIU (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/LongIslandUniversityM/Team/Roster",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Navy (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/USNavalAcademyM/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Le Moyne (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/LeMoyneCollegeM/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Binghamton (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/BinghamtonUniversitySUNYM/Team/",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Chicago State (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/ChicagoStateUniversityM/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Delaware (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/UniversityOfDelawareM/Team/Roster",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Temple (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/TempleUniversityM/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Wagner (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/WagnerCollegeM/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },

    # --- Women's Tennis (18 teams: FDU + 17 opponents) ---
    "FDU (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/FairleighDickinsonUnivW/Team",
        "team_wtn": 18.58,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Delaware (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/UniversityOfDelawareW/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Boston College (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/BostonCollegeW/Team/",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Army West Point (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/USMilitaryAcademyW/Team/Roster",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "St. Bonaventure (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/SaintBonaventureUniversityW/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Lafayette (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/LafayetteCollegeW/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Fordham (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/FordhamUniversityW/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Columbia (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/ColumbiaUniversityW/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Cornell (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/CornellUniversityW/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "NJIT (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/NewJerseyInstOfTechW/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "LIU (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/LongIslandUniversityW/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "RPI (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/RensselaerPolytechInstW/Team/Roster",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Chicago State (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/ChicagoStateUniversityW/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Le Moyne (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/LeMoyneCollegeW/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Binghamton (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/BinghamtonUniversitySUNYW/Team/",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "New Haven (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/UnivOfNewHavenW/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Temple (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/TempleUniversityW/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Wagner (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/WagnerCollegeW/Team",
        "team_wtn": 0.0,
        "power_6": 0.0,
        "last_updated": "",
        "players": [],
    },
}


# --- Pydantic Schemas ---
class TeamPlayerRecord(BaseModel):
    name: str
    singles_utr: float = Field(default=0.0, description="Numeric Singles UTR (1.0-16.5), else 0.0.")
    singles_wtn: float = Field(default=0.0, description="Numeric Singles WTN (1.0-40.0), else 0.0.")
    doubles_wtn: float = Field(default=0.0, description="Numeric Doubles WTN (1.0-40.0), else 0.0.")
    grad_year: str = Field(default="", description="Class/year (e.g., Fr., So., Jr., Sr., Gr.).")
    hand: str = Field(default="", description="R, L, or blank if unknown.")
    active: bool = Field(default=True, description="False only if marked injured/inactive/redshirt.")


class ParsedTeamRoster(BaseModel):
    team_name: str
    team_wtn: float = Field(default=0.0, description="Overall Team WTN if listed, else 0.0.")
    players: list[TeamPlayerRecord]


# --- Helpers ---
def _safe_float(val) -> float:
    try:
        num = float(val)
        return 0.0 if pd.isna(num) else num
    except (TypeError, ValueError):
        return 0.0


def _is_active(val) -> bool:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return True
    if isinstance(val, str):
        return val.strip().lower() not in {"false", "0", "no", "out", "inactive"}
    return bool(val)


def sort_players(players: list[dict], metric: str = "Singles WTN") -> list[dict]:
    """Sorts active players first. WTN: lower is stronger. UTR: higher is stronger."""
    is_utr = metric == "Singles UTR"
    cleaned = []
    for p in players:
        row = dict(p)
        row["Name"] = str(row.get("Name") or "").strip()
        row["Active"] = _is_active(row.get("Active", True))
        row["Singles UTR"] = round(_safe_float(row.get("Singles UTR")), 2)
        row["Singles WTN"] = round(_safe_float(row.get("Singles WTN")), 2)
        row["Doubles WTN"] = round(_safe_float(row.get("Doubles WTN")), 2)
        cleaned.append(row)

    def sort_key(p: dict):
        is_active = 0 if p["Active"] else 1
        val = _safe_float(p.get(metric))
        has_val = 0 if val > 0 else 1
        order_val = -val if is_utr else (val if val > 0 else 999.0)
        return (is_active, has_val, order_val, p["Name"].lower())

    ordered = sorted(cleaned, key=sort_key)
    rank = 0
    for row in ordered:
        if row["Active"] and _safe_float(row.get(metric)) > 0:
            rank += 1
            row["Order"] = f"#{rank}"
            row["Top 8"] = rank <= 8
        elif row["Active"]:
            row["Order"] = "Unrated"
            row["Top 8"] = False
        else:
            row["Order"] = "Out"
            row["Top 8"] = False
    return ordered


def parse_tabular_roster_text(raw_text: str) -> list[dict]:
    """Deterministic TSV/CSV parser (zero LLM calls). Returns [] if not tabular."""
    txt = (raw_text or "").strip()
    if not txt:
        return []
    first_line = txt.splitlines()[0]
    delimiter = "\t" if "\t" in first_line else ("," if "," in first_line else None)
    if not delimiter:
        return []

    reader = csv.DictReader(io.StringIO(txt), delimiter=delimiter)
    if not reader.fieldnames:
        return []

    lower_fields = {f.strip().lower(): f for f in reader.fieldnames if f}
    name_col = next((lower_fields[k] for k in ("name", "player", "student-athlete", "athlete") if k in lower_fields), None)
    if not name_col:
        return []

    utr_col = next((lower_fields[k] for k in ("singles utr", "utr", "singles_utr") if k in lower_fields), None)
    wtn_s_col = next((lower_fields[k] for k in ("singles wtn", "wtn", "singles_wtn", "rating") if k in lower_fields), None)
    wtn_d_col = next((lower_fields[k] for k in ("doubles wtn", "doubles_wtn") if k in lower_fields), None)
    cls_col = next((lower_fields[k] for k in ("class", "grad year", "yr", "year") if k in lower_fields), None)
    hand_col = next((lower_fields[k] for k in ("hand", "hands", "plays") if k in lower_fields), None)

    rows = []
    for r in reader:
        name = str(r.get(name_col) or "").strip()
        if not name:
            continue
        rows.append({
            "Name": name,
            "Singles UTR": round(_safe_float(r.get(utr_col)) if utr_col else 0.0, 2),
            "Singles WTN": round(_safe_float(r.get(wtn_s_col)) if wtn_s_col else 0.0, 2),
            "Doubles WTN": round(_safe_float(r.get(wtn_d_col)) if wtn_d_col else 0.0, 2),
            "Class": str(r.get(cls_col) or "").strip() if cls_col else "",
            "Hand": str(r.get(hand_col) or "").strip() if hand_col else "",
            "Active": True,
            "YouTube URL": "",
            "Visual Cue": "",
            "Strengths (3 bullets)": "",
            "Weaknesses (3 bullets)": "",
            "On-Court Plan": "",
        })
    return rows


def merge_players(
    new_rows: list[dict],
    existing_players: Optional[list[dict]] = None,
    metric: str = "Singles WTN",
) -> list[dict]:
    """Preserves existing YouTube links, notes, and any rating not supplied in the new import."""
    prev_by_name = {
        str(p.get("Name") or "").strip().lower(): p
        for p in (existing_players or [])
    }
    merged = []
    for row in new_rows:
        prev = prev_by_name.get(str(row.get("Name") or "").strip().lower(), {})
        merged.append({
            "Order": "",
            "Top 8": False,
            "Name": str(row.get("Name") or "").strip(),
            "Singles UTR": round(_safe_float(row.get("Singles UTR")) or _safe_float(prev.get("Singles UTR")), 2),
            "Singles WTN": round(_safe_float(row.get("Singles WTN")) or _safe_float(prev.get("Singles WTN")), 2),
            "Doubles WTN": round(_safe_float(row.get("Doubles WTN")) or _safe_float(prev.get("Doubles WTN")), 2),
            "Class": row.get("Class") or prev.get("Class", ""),
            "Hand": row.get("Hand") or prev.get("Hand", ""),
            "Active": _is_active(row.get("Active", prev.get("Active", True))),
            "YouTube URL": row.get("YouTube URL") or prev.get("YouTube URL", ""),
            "Visual Cue": row.get("Visual Cue") or prev.get("Visual Cue", ""),
            "Strengths (3 bullets)": row.get("Strengths (3 bullets)") or prev.get("Strengths (3 bullets)", ""),
            "Weaknesses (3 bullets)": row.get("Weaknesses (3 bullets)") or prev.get("Weaknesses (3 bullets)", ""),
            "On-Court Plan": row.get("On-Court Plan") or prev.get("On-Court Plan", ""),
        })
    return sort_players(merged, metric=metric)


def parse_pasted_team_roster(
    client: genai.Client,
    model_name: str,
    team_name: str,
    raw_text: str,
) -> ParsedTeamRoster:
    resp = client.models.generate_content(
        model=model_name,
        contents=(
            f"Extract EVERY tennis player on the '{team_name}' roster from the pasted text below.\n"
            f"Keep exact UTR and WTN decimals shown. Do NOT drop unrated players — set missing ratings to 0.0.\n"
            f"Also extract Team WTN if visible.\n\n{raw_text}"
        ),
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ParsedTeamRoster,
            temperature=0.0,
        ),
    )
    return ParsedTeamRoster.model_validate_json(resp.text)


def load_library() -> dict[str, dict]:
    if "team_library" not in st.session_state:
        base = json.loads(json.dumps(STARTER_TEAMS))
        if DEFAULT_LIBRARY_PATH.exists():
            try:
                saved = json.loads(DEFAULT_LIBRARY_PATH.read_text(encoding="utf-8"))
                for team_key, team_val in saved.items():
                    if team_key in base:
                        merged = dict(base[team_key])
                        for k, v in team_val.items():
                            if k == "players":
                                if v:
                                    merged["players"] = v
                            elif v not in (None, "", 0.0):
                                merged[k] = v
                        base[team_key] = merged
                    else:
                        base[team_key] = team_val
            except Exception:
                pass
        st.session_state["team_library"] = base
    return st.session_state["team_library"]


def reload_library_from_disk() -> dict[str, dict]:
    st.session_state.pop("team_library", None)
    return load_library()


def save_library_local(lib: dict[str, dict]) -> None:
    try:
        DEFAULT_LIBRARY_PATH.write_text(json.dumps(lib, indent=2), encoding="utf-8")
    except Exception:
        pass


def read_query_defaults(lib: dict[str, dict]) -> tuple[str, str, str]:
    """Reads optional URL query params so shared links open the exact matchup."""
    params = st.query_params

    div_param = params.get("div", "Men's Tennis")
    div_default = div_param if div_param in VALID_DIVISIONS else "Men's Tennis"

    metric_param = params.get("metric", "Singles UTR")
    metric_default = metric_param if metric_param in VALID_METRICS else "Singles UTR"

    fdu_key = "FDU (W)" if div_default == "Women's Tennis" else "FDU (M)"
    filtered_names = sorted(
        k for k, v in lib.items()
        if div_default == "All" or v.get("division") == div_default
    )
    opp_choices = [k for k in filtered_names if k != fdu_key] or filtered_names

    opp_param = params.get("opp", "")
    opp_default = opp_param if opp_param in opp_choices else (opp_choices[0] if opp_choices else "")
    return div_default, opp_default, metric_default


def sync_query_params(division: str, opponent: str, metric: str) -> None:
    """Keeps the browser URL shareable so teammates open the exact matchup."""
    try:
        st.query_params["tab"] = "library"
        st.query_params["div"] = division
        if opponent:
            st.query_params["opp"] = opponent
        st.query_params["metric"] = metric
    except Exception:
        pass


def _build_head_to_head(
    fdu_players: list[dict],
    opp_players: list[dict],
    opp_name: str,
    metric: str,
    spots: int = 6,
) -> pd.DataFrame:
    is_utr = metric == "Singles UTR"
    short = "UTR" if is_utr else "WTN"
    fdu_sorted = sort_players(fdu_players, metric=metric)
    opp_sorted = sort_players(opp_players, metric=metric)
    rows = []
    for i in range(spots):
        mine = fdu_sorted[i] if i < len(fdu_sorted) else None
        theirs = opp_sorted[i] if i < len(opp_sorted) else None
        m_val = _safe_float(mine.get(metric)) if mine else 0.0
        o_val = _safe_float(theirs.get(metric)) if theirs else 0.0
        if m_val > 0 and o_val > 0:
            edge = round((m_val - o_val) if is_utr else (o_val - m_val), 2)
            edge_str = f"{edge:+.2f} (FDU)" if edge > 0 else (f"{edge:+.2f} (Opp)" if edge < 0 else "0.00")
        else:
            edge_str = "-"
        rows.append({
            "Line": f"#{i + 1}",
            "FDU Player": mine["Name"] if mine else "-",
            f"FDU {short}": f"{m_val:.2f}" if m_val > 0 else "-",
            f"{short} Edge": edge_str,
            f"{opp_name} {short}": f"{o_val:.2f}" if o_val > 0 else "-",
            f"{opp_name} Player": theirs["Name"] if theirs else "-",
        })
    return pd.DataFrame(rows)


def _render_roster_editor(team_key: str, team_data: dict, lib: dict[str, dict], metric: str) -> None:
    players = team_data.get("players", [])
    if players:
        df = pd.DataFrame(sort_players(players, metric=metric))
        cols = ["Order", "Top 8", "Name", "Singles UTR", "Singles WTN", "Class", "Hand", "Active"]
        df_view = df[[c for c in cols if c in df.columns]]
        edited = st.data_editor(
            df_view,
            num_rows="dynamic",
            use_container_width=True,
            hide_index=True,
            disabled=["Order", "Top 8"],
            key=f"tl_editor_{team_key}_{metric}",
        )
        existing_map = {str(p.get("Name") or "").strip().lower(): p for p in players}
        merged_rows = []
        for r in edited.to_dict("records"):
            base_row = dict(existing_map.get(str(r.get("Name") or "").strip().lower(), {}))
            base_row.update(r)
            merged_rows.append(base_row)
        team_data["players"] = sort_players(merged_rows, metric=metric)
        save_library_local(lib)
    else:
        st.info(
            f"No players saved for {team_key} yet. Upload a CSV, paste the Roster tab below, "
            "or send a UTR screenshot to add it to `team_library.json`."
        )


# --- Drop-In Streamlit Tab Renderer ---
def render_team_library_tab(client: genai.Client, model_name: str) -> None:
    st.subheader("Opponent Team Library (Pinned FDU + UTR/WTN Compare)")
    st.caption(
        "Your FDU roster stays pinned for instant side-by-side comparison. "
        "CSV/TSV imports parse directly in Python (zero AI quota)."
    )

    lib = load_library()
    div_default, opp_default, metric_default = read_query_defaults(lib)

    top_l, top_m, top_r = st.columns([1.4, 1.4, 1.2])
    with top_l:
        div_filter = st.radio(
            "Division",
            VALID_DIVISIONS,
            index=VALID_DIVISIONS.index(div_default),
            horizontal=True,
            key="tl_div_filter",
        )
    with top_m:
        sort_metric = st.radio(
            "Rank / Compare By",
            VALID_METRICS,
            index=VALID_METRICS.index(metric_default),
            horizontal=True,
            key="tl_sort_metric",
        )
    with top_r:
        st.write("")
        if st.button("Reload team_library.json from Disk", use_container_width=True):
            reload_library_from_disk()
            st.success("Reloaded from disk.")
            st.rerun()

    filtered_names = sorted(
        k for k, v in lib.items()
        if div_filter == "All" or v.get("division") == div_filter
    )
    fdu_key = "FDU (W)" if div_filter == "Women's Tennis" else "FDU (M)"
    opp_choices = [k for k in filtered_names if k != fdu_key] or filtered_names

    sel_col, add_col = st.columns([2.8, 1.2])
    with sel_col:
        opp_index = opp_choices.index(opp_default) if opp_default in opp_choices else 0
        selected_team = st.selectbox(
            "Opponent to Compare & Scout",
            opp_choices,
            index=opp_index,
            key="tl_select_team",
        )
    sync_query_params(div_filter, selected_team, sort_metric)

    with add_col:
        st.write("")
        with st.popover("Add New Team", use_container_width=True):
            new_name = st.text_input("Team Name (e.g., Mar 15 Opponent (M))")
            new_div = st.radio("Division", ["Men's Tennis", "Women's Tennis"], horizontal=True, key="tl_new_div")
            new_url = st.text_input("ITA Roster URL (optional)")
            if st.button("Save New Team") and new_name.strip():
                lib[new_name.strip()] = {
                    "division": new_div,
                    "ita_url": new_url.strip(),
                    "team_wtn": 0.0,
                    "power_6": 0.0,
                    "last_updated": "",
                    "players": [],
                }
                save_library_local(lib)
                st.success(f"Added {new_name.strip()}.")
                st.rerun()

    fdu_team = lib.get(fdu_key, {"team_wtn": 0.0, "power_6": 0.0, "players": [], "ita_url": ""})
    team = lib[selected_team]

    # Pinned FDU vs Selected Opponent side-by-side
    pin_l, pin_r = st.columns(2)
    with pin_l:
        fdu_wtn = _safe_float(fdu_team.get("team_wtn"))
        fdu_p6 = _safe_float(fdu_team.get("power_6"))
        st.markdown(f"### Pinned: {fdu_key}")
        st.caption(f"Power 6: **{fdu_p6:.2f}**  |  Team WTN: **{fdu_wtn:.2f}**")
        _render_roster_editor(fdu_key, fdu_team, lib, sort_metric)
    with pin_r:
        opp_wtn = _safe_float(team.get("team_wtn"))
        opp_p6 = _safe_float(team.get("power_6"))
        st.markdown(f"### Opponent: {selected_team}")
        st.caption(
            f"Power 6: **{opp_p6:.2f}**  |  Team WTN: **{opp_wtn:.2f}**  |  "
            f"Updated: {team.get('last_updated') or 'Never'}"
        )
        if team.get("ita_url"):
            st.link_button("Open ITA Page (Copy Roster Table)", team["ita_url"])
        _render_roster_editor(selected_team, team, lib, sort_metric)

    # Instant Singles Top 6 comparison
    if fdu_team.get("players") and team.get("players") and selected_team != fdu_key:
        st.markdown(f"#### Instant Top 6 Comparison ({sort_metric})")
        st.dataframe(
            _build_head_to_head(fdu_team["players"], team["players"], selected_team, sort_metric, spots=6),
            use_container_width=True,
            hide_index=True,
        )

    st.divider()

    with st.expander("All 35 Teams Status (See Which Rosters Still Need Data)"):
        status_rows = [
            {
                "Team": k,
                "Division": v.get("division", ""),
                "Players": len(v.get("players", [])),
                "Power 6": _safe_float(v.get("power_6")) or None,
                "Team WTN": _safe_float(v.get("team_wtn")) or None,
                "Last Updated": v.get("last_updated") or "Empty",
            }
            for k, v in sorted(lib.items())
        ]
        st.dataframe(pd.DataFrame(status_rows), use_container_width=True, hide_index=True)

    # Deterministic CSV Upload + Paste Importer
    st.markdown(f"#### Update **{selected_team}** Roster")
    up_csv = st.file_uploader(
        "Upload CSV (columns: Name, Singles UTR, Singles WTN, Doubles WTN, Class, Hand)",
        type=["csv"],
        key=f"tl_csv_{selected_team}",
    )
    if up_csv and st.button("Import CSV Roster", use_container_width=True):
        rows = parse_tabular_roster_text(up_csv.getvalue().decode("utf-8", errors="replace"))
        if rows:
            team["players"] = merge_players(rows, team.get("players", []), metric=sort_metric)
            team["last_updated"] = date.today().isoformat()
            save_library_local(lib)
            st.success(f"Imported {len(rows)} player(s) directly from CSV (zero AI quota used).")
            st.rerun()
        else:
            st.warning("Could not find a 'Name' column header in that CSV.")

    paste_txt = st.text_area(
        f"Or paste {selected_team} roster (CSV/TSV table or raw copied text)",
        height=120,
        key=f"tl_paste_{selected_team}",
        placeholder="Name,Singles UTR,Singles WTN,Class\nArijan Kaliterna,12.71,7.64,Fr.",
    )
    a1, a2 = st.columns(2)
    with a1:
        if st.button("Import Paste & Save", type="primary", use_container_width=True):
            if not paste_txt.strip():
                st.warning("Paste roster text first.")
            else:
                direct_rows = parse_tabular_roster_text(paste_txt)
                if direct_rows:
                    team["players"] = merge_players(direct_rows, team.get("players", []), metric=sort_metric)
                    team["last_updated"] = date.today().isoformat()
                    save_library_local(lib)
                    st.success(f"Parsed {len(direct_rows)} player(s) directly (no AI call).")
                    st.rerun()
                else:
                    try:
                        with st.spinner(f"Parsing non-tabular text for {selected_team}..."):
                            parsed = parse_pasted_team_roster(client, model_name, selected_team, paste_txt)
                            rows = [
                                {
                                    "Name": p.name,
                                    "Singles UTR": p.singles_utr,
                                    "Singles WTN": p.singles_wtn,
                                    "Doubles WTN": p.doubles_wtn,
                                    "Class": p.grad_year,
                                    "Hand": p.hand,
                                    "Active": p.active,
                                }
                                for p in parsed.players
                            ]
                            team["players"] = merge_players(rows, team.get("players", []), metric=sort_metric)
                            if parsed.team_wtn > 0:
                                team["team_wtn"] = round(float(parsed.team_wtn), 2)
                            team["last_updated"] = date.today().isoformat()
                            save_library_local(lib)
                        st.success(f"Saved {len(team['players'])} player(s).")
                        st.rerun()
                    except Exception as e:
                        st.error(f"Could not parse roster: {e}")
    with a2:
        if st.button("Re-sort & Save Table Edits", use_container_width=True):
            team["players"] = sort_players(team.get("players", []), metric=sort_metric)
            save_library_local(lib)
            st.success(f"Sorted by {sort_metric}.")
            st.rerun()

    # Backup / Restore
    st.divider()
    st.caption(
        "Streamlit Cloud resets local files on redeploy/restart — download a backup and commit it "
        "to GitHub as `team_library.json` to keep updates permanently."
    )
    b1, b2 = st.columns(2)
    with b1:
        st.download_button(
            "Backup Entire Library (.json)",
            data=json.dumps(lib, indent=2),
            file_name="team_library.json",
            mime="application/json",
            use_container_width=True,
        )
    with b2:
        uploaded = st.file_uploader("Restore Library (.json)", type=["json"], label_visibility="collapsed")
        if uploaded and st.button("Apply Uploaded Backup", use_container_width=True):
            try:
                st.session_state["team_library"] = json.load(uploaded)
                save_library_local(st.session_state["team_library"])
                st.success("Library restored.")
                st.rerun()
            except Exception as e:
                st.error(f"Invalid backup JSON: {e}")
