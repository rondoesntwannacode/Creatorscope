"""Offline checks for the dashboard and ingestion service."""
import os
import unittest
from unittest.mock import patch

import pandas as pd
import requests
from streamlit.testing.v1 import AppTest

from analytics.videos import clean_videos, export_csv
from analytics.youtube_analytics import analyze_creator
from ingestion.youtube.apify_youtube import SearchError, actor_input, fetch_creator_data


class CreatorTests(unittest.TestCase):
    def test_sample_switch_filter_and_error(self):
        app = AppTest.from_file("../dashboard/app.py", default_timeout=12).run()
        self.assertEqual(app.metric[0].value, "1,532,609")
        app.button(key="FIFA").click().run()
        self.assertEqual(len(app.dataframe[0].value), 14)
        app.text_input[1].set_value("Highlights").run()
        self.assertTrue(0 < len(app.dataframe[0].value) < 14)
        app.button[0].click().run()
        self.assertTrue(app.warning)
        self.assertFalse(app.exception)
        self.assertIn("FIFA", app.session_state.report[1])

    def test_dated_windows(self):
        df = pd.DataFrame(dict(views=[100]*5+[150]*5, video_title="Travel",
                               published_at=pd.date_range("2025-01-01", periods=10), channel_name="A"))
        self.assertEqual(analyze_creator(df.sample(frac=1))["momentum"], "+50.0%")
        self.assertEqual(analyze_creator(df.head(9))["momentum"], "Insufficient dates")

    def test_cleanup(self):
        raw = pd.read_csv("dashboard/cache/animal_planet.csv")
        df = clean_videos(pd.concat([raw, raw]))
        self.assertEqual(len(df[df.channel_name == "Animal Planet"]), 11)
        self.assertTrue(clean_videos(pd.DataFrame()).empty)
        self.assertIn("'=1", export_csv(df.assign(video_title="=1")).decode())

    def test_inputs(self):
        self.assertEqual(actor_input("@example"), actor_input("youtube.com/@example/videos"))
        with self.assertRaises(SearchError):
            actor_input("https://example.org")

    @patch.dict(os.environ, APIFY_TOKEN="test")
    @patch("requests.post")
    def test_search(self, post):
        post.return_value.json.return_value = [
            dict(title=f"Title {i}", channelName=name, channelId=f"id{i}", viewCount=i,
                 date="2025-02-01", url=f"https://youtu.be/abcdefghij{i}")
            for i, name in enumerate(["Example channel", "Other"])
        ]
        app = AppTest.from_file("../dashboard/app.py", default_timeout=12).run()
        app.text_input[0].set_value("Example channel")
        app.button[0].click().run()
        self.assertEqual(app.metric[0].value, "0")
        app.selectbox[0].select("id1").run()
        self.assertEqual(app.metric[0].value, "1")
        self.assertFalse(app.exception)
        post.assert_called_once()
        post.side_effect = requests.Timeout
        with self.assertRaises(SearchError):
            fetch_creator_data("Example")
