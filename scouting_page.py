from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from urllib.parse import quote_plus

import pandas as pd
import requests
import streamlit as st
from google import genai

from team_library import LIBRARY_PATH, load_team_library_with_status

NOTES_PATH = Path("scouting_notes.json")


def save_json_atomic(path: Path, payload: dict[str, Any]) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def load_notes() -> dict[str, Any]:
    if not NOTES_PATH.exists():
        return {}
    try:
        return json.loads(NOTES_PATH.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def format_cc(value: Any) -> str:
    if value is None or value == "":
        return "—"
    try:
        return f"{float(value):.2f}"
    except (TypeError, ValueError):
        return str(value)


def yt_search_url(query: str) -> str:
    return f"https://www.youtube.com/results?search_query={quote_plus(query)}"


def search_youtube_top_video(query: str, yt_api_key: str) -> dict[str, str] | None:
    resp = requests.get(
        "https://www.googleapis.com/youtube/v3/search",
        params={
            "part": "snippet",
            "q": query,
            "type": "video",
            "maxResults": 1,
            "key": yt_api_key,
        },
        timeout=15,
    )
    resp.raise_for_status()
    items = resp.json().get("items", [])
    if not items:
        return None
    item = items[0]
    vid = item.get("id", {}).get("videoId")
    if not vid:
        return None
    return {
        "title": item.get("snippet", {}).get("title", ""),
        "url": f"https://www.youtube.com/watch?v={vid}",
    }


def summarize_video_with_gemini(
    client: genai.Client,
    video_url: str,
    player_name: str,
    model_name: str = "gemini-helium",
) -> str:
    prompt = (
        f"You are a college tennis coach scouting {player_name} from this pre-college recruiting video. "
        "Summarize:\n"
        "- **Strengths:** (3–4 bullet points)\n"
        "- **Weaknesses:** (2–3 bullet points)\n"
        "Refer to the footage as a recruiting video or video."
    )
    interaction = client.interactions.create(
        model=model_name,
        input=[
            {"type": "video", "uri": video_url},
            {"type": "text", "text": prompt},
        ],
    )
    return interaction.output_text


def render_scouting_page(client: genai.Client | None = None, model_name: str | None = None) -> None:
    st.title("Pre-College Scouting")
    st.caption(
        "Name + CC Score from the roster, YouTube search without school name, and strengths/weaknesses for 3 players."
    )

    loaded = load_team_library_with_status(LIBRARY_PATH)
    if getattr(loaded, "error", None):
        st.warning(loaded.error)
    library = getattr(loaded, "data", {}) or {}
    if not library:
        st.stop()

    teams = sorted(library.keys())
    default_team = "FDU (M)" if "FDU (M)" in teams else teams[0]
    team = st.selectbox("Team", teams, index=teams.index(default_team), key="scout_team")

    players = library[team].get("players", [])
    rows = []
    lookup: dict[str, dict[str, Any]] = {}
    for p in players:
        name = (p.get("Name") or "").strip()
        if not name:
            continue
        rows.append({"Name": name, "CC Score": p.get("CC Score")})
        lookup[name] = p

    if not rows:
        st.info("No players in this team roster.")
        return

    st.dataframe(
        pd.DataFrame(rows),
        hide_index=True,
        use_container_width=True,
        column_config={"CC Score": st.column_config.NumberColumn("CC Score", format="%.2f")},
    )

    names = [r["Name"] for r in rows]
    selected = st.multiselect(
        "Pick 3 players to scout",
        options=names,
        default=names[: min(3, len(names))],
        max_selections=3,
        key="scout_three",
    )

    notes_store = load_notes()
    gemini_key = st.secrets.get("GEMINI_API_KEY", "")
    yt_key = st.secrets.get("YOUTUBE_API_KEY", "")
    active_client = client or (genai.Client(api_key=gemini_key) if gemini_key else None)
    active_model = model_name or "gemini-helium"

    if st.button("Auto-Scout Selected (up to 3)", type="primary", disabled=not selected):
        if not active_client or not yt_key:
            st.error("Add GEMINI_API_KEY and YOUTUBE_API_KEY in Streamlit Community Cloud → Settings → Secrets.")
        else:
            for name in selected:
                query = f'"{name}" college tennis recruiting video'
                cc_val = lookup[name].get("CC Score")
                with st.spinner(f"Scouting {name}..."):
                    try:
                        video = search_youtube_top_video(query, yt_key)
                        if not video:
                            notes_store[f"{team}::{name}"] = {
                                "cc_score": cc_val,
                                "video_url": "",
                                "video_title": "",
                                "summary": "No public recruiting video found.",
                            }
                        else:
                            summary = summarize_video_with_gemini(
                                active_client,
                                video["url"],
                                name,
                                model_name=active_model,
                            )
                            notes_store[f"{team}::{name}"] = {
                                "cc_score": cc_val,
                                "video_url": video["url"],
                                "video_title": video["title"],
                                "summary": summary,
                            }
                    except Exception as exc:
                        st.warning(f"{name}: {exc}")
            save_json_atomic(NOTES_PATH, notes_store)

    for name in selected:
        cc_val = format_cc(lookup[name].get("CC Score"))
        saved = notes_store.get(f"{team}::{name}", {})
        query = f'"{name}" college tennis recruiting video'
        with st.container(border=True):
            left, right = st.columns([4, 1])
            left.markdown(f"### {name}")
            right.metric("CC Score", cc_val)
            if saved.get("video_url"):
                st.markdown(f"[{saved.get('video_title') or 'Recruiting video'}]({saved['video_url']})")
                st.markdown(saved.get("summary", ""))
            else:
                st.caption(saved.get("summary") or "Not auto-scouted yet.")
                st.link_button("Search YouTube", yt_search_url(query))
