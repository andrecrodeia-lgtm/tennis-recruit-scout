import json
from pathlib import Path
from typing import Optional

import pandas as pd
import streamlit as st

LIBRARY_PATH = Path("team_library.json")

UTR_MIN, UTR_MAX = 7.5, 14.5
WTN_WORST, WTN_BEST = 30.0, 5.0
UTR_WEIGHT = 0.62
WTN_WEIGHT = 0.38


def load_team_library() -> dict:
    if not LIBRARY_PATH.exists():
        return {}
    try:
        data = json.loads(LIBRARY_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _num_or_none(val) -> Optional[float]:
    if val in (None, "", "NPC", "Unrated", "None", "-"):
        return None
    try:
        f = float(val)
        return None if pd.isna(f) or f == 0.0 else round(f, 2)
    except (TypeError, ValueError):
        return None


def _clamp_0_10(val: float) -> float:
    return round(max(0.0, min(10.0, val)), 2)


def compute_cc_score(utr: Optional[float], wtn: Optional[float]) -> tuple[Optional[float], str]:
    u = _clamp_0_10(((utr - UTR_MIN) / (UTR_MAX - UTR_MIN)) * 10.0) if utr is not None else None
    w = _clamp_0_10(((WTN_WORST - wtn) / (WTN_WORST - WTN_BEST)) * 10.0) if wtn is not None else None

    if u is not None and w is not None:
        return round(UTR_WEIGHT * u + WTN_WEIGHT * w, 2), "UTR+WTN"
    if u is not None:
        return u, "UTR-only"
    if w is not None:
        return w, "WTN-only"
    return None, "—"


def _roster_df(players: list[dict]) -> pd.DataFrame:
    rows = []
    for p in players or []:
        if not isinstance(p, dict):
            continue
        name = str(p.get("Name") or p.get("name") or "").strip()
        if not name:
            continue

        country = str(
            p.get("Nationality")
            or p.get("Country")
            or p.get("nationality")
            or p.get("country")
            or ""
        ).strip()

        utr = _num_or_none(
            p.get("Singles UTR") if "Singles UTR" in p else p.get("UTR", p.get("utr"))
        )
        wtn = _num_or_none(
            p.get("Singles WTN") if "Singles WTN" in p else p.get("WTN", p.get("wtn"))
        )
        score, basis = compute_cc_score(utr, wtn)

        rows.append({
            "Name": name,
            "Country": country or None,
            "UTR": utr,
            "WTN": wtn,
            "CC Score": score,
            "Basis": basis,
        })

    return pd.DataFrame(rows, columns=["Name", "Country", "UTR", "WTN", "CC Score", "Basis"])


def render_team_comparison_page() -> None:
    st.title("Team Comparison")
    st.caption(
        "CC Score (0–10): 62% UTR (7.5–14.5) + 38% WTN (30–5). "
        "Falls back to single-metric when one rating is missing; cut-off/unrated rows stay blank."
    )

    lib = load_team_library()
    if not lib:
        st.warning("`team_library.json` was not found or could not be parsed.")
        return

    teams = sorted(lib.keys())
    default_a = "FDU (M)" if "FDU (M)" in teams else teams[0]
    default_b = "Temple (M)" if "Temple (M)" in teams else (teams[1] if len(teams) > 1 else teams[0])

    c1, c2, c3 = st.columns([2, 2, 1.4])
    with c1:
        team_a = st.selectbox("Your Team", teams, index=teams.index(default_a), key="tc_team_a")
    with c2:
        opp_choices = [t for t in teams if t != team_a] or teams
        opp_idx = opp_choices.index(default_b) if default_b in opp_choices else 0
        team_b = st.selectbox("Opponent", opp_choices, index=opp_idx, key="tc_team_b")
    with c3:
        sort_by = st.selectbox("Sort By", ["CC Score", "UTR", "WTN", "Lineup"], key="tc_sort_by")

    dfs: dict[str, pd.DataFrame] = {}
    for key in (team_a, team_b):
        df = _roster_df(lib.get(key, {}).get("players") or [])
        if sort_by == "CC Score":
            df = df.sort_values("CC Score", ascending=False, na_position="last")
        elif sort_by == "UTR":
            df = df.sort_values("UTR", ascending=False, na_position="last")
        elif sort_by == "WTN":
            df = df.sort_values("WTN", ascending=True, na_position="last")
        dfs[key] = df

    m1, m2, m3 = st.columns(3)
    for col, key in ((m1, team_a), (m2, team_b)):
        df = dfs[key]
        cc_avg = df["CC Score"].mean()
        utr_avg = df["UTR"].mean()
        wtn_avg = df["WTN"].mean()
        sub = f"UTR {utr_avg:.2f}" if pd.notna(utr_avg) else "UTR —"
        sub += f" · WTN {wtn_avg:.2f}" if pd.notna(wtn_avg) else " · WTN —"
        col.metric(key, f"CC {cc_avg:.2f}" if pd.notna(cc_avg) else "CC —", sub)

    diff = dfs[team_a]["CC Score"].mean() - dfs[team_b]["CC Score"].mean()
    m3.metric("Avg CC Diff (A - B)", f"{diff:+.2f}" if pd.notna(diff) else "—")

    left, right = st.columns(2)
    for col, key in ((left, team_a), (right, team_b)):
        meta = lib.get(key, {})
        with col:
            st.subheader(key)
            updated = meta.get("last_updated") or "—"
            p6 = meta.get("power_6")
            caption = f"As of: {updated}"
            if isinstance(p6, (int, float)) and p6 > 0:
                caption += f"  |  Power 6: {p6:.2f}"
            st.caption(caption)

            st.dataframe(
                dfs[key],
                hide_index=True,
                use_container_width=True,
                column_config={
                    "Country": st.column_config.TextColumn(width="small"),
                    "UTR": st.column_config.NumberColumn(format="%.2f", width="small"),
                    "WTN": st.column_config.NumberColumn(format="%.2f", width="small"),
                    "CC Score": st.column_config.NumberColumn(format="%.2f", width="small"),
                    "Basis": st.column_config.TextColumn(width="small"),
                },
            )
