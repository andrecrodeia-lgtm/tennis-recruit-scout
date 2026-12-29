import json
import os
from pathlib import Path

import streamlit as st
from google import genai

from team_comparison import load_team_library, render_team_comparison_page

st.set_page_config(page_title="My College Tennis App", layout="wide")

with st.sidebar:
    st.header("Navigation")
    page = st.radio(
        "Page",
        ["Team Comparison", "Library Overview"],
        index=0,
        key="nav_page",
    )

    st.divider()
    st.subheader("Engine Settings")
    model_name = st.text_input("Gemini Model", value="gemini-3.5-flash-lite")
    api_key = os.getenv("GEMINI_API_KEY", "")
    _ = genai.Client(api_key=api_key) if api_key else None

if page == "Team Comparison":
    render_team_comparison_page()
    st.stop()

# Fallback / Library Overview
st.title("My College Tennis App")
st.caption("Roster library viewer.")

lib = load_team_library()
if not lib:
    st.info("Add teams to `team_library.json` to view rosters.")
    st.stop()

team_key = st.selectbox("Select Team", sorted(lib.keys()))
team = lib.get(team_key, {})
st.caption(f"As of: {team.get('last_updated') or '—'}")
st.dataframe(team.get("players") or [], use_container_width=True)

lib_path = Path("team_library.json")
if lib_path.exists():
    st.download_button(
        "Download team_library.json",
        data=json.dumps(lib, indent=2),
        file_name="team_library.json",
        mime="application/json",
    )
