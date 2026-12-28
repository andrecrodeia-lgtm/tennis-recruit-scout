import os
import time
import streamlit as st
import pandas as pd
from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from fpdf import FPDF

st.set_page_config(page_title="AI Tennis Recruit Scout", page_icon="🎾", layout="wide")
st.title("AI Tennis Recruit Scout")
st.write("Scout 1 recruit, or paste 10+ YouTube recruiting videos to build a filterable, sortable recruiting board with blunt, accurate video scouting, optional WTN/ITF/UTR lookup, PDF & CSV export.")

# --- Structured Output Schemas ---
class KeyMoment(BaseModel):
    timestamp: str = Field(description="Timestamp in MM:SS format (e.g., 00:42).")
    note: str = Field(description="Max 8 words describing what happens.")

class SingleRecruitProfile(BaseModel):
    detected_name: str = Field(description="Player name if visible/mentioned in the video, else 'Unknown'.")
    country: str = Field(description="Country if visible/mentioned, else 'Unknown'.")
    grad_year: str = Field(description="Graduation year (e.g., '2026', '2027') if visible/mentioned, else 'Unknown'.")
    height_cm_or_ft: str = Field(description="Height if visible/mentioned on intro card (e.g., '5\'9\"' or '175 cm'), else 'Unknown'.")
    video_utr: float = Field(default=0.0, description="Numeric UTR if explicitly shown on the video intro card (e.g., 9.5), else 0.0.")
    play_style: str = Field(description="3-5 words max (e.g., 'Aggressive baseliner, heavy FH').")
    how_they_win_points: str = Field(description="1 crisp sentence, max 20 words, in real college tennis coach language explaining the primary way this player wins points.")
    strengths: list[str] = Field(description="Exactly 3 bullets. Max 10 words each. Observable weapons or patterns only.")
    areas_to_improve: list[str] = Field(description="Max 3 bullets, max 10 words each. ONLY what is visibly exposed; if highlight reel hides flaws, write 'Not clearly shown in video'.")
    key_moments: list[KeyMoment] = Field(description="3 best MM:SS timestamps to watch.")
    outreach_text: str = Field(description="Short, casual, human-sounding 2-3 sentence recruiting text/WhatsApp message referencing 1 specific shot/pattern from the video, mentioning we have an open roster spot. NEVER use the word 'film'—say 'your video'.")

class WebLookupProfile(BaseModel):
    utr_rating: float = Field(default=0.0, description="Numeric UTR if found, else 0.0.")
    wtn: str = Field(default="Unknown", description="ITF World Tennis Number (WTN) if found.")
    itf_ranking_and_results: str = Field(default="Unknown", description="Latest ITF ranking or recent notable results (1 short sentence).")
    country: str = Field(default="Unknown", description="Player's country/nationality if found.")
    grad_year: str = Field(default="Unknown", description="Grad year or birth year/age if found.")
    height: str = Field(default="Unknown", description="Height if found.")
    commitment_status: str = Field(default="No public commitment found", description="College commitment status from TennisRecruiting/UTR/news.")

# --- PDF Helper ---
def safe_text(text: str) -> str:
    return str(text).encode("latin-1", "replace").decode("latin-1")

def build_board_pdf(rows: list[dict], division_type: str, school_name: str) -> bytes:
    pdf = FPDF()
    pdf.set_auto_page_break(auto=True, margin=12)
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 15)
    pdf.cell(0, 8, safe_text(f"{school_name} - Recruiting Scouting Report"), ln=True)
    pdf.set_font("Helvetica", "", 9)
    pdf.set_text_color(80, 80, 80)
    pdf.cell(0, 5, safe_text(f"Lens: {division_type}  |  Total Players in Report: {len(rows)}"), ln=True)
    pdf.ln(2)
    pdf.set_draw_color(0, 0, 0)
    pdf.line(10, pdf.get_y(), 200, pdf.get_y())
    pdf.ln(3)

    for i, r in enumerate(rows, start=1):
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Helvetica", "B", 11)
        utr_label = f"{r['UTR']:.2f}" if r["UTR"] > 0 else "N/A"
        pdf.cell(0, 6, safe_text(f"{i}. {r['Name']}  |  UTR: {utr_label}  |  {r['Country']}  |  Class: {r['Grad Year']}  |  Ht: {r['Height']}"), ln=True)
        pdf.set_font("Helvetica", "I", 8.5)
        pdf.set_text_color(60, 60, 60)
        pdf.multi_cell(0, 4, safe_text(f"Style: {r['Play Style']}  |  {r['WTN / ITF / Commitment'][:280]}"))
        pdf.set_text_color(0, 0, 0)
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(0, 4.5, "How They Win Points:", ln=True)
        pdf.set_font("Helvetica", "", 9)
        pdf.multi_cell(0, 4, safe_text(r["How They Win Points"]))
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(0, 4.5, "Strengths:", ln=True)
        pdf.set_font("Helvetica", "", 9)
        pdf.multi_cell(0, 4, safe_text(r["Strengths"]))
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(0, 4.5, "Areas to Improve:", ln=True)
        pdf.set_font("Helvetica", "", 9)
        pdf.multi_cell(0, 4, safe_text(r["Areas to Improve"]))
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(0, 4.5, "Watch First:", ln=True)
        pdf.set_font("Helvetica", "", 9)
        pdf.multi_cell(0, 4, safe_text(r["Key Moments"]))
        pdf.set_font("Helvetica", "B", 9)
        pdf.cell(0, 4.5, "Outreach Draft:", ln=True)
        pdf.set_font("Helvetica", "", 8.5)
        pdf.multi_cell(0, 4, safe_text(r["Outreach Draft"]))
        pdf.ln(2)
        pdf.set_draw_color(180, 180, 180)
        pdf.line(10, pdf.get_y(), 200, pdf.get_y())
        pdf.ln(2)

    return bytes(pdf.output())

# --- Web Search Helper ---
def web_search(client: genai.Client, prompt: str) -> tuple[str, list[tuple[str, str]]]:
    try:
        resp = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=prompt,
            config=types.GenerateContentConfig(
                tools=[types.Tool(google_search=types.GoogleSearch())]
            ),
        )
        links = []
        if resp.candidates and resp.candidates[0].grounding_metadata:
            chunks = getattr(resp.candidates[0].grounding_metadata, "grounding_chunks", None) or []
            for c in chunks:
                if getattr(c, "web", None) and c.web.uri:
                    links.append((c.web.title or c.web.uri, c.web.uri))
        return resp.text or "No web results found.", links
    except Exception as e:
        if "429" in str(e) or "RESOURCE_EXHAUSTED" in str(e):
            return "Web search unavailable (Free Tier quota limit reached).", []
        return f"Web search skipped: {e}", []

# --- API Setup ---
api_key = os.environ.get("GEMINI_API_KEY")
if not api_key:
    st.error("GEMINI_API_KEY not found. Add it to Colab Secrets or Streamlit Cloud Secrets.")
    st.stop()

client = genai.Client(api_key=api_key)

# --- Session State so sorting/filtering doesn't re-run AI ---
if "scout_results" not in st.session_state:
    st.session_state["scout_results"] = []

# --- UI ---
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

urls_text = st.text_area(
    "Paste 1, 2, or 10+ YouTube Recruiting Video URLs (one per line)",
    height=130,
    placeholder="https://www.youtube.com/watch?v=VIDEO_1\nhttps://www.youtube.com/watch?v=VIDEO_2\nhttps://www.youtube.com/watch?v=VIDEO_3",
)

c_notes, c_web = st.columns([3, 1])
with c_notes:
    focus_notes = st.text_input(
        "Optional coach notes",
        placeholder="e.g., Focus on second serve placement, return depth, or doubles net skills.",
    )
with c_web:
    run_web_check = st.checkbox(
        "Auto Google Lookup (UTR, WTN, ITF, Country)",
        value=True,
        help="Searches Google if info is missing from the video. Turn off when running 10+ videos on Free Tier.",
    )

if st.button("Scout & Build Board", type="primary"):
    urls = [u.strip() for u in urls_text.splitlines() if u.strip()]
    if not urls:
        st.warning("Please paste at least one YouTube URL.")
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
            "ACCURACY RULE: Only report what you actually observe in the video (contact point, depth, recovery, shot choice, patterns). "
            "Highlight reels only show winners—if flaws aren't clearly exposed, put 'Not clearly shown in video' in areas_to_improve instead of guessing. "
            "Keep strengths and areas_to_improve strictly under 10 words per bullet. "
            "Use real tennis coach language (e.g., baseliner, counterpuncher, solid off both wings, heavy FH, takes ball early, +1 FH, "
            "return depth, spot serving, 2nd serve sits up, floats short under pressure, finishing at the net). "
            "Extract country, grad_year, height_cm_or_ft, and numeric video_utr if shown on the video intro card."
        )
        outreach_rules = (
            f"For outreach_text: Write a casual 2-3 sentence WhatsApp/text message directly from the coach. "
            f"Start naturally with: '{coach_intro.strip()}'. "
            "Mention ONE specific observable shot/pattern from the video (no generic praise). "
            "IMPORTANT: Always say 'your video' or 'your recruiting video' — NEVER use the word 'film'. "
            "Mention we're looking to fill an open spot on our team and end with a low-pressure question."
        )

        progress = st.progress(0, text=f"Starting analysis for {len(urls)} video(s)...")
        results = []

        for idx, url in enumerate(urls, start=1):
            progress.progress((idx - 1) / len(urls), text=f"Analyzing video {idx} of {len(urls)}...")
            try:
                prompt = f"Collegiate tennis coach{school_ctx}. {gender_lens}\n{coach_rubric}\n{outreach_rules}"
                if focus_notes.strip():
                    prompt += f"\nExtra coach focus: {focus_notes.strip()}"

                video_resp = client.models.generate_content(
                    model="gemini-3.5-flash-lite",
                    contents=[types.Part.from_uri(file_uri=url, mime_type="video/mp4"), prompt],
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=SingleRecruitProfile,
                    ),
                )
                prof = SingleRecruitProfile.model_validate_json(video_resp.text)

                web_txt = "Skipped (toggle off)"
                links = []
                if run_web_check and prof.detected_name.lower() != "unknown":
                    q = (
                        f"Search Google for tennis player '{prof.detected_name}' "
                        f"(hints from video: country={prof.country}, grad_year={prof.grad_year}). "
                        "Find: (1) current UTR, (2) ITF World Tennis Number (WTN), "
                        "(3) latest ITF Junior/Pro ranking or recent match results, "
                        "(4) country/nationality, (5) birth year or graduation year, "
                        "(6) height if listed, and (7) college commitment status on TennisRecruiting/UTR/news."
                    )
                    web_raw, links = web_search(client, q)

                    if "unavailable" not in web_raw.lower() and "skipped" not in web_raw.lower():
                        try:
                            parse_resp = client.models.generate_content(
                                model="gemini-3.5-flash-lite",
                                contents=f"Extract these fields from the search summary:\n\n{web_raw}",
                                config=types.GenerateContentConfig(
                                    response_mime_type="application/json",
                                    response_schema=WebLookupProfile,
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

                            web_txt = (
                                f"WTN: {web_data.wtn} | ITF: {web_data.itf_ranking_and_results} | "
                                f"Commitment: {web_data.commitment_status}"
                            )
                        except Exception:
                            web_txt = web_raw
                    else:
                        web_txt = web_raw

                results.append({
                    "Name": prof.detected_name,
                    "UTR": float(prof.video_utr or 0.0),
                    "Country": prof.country or "Unknown",
                    "Grad Year": prof.grad_year or "Unknown",
                    "Height": prof.height_cm_or_ft or "Unknown",
                    "Play Style": prof.play_style,
                    "How They Win Points": prof.how_they_win_points,
                    "Strengths": " | ".join(prof.strengths),
                    "Areas to Improve": " | ".join(prof.areas_to_improve),
                    "Key Moments": " | ".join([f"[{km.timestamp}] {km.note}" for km in prof.key_moments]),
                    "WTN / ITF / Commitment": web_txt,
                    "Outreach Draft": prof.outreach_text,
                    "Video URL": url,
                    "Sources": links,
                })
            except Exception as e:
                results.append({
                    "Name": f"Error (Video {idx})",
                    "UTR": 0.0,
                    "Country": "Unknown",
                    "Grad Year": "Unknown",
                    "Height": "Unknown",
                    "Play Style": "Analysis failed",
                    "How They Win Points": str(e),
                    "Strengths": "",
                    "Areas to Improve": "",
                    "Key Moments": "",
                    "WTN / ITF / Commitment": "",
                    "Outreach Draft": "",
                    "Video URL": url,
                    "Sources": [],
                })

            if idx < len(urls):
                time.sleep(6)

        progress.progress(1.0, text=f"Finished scouting {len(urls)} video(s)!")
        st.session_state["scout_results"] = results

# --- Display Filterable / Sortable Recruiting Board ---
results = st.session_state["scout_results"]
if results:
    st.divider()
    st.subheader("Recruiting Board (Filter & Sort)")

    f1, f2, f3, f4 = st.columns(4)
    countries = sorted(list({r["Country"] for r in results}))
    grad_years = sorted(list({r["Grad Year"] for r in results}))

    with f1:
        selected_countries = st.multiselect("Filter by Country", countries, default=[])
    with f2:
        selected_years = st.multiselect("Filter by Grad Year", grad_years, default=[])
    with f3:
        min_utr = st.number_input("Minimum UTR (from video/web)", min_value=0.0, max_value=16.5, value=0.0, step=0.25)
    with f4:
        sort_by = st.selectbox("Sort by", ["UTR", "Name", "Country", "Grad Year", "Height"])
        sort_desc = st.checkbox("Descending (highest first)", value=True)

    filtered = [
        r for r in results
        if (not selected_countries or r["Country"] in selected_countries)
        and (not selected_years or r["Grad Year"] in selected_years)
        and (r["UTR"] >= min_utr)
    ]

    filtered.sort(key=lambda x: x[sort_by], reverse=sort_desc)

    if not filtered:
        st.info("No recruits match those filters.")
    else:
        df = pd.DataFrame([
            {k: v for k, v in r.items() if k not in ["Sources"]}
            for r in filtered
        ])
        st.dataframe(df, use_container_width=True, hide_index=True)

        d1, d2 = st.columns(2)
        with d1:
            pdf_bytes = build_board_pdf(filtered, division_type, school_name)
            st.download_button(
                label="Download Filtered Report (PDF)",
                data=pdf_bytes,
                file_name="tennis_recruiting_board.pdf",
                mime="application/pdf",
            )
        with d2:
            csv_bytes = df.to_csv(index=False).encode("utf-8")
            st.download_button(
                label="Download Board (CSV / Excel)",
                data=csv_bytes,
                file_name="tennis_recruiting_board.csv",
                mime="text/csv",
            )

        st.subheader("Individual Recruit Cards")
        for r in filtered:
            utr_txt = f"{r['UTR']:.2f}" if r["UTR"] > 0 else "N/A"
            with st.expander(f"{r['Name']}  —  UTR: {utr_txt}  |  {r['Country']}  |  Class: {r['Grad Year']}  |  Ht: {r['Height']}"):
                st.caption(f"Style: {r['Play Style']}  |  [Watch Video]({r['Video URL']})")
                st.info(f"**WTN / ITF / Commitment:** {r['WTN / ITF / Commitment']}")
                st.success(f"**How They Win Points:** {r['How They Win Points']}")
                st.markdown(f"**Strengths:** {r['Strengths']}")
                st.markdown(f"**Areas to Improve:** {r['Areas to Improve']}")
                st.markdown(f"**Watch First:** {r['Key Moments']}")
                st.markdown("**Outreach Draft (Text / WhatsApp)**")
                st.code(r["Outreach Draft"], language=None)
                if r["Sources"]:
                    with st.expander("Web Sources"):
                        for title, uri in r["Sources"][:4]:
                            st.markdown(f"- [{title}]({uri})")
