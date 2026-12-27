import unittest

from game import Game, Rule, State
from hypotheses import check_hypotheses, predictions


class HypothesisTests(unittest.TestCase):
    def test_predictions(self):
        """На всех 20 входах прогнозируем состояние или конец партии."""
        table = predictions("'LOSE' if hp == 1 else (hp - 1, not x, y)")
        self.assertEqual(len(table), 20)
        self.assertEqual(table[State(1)], "LOSE")
        self.assertEqual(table[State(5, True, True)], State(4, False, True))

    def test_invalid_expressions(self):
        """Ошибка даже на одном входе делает гипотезу недопустимой."""
        for expr in [
            "(hp + 1, x, y)",  # при HP = 5 получится 6
            "(True, x, y)",
            "(hp, 1, y)",
            "(hp, x)",
            "'UNKNOWN'",
            "(hp,",
            "hp.real",
            "abs(hp)",
            "(secret, x, y)",
            "(hp, x, y) if hp > 0 else open('file')",
            "(hp % 0, x, y)",
            "not " * 20 + "x",
        ]:
            with self.subTest(expr=expr), self.assertRaises(ValueError):
                predictions(expr)

    def test_equivalent_programs(self):
        """Разная запись одного поведения даёт один голос."""
        candidates = {
            "H1": "(min(5, hp + 1), x, y)",
            "H2": "(hp + 1 if hp < 5 else 5, x, y)",
            "H3": "(hp + 1, x, y)",
        }
        accepted, rejected = check_hypotheses("A", candidates, [])
        self.assertEqual(list(accepted), ["H1"])
        self.assertEqual(set(rejected), {"H2", "H3"})

    def test_counterexample(self):
        """Порог победы различим только при дополнительной проверке."""
        game = Game({"A": Rule("exit", 4), "B": Rule("hp", 1)})
        candidates = {
            "от 4": "'WIN' if hp >= 4 else (hp, x, y)",
            "от 5": "'WIN' if hp >= 5 else (hp, x, y)",
            "всегда": "'WIN'",
        }
        game.step("A")
        game.step("RESET")
        game.step("B")
        accepted, _ = check_hypotheses("A", candidates, game.history)
        self.assertEqual(set(accepted), {"от 4", "от 5"})
        self.assertEqual(accepted["от 4"][game.state], "WIN")
        self.assertEqual(accepted["от 5"][game.state], State(4))

        game.step("A")
        game.step("RESET")
        accepted, rejected = check_hypotheses("A", candidates, game.history)
        self.assertEqual(list(accepted), ["от 4"])
        self.assertEqual(set(rejected), {"от 5", "всегда"})

    def test_all_refuted(self):
        game = Game({"A": Rule("hp", -1)})
        game.step("A")
        history = game.history.copy()
        active, rejected = check_hypotheses("A", {"H1": "(hp, x, y)"}, history)
        self.assertEqual(active, {})
        self.assertIn("H1", rejected)
        self.assertEqual(game.history, history)
        self.assertEqual(game.remaining, 49)
