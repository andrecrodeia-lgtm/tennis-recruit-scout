import json
from pathlib import Path
from typing import Optional

import pandas as pd
import streamlit as st
from google import genai

LIBRARY_PATH = Path("team_library.json")

UTR_MIN, UTR_MAX = 7.5, 14.5
WTN_WORST, WTN_BEST = 30.0, 5.0  # Lower WTN = stronger


def _load_library() -> dict:
    if not LIBRARY_PATH.exists():
        return {}
    try:
        data = json.loads(LIBRARY_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _save_library(lib: dict) -> None:
    try:
        LIBRARY_PATH.write_text(json.dumps(lib, indent=2), encoding="utf-8")
    except Exception:
        pass


def _num_or_none(val) -> Optional[float]:
    if val in (None, "", "NPC", "Unrated"):
        return None
    try:
        f = float(val)
        return None if pd.isna(f) or f == 0.0 else round(f, 2)
    except (TypeError, ValueError):
        return None


def _clamp_0_10(val: float) -> float:
    return round(max(0.0, min(10.0, val)), 2)


def compute_college_corner_score(
    utr: Optional[float],
    wtn: Optional[float],
    utr_weight: float = 0.5,
) -> tuple[Optional[float], str]:
    """Option A: 7.5-14.5 UTR -> 0-10 now; blends 50/50 once WTN exists."""
    utr_10 = _clamp_0_10(((utr - UTR_MIN) / (UTR_MAX - UTR_MIN)) * 10.0) if utr is not None else None
    wtn_10 = _clamp_0_10(((WTN_WORST - wtn) / (WTN_WORST - WTN_BEST)) * 10.0) if wtn is not None else None

    if utr_10 is not None and wtn_10 is not None:
        wtn_weight = 1.0 - utr_weight
        return round((utr_weight * utr_10) + (wtn_weight * wtn_10), 2), "UTR+WTN"
    if utr_10 is not None:
        return utr_10, "UTR-only"
    if wtn_10 is not None:
        return wtn_10, "WTN-only"
    return None, "NPC"


def _build_roster_df(players: list[dict], utr_weight: float = 0.5) -> pd.DataFrame:
    rows = []
    for p in players or []:
        name = str(p.get("Name") or p.get("name") or "").strip()
        if not name:
            continue
        utr = _num_or_none(p.get("Singles UTR", p.get("UTR")))
        wtn = _num_or_none(p.get("Singles WTN", p.get("WTN")))
        saved_score = _num_or_none(p.get("CC Score", p.get("College Corner Score")))
        computed_score, basis = compute_college_corner_score(utr, wtn, utr_weight=utr_weight)
        score = computed_score if (utr is not None or wtn is not None) else saved_score

        rows.append({
            "Name": name,
            "WTN": wtn,
            "UTR": utr,
            "CC Score": score,
            "Basis": basis,
        })
    return pd.DataFrame(rows, columns=["Name", "WTN", "UTR", "CC Score", "Basis"])


def render_team_comparison_page(
    client: Optional[genai.Client] = None,
    model_name: str = "gemini-3.5-flash-lite",
) -> None:
    st.header("Team Comparison (FDU vs. Opponent)")
    st.caption("College Corner Score (0–10): UTR 7.5–14.5 anchor. Cut-off/unrated players stay blank.")

    lib = _load_library()
    if not lib:
        st.info("No `team_library.json` found yet.")
        return

    team_keys = sorted(lib.keys())
    default_home = "FDU (M)" if "FDU (M)" in team_keys else team_keys[0]
    default_opp = "Temple (M)" if "Temple (M)" in team_keys else (team_keys[1] if len(team_keys) > 1 else team_keys[0])

    c1, c2, c3 = st.columns([1.6, 1.6, 1.2])
    with c1:
        home_key = st.selectbox("Your Team", team_keys, index=team_keys.index(default_home), key="tc_home")
    with c2:
        opp_choices = [k for k in team_keys if k != home_key] or team_keys
        opp_idx = opp_choices.index(default_opp) if default_opp in opp_choices else 0
        opp_key = st.selectbox("Opponent", opp_choices, index=opp_idx, key="tc_opp")
    with c3:
        sort_by = st.selectbox(
            "Sort Table By",
            ["Lineup Order", "CC Score (High → Low)", "UTR (High → Low)", "WTN (Low → High)"],
            key="tc_sort",
        )

    left_col, right_col = st.columns(2)
    for col, key, tag in [(left_col, home_key, "home"), (right_col, opp_key, "opp")]:
        team = lib.get(key, {})
        with col:
            p6 = team.get("power_6")
            meta = f"As of: {team.get('last_updated') or '—'}"
            if isinstance(p6, (int, float)) and p6 > 0:
                meta = f"Power 6: **{p6:.2f}**  |  {meta}"
            st.subheader(key)
            st.caption(meta)

            df = _build_roster_df(team.get("players") or [])
            if sort_by == "CC Score (High → Low)":
                df = df.sort_values(by="CC Score", ascending=False, na_position="last")
            elif sort_by == "UTR (High → Low)":
                df = df.sort_values(by="UTR", ascending=False, na_position="last")
            elif sort_by == "WTN (Low → High)":
                df = df.sort_values(by="WTN", ascending=True, na_position="last")

            edited = st.data_editor(
                df[["Name", "WTN", "UTR", "CC Score"]],
                hide_index=True,
                use_container_width=True,
                num_rows="dynamic",
                disabled=["CC Score"],
                key=f"tc_table_{tag}_{key}",
                column_config={
                    "Name": st.column_config.TextColumn("Name"),
                    "WTN": st.column_config.NumberColumn("WTN", format="%.2f", width="small"),
                    "UTR": st.column_config.NumberColumn("UTR", format="%.2f", width="small"),
                    "CC Score": st.column_config.NumberColumn("CC Score", format="%.2f", width="small"),
                },
            )

            existing_by_name = {
                str(p.get("Name") or "").strip().lower(): p
                for p in (team.get("players") or [])
            }
            updated_players = []
            for row in edited.to_dict("records"):
                name = str(row.get("Name") or "").strip()
                if not name:
                    continue
                prev = dict(existing_by_name.get(name.lower(), {}))
                utr_val = _num_or_none(row.get("UTR"))
                wtn_val = _num_or_none(row.get("WTN"))
                score_val, basis_val = compute_college_corner_score(utr_val, wtn_val)

                prev["Name"] = name
                prev["Singles WTN"] = wtn_val
                prev["Singles UTR"] = utr_val
                prev["CC Score"] = score_val
                prev["Score Basis"] = basis_val
                updated_players.append(prev)
            team["players"] = updated_players

    st.download_button(
        "Download Updated team_library.json",
        data=json.dumps(lib, indent=2),
        file_name="team_library.json",
        mime="application/json",
    )
