import json
import os
import re
import time
from typing import Literal

import pandas as pd
import streamlit as st
from fpdf import FPDF
from google import genai
from google.genai import types
from pydantic import BaseModel, Field

from team_library import render_team_library_tab

st.set_page_config(page_title="AI Tennis Recruit Scout", page_icon="🎾", layout="wide")
st.title("AI Tennis Recruit Scout")
st.write(
    "Paste YouTube recruiting links (or raw recruiting emails) to build a filterable board with blunt video scouting, "
    "player characteristics, WTN-first public lookup, lineup comparison, opponent team library, Coach's Cut timestamps, and PDF/CSV export."
)

# --- Regex, Number & Timestamp Helpers ---
YT_ID_RE = re.compile(
    r"(?:youtube\.com/(?:watch\?(?:[^&\s]*&)*v=|shorts/|embed/)|youtu\.be/)([A-Za-z0-9_-]{11})"
)

def extract_youtube_urls(raw_text: str) -> list[str]:
    """Extracts unique YouTube URLs from plain lists OR messy pasted recruiting emails."""
    ids = YT_ID_RE.findall(raw_text or "")
    return [f"https://www.youtube.com/watch?v={vid}" for vid in dict.fromkeys(ids)]

def extract_video_id(url: str) -> str:
    match = YT_ID_RE.search(url or "")
    return match.group(1) if match else ""

def parse_ts_to_seconds(ts: str) -> int:
    clean = str(ts or "").strip().strip("[]()")
    parts = clean.split(":")
    try:
        if len(parts) == 2:
            return max(0, int(parts[0]) * 60 + int(parts[1]))
        if len(parts) == 3:
            return max(0, int(parts[0]) * 3600 + int(parts[1]) * 60 + int(parts[2]))
    except ValueError:
        return 0
    return 0

def make_timestamp_link(url: str, seconds: int) -> str:
    vid = extract_video_id(url)
    return f"https://youtu.be/{vid}?t={seconds}s" if vid else url

def safe_float(val) -> float:
    try:
        num = float(val)
        return 0.0 if pd.isna(num) else num
    except (TypeError, ValueError):
        return 0.0

def clean_unicode_for_pdf(text: str) -> str:
    replacements = {
        "—": "-",
        "–": "-",
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "•": "-",
        "·": "|",
        "→": "->",
        "Δ": "Delta",
        "\u00a0": " ",
    }
    s = str(text or "")
    for old, new in replacements.items():
        s = s.replace(old, new)
    return s.encode("latin-1", "replace").decode("latin-1")

def wrap_long_tokens(text: str, max_len: int = 45) -> str:
    """Breaks long strings without spaces (like URLs) so FPDF never overflows."""
    parts = []
    for line in str(text or "").splitlines():
        fixed_words = []
        for w in line.split(" "):
            if len(w) > max_len:
                fixed_words.extend([w[i:i + max_len] for i in range(0, len(w), max_len)])
            else:
                fixed_words.append(w)
        parts.append(" ".join(fixed_words))
    return "\n".join(parts)

# --- Structured Output Schemas ---
class KeyMoment(BaseModel):
    timestamp: str = Field(description="Timestamp in MM:SS format (e.g., 00:42).")
    category: Literal["Weapon", "Weakness", "Serve/Return", "Pattern"] = Field(
        description="Type of moment shown at this timestamp."
    )
    label: str = Field(description="Short 3-5 word overlay caption (e.g., 'Inside-out FH weapon').")
    note: str = Field(description="Max 8 words describing what happens.")

class PlayerCharacteristics(BaseModel):
    archetype: Literal[
        "Aggressive Baseliner",
        "Counterpuncher / Grinder",
        "Big Server / First-Strike",
        "All-Court / Net Rusher",
        "Lefty / Disruptor",
        "Heavy-Spin Clay Profile",
        "Flat Ball-Striker",
    ]
    handedness: Literal["Right", "Left", "Unknown"] = "Unknown"
    backhand_wing: Literal["Two-Handed", "One-Handed", "Unknown"] = "Unknown"
    ball_shape: Literal[
        "Heavy Topspin",
        "Medium Margin",
        "Flat / Low Margin",
        "High Variety / Slicer",
    ]
    court_position: Literal[
        "Deep Behind Baseline",
        "Neutral Baseline",
        "Inside Court / Takes Early",
        "Transitional",
    ]
    preferred_pattern: str = Field(
        description="Max 14 words. Signature rally or point-ending pattern visibly used."
    )
    physical_profile: str = Field(
        description="Max 14 words. Observable movement, first step, reach, and recovery."
    )
    doubles_profile: str = Field(
        description="Max 14 words. Net instincts/volley/return/poach, or 'Not clearly shown in video'."
    )
    tactical_iq: Literal["High (Constructs Points)", "Solid", "Raw / Overhits"]
    readiness: Literal["Immediate Impact", "1-Year Developer", "Long-Term Project"]
    temperament_visible: str = Field(
        description="Body language/urgency/error response, or 'Not clearly shown in video' if edited reel."
    )
    trait_tags: list[str] = Field(
        description="4-6 short filterable tags (2-3 words max each), e.g., 'Lefty', 'Heavy FH', 'Spot Server', 'Net Comfortable', 'Short 2nd Serve'."
    )

class SingleRecruitProfile(BaseModel):
    detected_name: str = Field(description="Player name if visible/mentioned in the video, else 'Unknown'.")
    country: str = Field(description="Country if visible/mentioned, else 'Unknown'.")
    grad_year: str = Field(description="Graduation year (e.g., '2026', '2027') if visible/mentioned, else 'Unknown'.")
    height_cm_or_ft: str = Field(description="Height if visible/mentioned on intro card, else 'Unknown'.")
    video_utr: float = Field(default=0.0, description="Numeric UTR if explicitly shown in video, else 0.0.")
    video_type: Literal["Unedited Match", "Edited Highlight", "Practice/Drill"]
    evaluation_confidence: Literal["High", "Medium", "Low"]
    confidence_reason: str = Field(description="Max 12 words explaining why confidence is High/Medium/Low.")
    play_style: str = Field(description="3-5 words max (e.g., 'Aggressive baseliner, heavy FH').")
    how_they_win_points: str = Field(
        description="1 crisp sentence, max 20 words, in real college tennis coach language."
    )
    strengths: list[str] = Field(description="Exactly 3 bullets. Max 10 words each. Observable weapons/patterns only.")
    areas_to_improve: list[str] = Field(
        description="Max 3 bullets, max 10 words each. If highlight reel hides flaws, write 'Not clearly shown in video'."
    )
    characteristics: PlayerCharacteristics
    key_moments: list[KeyMoment] = Field(description="3 to 5 exact MM:SS moments covering weapons and weaknesses.")
    outreach_text: str = Field(
        description="Casual 2-3 sentence recruiting text/WhatsApp message referencing 1 specific observable shot/pattern and an open roster spot. NEVER use 'film'—say 'your video'."
    )

class WebLookupProfile(BaseModel):
    wtn_singles: str = Field(default="Unknown", description="Public Singles WTN with exact decimals shown, else 'Unknown'.")
    wtn_singles_num: float = Field(default=0.0, description="Numeric Singles WTN if found (1.0-40.0), else 0.0.")
    wtn_doubles: str = Field(default="Unknown", description="Public Doubles WTN with exact decimals shown, else 'Unknown'.")
    wtn_source_note: str = Field(default="", description="Site/date note for WTN, e.g., 'wtn.world.tennis' or 'ITA college page'.")
    utr_rating: float = Field(default=0.0, description="Numeric publicly visible UTR if found, else 0.0.")
    utr_note: str = Field(default="", description="e.g., 'Publicly listed' or 'Exact decimals unverified/paywalled'.")
    itf_ranking_and_results: str = Field(default="Unknown", description="Latest ITF ranking or recent notable results (1 short sentence).")
    country: str = Field(default="Unknown", description="Player's country/nationality if found.")
    grad_year: str = Field(default="Unknown", description="Grad year or birth year/age if found.")
    height: str = Field(default="Unknown", description="Height if found.")
    commitment_status: str = Field(default="No public commitment found", description="College commitment status from ITA/UTR/news.")
    ambiguity_warning: str = Field(default="", description="Brief warning if multiple players share this name; empty if clearly matched.")

class RosterPlayer(BaseModel):
    name: str
    singles_utr: float = 0.0
    doubles_utr: float = 0.0
    singles_wtn: float = 0.0
    doubles_wtn: float = 0.0
    reliable: bool = Field(default=True, description="True if reliable/verified rating for Top 6.")
    grad_year: str = Field(default="", description="Class/grad year if listed (e.g., '2027', 'Sr', 'Jr', 'Fr').")
    archetype: str = Field(default="", description="Optional playing style label if listed.")

class ParsedRoster(BaseModel):
    team_name: str
    players: list[RosterPlayer]

# --- PDF Helper (Cursor-Safe, Minimalist Black & White) ---
def pdf_write_line(pdf: FPDF, h: float, text: str, usable_w: float) -> None:
    pdf.set_x(pdf.l_margin)
    page_before = pdf.page_no()
    y_before = pdf.get_y()
    safe = clean_unicode_for_pdf(wrap_long_tokens(text))
    pdf.multi_cell(usable_w, h, safe if safe.strip() else " ")
    if pdf.page_no() == page_before and pdf.get_y() <= y_before:
        pdf.ln(h)
    pdf.set_x(pdf.l_margin)

def build_board_pdf(rows: list[dict], division_type: str, school_name: str) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=12)
    pdf.add_page()
    usable_w = pdf.w - pdf.l_margin - pdf.r_margin

    pdf.set_font("Helvetica", "B", 15)
    pdf_write_line(pdf, 8, f"{school_name} - Recruiting Scouting Report", usable_w)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(80, 80, 80)
    pdf_write_line(pdf, 5, f"Lens: {division_type}  |  Total Players: {len(rows)}", usable_w)
    pdf.ln(2)
    pdf.set_draw_color(0, 0, 0)
    pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
    pdf.ln(3)

    for i, r in enumerate(rows, start=1):
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Helvetica", "B", 11)
        utr_val = safe_float(r.get("UTR"))
        utr_label = f"{utr_val:.2f}" if utr_val > 0 else "N/A"
        wtn_s = r.get("WTN Singles", "Unknown")
        wtn_d = r.get("WTN Doubles", "Unknown")
        header = (
            f"{i}. {r['Name']}  |  UTR: {utr_label}  |  WTN S/D: {wtn_s}/{wtn_d}  |  "
            f"{r['Country']}  |  Class: {r['Grad Year']}  |  Ht: {r['Height']}"
        )
        pdf_write_line(pdf, 5.5, header, usable_w)

        pdf.set_font("Helvetica", "I", 8.5)
        pdf.set_text_color(60, 60, 60)
        sub = (
            f"Video: {r.get('Video Type', 'N/A')} ({r.get('Confidence', 'N/A')} conf.)  |  "
            f"{r.get('Archetype', 'N/A')} | {r.get('Hand / BH', 'N/A')} | {r.get('Readiness', 'N/A')}"
        )
        pdf_write_line(pdf, 4, sub, usable_w)
        if r.get("WTN / ITF / Commitment"):
            pdf_write_line(pdf, 4, r["WTN / ITF / Commitment"][:320], usable_w)

        pdf.set_text_color(0, 0, 0)
        sections = [
            ("How They Win Points", r.get("How They Win Points", "")),
            ("Strengths", r.get("Strengths", "")),
            ("Areas to Improve", r.get("Areas to Improve", "")),
            (
                "Characteristics",
                f"Ball: {r.get('Ball Shape', '')} | Pos: {r.get('Court Position', '')} | "
                f"IQ: {r.get('Tactical IQ', '')} | Pattern: {r.get('Preferred Pattern', '')} | "
                f"Doubles: {r.get('Doubles Profile', '')} | Physical: {r.get('Physical Profile', '')} | "
                f"Temperament: {r.get('Temperament', '')} | Tags: {r.get('Trait Tags', '')}",
            ),
            ("Watch First", r.get("Key Moments", "")),
            ("Outreach Draft", r.get("Outreach Draft", "")),
        ]
        for title, body in sections:
            if str(body).strip():
                pdf.set_font("Helvetica", "B", 8.5)
                pdf_write_line(pdf, 4.2, f"{title}:", usable_w)
                pdf.set_font("Helvetica", "", 8.5)
                pdf_write_line(pdf, 3.9, body, usable_w)

        pdf.ln(2)
        pdf.set_draw_color(180, 180, 180)
        pdf.line(pdf.l_margin, pdf.get_y(), pdf.w - pdf.r_margin, pdf.get_y())
        pdf.ln(2.5)

    return bytes(pdf.output())

# --- Web Search & Lineup Helpers ---
def web_search(client: genai.Client, model_name: str, prompt: str) -> tuple[str, list[tuple[str, str]], bool]:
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
        return (resp.text or "No web results found."), links, True
    except Exception as e:
        err = str(e)
        if "429" in err or "RESOURCE_EXHAUSTED" in err:
            return "Web search unavailable (API quota limit reached).", [], False
        return f"Web search skipped: {err}", [], False

def parse_roster_text(client: genai.Client, model_name: str, raw_text: str, team_label: str) -> list[dict]:
    resp = client.models.generate_content(
        model=model_name,
        contents=(
            f"Extract the college tennis roster for '{team_label}' from the pasted text below "
            f"(may come from UTR, ITA colleges.wearecollegetennis.com, WTN, or CSV).\n"
            f"Capture name, singles_utr, doubles_utr, singles_wtn, doubles_wtn, reliable (true unless marked UR/projected/unreliable), "
            f"grad_year/class, and archetype if mentioned. Use 0.0 when a rating is not present.\n\n{raw_text}"
        ),
        config=types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=ParsedRoster,
            temperature=0.0,
        ),
    )
    parsed = ParsedRoster.model_validate_json(resp.text)
    rows = [
        {
            "Name": p.name,
            "Singles UTR": float(p.singles_utr or 0.0),
            "Doubles UTR": float(p.doubles_utr or 0.0),
            "Singles WTN": float(p.singles_wtn or 0.0),
            "Doubles WTN": float(p.doubles_wtn or 0.0),
            "Reliable": bool(p.reliable),
            "Grad Year": p.grad_year or "",
            "Archetype": p.archetype or "",
        }
        for p in parsed.players
    ]
    return rows

def sort_roster_rows(rows: list[dict], mode: str) -> list[dict]:
    col = "Singles UTR" if mode == "UTR" else "Singles WTN"
    if mode == "UTR":
        return sorted(rows, key=lambda r: (0 if safe_float(r.get(col)) > 0 else 1, -safe_float(r.get(col))))
    return sorted(rows, key=lambda r: (0 if safe_float(r.get(col)) > 0 else 1, safe_float(r.get(col)) or 999.0))

def calc_top6(rows: list[dict], mode: str) -> tuple[float, float, int]:
    """Returns (sum_top6, avg_top6, count_used). Lower WTN is stronger; higher UTR is stronger."""
    col = "Singles UTR" if mode == "UTR" else "Singles WTN"
    eligible = [safe_float(r.get(col)) for r in rows if r.get("Reliable", True) and safe_float(r.get(col)) > 0]
    if len(eligible) < 6:
        eligible = [safe_float(r.get(col)) for r in rows if safe_float(r.get(col)) > 0]
    eligible.sort(reverse=(mode == "UTR"))
    top = eligible[:6]
    if not top:
        return 0.0, 0.0, 0
    total = round(sum(top), 2)
    return total, round(total / len(top), 2), len(top)

def compare_lineups(
    my_rows: list[dict],
    opp_rows: list[dict],
    mode: str,
    my_label: str,
    opp_label: str,
) -> tuple[pd.DataFrame, dict]:
    col = "Singles UTR" if mode == "UTR" else "Singles WTN"
    mine = sort_roster_rows(my_rows, mode)
    opp = sort_roster_rows(opp_rows, mode)
    slots = max(len(mine), len(opp), 6)

    table_rows = []
    favored = 0
    for i in range(slots):
        a = mine[i] if i < len(mine) else None
        b = opp[i] if i < len(opp) else None
        a_val = safe_float(a.get(col)) if a else 0.0
        b_val = safe_float(b.get(col)) if b else 0.0

        edge_txt = "-"
        if a_val > 0 and b_val > 0:
            edge = (a_val - b_val) if mode == "UTR" else (b_val - a_val)
            edge_txt = f"{edge:+.2f}"
            if i < 6 and edge > 0:
                favored += 1

        table_rows.append({
            "Spot": f"#{i + 1}",
            my_label: a.get("Name", "-") if a else "-",
            f"{my_label} {mode}": round(a_val, 2) if a_val > 0 else None,
            f"{my_label} Style": (a.get("Archetype") or "-") if a else "-",
            "Edge (+ Us)": edge_txt,
            opp_label: b.get("Name", "-") if b else "-",
            f"{opp_label} {mode}": round(b_val, 2) if b_val > 0 else None,
            f"{opp_label} Style": (b.get("Archetype") or "-") if b else "-",
        })

    my_sum, my_avg, my_n = calc_top6(mine, mode)
    opp_sum, opp_avg, opp_n = calc_top6(opp, mode)
    delta = (my_sum - opp_sum) if mode == "UTR" else (opp_sum - my_sum)

    summary = {
        "my_sum": my_sum,
        "my_avg": my_avg,
        "my_n": my_n,
        "opp_sum": opp_sum,
        "opp_avg": opp_avg,
        "opp_n": opp_n,
        "team_edge": round(delta, 2),
        "favored_spots": f"{favored}/6",
    }
    return pd.DataFrame(table_rows), summary

# --- API Setup ---
api_key = os.environ.get("GEMINI_API_KEY")
if not api_key:
    st.error("GEMINI_API_KEY not found. Add it to Colab Secrets or Streamlit Cloud Secrets.")
    st.stop()

client = genai.Client(api_key=api_key)

# --- Session State ---
st.session_state.setdefault("scout_results", [])
st.session_state.setdefault("my_roster", [])
st.session_state.setdefault("opp_roster", [])

# --- Sidebar Settings ---
with st.sidebar:
    st.subheader("Engine Settings")
    model_name = st.text_input(
        "Gemini Model",
        value="gemini-3.5-flash-lite",
        help="Default matches your current setup. Change here if testing another Gemini model.",
    )
    sleep_sec = st.slider(
        "Delay between videos (sec)",
        min_value=0,
        max_value=15,
        value=6,
        help="Keep ~6s on Free Tier to avoid 429 rate limits; lower to 0-1s on Paid Tier.",
    )
    st.divider()
    st.subheader("Roster Fit Context")
    target_level = st.text_input(
        "Target Team Rating Range",
        value="UTR 9.5-11.0 / WTN 17-22",
        help="Passed into video scouting so lineup role suggestions fit your program.",
    )

# --- Main Tabs ---
tab_scout, tab_compare, tab_lineups, tab_library, tab_reels = st.tabs(
    ["Scout & Board", "Compare 2", "Lineup Compare", "Team Library", "Coach's Cut"]
)

# =========================================================
# TAB 1: SCOUT & RECRUITING BOARD
# =========================================================
with tab_scout:
    c_div, c_school, c_intro = st.columns([1, 1, 2])
    with c_div:
        division_type = st.radio("Tour / Evaluation Lens", ["Women's Tennis", "Men's Tennis"], horizontal=True)
    with c_school:
        school_name = st.text_input("School / Program Name", value="FDU Tennis")
    with c_intro:
        coach_intro = st.text_input(
            "Your Intro (used in outreach)",
            value="I'm André, the Graduate Assistant Tennis Coach at FDU",
        )

    raw_urls_input = st.text_area(
        "Paste YouTube URLs (one per line) OR raw forwarded recruiting emails",
        height=130,
        placeholder=(
            "https://www.youtube.com/watch?v=VIDEO_1\n"
            "https://youtu.be/VIDEO_2\n"
            "...or paste full recruiting emails and links will be auto-extracted."
        ),
    )
    detected_urls = extract_youtube_urls(raw_urls_input)
    if raw_urls_input.strip():
        st.caption(f"Detected {len(detected_urls)} unique YouTube link(s).")

    c_notes, c_web = st.columns([3, 1])
    with c_notes:
        focus_notes = st.text_input(
            "Optional coach notes",
            placeholder="e.g., Focus on second serve placement, return depth, or doubles net skills.",
        )
    with c_web:
        run_web_check = st.checkbox(
            "Auto Google Lookup (WTN-first, ITF, UTR)",
            value=True,
            help="Prioritizes public WTN pages (wtn.world.tennis, itftennis.com, ITA college pages). Turn off if hitting Free Tier quota.",
        )

    if st.button("Scout & Build Board", type="primary"):
        if not detected_urls:
            st.warning("No valid YouTube URLs detected.")
        else:
            school_ctx = f" from {school_name.strip()}" if school_name.strip() else ""
            gender_lens = (
                "WOMEN'S TENNIS: Judge serve by placement, spin, percentage, hitting spots, and +1 setup—NOT men's ace standards. "
                "Prioritize return depth, rally tolerance, movement, and court position."
                if division_type == "Women's Tennis"
                else "MEN'S TENNIS: Judge serve power/spots, free points, +1 forehand aggression, return efficiency, and transition game."
            )
            coach_rubric = (
                "Act as a blunt, experienced college tennis coach. Zero fluff, zero AI buzzwords "
                "(ban: 'impressive', 'solid fundamentals', 'great potential', 'commendable', 'standout', 'needs more consistency'). "
                f"Target program level: {target_level}. "
                "ACCURACY RULE: Only report what you actually observe in the video (contact point, depth, recovery, shot choice, patterns). "
                "Classify video_type accurately (Unedited Match, Edited Highlight, or Practice/Drill). "
                "If it is an Edited Highlight reel, set evaluation_confidence to 'Low' or 'Medium' and do NOT guess hidden flaws or temperament — "
                "write 'Not clearly shown in video' instead. "
                "Keep strengths and areas_to_improve strictly under 10 words per bullet. "
                "Use real tennis coach language (e.g., baseliner, counterpuncher, solid off both wings, heavy FH, takes ball early, +1 FH, "
                "return depth, spot serving, 2nd serve sits up, floats short under pressure, finishing at the net). "
                "Extract country, grad_year, height_cm_or_ft, and numeric video_utr if shown on the video intro card. "
                "Include 3 to 5 accurate key_moments with MM:SS timestamps covering both weapons and exposed flaws (if shown)."
            )
            outreach_rules = (
                f"For outreach_text: Write a casual 2-3 sentence WhatsApp/text message directly from the coach. "
                f"Start naturally with: '{coach_intro.strip()}'. "
                "Mention ONE specific observable shot/pattern from the video (no generic praise). "
                "IMPORTANT: Always say 'your video' or 'your recruiting video' — NEVER use the word 'film'. "
                "Mention we're looking to fill an open spot on our team and end with a low-pressure question."
            )

            progress = st.progress(0, text=f"Starting analysis for {len(detected_urls)} video(s)...")
            results = []

            for idx, url in enumerate(detected_urls, start=1):
                progress.progress((idx - 1) / len(detected_urls), text=f"Analyzing video {idx} of {len(detected_urls)}...")
                try:
                    # Pass 1: Video-only evaluation (zero ranking bias)
                    prompt = f"Collegiate tennis coach{school_ctx}. {gender_lens}\n{coach_rubric}\n{outreach_rules}"
                    if focus_notes.strip():
                        prompt += f"\nExtra coach focus: {focus_notes.strip()}"

                    video_resp = client.models.generate_content(
                        model=model_name,
                        contents=[types.Part.from_uri(file_uri=url, mime_type="video/mp4"), prompt],
                        config=types.GenerateContentConfig(
                            response_mime_type="application/json",
                            response_schema=SingleRecruitProfile,
                            temperature=0.2,
                        ),
                    )
                    prof = SingleRecruitProfile.model_validate_json(video_resp.text)
                    ch = prof.characteristics

                    # Pass 2: WTN-first public Google Search lookup
                    web_txt = "Skipped (toggle off)"
                    wtn_s, wtn_d, wtn_s_num = "Unknown", "Unknown", 0.0
                    ambiguity_warn = ""
                    links = []

                    if run_web_check and prof.detected_name.lower() != "unknown":
                        q = (
                            f"Look up the tennis player '{prof.detected_name}' "
                            f"(hints from video: country={prof.country}, grad_year={prof.grad_year}).\n"
                            "Search public sources in this priority order:\n"
                            "1. ITF World Tennis Number (wtn.world.tennis / itftennis.com) for exact Singles & Doubles WTN decimals\n"
                            "2. ITA college tennis pages (colleges.wearecollegetennis.com / wearecollegetennis.com) for WTN/roster info\n"
                            "3. Publicly indexed UTR (mark exact decimals unverified/paywalled if hidden), ITF Junior/Pro ranking & recent results, "
                            "country, birth/grad year, height, and college commitment status.\n"
                            "Include source names/URLs and explicitly warn if multiple players share this name."
                        )
                        web_raw, links, ok = web_search(client, model_name, q)

                        if ok:
                            try:
                                parse_resp = client.models.generate_content(
                                    model=model_name,
                                    contents=f"Extract the structured fields from this web lookup summary:\n\n{web_raw}",
                                    config=types.GenerateContentConfig(
                                        response_mime_type="application/json",
                                        response_schema=WebLookupProfile,
                                        temperature=0.0,
                                    ),
                                )
                                web_data = WebLookupProfile.model_validate_json(parse_resp.text)

                                if (prof.video_utr or 0.0) == 0.0 and web_data.utr_rating > 0:
                                    prof.video_utr = web_data.utr_rating
                                if prof.country.lower() == "unknown" and web_data.country.lower() != "unknown":
                                    prof.country = web_data.country
                                if prof.grad_year.lower() == "unknown" and web_data.grad_year.lower() != "unknown":
                                    prof.grad_year = web_data.grad_year
                                if prof.height_cm_or_ft.lower() == "unknown" and web_data.height.lower() != "unknown":
                                    prof.height_cm_or_ft = web_data.height

                                wtn_s = web_data.wtn_singles or "Unknown"
                                wtn_d = web_data.wtn_doubles or "Unknown"
                                wtn_s_num = float(web_data.wtn_singles_num or 0.0)
                                ambiguity_warn = web_data.ambiguity_warning or ""

                                parts = [f"WTN Singles: {wtn_s}", f"WTN Doubles: {wtn_d}"]
                                if web_data.wtn_source_note:
                                    parts.append(f"WTN Source: {web_data.wtn_source_note}")
                                if web_data.utr_note:
                                    parts.append(f"UTR Note: {web_data.utr_note}")
                                parts.append(f"ITF: {web_data.itf_ranking_and_results}")
                                parts.append(f"Commitment: {web_data.commitment_status}")
                                web_txt = " | ".join(parts)
                            except Exception:
                                web_txt = web_raw
                        else:
                            web_txt = web_raw
                    elif run_web_check:
                        web_txt = "Skipped (player name not detected in video)"

                    moments_list = [
                        {
                            "timestamp": km.timestamp,
                            "seconds": parse_ts_to_seconds(km.timestamp),
                            "category": km.category,
                            "label": km.label,
                            "note": km.note,
                            "link": make_timestamp_link(url, parse_ts_to_seconds(km.timestamp)),
                        }
                        for km in prof.key_moments
                    ]

                    results.append({
                        "Name": prof.detected_name,
                        "UTR": float(prof.video_utr or 0.0),
                        "WTN Singles": wtn_s,
                        "WTN Doubles": wtn_d,
                        "WTN Num": wtn_s_num,
                        "Country": prof.country or "Unknown",
                        "Grad Year": prof.grad_year or "Unknown",
                        "Height": prof.height_cm_or_ft or "Unknown",
                        "Video Type": prof.video_type,
                        "Confidence": prof.evaluation_confidence,
                        "Confidence Reason": prof.confidence_reason,
                        "Archetype": ch.archetype,
                        "Hand / BH": f"{ch.handedness} / {ch.backhand_wing}",
                        "Ball Shape": ch.ball_shape,
                        "Court Position": ch.court_position,
                        "Readiness": ch.readiness,
                        "Tactical IQ": ch.tactical_iq,
                        "Preferred Pattern": ch.preferred_pattern,
                        "Physical Profile": ch.physical_profile,
                        "Doubles Profile": ch.doubles_profile,
                        "Temperament": ch.temperament_visible,
                        "Trait Tags": ", ".join(ch.trait_tags),
                        "Trait List": ch.trait_tags,
                        "Play Style": prof.play_style,
                        "How They Win Points": prof.how_they_win_points,
                        "Strengths": " | ".join(prof.strengths),
                        "Areas to Improve": " | ".join(prof.areas_to_improve),
                        "Key Moments": " | ".join([f"[{m['timestamp']}] {m['category']}: {m['note']}" for m in moments_list]),
                        "WTN / ITF / Commitment": web_txt,
                        "Ambiguity Warning": ambiguity_warn,
                        "Outreach Draft": prof.outreach_text,
                        "Video URL": url,
                        "Sources": links,
                        "Moments List": moments_list,
                    })
                except Exception as e:
                    results.append({
                        "Name": f"Error (Video {idx})",
                        "UTR": 0.0,
                        "WTN Singles": "Unknown",
                        "WTN Doubles": "Unknown",
                        "WTN Num": 0.0,
                        "Country": "Unknown",
                        "Grad Year": "Unknown",
                        "Height": "Unknown",
                        "Video Type": "Unknown",
                        "Confidence": "Low",
                        "Confidence Reason": "Analysis error",
                        "Archetype": "Unknown",
                        "Hand / BH": "Unknown",
                        "Ball Shape": "Unknown",
                        "Court Position": "Unknown",
                        "Readiness": "Unknown",
                        "Tactical IQ": "Unknown",
                        "Preferred Pattern": "",
                        "Physical Profile": "",
                        "Doubles Profile": "",
                        "Temperament": "",
                        "Trait Tags": "",
                        "Trait List": [],
                        "Play Style": "Analysis failed",
                        "How They Win Points": str(e),
                        "Strengths": "",
                        "Areas to Improve": "",
                        "Key Moments": "",
                        "WTN / ITF / Commitment": "",
                        "Ambiguity Warning": "",
                        "Outreach Draft": "",
                        "Video URL": url,
                        "Sources": [],
                        "Moments List": [],
                    })

                if idx < len(detected_urls) and sleep_sec > 0:
                    time.sleep(sleep_sec)

            progress.progress(1.0, text=f"Finished scouting {len(detected_urls)} video(s)!")
            st.session_state["scout_results"] = results

    # --- Display Filterable / Sortable Board ---
    results = st.session_state["scout_results"]
    if results:
        st.divider()
        st.subheader("Recruiting Board (Filter & Sort)")

        f1, f2, f3, f4 = st.columns(4)
        countries = sorted({r["Country"] for r in results})
        grad_years = sorted({r["Grad Year"] for r in results})
        archetypes = sorted({r["Archetype"] for r in results if r["Archetype"] != "Unknown"})
        video_types = sorted({r["Video Type"] for r in results if r["Video Type"] != "Unknown"})
        all_tags = sorted({tag for r in results for tag in r.get("Trait List", [])})

        with f1:
            selected_countries = st.multiselect("Country", countries, default=[])
            selected_arch = st.multiselect("Game Style / Archetype", archetypes, default=[])
        with f2:
            selected_years = st.multiselect("Grad Year", grad_years, default=[])
            selected_vtypes = st.multiselect("Video Type", video_types, default=[])
        with f3:
            min_utr = st.number_input("Minimum UTR", min_value=0.0, max_value=16.5, value=0.0, step=0.25)
            selected_tags = st.multiselect("Trait Tags", all_tags, default=[])
        with f4:
            sort_by = st.selectbox(
                "Sort by",
                ["UTR", "WTN (strongest first)", "Name", "Country", "Grad Year", "Readiness", "Confidence"],
            )
            sort_desc = st.checkbox("Descending", value=True)

        filtered = [
            r for r in results
            if (not selected_countries or r["Country"] in selected_countries)
            and (not selected_years or r["Grad Year"] in selected_years)
            and (not selected_arch or r["Archetype"] in selected_arch)
            and (not selected_vtypes or r["Video Type"] in selected_vtypes)
            and (not selected_tags or any(t in r.get("Trait List", []) for t in selected_tags))
            and (r["UTR"] >= min_utr)
        ]

        if sort_by == "WTN (strongest first)":
            filtered.sort(key=lambda x: (0 if x.get("WTN Num", 0) > 0 else 1, x.get("WTN Num", 999.0)))
        else:
            filtered.sort(key=lambda x: x.get(sort_by, ""), reverse=sort_desc)

        if not filtered:
            st.info("No recruits match those filters.")
        else:
            hidden_cols = {"Sources", "Moments List", "Trait List", "WTN Num"}
            display_cols = [
                "Name", "UTR", "WTN Singles", "WTN Doubles", "Country", "Grad Year",
                "Height", "Video Type", "Confidence", "Archetype", "Hand / BH",
                "Readiness", "Trait Tags", "Play Style", "How They Win Points",
                "Strengths", "Areas to Improve", "WTN / ITF / Commitment", "Video URL",
            ]
            full_df = pd.DataFrame([{k: v for k, v in r.items() if k not in hidden_cols} for r in filtered])
            st.dataframe(full_df[[c for c in display_cols if c in full_df.columns]], use_container_width=True, hide_index=True)

            d1, d2 = st.columns(2)
            with d1:
                try:
                    pdf_bytes = build_board_pdf(filtered, division_type, school_name)
                    st.download_button(
                        label="Download Filtered Report (PDF)",
                        data=pdf_bytes,
                        file_name="tennis_recruiting_board.pdf",
                        mime="application/pdf",
                    )
                except Exception as pdf_err:
                    st.warning(f"PDF export error: {pdf_err}. CSV and cards below still work.")
            with d2:
                csv_bytes = full_df.to_csv(index=False).encode("utf-8")
                st.download_button(
                    label="Download Board (CSV / Excel)",
                    data=csv_bytes,
                    file_name="tennis_recruiting_board.csv",
                    mime="text/csv",
                )

            st.subheader("Individual Recruit Cards")
            for r in filtered:
                utr_txt = f"{r['UTR']:.2f}" if r["UTR"] > 0 else "N/A"
                header = (
                    f"{r['Name']}  —  UTR: {utr_txt}  |  WTN: {r['WTN Singles']}  |  "
                    f"{r['Archetype']}  |  {r['Country']}  |  Class: {r['Grad Year']}"
                )
                with st.expander(header):
                    st.caption(
                        f"Video: **{r['Video Type']}** ({r['Confidence']} confidence — {r['Confidence Reason']})  |  "
                        f"Ht: {r['Height']}  |  {r['Hand / BH']}  |  [Open Video]({r['Video URL']})"
                    )
                    if r.get("Trait List"):
                        st.markdown(" ".join([f"`{t}`" for t in r["Trait List"]]))
                    if r.get("Ambiguity Warning"):
                        st.warning(f"**Name Ambiguity Warning:** {r['Ambiguity Warning']}")
                    if r.get("WTN / ITF / Commitment"):
                        st.info(f"**WTN / ITF / Commitment:** {r['WTN / ITF / Commitment']}")
                    st.success(f"**How They Win Points:** {r['How They Win Points']}")

                    c_left, c_right = st.columns(2)
                    with c_left:
                        st.markdown(f"**Strengths:** {r['Strengths']}")
                        st.markdown(f"**Areas to Improve:** {r['Areas to Improve']}")
                        st.markdown(f"**Preferred Pattern:** {r['Preferred Pattern']}")
                        st.markdown(f"**Physical / Movement:** {r['Physical Profile']}")
                    with c_right:
                        st.markdown(f"**Ball / Court Pos:** {r['Ball Shape']} · {r['Court Position']}")
                        st.markdown(f"**Readiness / IQ:** {r['Readiness']} · {r['Tactical IQ']}")
                        st.markdown(f"**Doubles Profile:** {r['Doubles Profile']}")
                        st.markdown(f"**Temperament:** {r['Temperament']}")

                    if r.get("Moments List"):
                        st.markdown("**Watch First (clickable jumps):**")
                        for m in r["Moments List"]:
                            st.markdown(
                                f"- [{m['timestamp']}]({m['link']}) — **{m['category']}** ({m['label']}): {m['note']}"
                            )

                    if r.get("Outreach Draft"):
                        st.markdown("**Outreach Draft (Text / WhatsApp)**")
                        st.code(r["Outreach Draft"], language=None)

                    if r.get("Sources"):
                        source_links = " · ".join([f"[{title}]({uri})" for title, uri in r["Sources"][:5]])
                        st.caption(f"Verified web sources: {source_links}")

# =========================================================
# TAB 2: SIDE-BY-SIDE COMPARE 2
# =========================================================
with tab_compare:
    st.subheader("Compare 2 Scouted Recruits")
    results = st.session_state["scout_results"]
    if len(results) < 2:
        st.info("Scout at least 2 videos in 'Scout & Board' to compare players side by side.")
    else:
        labels = [f"{r['Name']} (UTR {r['UTR']:.2f} | WTN {r['WTN Singles']})" for r in results]
        col_a, col_b = st.columns(2)
        idx_a = col_a.selectbox("Player A", range(len(labels)), format_func=lambda i: labels[i], key="cmp_a")
        idx_b = col_b.selectbox("Player B", range(len(labels)), index=1, format_func=lambda i: labels[i], key="cmp_b")

        for col, idx in [(col_a, idx_a), (col_b, idx_b)]:
            r = results[idx]
            with col:
                m1, m2 = st.columns(2)
                m1.metric("UTR", f"{r['UTR']:.2f}" if r["UTR"] > 0 else "N/A")
                m2.metric("WTN (S / D)", f"{r['WTN Singles']} / {r['WTN Doubles']}")
                st.caption(f"{r['Video Type']} · {r['Confidence']} conf. · {r['Country']} · Class {r['Grad Year']} · Ht {r['Height']}")
                st.markdown(f"**Archetype:** {r['Archetype']} ({r['Hand / BH']})")
                st.markdown(f"**Ball / Position:** {r['Ball Shape']} · {r['Court Position']}")
                st.markdown(f"**Readiness / IQ:** {r['Readiness']} · {r['Tactical IQ']}")
                st.markdown(f"**Traits:** {r['Trait Tags']}")
                st.success(r["How They Win Points"])
                st.markdown(f"**Strengths:** {r['Strengths']}")
                st.markdown(f"**Areas to Improve:** {r['Areas to Improve']}")
                st.markdown(f"**Doubles:** {r['Doubles Profile']}")
                if r.get("Moments List"):
                    st.markdown("**Key Clips:** " + " · ".join([f"[{m['timestamp']}]({m['link']})" for m in r["Moments List"]]))

# =========================================================
# TAB 3: LINEUP COMPARE (UTR OR WTN) + WHAT-IF SIMULATOR
# =========================================================
with tab_lineups:
    st.subheader("Lineup Comparison & 'What-If' Recruit Simulator")
    st.caption(
        "Paste copy-pasted text straight from your UTR team page, ITA college pages (colleges.wearecollegetennis.com), "
        "or a CSV. Save rosters as JSON so you don't have to re-paste them next session."
    )

    r_mode_col, my_name_col, opp_name_col = st.columns([1, 1, 1])
    with r_mode_col:
        rating_mode = st.radio(
            "Compare Using",
            ["UTR", "WTN"],
            horizontal=True,
            help="UTR: higher is stronger. WTN: lower is stronger.",
        )
    with my_name_col:
        my_label = st.text_input("My Team Label", value="FDU Tennis")
    with opp_name_col:
        opp_label = st.text_input("Opponent Label", value="Opponent")

    in_a, in_b = st.columns(2)
    with in_a:
        my_raw = st.text_area(
            f"Paste {my_label} Roster (UTR / ITA WTN / CSV)",
            height=150,
            key="my_roster_raw",
            placeholder="Example:\nPlayer One, 10.45 UTR, WTN 19.20, Sr, Big Server\nPlayer Two, 10.10 UTR, WTN 20.15, So, Grinder",
        )
        up_my = st.file_uploader(f"Load saved {my_label} JSON", type=["json"], key="up_my_json")
        if up_my and st.button("Apply Loaded My Roster"):
            st.session_state["my_roster"] = json.load(up_my)
            st.success("Loaded My Roster from JSON.")
    with in_b:
        opp_raw = st.text_area(
            f"Paste {opp_label} Roster (UTR / ITA WTN / CSV)",
            height=150,
            key="opp_roster_raw",
            placeholder="Paste opponent roster from UTR or colleges.wearecollegetennis.com",
        )
        up_opp = st.file_uploader(f"Load saved {opp_label} JSON", type=["json"], key="up_opp_json")
        if up_opp and st.button("Apply Loaded Opponent Roster"):
            st.session_state["opp_roster"] = json.load(up_opp)
            st.success("Loaded Opponent Roster from JSON.")

    if st.button("Parse Pasted Rosters", type="primary"):
        with st.spinner("Parsing rosters..."):
            if my_raw.strip():
                st.session_state["my_roster"] = parse_roster_text(client, model_name, my_raw, my_label)
            if opp_raw.strip():
                st.session_state["opp_roster"] = parse_roster_text(client, model_name, opp_raw, opp_label)

    ed_a, ed_b = st.columns(2)
    my_active = st.session_state["my_roster"]
    opp_active = st.session_state["opp_roster"]

    with ed_a:
        if my_active:
            st.markdown(f"**{my_label} Roster (editable)**")
            my_df_ed = st.data_editor(pd.DataFrame(my_active), num_rows="dynamic", use_container_width=True, key="ed_my_df")
            my_active = my_df_ed.to_dict("records")
            st.download_button(
                f"Save {my_label} Roster (.json)",
                data=json.dumps(my_active, indent=2),
                file_name=f"{my_label.lower().replace(' ', '_')}_roster.json",
                mime="application/json",
            )
    with ed_b:
        if opp_active:
            st.markdown(f"**{opp_label} Roster (editable)**")
            opp_df_ed = st.data_editor(pd.DataFrame(opp_active), num_rows="dynamic", use_container_width=True, key="ed_opp_df")
            opp_active = opp_df_ed.to_dict("records")
            st.download_button(
                f"Save {opp_label} Roster (.json)",
                data=json.dumps(opp_active, indent=2),
                file_name=f"{opp_label.lower().replace(' ', '_')}_roster.json",
                mime="application/json",
            )

    if my_active and opp_active:
        st.divider()
        sim_pool = [r for r in st.session_state["scout_results"] if not r["Name"].startswith("Error")]
        sim_my = list(my_active)

        w1, w2, w3 = st.columns([2, 1, 1])
        with w1:
            choices = ["None (current lineup)"] + [r["Name"] for r in sim_pool]
            pick = st.selectbox("Simulate adding a scouted recruit", choices)
        with w2:
            drop_grads = st.checkbox("Drop graduating players first")
        with w3:
            grad_tags = st.text_input("Grad tags (comma-sep)", value="2027, Sr, Senior, GR")

        if drop_grads and grad_tags.strip():
            tags = [t.strip().lower() for t in grad_tags.split(",") if t.strip()]
            sim_my = [
                p for p in sim_my
                if not any(t in str(p.get("Grad Year", "")).lower() for t in tags)
            ]

        if pick != "None (current lineup)":
            chosen = next(r for r in sim_pool if r["Name"] == pick)
            default_val = float(chosen["UTR"]) if rating_mode == "UTR" else float(chosen.get("WTN Num") or 0.0)
            sim_rating = st.number_input(
                f"Recruit's {rating_mode} to simulate",
                min_value=0.0,
                max_value=40.0,
                value=default_val,
                step=0.05,
            )
            if sim_rating > 0:
                before_sum, before_avg, _ = calc_top6(sim_my, rating_mode)
                rec_entry = {
                    "Name": f"{pick} (Recruit)",
                    "Singles UTR": sim_rating if rating_mode == "UTR" else 0.0,
                    "Doubles UTR": 0.0,
                    "Singles WTN": sim_rating if rating_mode == "WTN" else 0.0,
                    "Doubles WTN": 0.0,
                    "Reliable": True,
                    "Grad Year": chosen.get("Grad Year", ""),
                    "Archetype": chosen.get("Archetype", ""),
                }
                updated = sort_roster_rows(sim_my + [rec_entry], rating_mode)
                after_sum, after_avg, _ = calc_top6(updated, rating_mode)
                spot = next(i + 1 for i, p in enumerate(updated) if p["Name"] == rec_entry["Name"])
                gain = (after_sum - before_sum) if rating_mode == "UTR" else (before_sum - after_sum)
                st.success(
                    f"**{pick}** slots in at **#{spot}**  |  "
                    f"Top 6 {rating_mode} Sum: **{before_sum:.2f} → {after_sum:.2f}** "
                    f"(Avg: {before_avg:.2f} → {after_avg:.2f}, Strength Gain: **{gain:+.2f}**)"
                )
                sim_my = updated

        comp_df, stats = compare_lineups(sim_my, opp_active, rating_mode, my_label, opp_label)
        k1, k2, k3, k4 = st.columns(4)
        k1.metric(f"{my_label} Top {stats['my_n']} {rating_mode}", f"{stats['my_sum']:.2f}", f"Avg {stats['my_avg']:.2f}", delta_color="off")
        k2.metric(f"{opp_label} Top {stats['opp_n']} {rating_mode}", f"{stats['opp_sum']:.2f}", f"Avg {stats['opp_avg']:.2f}", delta_color="off")
        k3.metric("Team Edge (+ Favors Us)", f"{stats['team_edge']:+.2f}")
        k4.metric("Stronger Spots (Top 6)", stats["favored_spots"])
        st.dataframe(comp_df, use_container_width=True, hide_index=True)

# =========================================================
# TAB 4: TEAM LIBRARY (35-TEAM WTN-SORTED OPPONENT ROSTERS)
# =========================================================
with tab_library:
    render_team_library_tab(client, model_name)

# =========================================================
# TAB 5: COACH'S CUT (BROWSER REEL VIEWER + STORYBOARD)
# =========================================================
with tab_reels:
    st.subheader("Coach's Cut — Instant Moment Player & Reel Storyboard")
    st.caption(
        "Runs right inside the browser (zero server crashes on Streamlit Cloud). "
        "Pick any weapon or weakness clip below to jump straight to that exact second."
    )
    reel_pool = [r for r in st.session_state["scout_results"] if r.get("Moments List")]
    if not reel_pool:
        st.info("Scout at least 1 video to generate clickable Coach's Cut clips.")
    else:
        for idx, r in enumerate(reel_pool):
            moments = r["Moments List"]
            st.markdown(f"### {r['Name']} — {r['Archetype']} ({r['Video Type']})")
            st.caption(f"UTR: {r['UTR']:.2f} | WTN: {r['WTN Singles']} | {r['Country']} | Class: {r['Grad Year']}")

            labels = [f"{m['timestamp']} — {m['category']}: {m['label']}" for m in moments]
            selected_idx = st.radio(
                "Jump to moment:",
                range(len(labels)),
                format_func=lambda i, lbls=labels: lbls[i],
                horizontal=True,
                key=f"reel_pick_{idx}",
            )
            chosen_m = moments[selected_idx]

            v_col, s_col = st.columns([3, 2])
            with v_col:
                st.video(r["Video URL"], start_time=chosen_m["seconds"])
            with s_col:
                st.markdown(f"**Overlay Caption:** `{chosen_m['category']} | {chosen_m['label']}`")
                st.write(f"**Coaching Note:** {chosen_m['note']}")
                st.link_button("Open Exact Clip on YouTube", chosen_m["link"])
                storyboard = "\n".join(
                    [f"{m['timestamp']}  [{m['category']}] {m['label']} — {m['note']}" for m in moments]
                )
                st.markdown("**Copyable Staff/Reel Storyboard**")
                st.code(f"{r['Name']} | UTR {r['UTR']:.2f} | WTN {r['WTN Singles']}\n{storyboard}", language=None)
            st.divider()
