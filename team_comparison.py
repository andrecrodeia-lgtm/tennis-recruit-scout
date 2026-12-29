from __future__ import annotations

import inspect
import json
from typing import Any

import pandas as pd
import streamlit as st

from team_library import (
    DEFAULT_UTR_WEIGHT,
    LIBRARY_PATH,
    compute_cc_score,
    load_team_library_with_status,
    normalize_name_key,
    normalize_player_row,
    num_or_none,
    save_team_library,
)


def _render_dataframe(df: pd.DataFrame, column_config: dict[str, Any], key: str) -> None:
    sig = inspect.signature(st.dataframe)
    kwargs: dict[str, Any] = {
        "hide_index": True,
        "column_config": column_config,
        "key": key,
    }
    if "width" in sig.parameters:
        kwargs["width"] = "stretch"
    else:
        kwargs["use_container_width"] = True
    st.dataframe(df, **kwargs)


def _render_editor(df: pd.DataFrame, column_config: dict[str, Any], disabled: list[str], key: str) -> pd.DataFrame:
    sig = inspect.signature(st.data_editor)
    kwargs: dict[str, Any] = {
        "hide_index": True,
        "num_rows": "dynamic",
        "disabled": disabled,
        "column_config": column_config,
        "key": key,
    }
    if "width" in sig.parameters:
        kwargs["width"] = "stretch"
    else:
        kwargs["use_container_width"] = True
    return st.data_editor(df, **kwargs)


def _build_roster_df(players: list[dict[str, Any]], utr_weight: float) -> pd.DataFrame:
    rows = []
    for player in players or []:
        if not isinstance(player, dict):
            continue
        row = normalize_player_row(player, utr_weight=utr_weight)
        if row["Name"]:
            rows.append(row)

    columns = ["Name", "Country", "UTR", "WTN", "CC Score", "Basis", "Video", "Strengths", "Weaknesses"]
    if not rows:
        return pd.DataFrame(columns=columns)
    return pd.DataFrame(rows, columns=columns)


def _team_average_cc(df: pd.DataFrame, include_wtn_only: bool) -> float:
    if df.empty:
        return float("nan")
    if include_wtn_only:
        series = df["CC Score"]
    else:
        series = df.loc[df["Basis"] != "WTN-only", "CC Score"]
    return float(series.mean()) if series.notna().any() else float("nan")


def _summarize_with_gemini(client: Any, model_name: str, player_name: str, notes: str) -> str:
    if client is None or not notes.strip():
        return ""
    prompt = (
        f"Summarize these coaching notes for {player_name} into short Strengths and "
        f"Weaknesses bullets. Only use facts explicitly present in the notes:\n\n{notes}"
    )
    response = client.models.generate_content(model=model_name, contents=prompt)
    return (getattr(response, "text", "") or "").strip()


def render_team_comparison_page(
    client: Any = None,
    model_name: str = "gemini-3.5-flash-lite",
) -> None:
    st.title("Team Comparison")
    st.caption(
        "CC Score (0–10): 62% UTR (7.5–14.5) + 38% WTN (30–5). "
        "Falls back to single-metric when one rating is missing; unrated/cut-off rows stay blank."
    )

    loaded = load_team_library_with_status(LIBRARY_PATH)
    if loaded.error:
        st.warning(loaded.error)
        st.caption(f"Expected path: `{LIBRARY_PATH}`")
        return

    lib = loaded.data
    teams = sorted(lib.keys())
    if not teams:
        st.info("`team_library.json` has no teams yet.")
        return

    default_a = "FDU (M)" if "FDU (M)" in teams else teams[0]
    default_b = "Temple (M)" if "Temple (M)" in teams else (teams[1] if len(teams) > 1 else teams[0])

    c1, c2, c3, c4 = st.columns([1.6, 1.6, 1.1, 1.1])
    with c1:
        team_a = st.selectbox("Your Team", teams, index=teams.index(default_a), key="tc_team_a")
    with c2:
        opp_choices = [t for t in teams if t != team_a] or teams
        opp_idx = opp_choices.index(default_b) if default_b in opp_choices else 0
        team_b = st.selectbox("Opponent", opp_choices, index=opp_idx, key="tc_team_b")
    with c3:
        sort_by = st.selectbox("Sort By", ["CC Score", "UTR", "WTN", "Lineup"], key="tc_sort_by")
    with c4:
        utr_weight = st.slider(
            "UTR Weight",
            min_value=0.0,
            max_value=1.0,
            value=DEFAULT_UTR_WEIGHT,
            step=0.01,
            key="tc_utr_weight",
        )

    include_wtn_only = st.checkbox(
        "Include WTN-only rows in average CC Score",
        value=False,
        key="tc_include_wtn_only",
        help="Keep unchecked so unanchored WTN-only roster entries don't skew team averages.",
    )

    dfs: dict[str, pd.DataFrame] = {}
    for key in (team_a, team_b):
        roster = lib.get(key, {}).get("players") or []
        df = _build_roster_df(roster, utr_weight=utr_weight)
        if sort_by == "CC Score":
            df = df.sort_values("CC Score", ascending=False, na_position="last")
        elif sort_by == "UTR":
            df = df.sort_values("UTR", ascending=False, na_position="last")
        elif sort_by == "WTN":
            df = df.sort_values("WTN", ascending=True, na_position="last")
        dfs[key] = df

    m1, m2, m3 = st.columns(3)
    cc_a = _team_average_cc(dfs[team_a], include_wtn_only=include_wtn_only)
    cc_b = _team_average_cc(dfs[team_b], include_wtn_only=include_wtn_only)

    for col, key, cc_val in ((m1, team_a, cc_a), (m2, team_b, cc_b)):
        df = dfs[key]
        utr_avg = df["UTR"].mean() if not df.empty else float("nan")
        wtn_avg = df["WTN"].mean() if not df.empty else float("nan")
        parts = [
            f"UTR {utr_avg:.2f}" if pd.notna(utr_avg) else "UTR —",
            f"WTN {wtn_avg:.2f}" if pd.notna(wtn_avg) else "WTN —",
        ]
        col.metric(key, f"CC {cc_val:.2f}" if pd.notna(cc_val) else "CC —", " · ".join(parts))

    diff = cc_a - cc_b if (pd.notna(cc_a) and pd.notna(cc_b)) else float("nan")
    m3.metric("Avg CC Diff (A - B)", f"{diff:+.2f}" if pd.notna(diff) else "—")

    col_cfg = {
        "Name": st.column_config.TextColumn("Name"),
        "Country": st.column_config.TextColumn("Country", width="small"),
        "UTR": st.column_config.NumberColumn("UTR", format="%.2f", width="small"),
        "WTN": st.column_config.NumberColumn("WTN", format="%.2f", width="small"),
        "CC Score": st.column_config.NumberColumn("CC Score", format="%.2f", width="small"),
        "Basis": st.column_config.TextColumn("Basis", width="small"),
        "Video": st.column_config.LinkColumn("Video", display_text="Watch"),
    }

    left, right = st.columns(2)
    for col, key, tag in ((left, team_a, "a"), (right, team_b, "b")):
        team_obj = lib.get(key, {})
        with col:
            st.subheader(key)
            updated = team_obj.get("last_updated") or "—"
            p6 = team_obj.get("power_6")
            meta_line = f"As of: {updated}"
            if isinstance(p6, (int, float)) and p6 > 0:
                meta_line += f"  |  Power 6: {p6:.2f}"
            st.caption(meta_line)

            view_df = dfs[key][["Name", "Country", "UTR", "WTN", "CC Score", "Basis", "Video"]]
            _render_dataframe(view_df, column_config=col_cfg, key=f"tc_view_{tag}_{key}")

    with st.expander("Edit Player Ratings (Explicit Save)"):
        edit_team = st.selectbox("Team to Edit", [team_a, team_b], key="tc_edit_team")
        edit_obj = lib.setdefault(edit_team, {})
        edit_df = _build_roster_df(edit_obj.get("players") or [], utr_weight=utr_weight)[
            ["Name", "Country", "UTR", "WTN", "CC Score", "Basis"]
        ]
        edited_df = _render_editor(
            edit_df,
            column_config={k: v for k, v in col_cfg.items() if k != "Video"},
            disabled=["CC Score", "Basis"],
            key=f"tc_editor_{edit_team}",
        )

        if st.button("Save Roster Changes to Disk", type="primary", key="tc_save_roster"):
            existing_map = {
                normalize_name_key(p.get("Name")): dict(p)
                for p in (edit_obj.get("players") or [])
                if isinstance(p, dict) and p.get("Name")
            }
            new_players: list[dict[str, Any]] = []
            for row in edited_df.to_dict("records"):
                name = str(row.get("Name") or "").strip()
                if not name:
                    continue
                norm_key = normalize_name_key(name)
                prev = existing_map.get(norm_key, {"Class": "", "Hand": "", "Active": True})
                utr_val = num_or_none(row.get("UTR"))
                wtn_val = num_or_none(row.get("WTN"))
                score_val, basis_val = compute_cc_score(utr_val, wtn_val, utr_weight=utr_weight)

                prev["Name"] = name
                prev["Nationality"] = str(row.get("Country") or "").strip()
                prev["Singles UTR"] = utr_val
                prev["Singles WTN"] = wtn_val
                prev["CC Score"] = score_val
                prev["Score Basis"] = basis_val
                new_players.append(prev)

            edit_obj["players"] = new_players
            ok, err = save_team_library(lib, LIBRARY_PATH)
            if ok:
                st.success(f"Saved {edit_team} to {LIBRARY_PATH.name}. Export below to commit to GitHub.")
                st.rerun()
            else:
                st.error(err)

    st.divider()
    st.subheader("Scouting Notes (Strengths & Weaknesses)")
    side = st.radio("Roster", [team_a, team_b], horizontal=True, key="tc_scout_side")
    roster_players = [p for p in (lib.get(side, {}).get("players") or []) if isinstance(p, dict) and p.get("Name")]

    if roster_players:
        names = [str(p["Name"]) for p in roster_players]
        selected_name = st.selectbox("Player", names, key="tc_scout_player")
        player_obj = next(p for p in roster_players if str(p["Name"]) == selected_name)

        video_url = str(player_obj.get("Video URL") or "").strip()
        search_url = (
            "https://www.youtube.com/results?search_query="
            f"{selected_name.replace(' ', '+')}+{side.split('(')[0].strip().replace(' ', '+')}+tennis"
        )
        st.link_button("Open Video" if video_url else "Search YouTube", video_url or search_url)

        s_col, w_col = st.columns(2)
        with s_col:
            strengths = st.text_area(
                "Strengths",
                value=str(player_obj.get("Strengths") or ""),
                height=100,
                key="tc_scout_strengths_input",
            )
        with w_col:
            weaknesses = st.text_area(
                "Weaknesses",
                value=str(player_obj.get("Weaknesses") or ""),
                height=100,
                key="tc_scout_weaknesses_input",
            )

        notes = st.text_area(
            "Match Notes to Summarize (Optional)",
            height=75,
            key="tc_scout_notes_input",
            placeholder="Paste rally notes or scouting observations...",
        )
        b1, b2 = st.columns(2)
        with b1:
            if st.button("Summarize Notes", key="tc_btn_sum"):
                summary = _summarize_with_gemini(client, model_name, selected_name, notes)
                if summary:
                    st.markdown(summary)
                else:
                    st.info("Add a Gemini API key and paste notes first.")
        with b2:
            if st.button("Save Scouting Notes", type="primary", key="tc_btn_save"):
                player_obj["Strengths"] = strengths
                player_obj["Weaknesses"] = weaknesses
                ok, err = save_team_library(lib, LIBRARY_PATH)
                if ok:
                    st.success(f"Saved notes for {selected_name}.")
                else:
                    st.error(err)

    st.download_button(
        "Download team_library.json",
        data=json.dumps(lib, indent=2, ensure_ascii=False),
        file_name="team_library.json",
        mime="application/json",
    )
