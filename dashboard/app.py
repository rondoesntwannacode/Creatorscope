"""Run with streamlit run dashboard/app.py from the repository root."""
import sys
from datetime import datetime, timezone
from html import escape
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

HERE = Path(__file__).resolve().parent
if sys.path[0] != str(HERE.parent):
    sys.path.insert(0, str(HERE.parent))
from analytics.videos import clean_videos, export_csv
from analytics.youtube_analytics import analyze_creator, generate_creator_dna
from ingestion.youtube.apify_youtube import SearchError, fetch_creator_data

st.set_page_config(page_title="CreatorScope · YouTube analytics", page_icon="◉", layout="wide")
SAMPLES = {"Animal Planet": "animal_planet.csv", "FIFA": "fifa.csv"}


@st.cache_data(ttl=3600, max_entries=128, show_spinner=False)
def search(query):
    data = clean_videos(fetch_creator_data(query))
    if data.empty:
        raise SearchError("No usable videos found. Try the channel’s exact @handle.")
    return data, datetime.now(timezone.utc).strftime("%d %b %Y · %H:%M UTC")


def sample(name):
    data = clean_videos(pd.read_csv(HERE / "cache" / SAMPLES[name]))
    data["likes"] = float("nan")  # The previous importer filled missing likes with zero.
    return data[data.channel_name == name], name, "Saved sample"


def ranking(data):
    top = data.head(8).iloc[::-1]
    labels = [escape(t[:33] + "…" if len(t) > 36 else t) for t in top.video_title]
    fig = go.Figure(go.Bar(
        x=top.views.tolist(), y=list(range(len(top))), orientation="h",
        marker_color=["#A7A1EF"] * (len(top)-1) + ["#5544CF"],
        texttemplate="%{x:.3s}", textposition="outside", cliponaxis=False,
        customdata=[escape(t) for t in top.video_title],
        hovertemplate="%{customdata}<br>%{x:,} views<extra></extra>",
    ))
    fig.update_yaxes(tickvals=list(range(len(top))), ticktext=labels, automargin=True)
    fig.update_xaxes(visible=False, range=[0, max(1, top.views.max()*1.25)])
    fig.update_layout(height=max(160, 46*len(top)), bargap=.44,
                      margin=dict(l=0, r=38, t=4, b=4), showlegend=False)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


st.markdown("""
<style>
.block-container{max-width:1180px;padding-top:4.2rem;padding-bottom:3rem}
.mast{display:flex;align-items:center;gap:12px;font-size:1.45rem;font-weight:800;letter-spacing:-.05em}
.mast span{margin-left:auto;font:600 11px sans-serif;letter-spacing:.12em}
.mast i{display:block;width:34px;height:34px;border-radius:11px;background:
radial-gradient(circle,#fff 12%,transparent 14% 29%,#fff 31% 38%,transparent 40%),#5544cf}
[data-testid="stMetric"]{padding:16px 20px;border-radius:16px;background:#8176ed10;border:1px solid #8176ed30}
[data-testid="stMetricValue"]{font-size:clamp(1.35rem,2.2vw,2rem);font-weight:700;letter-spacing:-.045em}
.report{display:flex;align-items:center;gap:16px;margin:8px 0;flex-wrap:wrap}
.report strong{font-size:clamp(1.6rem,4vw,2.45rem);letter-spacing:-.045em;overflow-wrap:anywhere}
.report small{background:#8073f01a;padding:6px 12px;border-radius:24px;font-weight:600}
@media(max-width:600px){.mast span{display:none}.block-container{padding-top:3.6rem}}
</style>
<div class="mast"><i></i>CreatorScope<span>YOUTUBE ANALYTICS</span></div>
""", unsafe_allow_html=True)
st.caption("Explore a channel’s most watched videos and see how they compare with a typical upload.")
with st.form("lookup", border=False):
    field, action = st.columns([5, 1], vertical_alignment="bottom")
    query = field.text_input("YouTube channel", placeholder="Channel name, @handle or channel URL",
                             max_chars=100, label_visibility="collapsed").strip()
    submitted = action.form_submit_button("Analyze", type="primary", width="stretch")

state = st.session_state
with st.container(horizontal=True, vertical_alignment="center"):
    st.caption("Sample reports")
    for name in SAMPLES:
        if st.button(name, key=name):
            state.report = sample(name)
if "report" not in state:
    state.report = sample("Animal Planet")
if submitted:
    try:
        with st.spinner("Finding videos on YouTube…"):
            results, stamp = search(query)
        state.report = results, query, stamp
    except SearchError as error:
        st.warning(str(error) + " The report below is unchanged.")

results, term, source = state.report
if results.empty:
    st.info("No videos available. Try another report.")
    st.stop()
groups = results.channel.value_counts()
names = results.groupby("channel").channel_name.first()
options = sorted(groups.index, key=lambda k: names[k].casefold() != term.casefold())
selected = options[0]
if len(options) > 1:
    selected = st.selectbox(
        "Choose a channel from the search results", options,
        format_func=lambda k: f"{names[k]} · {groups[k]} videos" + (f" · {k}" if names[k] != k else ""),
        key=f"choice-{term}-{source}",
    )
data = results[results.channel == selected]
a = analyze_creator(data)
total = a["total_views"]
st.markdown(f'<div class="report"><strong>{escape(a["channel_name"])}</strong>'
            f'<small>{source}</small></div>', unsafe_allow_html=True)
st.caption(f"Based on {len(data)} videos in this report. Channel lifetime totals may differ.")
for col, (label, value) in zip(st.columns(4), [
    ("Total views", total), ("Median views", a["median_views"]),
    ("Average views", a["average_views"]), ("Top video", a["top_video_views"])
]):
    col.metric(label, f"{value:,}")

overview, videos, profile = st.tabs(["Overview", "Video library", "Creator DNA"])
with overview:
    chart, insight = st.columns([1.8, 1], gap="medium")
    with chart:
        with st.container(border=True):
            st.subheader("Most watched")
            st.caption("Views per video · hover for the full title")
            ranking(data)
    with insight:
        with st.container(border=True):
            st.subheader("Top performer")
            st.text(a["top_video"])
            if total:
                share = a["top_video_views"] / total
                st.progress(share)
                st.write(f"**{share:.1%}** of all views in this sample")
            st.link_button("Watch on YouTube ↗", data.iloc[0].video_url)
        with st.container(border=True):
            st.markdown("**How typical is the top video?**")
            if a["median_views"] and len(data) > 1:
                ratio = a["top_video_views"] / data.views.median()
                st.write(f"It earned **{ratio:.1f}×** the median views. Compare its title and topic with the other top uploads.")
            else:
                st.caption("A comparison needs multiple videos and a positive median.")
    dated = data.dropna(subset=["published_at"]).sort_values("published_at")
    if len(dated) >= 2:
        st.subheader("Views by publication date")
        st.caption("Each point shows current views on a video. Older uploads have had longer to collect views.")
        fig = go.Figure(go.Scatter(x=dated.published_at.tolist(), y=dated.views.tolist(),
                        mode="markers", marker=dict(size=11, color="#6554DB"),
                        text=[escape(t) for t in dated.video_title],
                        hovertemplate="%{text}<br>%{x|%d %b %Y} · %{y:,} views<extra></extra>"))
        fig.update_layout(height=280, margin=dict(l=0,r=10,t=10,b=10))
        st.plotly_chart(fig, width="stretch")
with videos:
    needle = st.text_input("Filter titles", placeholder="Find a video", key=f"filter-{selected}-{source}")
    filtered = data[data.video_title.str.contains(needle.strip(), case=False, regex=False)]
    if filtered.empty:
        st.info("No matching titles. Clear the filter to see all videos.")
    else:
        st.dataframe(filtered[["video_title", "views", "likes", "published_at", "video_url"]],
                     column_config={"video_title": "Video", "views": "Views", "likes": "Likes",
                                    "published_at": st.column_config.DateColumn("Published"),
                                    "video_url": st.column_config.LinkColumn("YouTube", display_text="Watch ↗")},
                     hide_index=True, width="stretch")
        st.caption("Blank values mean the source did not supply the data.")
        st.download_button(f"Download {len(filtered)} videos as CSV", export_csv(filtered),
                           "creatorscope.csv", "text/csv")
with profile:
    st.subheader("Creator DNA")
    st.write(a["summary"])
    st.write(f"**Creator score · {a['creator_score']}/100**")
    st.progress(a["creator_score"] / 100)
    st.table(pd.DataFrame(generate_creator_dna(a).items(), columns=["Measure", "Estimate"]).set_index("Measure"))
    st.caption("These estimates use title keywords and view counts. The score adds average views divided by 150,000, "
               "35 times the median-to-average ratio and 1.2 points per video, capped at 100. "
               "Newer vs older compares mean views for the five newest and five oldest dated uploads in this sample. "
               "It requires ten dated videos and a positive baseline.")
