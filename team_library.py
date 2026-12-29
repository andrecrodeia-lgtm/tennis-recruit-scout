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

# All 35 verified teams (17 Men's + 18 Women's). Mar 15, 16, and 18 left open until booked.
STARTER_TEAMS: dict[str, dict] = {
    # --- Men's Tennis (17 teams: FDU + 16 opponents) ---
    "FDU (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/FairleighDickinsonUnivM/Team/Roster",
        "team_wtn": 12.29,
        "last_updated": "",
        "players": [],
    },
    "St. John's (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/SaintJohnsUniversityNYM/Team",
        "team_wtn": 7.74,
        "last_updated": "",
        "players": [],
    },
    "St. Bonaventure (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/SaintBonaventureUniversityM/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Army West Point (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/USMilitaryAcademyM/Team",
        "team_wtn": 9.84,
        "last_updated": "",
        "players": [],
    },
    "Lafayette (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/LafayetteCollegeM/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "NJIT (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/NewJerseyInstOfTechM/Team/Roster",
        "team_wtn": 8.42,
        "last_updated": "",
        "players": [],
    },
    "Lehigh (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/LehighUniversityM/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "STAC (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/SaintThomasAquinasCollegeM/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Monmouth (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/MonmouthUniversityM/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "LIU (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/LongIslandUniversityM/Team/Roster",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Navy (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/USNavalAcademyM/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Le Moyne (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/LeMoyneCollegeM/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Binghamton (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/BinghamtonUniversitySUNYM/Team/",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Chicago State (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/ChicagoStateUniversityM/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Delaware (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/UniversityOfDelawareM/Team/Roster",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Temple (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/TempleUniversityM/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Wagner (M)": {
        "division": "Men's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/WagnerCollegeM/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },

    # --- Women's Tennis (18 teams: FDU + 17 opponents) ---
    "FDU (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/FairleighDickinsonUnivW/Team",
        "team_wtn": 18.58,
        "last_updated": "",
        "players": [],
    },
    "Delaware (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/UniversityOfDelawareW/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Boston College (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/BostonCollegeW/Team/",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Army West Point (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/USMilitaryAcademyW/Team/Roster",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "St. Bonaventure (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/SaintBonaventureUniversityW/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Lafayette (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/LafayetteCollegeW/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Fordham (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/FordhamUniversityW/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Columbia (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/ColumbiaUniversityW/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Cornell (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/CornellUniversityW/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "NJIT (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/NewJerseyInstOfTechW/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "LIU (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/LongIslandUniversityW/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "RPI (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/RensselaerPolytechInstW/Team/Roster",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Chicago State (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/ChicagoStateUniversityW/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Le Moyne (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/LeMoyneCollegeW/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Binghamton (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/BinghamtonUniversitySUNYW/Team/",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "New Haven (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/UnivOfNewHavenW/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Temple (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/TempleUniversityW/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
    "Wagner (W)": {
        "division": "Women's Tennis",
        "ita_url": "https://colleges.wearecollegetennis.com/WagnerCollegeW/Team",
        "team_wtn": 0.0,
        "last_updated": "",
        "players": [],
    },
}


# --- Pydantic Schemas ---
class TeamPlayerRecord(BaseModel):
    name: str
    singles_wtn: float = Field(default=0.0, description="Numeric Singles WTN (1.0-40.0), else 0.0 if missing.")
    doubles_wtn: float = Field(default=0.0, description="Numeric Doubles WTN (1.0-40.0), else 0.0 if missing.")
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


def sort_players_by_wtn(players: list[dict], metric: str = "Singles WTN") -> list[dict]:
    """Sorts active players first by lowest WTN (strongest); missing/0.0 WTNs go last."""
    cleaned = []
    for p in players:
        row = dict(p)
        row["Name"] = str(row.get("Name") or "").strip()
        row["Active"] = _is_active(row.get("Active", True))
        row["Singles WTN"] = round(_safe_float(row.get("Singles WTN")), 2)
        row["Doubles WTN"] = round(_safe_float(row.get("Doubles WTN")), 2)
        cleaned.append(row)

    def sort_key(p: dict):
        is_active = 0 if p["Active"] else 1
        val = _safe_float(p.get(metric))
        has_val = 0 if val > 0 else 1
        return (is_active, has_val, val if val > 0 else 999.0, p["Name"].lower())

    ordered = sorted(cleaned, key=sort_key)
    rank = 0
    for row in ordered:
        if row["Active"] and _safe_float(row.get(metric)) > 0:
            rank += 1
            row["WTN Order"] = f"#{rank}"
            row["Top 8"] = rank <= 8
        elif row["Active"]:
            row["WTN Order"] = "Unrated"
            row["Top 8"] = False
        else:
            row["WTN Order"] = "Out"
            row["Top 8"] = False
    return ordered


def normalize_players(
    raw_players: list[TeamPlayerRecord],
    existing_players: Optional[list[dict]] = None,
) -> list[dict]:
    """Preserves previously saved YouTube links, cues, and notes when refreshing WTN weekly."""
    prev_by_name = {
        str(p.get("Name") or "").strip().lower(): p
        for p in (existing_players or [])
    }
    rows = []
    for p in raw_players:
        prev = prev_by_name.get(p.name.strip().lower(), {})
        rows.append({
            "WTN Order": "",
            "Top 8": False,
            "Name": p.name.strip(),
            "Singles WTN": round(float(p.singles_wtn or 0.0), 2),
            "Doubles WTN": round(float(p.doubles_wtn or 0.0), 2),
            "Class": p.grad_year or prev.get("Class", ""),
            "Hand": p.hand or prev.get("Hand", ""),
            "Active": bool(p.active),
            "YouTube URL": prev.get("YouTube URL", ""),
            "Visual Cue": prev.get("Visual Cue", ""),
            "Strengths (3 bullets)": prev.get("Strengths (3 bullets)", ""),
            "Weaknesses (3 bullets)": prev.get("Weaknesses (3 bullets)", ""),
            "On-Court Plan": prev.get("On-Court Plan", ""),
        })
    return sort_players_by_wtn(rows)


def parse_pasted_team_roster(
    client: genai.Client,
    model_name: str,
    team_name: str,
    raw_text: str,
) -> ParsedTeamRoster:
    resp = client.models.generate_content(
        model=model_name,
        contents=(
            f"Extract EVERY tennis player on the '{team_name}' roster from the pasted text below "
            f"(likely copied from ITA colleges.wearecollegetennis.com, school athletics, or CSV).\n"
            f"Keep exact WTN decimals shown. Do NOT drop unrated players — set singles_wtn/doubles_wtn to 0.0.\n"
            f"Also extract Team WTN if visible.\n\n{raw_text}"
        ),
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ParsedTeamRoster,
            temperature=0.0,
        ),
    )
    return ParsedTeamRoster.model_validate_json(resp.text)


def google_draft_team_roster(
    client: genai.Client,
    model_name: str,
    team_name: str,
    division: str,
    ita_url: str = "",
) -> tuple[str, list[tuple[str, str]], bool]:
    """Two-step safe Pass 1: grounded search returning plain text + clickable source links."""
    url_hint = f" (check {ita_url})" if ita_url else ""
    prompt = (
        f"List the 2026-27 college tennis roster for {team_name} ({division}){url_hint}.\n"
        "Search public sources in priority order:\n"
        "1. colleges.wearecollegetennis.com (ITA roster & Team WTN)\n"
        "2. wtn.world.tennis / itftennis.com (individual Singles & Doubles WTN)\n"
        "3. Official university athletics 2026-27 roster (class year, handedness).\n"
        "Return every player listed with: Name, Singles WTN (exact decimals if shown), Doubles WTN, Class Year, Handedness. "
        "Explicitly mark 'Unverified' when a WTN is not publicly visible."
    )
    try:
        resp = client.models.generate_content(
            model=model_name,
            contents=prompt,
            config=types.GenerateContentConfig(
                tools=[types.Tool(google_search=types.GoogleSearch())],
                temperature=0.1,
            ),
        )
        links = []
        if resp.candidates and resp.candidates[0].grounding_metadata:
            chunks = getattr(resp.candidates[0].grounding_metadata, "grounding_chunks", None) or []
            seen = set()
            for c in chunks:
                if getattr(c, "web", None) and c.web.uri and c.web.uri not in seen:
                    seen.add(c.web.uri)
                    links.append((c.web.title or c.web.uri, c.web.uri))
        return (resp.text or ""), links, True
    except Exception as e:
        return f"Web lookup failed or quota reached: {e}", [], False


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


def save_library_local(lib: dict[str, dict]) -> None:
    try:
        DEFAULT_LIBRARY_PATH.write_text(json.dumps(lib, indent=2), encoding="utf-8")
    except Exception:
        pass


def _build_head_to_head(fdu_players: list[dict], opp_players: list[dict], opp_name: str, spots: int = 6) -> pd.DataFrame:
    fdu_sorted = sort_players_by_wtn(fdu_players)
    opp_sorted = sort_players_by_wtn(opp_players)
    rows = []
    for i in range(spots):
        mine = fdu_sorted[i] if i < len(fdu_sorted) else None
        theirs = opp_sorted[i] if i < len(opp_sorted) else None
        m_wtn = _safe_float(mine.get("Singles WTN")) if mine else 0.0
        o_wtn = _safe_float(theirs.get("Singles WTN")) if theirs else 0.0
        if m_wtn > 0 and o_wtn > 0:
            edge = round(o_wtn - m_wtn, 2)  # Positive = FDU lower (stronger) WTN
            edge_str = f"{edge:+.2f} (FDU)" if edge > 0 else (f"{edge:+.2f} (Opp)" if edge < 0 else "0.00")
        else:
            edge_str = "-"
        rows.append({
            "Line": f"#{i + 1}",
            "FDU Player": mine["Name"] if mine else "-",
            "FDU WTN": f"{m_wtn:.2f}" if m_wtn > 0 else "-",
            "WTN Edge": edge_str,
            f"{opp_name} WTN": f"{o_wtn:.2f}" if o_wtn > 0 else "-",
            f"{opp_name} Player": theirs["Name"] if theirs else "-",
        })
    return pd.DataFrame(rows)


def _render_roster_editor(team_key: str, team_data: dict, lib: dict[str, dict], compact: bool = False) -> None:
    players = team_data.get("players", [])
    if players:
        df = pd.DataFrame(sort_players_by_wtn(players))
        cols = ["WTN Order", "Top 8", "Name", "Singles WTN", "Class", "Hand", "Active"] if compact else list(df.columns)
        df_view = df[[c for c in cols if c in df.columns]]
        edited = st.data_editor(
            df_view,
            num_rows="dynamic",
            use_container_width=True,
            hide_index=True,
            disabled=["WTN Order", "Top 8"],
            key=f"tl_editor_{team_key}_{'pin' if compact else 'full'}",
        )
        existing_map = {str(p.get("Name") or "").strip().lower(): p for p in players}
        merged_rows = []
        for r in edited.to_dict("records"):
            base_row = dict(existing_map.get(str(r.get("Name") or "").strip().lower(), {}))
            base_row.update(r)
            merged_rows.append(base_row)
        team_data["players"] = sort_players_by_wtn(merged_rows)
        save_library_local(lib)
    else:
        st.info(f"No players saved for {team_key} yet. Click **Open ITA Page**, copy the Roster tab, paste below, and save.")


# --- Drop-In Streamlit Tab Renderer ---
def render_team_library_tab(client: genai.Client, model_name: str) -> None:
    st.subheader("Opponent Team Library (Pinned FDU + WTN-Sorted Rosters)")
    st.caption(
        "Your FDU roster stays pinned for instant side-by-side comparison. Refreshing a roster preserves "
        "previously saved YouTube links, visual cues, and scouting notes. Lower WTN = stronger player."
    )

    lib = load_library()

    div_col, sel_col, add_col = st.columns([1.2, 2, 1.2])
    with div_col:
        div_filter = st.radio(
            "Filter",
            ["Men's Tennis", "Women's Tennis", "All"],
            horizontal=True,
            key="tl_div_filter",
        )
    filtered_names = sorted(
        k for k, v in lib.items()
        if div_filter == "All" or v.get("division") == div_filter
    )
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
                    "last_updated": "",
                    "players": [],
                }
                save_library_local(lib)
                st.success(f"Added {new_name.strip()}.")
                st.rerun()

    if not filtered_names:
        st.info(f"No teams saved under {div_filter} yet.")
        return

    fdu_key = "FDU (W)" if div_filter == "Women's Tennis" else "FDU (M)"
    opp_choices = [k for k in filtered_names if k != fdu_key] or filtered_names
    with sel_col:
        selected_team = st.selectbox("Opponent to Compare & Scout", opp_choices, key="tl_select_team")

    fdu_team = lib.get(fdu_key, {"team_wtn": 0.0, "players": [], "ita_url": ""})
    team = lib[selected_team]

    # Pinned FDU vs Selected Opponent side-by-side
    pin_l, pin_r = st.columns(2)
    with pin_l:
        fdu_wtn = _safe_float(fdu_team.get("team_wtn"))
        st.markdown(f"### Pinned: {fdu_key}")
        st.caption(f"Team WTN: **{fdu_wtn:.2f}**" if fdu_wtn > 0 else "Team WTN: N/A")
        _render_roster_editor(fdu_key, fdu_team, lib, compact=True)
    with pin_r:
        opp_wtn = _safe_float(team.get("team_wtn"))
        st.markdown(f"### Opponent: {selected_team}")
        st.caption(
            f"Team WTN: **{opp_wtn:.2f}**  |  Last updated: {team.get('last_updated') or 'Never'}"
            if opp_wtn > 0 else f"Team WTN: N/A  |  Last updated: {team.get('last_updated') or 'Never'}"
        )
        if team.get("ita_url"):
            st.link_button("Open ITA Page (Copy Roster Table)", team["ita_url"])
        _render_roster_editor(selected_team, team, lib, compact=True)

    # Instant Singles Top 6 comparison
    if fdu_team.get("players") and team.get("players") and selected_team != fdu_key:
        st.markdown("#### Instant Singles WTN Comparison (Top 6)")
        st.dataframe(
            _build_head_to_head(fdu_team["players"], team["players"], selected_team, spots=6),
            use_container_width=True,
            hide_index=True,
        )

    st.divider()

    # Roster coverage overview across all 35 teams
    with st.expander("All 35 Teams Status (See Which Rosters Still Need Paste)"):
        status_rows = [
            {
                "Team": k,
                "Division": v.get("division", ""),
                "Players": len(v.get("players", [])),
                "Team WTN": _safe_float(v.get("team_wtn")) or None,
                "Last Updated": v.get("last_updated") or "Empty",
            }
            for k, v in sorted(lib.items())
        ]
        st.dataframe(pd.DataFrame(status_rows), use_container_width=True, hide_index=True)

    # Paste / Refresh selected team
    paste_txt = st.text_area(
        f"Paste {selected_team} roster from ITA Roster tab / athletics site (or CSV)",
        height=120,
        key=f"tl_paste_{selected_team}",
        placeholder="Open the ITA page above (click the Roster tab if it lands on /Team), highlight the full table, copy, and paste here.",
    )
    a1, a2, a3 = st.columns([1.4, 1.4, 1])
    with a1:
        if st.button("Parse Paste, Sort by WTN & Save", type="primary", use_container_width=True):
            if not paste_txt.strip():
                st.warning("Paste the team roster text first.")
            else:
                try:
                    with st.spinner(f"Parsing {selected_team}..."):
                        parsed = parse_pasted_team_roster(client, model_name, selected_team, paste_txt)
                        team["players"] = normalize_players(parsed.players, team.get("players", []))
                        if parsed.team_wtn > 0:
                            team["team_wtn"] = round(float(parsed.team_wtn), 2)
                        team["last_updated"] = date.today().isoformat()
                        save_library_local(lib)
                    st.success(f"Saved {len(team['players'])} player(s), sorted by Singles WTN.")
                    st.rerun()
                except Exception as e:
                    st.error(f"Could not parse roster: {e}")
    with a2:
        if st.button("Auto-Draft Roster via Google Lookup", use_container_width=True):
            try:
                with st.spinner(f"Searching public sources for {selected_team}..."):
                    raw_web, links, ok = google_draft_team_roster(
                        client, model_name, selected_team, team.get("division", ""), team.get("ita_url", "")
                    )
                    if ok and raw_web.strip():
                        parsed = parse_pasted_team_roster(client, model_name, selected_team, raw_web)
                        team["players"] = normalize_players(parsed.players, team.get("players", []))
                        if parsed.team_wtn > 0:
                            team["team_wtn"] = round(float(parsed.team_wtn), 2)
                        team["last_updated"] = date.today().isoformat()
                        team["sources"] = links
                        save_library_local(lib)
                        st.info("Draft saved — compare against the ITA Roster tab to catch any missing players or decimals.")
                        st.rerun()
                    else:
                        st.warning(raw_web or "No roster text found.")
            except Exception as e:
                st.error(f"Web lookup error: {e}")
    with a3:
        if st.button("Sort & Save Edits", use_container_width=True):
            team["players"] = sort_players_by_wtn(team.get("players", []))
            save_library_local(lib)
            st.success("Sorted by Singles WTN.")
            st.rerun()

    # Backup / Restore
    st.divider()
    st.caption("Streamlit Cloud resets local files on redeploy/restart — download a backup after updating rosters (or commit it to GitHub as `team_library.json`).")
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
