"""Prepare one row per video and one selectable group per channel."""
import pandas as pd


def clean_videos(raw):
    df = raw.reindex(columns=["channel_name", "channel_id", "video_title", "views",
                              "likes", "published_at", "video_url"]).copy()
    for field in ("channel_name", "video_title", "channel_id", "video_url"):
        df[field] = df[field].fillna("").astype(str).str.strip()
    for field in ("views", "likes"):
        n = pd.to_numeric(df[field].astype(str).str.replace(",", ""), errors="coerce")
        df[field] = n.where(n.between(0, 10**15) & (n % 1 == 0))
    df["published_at"] = pd.to_datetime(df.published_at, utc=True, errors="coerce", format="mixed")
    ids = df.video_url.str.extract(
        r"^https?://(?:(?:www|m)\.youtube\.com/(?:watch\?v=|shorts/|live/)|youtu\.be/)"
        r"([\w-]{11})(?:[?&#/]|$)", expand=False)
    valid = ids.notna() & df.views.notna()
    for field in ("channel_name", "video_title"):
        valid &= ~df[field].str.casefold().isin(["", "unknown"])
    df["video_url"] = "https://www.youtube.com/watch?v=" + ids
    df["channel"] = df.channel_id.where(df.channel_id != "", df.channel_name)
    df = df[valid].drop_duplicates("video_url").copy()
    df["views"] = df.views.astype("int64")
    return df.sort_values("views", ascending=False).reset_index(drop=True)


def export_csv(df):
    rows = df[["channel_name", "video_title", "views", "likes", "published_at", "video_url"]].copy()
    for field in ("channel_name", "video_title"):
        rows[field] = rows[field].str.replace(r"^(?=\s*[=+@-])", "'", regex=True)
    return rows.to_csv(index=False).encode("utf-8-sig")
