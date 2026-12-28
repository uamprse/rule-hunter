import json
import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from model import DEFAULT_API_MODEL, Model


class OpenAITests(unittest.TestCase):
    def setUp(self):
        self.cache = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch("model.CACHE", self.cache))
        self.enterContext(patch.dict(os.environ, OPENAI_API_KEY="test-key"))
        client = self.enterContext(patch("openai.OpenAI")).return_value.__enter__.return_value
        self.create = client.responses.create
        self.response = self.create.return_value
        self.response.status = "completed"
        self.example = {"worlds": [dict.fromkeys("ABCDEFGHI", "(hp, x, y)")]}
        self.response.output_text = json.dumps(self.example)
        self.response.usage = None

    def test_replay_without_key(self):
        ask = Model(api_model=DEFAULT_API_MODEL)
        answer = ask("Мир 207")
        self.assertEqual(answer, self.example)
        self.assertFalse(ask.calls[0]["cached"])
        self.assertEqual(self.create.call_args.kwargs["model"], DEFAULT_API_MODEL)
        del os.environ["OPENAI_API_KEY"]
        replay = Model(api_model=DEFAULT_API_MODEL)
        self.assertEqual(replay("Мир 207"), answer)
        self.assertTrue(replay.calls[0]["cached"])
        self.create.assert_called_once()

    def test_separate_caches(self):
        Model(api_model="offline-examples")("Мир 207")
        Model(api_model=DEFAULT_API_MODEL)("Мир 207")
        self.assertEqual(self.create.call_count, 2)
        with self.assertRaisesRegex(RuntimeError, "нет записи"):
            Model()("Мир 207")

    def test_invalid_answers_are_not_cached(self):
        for kind, status, text in (
            ("worlds", "completed", "{"),
            ("worlds", "completed", '{"objects":{"A":"string"}}'),
            ("worlds", "completed", '{"worlds":[{"A": "hp"}]}'),
            ("plan", "completed", '{"plan":[1]}'),
            ("plan", "incomplete", '{"plan":["B"]}'),
        ):
            with self.subTest(kind=kind, text=text):
                self.response.status = status
                self.response.output_text = text
                with self.assertRaises(RuntimeError):
                    Model(api_model=DEFAULT_API_MODEL)("Мир 207", kind=kind)
                self.assertEqual(list(self.cache.iterdir()), [])

    def test_missing_key(self):
        del os.environ["OPENAI_API_KEY"]
        with self.assertRaisesRegex(RuntimeError, "OPENAI_API_KEY"):
            Model(api_model=DEFAULT_API_MODEL)("Мир 207")
        self.create.assert_not_called()


if __name__ == "__main__":
    unittest.main()
