from __future__ import annotations

import inspect
import json
import os
from typing import Any

import streamlit as st

from team_comparison import render_team_comparison_page
from scouting_page import render_scouting_page
from team_library import LIBRARY_PATH, load_team_library_with_status

st.set_page_config(page_title="My College Tennis App", layout="wide")


def _show_dataframe(df: Any, key: str) -> None:
    sig = inspect.signature(st.dataframe)
    kwargs: dict[str, Any] = {"hide_index": True, "key": key}
    if "width" in sig.parameters:
        kwargs["width"] = "stretch"
    else:
        kwargs["use_container_width"] = True
    st.dataframe(df, **kwargs)


def _get_gemini_api_key() -> str:
    try:
        secret_val = st.secrets.get("GEMINI_API_KEY", "")
        if secret_val:
            return str(secret_val).strip()
    except Exception:
        pass
    return os.getenv("GEMINI_API_KEY", "").strip()


def _build_gemini_client(api_key: str) -> Any:
    if not api_key:
        return None
    try:
        from google import genai

        return genai.Client(api_key=api_key)
    except Exception:
        return None


def _call_scouting_page(client: Any, model_name: str) -> None:
    sig = inspect.signature(render_scouting_page)
    params = sig.parameters
    if not params:
        render_scouting_page()
        return

    kwargs: dict[str, Any] = {}
    if "client" in params:
        kwargs["client"] = client
    if "model_name" in params:
        kwargs["model_name"] = model_name
    elif "model" in params:
        kwargs["model"] = model_name
    render_scouting_page(**kwargs)


with st.sidebar:
    st.header("Navigation")
    page = st.radio(
        "Page",
        ["Team Comparison", "Scouting", "Library Overview"],
        index=0,
        key="nav_page",
    )

    st.divider()
    st.subheader("Engine Settings")
    model_name = st.text_input("Gemini Model", value="gemini-3.5-flash-lite", key="gemini_model")
    client = _build_gemini_client(_get_gemini_api_key())

if page == "Team Comparison":
    render_team_comparison_page(client=client, model_name=model_name)
    st.stop()

if page == "Scouting":
    _call_scouting_page(client=client, model_name=model_name)
    st.stop()

st.title("My College Tennis App")
st.caption("Roster library viewer and JSON export.")

loaded = load_team_library_with_status(LIBRARY_PATH)
if loaded.error:
    st.warning(loaded.error)
    st.stop()

lib = loaded.data
team_keys = sorted(lib.keys())
selected_team = st.selectbox("Select Team", team_keys, key="lib_team_select")
team_obj = lib.get(selected_team, {})

st.caption(
    f"As of: {team_obj.get('last_updated') or '—'}  |  "
    f"Team WTN: {team_obj.get('team_wtn') or '—'}  |  "
    f"Teams in library: {len(team_keys)}"
)
_show_dataframe(team_obj.get("players") or [], key=f"lib_df_{selected_team}")

st.download_button(
    "Download team_library.json",
    data=json.dumps(lib, indent=2, ensure_ascii=False),
    file_name="team_library.json",
    mime="application/json",
)
