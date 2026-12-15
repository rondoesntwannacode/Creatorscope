"""YouTube search and direct channel lookup. No credentials required on import."""
import os
import re

import pandas as pd
import requests
from dotenv import load_dotenv

ENDPOINT = "https://api.apify.com/v2/actors/streamers~youtube-scraper/run-sync-get-dataset-items"


class SearchError(Exception):
    """Messages safe to display to visitors."""


def actor_input(query):
    query = " ".join(query.split())
    if not query or len(query) > 100:
        raise SearchError("Enter a channel name or @handle (up to 100 characters).")
    if query.startswith("@"):
        query = "https://www.youtube.com/" + query
    match = re.fullmatch(
        r"(?i)(?:https?://)?(?:(?:www|m)\.)?youtube\.com/"
        r"(@[\w.-]+|channel/[\w-]+)(?:/videos)?/?(?:\?[^\s]*)?", query
    )
    if match:
        source = {"startUrls": [{"url": "https://www.youtube.com/" + match[1]}]}
    elif "://" in query or "/" in query:
        raise SearchError("Use a channel name, @handle or YouTube channel link.")
    else:
        source = {"searchQueries": [query]}
    return {**source, "maxResults": 30, "maxResultsShorts": 0, "maxResultStreams": 0}


def fetch_creator_data(channel_name):
    payload = actor_input(channel_name)
    load_dotenv()
    token = os.getenv("APIFY_TOKEN")
    if not token:
        raise SearchError("Live search needs APIFY_TOKEN in Streamlit secrets. Try a sample below.")
    try:
        response = requests.post(
            ENDPOINT, headers={"Authorization": f"Bearer {token}"},
            params={"timeout": 120}, json=payload, timeout=(8, 135)
        )
        if response.status_code in (401, 402, 403, 429):
            raise SearchError("Live search is unavailable. Check the Apify token and usage limits.")
        response.raise_for_status()
        items = response.json()
    except (requests.RequestException, ValueError) as exc:
        raise SearchError("YouTube search did not finish. Try again later or open a sample.") from exc
    if not isinstance(items, list):
        raise SearchError("Unexpected search response. Try again later.")
    return pd.DataFrame([
        dict(video_title=i.get("title"), channel_name=i.get("channelName"),
             channel_id=i.get("channelId"), views=i.get("viewCount"),
             likes=i.get("likes", i.get("likeCount")),
             published_at=i.get("date") or i.get("publishedTime"), video_url=i.get("url"))
        for i in items if isinstance(i, dict)
    ])
