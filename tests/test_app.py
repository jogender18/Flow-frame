import unittest
from unittest.mock import patch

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
        self.assertIn(b"transcribe audio from a file on this device", response.data)
        self.assertIn(b"Audio and video files you select are not uploaded", response.data)
        self.assertIn(b'id="media_file"', response.data)
        self.assertIn(b"video/*", response.data)
        self.assertNotIn(b'name="media_file"', response.data)
        self.assertIn(b'id="demo"', response.data)
        self.assertIn(b"agent-architecture-demo.png", response.data)
        self.assertIn(b"Follow on GitHub", response.data)
        self.assertIn(b"Contact Jogender", response.data)

    def test_serves_the_agent_architecture_demo_image(self):
        with self.client.get("/static/images/agent-architecture-demo.png") as response:
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.data.startswith(b"\x89PNG"))


    @patch("app.generate_guide")
    def test_displays_simple_explanation_before_timestamped_steps(self, generate_guide):
        generate_guide.return_value = {
            "summary": "First make a project, then open its main file.",
            "steps": [
                {
                    "title": "Create the project",
                    "explanation": "Start a new project.",
                    "timestamp": "00:00:12.000",
                    "seconds": 12.0,
                    "excerpt": "Create a new project.",
                }
            ],
            "visualization": {
                "type": "flowchart",
                "title": "Create the project",
                "nodes": [
                    {"id": "create", "label": "Create a new project"},
                    {"id": "open", "label": "Open the main source file"},
                ],
                "edges": [
                    {
                        "from": "create",
                        "to": "open",
                        "timestamp": "00:00:12.000",
                        "excerpt": "Create a new project.",
                    }
                ],
                "frames": [
                    {
                        "active": ["create"],
                        "caption": "Create the project.",
                        "timestamp": "00:00:12.000",
                        "excerpt": "Create a new project.",
                    }
                ],
            },
        }

        response = self.client.post(
            "/",
            data={
                "video_url": "https://youtu.be/abcdefghijk",
                "transcript_text": "[00:00:12] Create a new project.",
            },
        )

        self.assertEqual(response.status_code, 200)
        self.assertIn(b"In simple words", response.data)
        self.assertIn(b"First make a project, then open its main file.", response.data)
        self.assertIn(b"Step by step", response.data)
        self.assertIn(b'class="concept-visualization"', response.data)
        self.assertIn(b'"type": "flowchart"', response.data)


if __name__ == "__main__":
    unittest.main()
