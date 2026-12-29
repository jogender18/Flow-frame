import json
import unittest
from unittest.mock import patch

from steps import StepGenerationError, generate_steps, parse_generated_steps
from transcripts import TranscriptCue


class GenerateStepsTests(unittest.TestCase):
    def setUp(self):
        self.cues = [
            TranscriptCue(12.0, 16.0, "Create a new project."),
            TranscriptCue(24.0, 29.0, "Open the main source file."),
        ]

    def test_parses_grounded_steps_in_video_order(self):
        response = json.dumps(
            {
                "steps": [
                    {
                        "title": "Create the project",
                        "explanation": "Start a new project.",
                        "timestamp": "00:00:12.000",
                        "excerpt": "Create a new project.",
                    },
                    {
                        "title": "Open the source file",
                        "explanation": "Continue in the main file.",
                        "timestamp": "00:00:24.000",
                        "excerpt": "Open the main source file.",
                    },
                ]
            }
        )

        steps = parse_generated_steps(response, self.cues)

        self.assertEqual([step["seconds"] for step in steps], [12, 24])
        self.assertEqual(steps[0]["excerpt"], "Create a new project.")

    def test_rejects_unmatched_excerpt_and_out_of_order_timestamps(self):
        bad_excerpt = json.dumps(
            {
                "steps": [
                    {
                        "title": "Install dependencies",
                        "explanation": "Install packages.",
                        "timestamp": "00:00:12.000",
                        "excerpt": "Install the framework dependencies.",
                    }
                ]
            }
        )
        with self.assertRaisesRegex(StepGenerationError, "not found"):
            parse_generated_steps(bad_excerpt, self.cues)

        excerpt_from_another_cue = json.dumps(
            {
                "steps": [
                    {
                        "title": "Create project",
                        "explanation": "Create it.",
                        "timestamp": "00:00:12.000",
                        "excerpt": "Open the main source file.",
                    }
                ]
            }
        )
        with self.assertRaisesRegex(StepGenerationError, "timestamped transcript cue"):
            parse_generated_steps(excerpt_from_another_cue, self.cues)

        reversed_steps = json.dumps(
            {
                "steps": [
                    {
                        "title": "Open source file",
                        "explanation": "Open the file.",
                        "timestamp": "00:00:24.000",
                        "excerpt": "Open the main source file.",
                    },
                    {
                        "title": "Create project",
                        "explanation": "Create it.",
                        "timestamp": "00:00:12.000",
                        "excerpt": "Create a new project.",
                    },
                ]
            }
        )
        with self.assertRaisesRegex(StepGenerationError, "video order"):
            parse_generated_steps(reversed_steps, self.cues)

    @patch("steps.urllib.request.urlopen")
    def test_generation_sends_transcript_to_gemini_and_parses_response(self, urlopen):
        generated = {
            "steps": [
                {
                    "title": "Create the project",
                    "explanation": "Start a new project.",
                    "timestamp": "00:00:12.000",
                    "excerpt": "Create a new project.",
                }
            ]
        }
        response = {
            "candidates": [
                {"content": {"parts": [{"text": json.dumps(generated)}]}}
            ]
        }

        class FakeResponse:
            def __enter__(self):
                return self

            def __exit__(self, *_args):
                return False

            def read(self):
                return json.dumps(response).encode()

        urlopen.return_value = FakeResponse()
        steps = generate_steps(self.cues, api_key="test-key")

        self.assertEqual(steps[0]["timestamp"], "00:00:12.000")
        request = urlopen.call_args.args[0]
        self.assertEqual(request.get_header("X-goog-api-key"), "test-key")
        self.assertIn("Create a new project.", request.data.decode())


if __name__ == "__main__":
    unittest.main()
