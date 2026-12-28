import unittest
from unittest.mock import Mock

from game import Rule, transition
from hypotheses import predictions
from player import play

WORLD = {
    "A": Rule("toggle", key="X"),
    "B": Rule("toggle", key="Y"),
    "C": Rule("hp", 1, "Y"),
    "D": Rule("exit", 4),
    "E": Rule("hp", 2),
}


class PlayerTests(unittest.TestCase):
    def test_one_attempt_filtered_manual(self):
        manual = {"A": "(hp, not x, y)", "E": "hidden"}
        ask = Mock(return_value={"plan": ["B", "C", "D"]})
        report = play(WORLD, manual, ask)
        ask.assert_called_once()
        self.assertNotIn("hidden", ask.call_args.args[0])
        self.assertEqual(
            report,
            {
                "objects": list("ABCD"),
                "start": "HP 3 · ∅",
                "rules": {"A": manual["A"]},
                "plan": list("BCD"),
                "result": "WIN",
            },
        )

    def test_no_hidden_information(self):
        ask = Mock(return_value={"plan": list("BCD")})
        other = dict(WORLD, C=Rule("hp", 1, "X"))
        first = play(WORLD, {}, ask)
        second = play(other, {}, ask)
        self.assertEqual(ask.call_args_list[0], ask.call_args_list[1])
        self.assertEqual(first["rules"], {})
        self.assertEqual((first["result"], second["result"]), ("WIN", "LIMIT"))

    def test_oracle_matches_engine(self):
        for key in "XY":
            world = dict(WORLD, C=Rule("hp", 1, key), D=Rule("exit", 5))
            report = play(world, "oracle", Mock(return_value={"plan": ["D"]}))
            self.assertEqual(report["start"], "HP 4 · ∅")
            self.assertEqual(set(report["rules"]), set("ABCD"))
            for name, expr in report["rules"].items():
                for state, result in predictions(expr).items():
                    self.assertEqual(result, transition(state, world[name]))

    def test_invalid_plans_and_no_reset(self):
        for response in (
            None,
            {},
            {"plan": "BCD"},
            {"plan": [0]},
            {"plan": []},
            {"plan": ["RESET"]},
            {"plan": ["E"]},
            {"plan": list("BCDD")},
        ):
            with self.subTest(response=response):
                result = play(WORLD, {}, Mock(return_value=response))
                self.assertEqual(result["result"], "INVALID")

    def test_lose(self):
        report = play(WORLD, {}, Mock(return_value={"plan": list("CCC")}))
        self.assertEqual(report["result"], "LOSE")


if __name__ == "__main__":
    unittest.main()
