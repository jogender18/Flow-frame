import unittest

from app import app, youtube_video_id


class FlowFrameRouteTests(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True)
        self.client = app.test_client()

    def test_accepts_supported_youtube_link_formats(self):
        self.assertEqual(
            youtube_video_id("https://www.youtube.com/watch?v=abcdefghijk"),
            "abcdefghijk",
        )
        self.assertEqual(
            youtube_video_id("https://youtu.be/abcdefghijk?t=42"),
            "abcdefghijk",
        )
        self.assertIsNone(youtube_video_id("https://example.com/watch?v=abcdefghijk"))

    def test_missing_transcript_shows_explicit_non_scraping_message(self):
        response = self.client.post(
            "/",
            data={"video_url": "https://youtu.be/abcdefghijk"},
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"does not scrape YouTube captions", response.data)
        self.assertIn(b"Your steps will appear here", response.data)


if __name__ == "__main__":
    unittest.main()
