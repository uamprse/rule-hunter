import unittest
from unittest.mock import Mock, patch

from benchmark import run, score
from game import Game, State, generate_world
from hypotheses import predictions
from planner import outcomes
from player import oracle_rule
from research import MAX_BATCHES, research
from scout import scout
from synthesis import programs, propose

KEEP = "(hp, x, y)"
FLIP = "(hp, not x, y)"


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.world = generate_world(42)
        self.game = Game(self.world)
        self.rules = {obj: oracle_rule(rule) for obj, rule in self.world.items()}

    def test_only_distinct_compatible_worlds_vote(self):
        scout(self.game)
        duplicate = {k: f"({v})" for k, v in self.rules.items()}
        offers = [
            self.rules,
            duplicate,
            {"A": KEEP},
            dict(self.rules, A=KEEP),
            dict(self.rules, B="1/0"),
        ]
        self.assertEqual(propose(self.game, Mock(return_value={"worlds": offers})), [self.rules])

    def test_one_experiment_changes_other_predictions(self):
        worlds = [{"A": KEEP, "B": KEEP}, {"A": FLIP, "B": FLIP}]
        self.assertEqual(len(set(outcomes(worlds, "B", State()))), 2)
        survivors = [w for w in worlds if predictions(w["A"])[State()] == State(x=True)]
        self.assertEqual(programs(survivors, "B"), [FLIP])

    def test_no_scheduled_updates(self):
        ask = Mock(return_value={"worlds": [self.rules]})
        result = research(self.game, "epig", ask, 42)
        self.assertEqual(result["manual"], self.rules)
        self.assertEqual(len(self.game.history), 50)
        ask.assert_called_once()

    def test_refutation_triggers_generation(self):
        wrong = dict(self.rules, A="(1, x, y)")
        ask = Mock(side_effect=[{"worlds": [wrong]}, {"worlds": [self.rules]}])
        result = research(self.game, "epig", ask, 42)
        self.assertEqual(ask.call_count, 2)
        self.assertEqual(result["manual"], self.rules)
        self.assertEqual(sum(bool(e.get("regenerated")) for e in result["trace"]), 1)

    def test_exhausted_budget_keeps_consistent_rules(self):
        wrong = dict(self.rules, A="(1, x, y)")
        with patch("research.MAX_BATCHES", 1):
            result = research(self.game, "epig", Mock(return_value={"worlds": [wrong]}), 42)
        self.assertEqual(set(result["manual"]), set(self.rules) - {"A"})

    def test_invalid_worlds_do_not_cause_a_loop(self):
        ask = Mock(return_value={"worlds": []})
        result = research(self.game, "epig", ask, 42)
        self.assertEqual(result["batches"], MAX_BATCHES)
        self.assertEqual(result["manual"], {})
        self.assertEqual(self.game.remaining, 0)

    def test_score_without_a_program_counts_unique_observations(self):
        self.game.step("A")
        self.game.step("RESET")
        self.game.step("A")
        result = score(self.world, {}, self.game.history)
        self.assertEqual(result, {"core": 1 / 80, "total": 1 / 180, "exact": 0})

    def test_offline_demo(self):
        report = run(42, "structured", "epig", show=True)
        self.assertTrue(all(call["cached"] for call in report["calls"]))
        self.assertLessEqual(len(report["calls"]), 5)
        self.assertEqual([frame["step"] for frame in report["frames"]], list(range(18, 51)))
        scout(self.game)
        for event in report["trace"]:
            self.game.step(event["action"])
        for s, obj, end in self.game.history:
            if obj in report["manual"]:
                self.assertEqual(predictions(report["manual"][obj])[s], end)


if __name__ == "__main__":
    unittest.main()
