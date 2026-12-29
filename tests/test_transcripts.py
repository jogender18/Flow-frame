import unittest

from transcripts import TranscriptError, format_timestamp, parse_transcript


class ParseTranscriptTests(unittest.TestCase):
    def test_parses_webvtt_cues_and_cleans_caption_markup(self):
        cues = parse_transcript(
            """WEBVTT

00:00:01.200 --> 00:00:03.000
<v Instructor>Open the &amp; editor</v>

00:01:05.000 --> 00:01:07.500
Save the file
""",
            is_vtt=True,
        )

        self.assertEqual(len(cues), 2)
        self.assertEqual(cues[0].start, 1.2)
        self.assertEqual(cues[0].text, "Open the & editor")
        self.assertEqual(cues[1].start, 65.0)

    def test_parses_timestamped_pasted_transcript(self):
        cues = parse_transcript(
            "[00:00:18] Open the main file\n[00:00:12] Create a project"
        )

        self.assertEqual([cue.start for cue in cues], [12, 18])
        self.assertEqual(format_timestamp(cues[1].start), "00:00:18.000")

    def test_rejects_transcript_without_timestamped_cues(self):
        with self.assertRaisesRegex(TranscriptError, "No timestamped"):
            parse_transcript("First create a project, then open the editor.")

    def test_rejects_invalid_timestamp_components(self):
        with self.assertRaisesRegex(TranscriptError, "Invalid timestamp"):
            parse_transcript("[00:01:75] Open the editor")


if __name__ == "__main__":
    unittest.main()
