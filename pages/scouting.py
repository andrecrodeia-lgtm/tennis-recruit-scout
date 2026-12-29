import json
from pathlib import Path
from urllib.parse import quote_plus

import pandas as pd
import requests
import streamlit as st
from google import genai

LIBRARY_PATH = Path("team_library.json")
NOTES_PATH = Path("scouting_notes.json")


def load_json_safe(path: Path, default):
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        st.error(f"JSON error in {path}: {exc}")
        return default


def save_json_atomic(path: Path, payload: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


def format_cc_score(value) -> str:
    if value is None or value == "":
        return "—"
    try:
        return f"{float(value):.2f}"
    except (TypeError, ValueError):
        return str(value)


def youtube_search_url(query: str) -> str:
    return f"https://www.youtube.com/results?search_query={quote_plus(query)}"


def search_youtube_top_video(query: str, yt_api_key: str) -> dict | None:
    url = "https://www.googleapis.com/youtube/v3/search"
    params = {
        "part": "snippet",
        "q": query,
        "type": "video",
        "maxResults": 1,
        "key": yt_api_key,
    }
    resp = requests.get(url, params=params, timeout=15)
    resp.raise_for_status()
    items = resp.json().get("items", [])
    if not items:
        return None
    item = items[0]
    video_id = item.get("id", {}).get("videoId")
    if not video_id:
        return None
    return {
        "video_id": video_id,
        "title": item.get("snippet", {}).get("title", ""),
        "channel": item.get("snippet", {}).get("channelTitle", ""),
        "url": f"https://www.youtube.com/watch?v={video_id}",
    }


def summarize_video_with_gemini(client: genai.Client, video_url: str, player_name: str) -> str:
    prompt = (
        f"You are a college tennis coach scouting {player_name} from this pre-college recruiting video. "
        "Provide a concise, practical scouting report with:\n"
        "- **Strengths:** (3–4 bullet points covering shots, patterns, serve/return, movement)\n"
        "- **Weaknesses:** (2–3 bullet points covering exploitable habits or technical gaps)\n"
        "- **Game Style:** (1 short sentence)\n"
        "Use the term 'recruiting video' or 'video' if referencing the footage."
    )
    interaction = client.interactions.create(
        model="gemini-helium",
        input=[
            {"type": "video", "uri": video_url},
            {"type": "text", "text": prompt},
        ],
    )
    return interaction.output_text


st.title("Auto-Scouting (Batch of 3)")
st.caption(
    "Automatically searches YouTube for pre-college recruiting videos (no college prefix) "
    "and summarizes strengths and weaknesses."
)

library = load_json_safe(LIBRARY_PATH, {})
notes_store = load_json_safe(NOTES_PATH, {})

if not library:
    st.warning("No teams found in team_library.json.")
    st.stop()

teams = sorted(library.keys())
default_team = "FDU (M)" if "FDU (M)" in teams else teams[0]
team = st.selectbox("Team", teams, index=teams.index(default_team))

players = library[team].get("players", [])
if not players:
    st.warning(f"No players found for {team}.")
    st.stop()

roster_rows = []
player_lookup = {}
for p in players:
    name = p.get("Name", "").strip()
    if not name:
        continue
    roster_rows.append({"Name": name, "CC Score": p.get("CC Score")})
    player_lookup[name] = p

st.subheader(f"{team} — Roster & CC Scores")
st.dataframe(
    pd.DataFrame(roster_rows),
    use_container_width=True,
    hide_index=True,
    column_config={"CC Score": st.column_config.NumberColumn("CC Score", format="%.2f")},
)

player_names = [r["Name"] for r in roster_rows]
selected_players = st.multiselect(
    "Select 3 players to auto-scout",
    options=player_names,
    default=player_names[:3],
    max_selections=3,
)

gemini_key = st.secrets.get("GEMINI_API_KEY", "")
yt_key = st.secrets.get("YOUTUBE_API_KEY", "")

if st.button("Auto-Scout Selected 3 Players", type="primary", disabled=len(selected_players) == 0):
    if not yt_key or not gemini_key:
        st.error("Missing YOUTUBE_API_KEY or GEMINI_API_KEY in st.secrets.")
    else:
        client = genai.Client(api_key=gemini_key)
        progress = st.progress(0)
        for idx, name in enumerate(selected_players, start=1):
            rec = player_lookup[name]
            cc_score = rec.get("CC Score")
            query = f'"{name}" college tennis recruiting video'
            note_key = f"{team}::{name}"

            with st.spinner(f"Scouting {name} ({idx}/{len(selected_players)})..."):
                try:
                    video = search_youtube_top_video(query, yt_key)
                    if not video:
                        notes_store[note_key] = {
                            "team": team,
                            "player": name,
                            "cc_score": cc_score,
                            "query": query,
                            "video_url": "",
                            "video_title": "",
                            "summary": "No public recruiting video found on YouTube.",
                        }
                    else:
                        summary = summarize_video_with_gemini(client, video["url"], name)
                        notes_store[note_key] = {
                            "team": team,
                            "player": name,
                            "cc_score": cc_score,
                            "query": query,
                            "video_url": video["url"],
                            "video_title": video["title"],
                            "summary": summary,
                        }
                except Exception as exc:
                    st.warning(f"Error scouting {name}: {exc}")
            progress.progress(idx / len(selected_players))

        save_json_atomic(NOTES_PATH, notes_store)
        st.success("Finished scouting selected players.")

# Display saved cards for the selected players
st.divider()
st.subheader("Scouting Cards")
for name in selected_players:
    rec = player_lookup[name]
    cc_score = format_cc_score(rec.get("CC Score"))
    note_key = f"{team}::{name}"
    saved = notes_store.get(note_key)
    query = f'"{name}" college tennis recruiting video'

    with st.container(border=True):
        c1, c2 = st.columns([4, 1])
        c1.markdown(f"### {name}")
        c2.metric("CC Score", cc_score)

        if saved and saved.get("video_url"):
            st.markdown(f"**Video:** [{saved.get('video_title', 'Watch on YouTube')}]({saved['video_url']})")
            st.markdown(saved.get("summary", ""))
        elif saved:
            st.info(saved.get("summary", "No video saved yet."))
            st.link_button("Open YouTube Search", youtube_search_url(query))
        else:
            st.caption("Click **Auto-Scout Selected 3 Players** above to fetch and summarize a recruiting video.")
            st.link_button("Preview YouTube Search", youtube_search_url(query))
