import unittest
from math import log2
from random import Random

from game import State
from hypotheses import predictions
from planner import choose

START = State()
UNCHANGED = predictions("(hp, x, y)")
FLIP_X = predictions("(hp, not x, y)")
HALF = [(0.5, UNCHANGED), (0.5, FLIP_X)]


def version(**mixtures):
    return {obj: mixtures.get(obj, [(1.0, UNCHANGED)]) for obj in "ABCDEFGHI"}


def plan(models, strategy="epig", state=START, history=(), remaining=5):
    return choose(state, history, remaining, models, strategy, Random(42))


class PlannerTests(unittest.TestCase):
    def test_independent(self):
        """Для разных объектов программы независимы, даже при одинаковых пулах."""
        models = [(1.0, version(A=HALF, B=HALF))]
        for strategy in ("local", "shared", "epig"):
            result = plan(models, strategy)
            self.assertEqual(result["path"], ["A"])
            self.assertAlmostEqual(result["local"], 1.0)
            self.assertAlmostEqual(result["global"], 1 / 9)

    def test_transfer_changes_choice(self):
        """А даёт один бит, B и C делят один бит с неравными весами исходов."""
        models = [
            (0.75, version(A=HALF)),
            (0.25, version(A=HALF, B=[(1, FLIP_X)], C=[(1, FLIP_X)])),
        ]
        local = plan(models, "shared")
        global_plan = plan(models)
        entropy = -0.75 * log2(0.75) - 0.25 * log2(0.25)
        self.assertEqual(local["obj"], "A")
        self.assertEqual(global_plan["obj"], "B")
        self.assertAlmostEqual(global_plan["local"], entropy)
        self.assertAlmostEqual(global_plan["global"], 2 * entropy / 9)

    def test_mixture_is_conditionally_independent(self):
        # A и B совпадают всегда в двух общих версиях и половину раз в независимой.
        flip = [(1, FLIP_X)]
        models = [
            (0.5, version(A=HALF, B=HALF)),
            (0.25, version()),
            (0.25, version(A=flip, B=flip)),
        ]
        cross = 1 + 0.75 * log2(0.75) + 0.25 * log2(0.25)
        result = plan(models)
        self.assertAlmostEqual(result["local"], 1.0)
        self.assertAlmostEqual(result["global"], (1 + cross) / 9)

    def test_shortest_paid_path_and_budget(self):
        history = [(State(), "C", State(4)), (State(4), "D", State(5)), (State(5), "E", "WIN")]
        only_five = predictions("'WIN' if hp == 5 else (hp, x, y)")
        models = [(1.0, version(A=[(0.5, UNCHANGED), (0.5, only_five)]))]
        result = plan(models, state="WIN", history=history, remaining=4)
        self.assertEqual(result["path"], ["RESET", "C", "D", "A"])
        self.assertEqual(result["target"], State(5))
        self.assertAlmostEqual(result["local"], 4 / 20)
        self.assertIsNone(plan(models, state="WIN", history=history, remaining=1))
        self.assertIsNone(plan(models, remaining=0))

    def test_cost_can_change_winner(self):
        history = [(State(), "C", State(4)), (State(4), "RESET", State())]
        at_four = predictions("'WIN' if hp == 4 else (hp, x, y)")
        at_three = predictions("'LOSE' if hp == 3 else (hp, x, y)")
        models = [
            (
                1.0,
                version(
                    A=[(0.5, UNCHANGED), (0.5, at_four)], B=[(0.75, UNCHANGED), (0.25, at_three)]
                ),
            )
        ]
        self.assertEqual(plan(models, history=history)["path"], ["B"])

    def test_unknown_and_repeated_pairs(self):
        history = [(State(), "A", State())]
        models = [(1.0, version(A=HALF, D=[]))]
        # A уже проверен при этом состоянии, остальные прогнозы не расходятся.
        for strategy in ("explore", "epig", "local"):
            self.assertEqual(plan(models, strategy, history=history)["obj"], "D")
        random_plan = plan(models, "random", history=history)
        self.assertNotEqual(random_plan["obj"], "A")
        self.assertEqual(random_plan, plan(models, "random", history=history))


if __name__ == "__main__":
    unittest.main()
