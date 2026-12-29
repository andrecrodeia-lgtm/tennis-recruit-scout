import json
import os
from pathlib import Path

import pandas as pd
import streamlit as st
from google import genai

from team_library import render_team_library_tab

st.set_page_config(
    page_title="My College Tennis App",
    layout="wide",
)

LIBRARY_PATH = Path("team_library.json")

# Fallback FDU (M) snapshot (as of 2026-12-29) so the pinned card is never empty
FALLBACK_FDU_M_PLAYERS = [
    {"Name": "Tauras Mickus", "WTN": None, "UTR": 11.48, "Country": "LT"},
    {"Name": "Ko Nagashima", "WTN": None, "UTR": 11.33, "Country": "JP"},
    {"Name": "Nate Roberman", "WTN": None, "UTR": 11.31, "Country": "US"},
    {"Name": "Adavait Mahesh Mantri", "WTN": None, "UTR": 11.30, "Country": "SG"},
    {"Name": "Vincenzo Marchese", "WTN": None, "UTR": 10.66, "Country": "US"},
    {"Name": "Benjamin Wrann", "WTN": None, "UTR": 10.59, "Country": "GB"},
    {"Name": "Asaf Schwartz", "WTN": None, "UTR": 10.32, "Country": "IL"},
    {"Name": "Matias Neira", "WTN": None, "UTR": 9.33, "Country": "EC"},
]


def _get_gemini_client() -> genai.Client | None:
    api_key = st.secrets.get("GEMINI_API_KEY") if hasattr(st, "secrets") else None
    api_key = api_key or os.environ.get("GEMINI_API_KEY")
    if not api_key:
        return None
    return genai.Client(api_key=api_key)


def _load_raw_library() -> dict:
    if not LIBRARY_PATH.exists():
        return {}
    try:
        data = json.loads(LIBRARY_PATH.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _to_rating_table(players: list[dict], fallback_if_empty: list[dict] | None = None) -> pd.DataFrame:
    rows = []
    source = players if players else (fallback_if_empty or [])
    for p in source:
        name = str(p.get("Name") or p.get("name") or "").strip()
        if not name:
            continue
        wtn = p.get("Singles WTN", p.get("WTN"))
        utr = p.get("Singles UTR", p.get("UTR"))
        country = str(
            p.get("Country")
            or p.get("Nationality")
            or p.get("country")
            or p.get("nationality")
            or ""
        ).strip()
        rows.append({
            "Name": name,
            "WTN": None if wtn in (None, "", 0, 0.0) else float(wtn),
            "UTR": None if utr in (None, "", 0, 0.0) else float(utr),
            "Country": country or None,
        })
    return pd.DataFrame(rows, columns=["Name", "WTN", "UTR", "Country"])


def render_pinned_roster_card(title: str, team_data: dict, fallback_players: list[dict] | None = None) -> None:
    st.subheader(title)
    p6 = team_data.get("power_6")
    team_wtn = team_data.get("team_wtn")
    updated = team_data.get("last_updated") or "—"
    meta = []
    if isinstance(p6, (int, float)) and p6 > 0:
        meta.append(f"Power 6: **{p6:.2f}**")
    if isinstance(team_wtn, (int, float)) and team_wtn > 0:
        meta.append(f"Team WTN: **{team_wtn:.2f}**")
    meta.append(f"As of: {updated}")
    st.caption("  |  ".join(meta))

    df = _to_rating_table(team_data.get("players") or [], fallback_if_empty=fallback_players)
    if df.empty:
        st.info("No roster players saved for this team yet.")
        return

    st.dataframe(
        df,
        hide_index=True,
        width="stretch",
        column_config={
            "Name": st.column_config.TextColumn("Name"),
            "WTN": st.column_config.NumberColumn("WTN", format="%.2f"),
            "UTR": st.column_config.NumberColumn("UTR", format="%.2f"),
            "Country": st.column_config.TextColumn("Country"),
        },
    )


def main() -> None:
    st.title("My College Tennis App")
    st.caption("Pinned FDU roster comparison, UTR & WTN snapshots, and recruiting scouting.")

    with st.sidebar:
        st.header("Engine Settings")
        model_name = st.text_input("Gemini Model", value="gemini-3.5-flash-lite")

    lib = _load_raw_library()
    fdu_m = lib.get("FDU (M)", {})

    opponents = [k for k in lib.keys() if k != "FDU (M)"]
    col_pin, col_opp = st.columns(2)

    with col_pin:
        render_pinned_roster_card("Pinned: FDU (M)", fdu_m, fallback_players=FALLBACK_FDU_M_PLAYERS)

    with col_opp:
        if opponents:
            selected_opp = st.selectbox("Opponent", opponents, key="app_opp_select")
            render_pinned_roster_card(f"Opponent: {selected_opp}", lib.get(selected_opp, {}))
        else:
            st.info("Add opponent teams to `team_library.json` to compare side-by-side.")

    st.divider()

    client = _get_gemini_client()
    if client is not None:
        render_team_library_tab(client, model_name)
    else:
        st.warning("Set `GEMINI_API_KEY` in Streamlit Secrets or environment variables to enable AI scouting tabs.")


if __name__ == "__main__":
    main()
