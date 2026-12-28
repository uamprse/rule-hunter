import unittest
from random import Random

from game import Game, Rule
from planner import choose, information

KEEP = "(hp, x, y)"
FLIP = "(hp, not x, y)"
HEAL = "(min(hp + 1, 5), x, y)"
EXIT = "'WIN' if hp == 5 else (hp, x, y)"


class PlannerTests(unittest.TestCase):
    def setUp(self):
        self.game = Game({"A": Rule("toggle", key="X"), "B": Rule("exit", 5), "C": Rule("hp", 1)})

    def plan(self, worlds, strategy="epig"):
        return choose(self.game, worlds, strategy, Random(42))

    def test_information_in_bits(self):
        left = [0, 0, 1, 1]
        self.assertAlmostEqual(information(left, [1, 1, 0, 0]), 1)
        self.assertAlmostEqual(information(left, [0, 1, 0, 1]), 0)

    def test_shared_rule_changes_choice(self):
        # Для A спорны 20 состояний, для B и C по 16. Один опыт с B объясняет и C.
        conditional = "(hp, not x, y) if hp > 1 else (hp, x, y)"
        worlds = [
            {"A": a, "B": shared, "C": shared}
            for a in (KEEP, FLIP)
            for shared in (KEEP, conditional)
        ]
        local = self.plan(worlds, "local")
        self.assertEqual(local["obj"], "A")
        self.assertAlmostEqual(local["local"], 1)
        self.assertAlmostEqual(local["epig"], 20 / 60)
        global_plan = self.plan(worlds)
        self.assertIn(global_plan["obj"], ("B", "C"))
        self.assertAlmostEqual(global_plan["local"], 16 / 20)
        self.assertAlmostEqual(global_plan["epig"], 32 / 60)

    def test_cost_can_change_winner(self):
        at_four = "'WIN' if hp == 4 else (hp, x, y)"
        at_three = "'WIN' if hp == 3 and not (x and y) else (hp, x, y)"
        worlds = [{"A": a, "B": b, "C": HEAL} for a in (KEEP, at_four) for b in (KEEP, at_three)]
        self.game.step("C")
        self.assertEqual(self.plan(worlds)["path"], ["A"])
        self.game.step("RESET")
        # A прояснит четыре перехода за два действия, B — три за одно.
        self.assertEqual(self.plan(worlds)["path"], ["B"])

    def test_budget_includes_reset_and_probe(self):
        worlds = [{"A": a, "B": EXIT, "C": HEAL} for a in (KEEP, EXIT)]
        for action in ("C", "C", "B"):
            self.game.step(action)
        self.game.remaining = 4
        self.assertEqual(self.plan(worlds)["path"], ["RESET", "C", "C", "A"])
        self.game.remaining = 1
        self.assertIsNone(self.plan(worlds))

    def test_fallback_prefers_least_observed_object(self):
        for action in ("C", "A", "RESET"):
            self.game.step(action)
        for worlds in ([], [{"A": FLIP, "B": EXIT, "C": HEAL}]):
            plan = self.plan(worlds)
            self.assertEqual(plan["path"], ["B"])
            self.assertEqual(plan["epig"], 0)

    def test_last_move_must_be_a_new_probe(self):
        self.game.step("C")
        self.game.step("RESET")
        self.game.remaining = 1
        for strategy in ("epig", "local", "random"):
            self.assertIn(self.plan([], strategy)["path"], (["A"], ["B"]))
        self.game.remaining = 0
        self.assertIsNone(self.plan([]))


if __name__ == "__main__":
    unittest.main()
