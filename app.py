import io
import json
import logging
import base64
from pathlib import Path

import pandas as pd
import streamlit as st

from scraper.fixtures import extract_scorecard_links
from scraper.scorecard import fetch_scorecard_players
from scraper.team_roster import fetch_team_roster_player_names, is_team_roster_url
from core.normalize import build_player_matcher
from core.appearances import build_appearance_report
from core.eligibility import apply_eligibility
from core.summaries import summarize_eligibility
from storage.db import get_run_report, list_recent_runs, save_season_run
from storage.compare import compare_eligibility_snapshots

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")

# Branding (can be replaced with a local file path later, e.g. "assets/phoenixxi-logo.png")
BRAND_NAME = "Phoenix XI"
BRAND_TAGLINE = "Data-powered availability & eligibility"
BRAND_LOGO_PATH = Path("assets/70C1D6F1-6A3E-46BA-92AD-4142B5080F8D-e0650eb1-9524-4180-9e76-aa803c29d3d0.png")
BRAND_LOGO_FALLBACK_URL = "https://media.cricclubs.com/documentsRep/teamLogos/f73b5403-168e-49e2-849b-043c65646e71.jpg"


def _brand_logo_src() -> str:
    if BRAND_LOGO_PATH.is_file():
        raw = BRAND_LOGO_PATH.read_bytes()
        b64 = base64.b64encode(raw).decode("ascii")
        return f"data:image/png;base64,{b64}"
    return BRAND_LOGO_FALLBACK_URL

st.set_page_config(
    page_title="CricClubs roster & eligibility",
    page_icon=str(BRAND_LOGO_PATH) if BRAND_LOGO_PATH.is_file() else BRAND_LOGO_FALLBACK_URL,
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown(
    """
    <style>
        :root{
            --cc-bg1:#0b1220;
            --cc-bg2:#0f172a;
            --cc-panel: rgba(255,255,255,0.06);
            --cc-border: rgba(148, 163, 184, 0.35);
            --cc-text:#e5e7eb;
            --cc-muted:#94a3b8;
            --cc-accent:#4f46e5;
            --cc-accent2:#22c55e;
        }

        body{
            background: radial-gradient(1200px 800px at 10% -10%, rgba(79,70,229,0.25), transparent 55%),
                        radial-gradient(900px 650px at 90% 10%, rgba(34,197,94,0.18), transparent 50%),
                        linear-gradient(180deg, var(--cc-bg1), var(--cc-bg2));
        }

        .cc-hero {
            padding: 0.25rem 0 1.25rem 0;
            border-bottom: 1px solid rgba(148, 163, 184, 0.35);
            margin-bottom: 1.25rem;
        }
        .cc-brand-wrap{
            display:flex;
            align-items:center;
            gap: 0.9rem;
            margin-bottom: 0.5rem;
        }
        .cc-brand-logo{
            width: 58px;
            height: 58px;
            border-radius: 14px;
            border: 1px solid rgba(148,163,184,0.35);
            object-fit: cover;
            box-shadow: 0 10px 25px rgba(0,0,0,0.28);
            animation: ccFadeUp .6s ease both;
        }
        .cc-brand-name{
            font-size: 1.04rem;
            font-weight: 700;
            letter-spacing: .02em;
            color: #cbd5e1;
            margin: 0;
        }
        .cc-brand-tag{
            margin: 0;
            font-size: .85rem;
            color: #94a3b8;
        }
        .cc-hero h1 {
            font-size: clamp(1.65rem, 2.5vw, 2.1rem);
            font-weight: 700;
            letter-spacing: -0.03em;
            margin: 0 0 0.35rem 0;
            line-height: 1.15;
        }
        .cc-hero p {
            margin: 0;
            font-size: 1.05rem;
            color: var(--text-color, #64748b);
            max-width: 52rem;
        }
        div[data-testid="stSidebar"] .block-container { padding-top: 1.5rem; }
        div[data-testid="stSidebar"] hr { margin: 1rem 0; }

        @keyframes ccFadeUp{
            from { opacity: 0; transform: translateY(10px); }
            to { opacity: 1; transform: translateY(0); }
        }

        @keyframes ccGlow{
            0% { box-shadow: 0 0 0 rgba(79,70,229,0.0); }
            50% { box-shadow: 0 0 38px rgba(79,70,229,0.25); }
            100% { box-shadow: 0 0 0 rgba(79,70,229,0.0); }
        }

        .cc-glow{
            border: 1px solid var(--cc-border);
            border-radius: 14px;
            background: rgba(148,163,184,0.06);
            padding: 0.85rem 1rem;
            animation: ccGlow 3.2s ease-in-out infinite;
        }

        @keyframes ccShimmer{
            0% { background-position: 100% 0; }
            100% { background-position: 0 0; }
        }

        .cc-skeleton{
            border: 1px solid rgba(148, 163, 184, 0.25);
            border-radius: 14px;
            background: rgba(148,163,184,0.06);
            padding: 14px 16px;
            margin-top: 14px;
        }
        .cc-skeleton .cc-line{
            height: 14px;
            border-radius: 10px;
            margin: 10px 0;
            background: linear-gradient(90deg, rgba(148,163,184,0.12), rgba(79,70,229,0.22), rgba(148,163,184,0.12));
            background-size: 200% 100%;
            animation: ccShimmer 1.35s ease-in-out infinite;
        }
        .cc-skeleton .cc-line.sm{ width: 35%; }
        .cc-skeleton .cc-line.md{ width: 65%; }
        .cc-skeleton .cc-line.lg{ width: 100%; }
        .cc-skeleton .cc-progress{
            height: 10px;
            border-radius: 999px;
            background: rgba(148,163,184,0.12);
            overflow: hidden;
            margin-top: 12px;
        }
        .cc-skeleton .cc-progress > i{
            display: block;
            height: 100%;
            width: 45%;
            border-radius: 999px;
            background: linear-gradient(90deg, rgba(79,70,229,0.75), rgba(34,197,94,0.55));
            background-size: 200% 100%;
            animation: ccShimmer 1.35s ease-in-out infinite;
        }

        /* Subtle entrance animations for core widgets */
        div[data-testid="stMetric"]{ animation: ccFadeUp 0.65s ease both; }
        div[data-testid="stDataFrame"]{ animation: ccFadeUp 0.75s ease both; }
        div[data-testid="stTable"]{ animation: ccFadeUp 0.75s ease both; }

        /* Modern button feel */
        .stButton > button{
            border-radius: 12px;
            border: 1px solid rgba(148, 163, 184, 0.35);
            background: linear-gradient(135deg, rgba(79,70,229,0.92), rgba(34,197,94,0.75));
            color: white;
            box-shadow: 0 10px 30px rgba(0,0,0,0.22);
            transition: transform 160ms ease, box-shadow 160ms ease, filter 160ms ease;
        }
        .stButton > button:hover{
            transform: translateY(-1px);
            box-shadow: 0 14px 38px rgba(0,0,0,0.28);
            filter: brightness(1.05);
        }
    </style>
    """,
    unsafe_allow_html=True,
)

st.markdown(
    f'<div class="cc-hero cc-glow">'
    f'<div class="cc-brand-wrap">'
    f'<img src="{_brand_logo_src()}" alt="{BRAND_NAME} logo" class="cc-brand-logo" />'
    f'<div><p class="cc-brand-name">{BRAND_NAME}</p><p class="cc-brand-tag">{BRAND_TAGLINE}</p></div>'
    f'</div>'
    "<h1>CricClubs roster tracker</h1>"
    "<p>Count scorecard appearances for <strong>any team name</strong> on CricClubs, "
    "apply a games-played rule, and keep a local history of runs.</p></div>",
    unsafe_allow_html=True,
)

aliases_path = Path("data/player_aliases.json")
aliases_data = {}
if aliases_path.exists():
    try:
        aliases_data = json.loads(aliases_path.read_text(encoding="utf-8"))
    except Exception:
        aliases_data = {}

with st.sidebar:
    runs = list_recent_runs(limit=20)

    st.markdown("### Run configuration")
    fixtures_url = st.text_input(
        "Fixtures page URL",
        placeholder="https://cricclubs.com/…/fixtures.do?…",
        help="League or club fixtures list that links to full scorecards.",
    )
    team_name = st.text_input(
        "Team name (as on scorecard)",
        value="",
        placeholder="e.g. Phoenix XI",
        help="Must match the innings heading on the HTML scorecard.",
    )
    min_games = st.number_input("Minimum matches for eligibility", min_value=1, max_value=50, value=3)
    season_label = st.text_input(
        "Season label",
        placeholder="Spring 2026",
        help="Shown in history; defaults to part of the fixtures URL if empty.",
    )

    st.markdown("---")
    st.markdown("### Browser")
    wait_seconds = st.slider("Post-load wait (seconds)", 2, 15, 6)
    headless = st.toggle("Headless browser", value=True)
    max_retries = st.slider("Page load retries", 1, 6, 3)
    use_cache = st.toggle("Reuse cached scorecards (by match id)", value=True)

    st.markdown("---")
    st.markdown("### History")
    save_history = st.toggle("Save this run to SQLite", value=True)

    with st.expander("Recent runs"):
        if not runs:
            st.caption("No saved runs yet.")
        else:
            rdf = pd.DataFrame(runs)[["id", "season_label", "team_name", "match_count", "created_at"]]
            rdf["created_at"] = pd.to_datetime(rdf["created_at"], unit="s").dt.strftime("%Y-%m-%d %H:%M")
            st.dataframe(rdf, use_container_width=True, hide_index=True)

    with st.expander("Compare two saved runs"):
        if len(runs) < 2:
            st.caption("Save at least two reports to compare.")
        else:
            opts = {f"#{r['id']} — {r['season_label']} ({r['team_name']})": r["id"] for r in runs}
            keys = list(opts.keys())
            a_label = st.selectbox("Baseline run", keys, index=min(1, len(keys) - 1))
            b_label = st.selectbox("Compare run", keys, index=0)
            if st.button("Show diff", key="cmp_diff"):
                ra = get_run_report(opts[a_label])
                rb = get_run_report(opts[b_label])
                if ra and rb:
                    cmp_df = compare_eligibility_snapshots(
                        ra["report"],
                        f"#{opts[a_label]}",
                        rb["report"],
                        f"#{opts[b_label]}",
                    )
                    st.dataframe(cmp_df, use_container_width=True, hide_index=True)
                else:
                    st.error("Could not load one or both runs.")

with st.container(border=True):
    st.markdown("##### Roster source")
    roster_mode = st.radio(
        "How should we load player names?",
        [
            "Type or paste list",
            "Read local file",
            "Upload a .txt file",
            "CricClubs team roster URL",
        ],
        horizontal=False,
        label_visibility="collapsed",
    )

    player_list_text = ""
    team_roster_url = ""
    default_path = "data/players"
    if roster_mode == "Type or paste list":
        player_list_text = st.text_area(
            "One player per line",
            placeholder="First Last\n…",
            height=200,
            label_visibility="collapsed",
        )
    elif roster_mode == "Read local file":
        roster_path = st.text_input("Path to roster file", value=default_path)
        p = Path(roster_path.strip())
        if p.is_file():
            player_list_text = p.read_text(encoding="utf-8")
            st.caption(
                f"Loaded {len([x for x in player_list_text.splitlines() if x.strip()])} names from `{p}`"
            )
        else:
            st.warning(f"File not found: `{p}`")
    elif roster_mode == "Upload a .txt file":
        up = st.file_uploader("Roster .txt", type=["txt"])
        if up is not None:
            player_list_text = up.read().decode("utf-8", errors="replace")
    else:
        team_roster_url = st.text_input(
            "Team roster page URL",
            placeholder="https://cricclubs.com/…/viewTeam.do?teamId=…&clubId=…",
            help="Opens in the browser (same as fixtures). Player names are taken from squad links to viewPlayer.do.",
        )
        if team_roster_url.strip() and not is_team_roster_url(team_roster_url.strip()):
            st.warning("Use a **viewTeam.do** roster URL (not fixtures or scorecard).")
        st.caption(
            "Example: `…/viewTeam.do?teamId=1145&league=41&clubId=10762` — increase **Post-load wait** if the list is empty."
        )
        if st.button("Preview roster (fetch names only)", key="preview_team_roster"):
            if not team_roster_url.strip():
                st.error("Paste a team roster URL first.")
            elif not is_team_roster_url(team_roster_url.strip()):
                st.error("URL must be a viewTeam.do page.")
            else:
                with st.spinner("Loading team page…"):
                    preview_names = fetch_team_roster_player_names(
                        team_roster_url.strip(),
                        headless=headless,
                        wait_seconds=wait_seconds,
                        max_retries=max_retries,
                    )
                st.session_state["team_roster_preview"] = preview_names
        if roster_mode == "CricClubs team roster URL" and "team_roster_preview" in st.session_state:
            prev = st.session_state["team_roster_preview"]
            if prev:
                st.dataframe(
                    pd.DataFrame({"#": range(1, len(prev) + 1), "Player": prev}),
                    use_container_width=True,
                    hide_index=True,
                    height=min(420, 56 + len(prev) * 35),
                )
            else:
                st.info(
                    "No names extracted. Try **Post-load wait 10–15s**, turn off **Headless** once, then preview again. "
                    "If it still fails, paste roster names manually and continue."
                )
            st.caption(f"**{len(prev)}** players in preview.")

run = st.button("Run report", type="primary", use_container_width=True)

if run:
    if not fixtures_url.strip():
        st.error("Add a fixtures page URL.")
        st.stop()
    if not team_name.strip():
        st.error("Enter the team name exactly as it appears on the scorecard innings header.")
        st.stop()

    if roster_mode == "CricClubs team roster URL":
        if not team_roster_url.strip():
            st.error("Enter a CricClubs team roster URL (viewTeam.do), or choose another roster source.")
            st.stop()
        if not is_team_roster_url(team_roster_url.strip()):
            st.error("The roster URL must be a **viewTeam.do** page with teamId and clubId.")
            st.stop()
        with st.spinner("Fetching player names from team roster page…"):
            player_list = fetch_team_roster_player_names(
                team_roster_url.strip(),
                headless=headless,
                wait_seconds=wait_seconds,
                max_retries=max_retries,
            )
        if not player_list:
            st.error(
                "No players found on that page. Try **Post-load wait 10–15s**, run **non-headless** once, "
                "or paste names manually as a fallback."
            )
            st.stop()
        st.success(f"Loaded **{len(player_list)}** players from the team page.")
    else:
        player_list = [p.strip() for p in player_list_text.splitlines() if p.strip()]
        if not player_list:
            st.error("Add at least one player (paste, file, or upload).")
            st.stop()

    matcher = build_player_matcher(player_list, aliases_data)

    progress = st.progress(0)
    status = st.empty()
    scrape_skeleton = st.empty()
    scrape_skeleton.markdown(
        """
        <div class="cc-skeleton" aria-hidden="true">
            <div class="cc-line sm"></div>
            <div class="cc-line md"></div>
            <div class="cc-line lg"></div>
            <div class="cc-line sm"></div>
            <div class="cc-line md"></div>
            <div class="cc-progress"><i></i></div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    try:
        status.info("Collecting scorecard links…")
        scorecard_links = extract_scorecard_links(
            fixtures_url,
            headless=headless,
            wait_seconds=wait_seconds,
            max_retries=max_retries,
        )

        if not scorecard_links:
            st.error("No scorecard links found. Check the fixtures URL and wait time.")
            st.stop()

        st.success(f"{len(scorecard_links)} matches linked (deduped by match id).")

        per_game_players = []
        for idx, link in enumerate(scorecard_links, start=1):
            status.info(f"Scorecard {idx} / {len(scorecard_links)}")
            players = fetch_scorecard_players(
                scorecard_url=link,
                team_name=team_name.strip(),
                matcher=matcher,
                headless=headless,
                wait_seconds=wait_seconds,
                max_retries=max_retries,
                use_cache=use_cache,
            )
            per_game_players.append({"game": idx, "players": players})
            progress.progress(idx / len(scorecard_links))

        progress.progress(1.0)
        status.success("Done.")
        scrape_skeleton.empty()

        df = build_appearance_report(per_game_players, player_list)
        df = apply_eligibility(df, min_games)

        m1, m2, m3 = st.columns(3)
        elig_n = int((df["Eligible"] == "Yes").sum()) if not df.empty else 0
        pend_n = int((df["Eligible"] == "No").sum()) if not df.empty else 0
        m1.metric("Eligible", elig_n)
        m2.metric("Below threshold", pend_n)
        m3.metric("Matches scraped", len(scorecard_links))

        st.markdown("##### Results")
        st.dataframe(df, use_container_width=True, hide_index=True)

        st.markdown("##### Summary")
        st.markdown(
            summarize_eligibility(df, team_name=team_name.strip(), min_games=min_games)
        )

        dl_col, _ = st.columns([1, 2])
        with dl_col:
            csv_buf = io.StringIO()
            df.to_csv(csv_buf, index=False)
            st.download_button(
                label="Download CSV",
                data=csv_buf.getvalue(),
                file_name="roster_eligibility_report.csv",
                mime="text/csv",
                use_container_width=True,
            )

        if save_history:
            slug = season_label.strip() or (fixtures_url.split("/")[-1][:48] or "season")
            rid = save_season_run(
                season_label=slug,
                fixtures_url=fixtures_url.strip(),
                team_name=team_name.strip(),
                min_games=min_games,
                match_count=len(scorecard_links),
                report_records=df.to_dict(orient="records"),
            )
            st.caption(f"Saved as run **#{rid}** in `data/season_history.db`.")
    except Exception as e:
        scrape_skeleton.empty()
        st.exception(e)
