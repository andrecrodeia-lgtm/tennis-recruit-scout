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


def _load_library() -> dict:
    if not LIBRARY_PATH.exists():
        return {}
    try:
        data = json.loads(LIBRARY_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _num_or_none(val) -> Optional[float]:
    if val in (None, "", "NPC", "Unrated", "-"):
        return None
    try:
        f = float(val)
        return None if pd.isna(f) or f == 0.0 else round(f, 2)
    except (TypeError, ValueError):
        return None


def _clamp_0_10(val: float) -> float:
    return round(max(0.0, min(10.0, val)), 2)


def cc_score(utr: Optional[float], wtn: Optional[float]) -> tuple[Optional[float], str]:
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
        name = str(p.get("Name") or p.get("name") or "").strip()
        if not name:
            continue
        utr = _num_or_none(p.get("Singles UTR") if "Singles UTR" in p else p.get("UTR"))
        wtn = _num_or_none(p.get("Singles WTN") if "Singles WTN" in p else p.get("WTN"))
        score, basis = cc_score(utr, wtn)
        rows.append({
            "Name": name,
            "UTR": utr,
            "WTN": wtn,
            "CC Score": score,
            "Basis": basis,
        })
    return pd.DataFrame(rows, columns=["Name", "UTR", "WTN", "CC Score", "Basis"])


def render_team_comparison_page() -> None:
    st.header("Team Comparison")
    st.caption("CC Score (0–10): 62% UTR (7.5–14.5) + 38% WTN (30–5); falls back to single rating when one is missing.")

    lib = _load_library()
    if not lib:
        st.warning("No `team_library.json` found.")
        return

    teams = sorted(lib.keys())
    default_a = "FDU (M)" if "FDU (M)" in teams else teams[0]
    default_b = "Temple (M)" if "Temple (M)" in teams else (teams[1] if len(teams) > 1 else teams[0])

    c1, c2, c3 = st.columns([2, 2, 1.5])
    with c1:
        team_a = st.selectbox("Team A", teams, index=teams.index(default_a))
    with c2:
        opp_list = [t for t in teams if t != team_a] or teams
        team_b = st.selectbox("Team B", opp_list, index=opp_list.index(default_b) if default_b in opp_list else 0)
    with c3:
        sort_by = st.selectbox("Sort by", ["CC Score", "UTR", "WTN", "Lineup"])

    dfs = {}
    for key in (team_a, team_b):
        df = _roster_df(lib.get(key, {}).get("players") or [])
        if sort_by == "CC Score":
            df = df.sort_values("CC Score", ascending=False, na_position="last")
        elif sort_by == "UTR":
            df = df.sort_values("UTR", ascending=False, na_position="last")
        elif sort_by == "WTN":
            df = df.sort_values("WTN", ascending=True, na_position="last")
        dfs[key] = df

    # Quick team summary bar
    s1, s2, s3 = st.columns(3)
    for col, key in ((s1, team_a), (s2, team_b)):
        df = dfs[key]
        col.metric(
            key,
            f"CC {df['CC Score'].mean():.2f}" if df["CC Score"].notna().any() else "CC —",
            f"UTR {df['UTR'].mean():.2f} · WTN {df['WTN'].mean():.2f}" if df["WTN"].notna().any() else f"UTR {df['UTR'].mean():.2f}",
        )
    diff = dfs[team_a]["CC Score"].mean() - dfs[team_b]["CC Score"].mean()
    s3.metric("Avg CC Diff (A - B)", f"{diff:+.2f}" if pd.notna(diff) else "—")

    # Side-by-side tables
    left, right = st.columns(2)
    for col, key in ((left, team_a), (right, team_b)):
        with col:
            st.subheader(key)
            st.dataframe(
                dfs[key],
                hide_index=True,
                use_container_width=True,
                column_config={
                    "UTR": st.column_config.NumberColumn(format="%.2f"),
                    "WTN": st.column_config.NumberColumn(format="%.2f"),
                    "CC Score": st.column_config.NumberColumn(format="%.2f"),
                },
            )
