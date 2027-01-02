import json
import unittest
from unittest.mock import MagicMock, patch

from steps import (
    StepGenerationError,
    generate_guide,
    parse_generated_guide,
    parse_generated_steps,
    parse_visualization,
)
from transcripts import TranscriptCue


class GenerateStepsTests(unittest.TestCase):
    def setUp(self):
        self.cues = [
            TranscriptCue(12.0, 16.0, "Create a new project."),
            TranscriptCue(24.0, 29.0, "Open the main source file."),
        ]

    def mock_api_response(self, urlopen):
        generated = {
            "summary": "Create a project, then open its source file.",
            "steps": [
                {
                    "title": "Create the project",
                    "explanation": "Start a new project.",
                    "timestamp": "00:00:12.000",
                    "excerpt": "Create a new project.",
                }
            ],
        }
        response = MagicMock()
        response.__enter__.return_value.read.return_value = json.dumps(
            {"choices": [{"message": {"content": json.dumps(generated)}}]}
        ).encode()
        urlopen.return_value = response

    def test_parses_grounded_steps_in_video_order(self):
        response = json.dumps(
            {
                "summary": "Create a project, then open its source file.",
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

    def test_parses_plain_language_guide_summary(self):
        response = json.dumps(
            {
                "summary": "First make a new project. Then open its main file.",
                "steps": [
                    {
                        "title": "Create the project",
                        "explanation": "Start a new project.",
                        "timestamp": "00:00:12.000",
                        "excerpt": "Create a new project.",
                    }
                ],
            }
        )

        guide = parse_generated_guide(response, self.cues)

        self.assertEqual(
            guide["summary"], "First make a new project. Then open its main file."
        )
        self.assertEqual(len(guide["steps"]), 1)
        self.assertIsNone(guide["visualization"])

    def test_parses_only_transcript_grounded_visualizations(self):
        cues = [
            TranscriptCue(5.0, 9.0, "Connect A to B."),
            TranscriptCue(10.0, 14.0, "Start at A and visit A."),
            TranscriptCue(15.0, 19.0, "Then visit B."),
        ]
        visualization = {
            "type": "graph",
            "title": "Visit the graph",
            "nodes": [
                {"id": "a", "label": "A"},
                {"id": "b", "label": "B"},
            ],
            "edges": [
                {
                    "from": "a",
                    "to": "b",
                    "timestamp": "00:00:05.000",
                    "excerpt": "Connect A to B.",
                }
            ],
            "frames": [
                {
                    "active": ["a"],
                    "caption": "Start at A.",
                    "timestamp": "00:00:10.000",
                    "excerpt": "Start at A and visit A.",
                },
                {
                    "active": ["b"],
                    "caption": "Visit B.",
                    "timestamp": "00:00:15.000",
                    "excerpt": "Then visit B.",
                },
            ],
        }

        parsed = parse_visualization(visualization, cues)
        self.assertEqual(parsed["type"], "graph")
        self.assertEqual([frame["seconds"] for frame in parsed["frames"]], [10, 15])

        visualization["frames"][1]["excerpt"] = "Visit C next."
        self.assertIsNone(parse_visualization(visualization, cues))

    def test_parses_grounded_stack_frames_without_graph_nodes(self):
        cues = [
            TranscriptCue(5.0, 9.0, "Push A onto the stack."),
            TranscriptCue(10.0, 14.0, "Push B on top of A."),
        ]
        visualization = {
            "type": "stack",
            "title": "Push values onto the stack",
            "frames": [
                {
                    "caption": "Push A.",
                    "timestamp": "00:00:05.000",
                    "excerpt": "Push A onto the stack.",
                    "items": ["A"],
                },
                {
                    "caption": "Push B.",
                    "timestamp": "00:00:10.000",
                    "excerpt": "Push B on top of A.",
                    "items": ["A", "B"],
                },
            ],
        }

        parsed = parse_visualization(visualization, cues)

        self.assertEqual(parsed["frames"][1]["items"], ["A", "B"])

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

    @patch.dict(
        "steps.os.environ",
        {},
        clear=True,
    )
    @patch("steps.urllib.request.urlopen")
    def test_generation_defaults_to_local_ollama_without_an_api_key(self, urlopen):
        self.mock_api_response(urlopen)
        guide = generate_guide(self.cues)

        self.assertEqual(guide["summary"], "Create a project, then open its source file.")
        self.assertEqual(guide["steps"][0]["timestamp"], "00:00:12.000")
        request = urlopen.call_args.args[0]
        self.assertEqual(
            request.full_url,
            "http://localhost:11434/v1/chat/completions",
        )
        self.assertIsNone(request.get_header("Authorization"))
        payload = json.loads(request.data.decode())
        self.assertEqual(payload["model"], "qwen2.5:7b")
        self.assertEqual(payload["response_format"]["type"], "json_object")
        self.assertIn("Create a new project.", payload["messages"][1]["content"])
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 300)

    @patch.dict(
        "steps.os.environ",
        {
            "FLOWFRAME_LLM_PROVIDER": "groq",
            "GROQ_API_KEY": "test-key",
        },
        clear=True,
    )
    @patch("steps.urllib.request.urlopen")
    def test_groq_remains_available_when_explicitly_selected(self, urlopen):
        self.mock_api_response(urlopen)

        generate_guide(self.cues)

        request = urlopen.call_args.args[0]
        self.assertEqual(
            request.full_url,
            "https://api.groq.com/openai/v1/chat/completions",
        )
        self.assertEqual(request.get_header("Authorization"), "Bearer test-key")

    @patch.dict(
        "steps.os.environ",
        {
            "FLOWFRAME_LLM_PROVIDER": "openai-compatible",
            "FLOWFRAME_LLM_BASE_URL": "https://example.test/v1",
            "FLOWFRAME_LLM_MODEL": "provider/model",
            "FLOWFRAME_LLM_API_KEY": "hosted-test-key",
        },
        clear=True,
    )
    @patch("steps.urllib.request.urlopen")
    def test_openai_compatible_provider_uses_environment_settings(self, urlopen):
        self.mock_api_response(urlopen)

        generate_guide(self.cues)

        request = urlopen.call_args.args[0]
        self.assertEqual(
            request.full_url,
            "https://example.test/v1/chat/completions",
        )
        self.assertEqual(
            request.get_header("Authorization"),
            "Bearer hosted-test-key",
        )
        self.assertEqual(
            json.loads(request.data.decode())["model"],
            "provider/model",
        )


if __name__ == "__main__":
    unittest.main()
