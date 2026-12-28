"""Автономные проверки вывода и воспроизводимости по сохранённым ответам."""

import unittest

from beliefs import Beliefs
from benchmark import run, score
from game import Game, State, generate_world
from hypotheses import predictions
from model import Model
from research import research
from scout import scout

KEEP = "(hp, x, y)"
FLIP = "(hp, not x, y)"


class BeliefTests(unittest.TestCase):
    def test_posterior_transfer(self):
        local = {obj: [KEEP, FLIP] for obj in "ABCD"}
        template = {"sources": ["A", "B"], "objects": dict.fromkeys("ABC", FLIP)}
        beliefs = Beliefs(local, [template])
        before, after = State(), State(x=True)
        # У версии с общим шаблоном вероятность FLIP равна 0.8 + 0.2 * 0.5.
        self.assertAlmostEqual(beliefs.forecast("C", before)[after], 0.7)
        beliefs.observe(before, "A", after)
        # Веса версий пропорциональны 0.5 * 0.5 и 0.5 * 0.9.
        self.assertAlmostEqual(beliefs.models[0][0], 5 / 14)
        self.assertAlmostEqual(beliefs.models[1][0], 9 / 14)
        self.assertEqual(beliefs.programs("A"), [FLIP])
        self.assertAlmostEqual(beliefs.forecast("C", before)[after], 53 / 70)
        self.assertAlmostEqual(beliefs.forecast("D", before)[after], 0.5)
        for obj in local:
            self.assertAlmostEqual(sum(beliefs.forecast(obj, before).values()), 1)

    def test_refute_and_repair(self):
        beliefs = Beliefs({"A": [KEEP, FLIP], "B": [FLIP]}, [])
        before, after = State(), State(y=True)
        beliefs.observe(before, "A", after)
        self.assertEqual(beliefs.programs("A"), [])
        self.assertFalse(beliefs.forecast("A", before))
        self.assertEqual(beliefs.programs("B"), [FLIP])
        # Опровергнутую программу повторно предлагать можно, принять нельзя.
        candidate = "(hp, x, not y)"
        answer = {"objects": {"A": [KEEP, candidate]}}
        beliefs.repair([(before, "A", after)], lambda _: answer)
        self.assertEqual(beliefs.programs("A"), [candidate])


class ReplayTests(unittest.TestCase):
    def test_missing_program_gets_only_distinct_observations(self):
        world = generate_world(42)
        game = Game(world)
        obj = next(o for o, rule in world.items() if rule.kind == "hp" and rule.key)
        for action in (obj, "RESET", obj):
            game.step(action)
        result = score(world, {}, game.history)
        self.assertEqual(result["core"], 1 / 80)
        self.assertEqual(result["total"], 1 / 180)
        self.assertEqual(result["exact"], 0)

    def test_equal_initial_scores(self):
        world = generate_world(42)
        for left, right in (("random", "local"), ("shared", "epig")):
            reports = []
            for strategy in (left, right):
                game = Game(world)
                cache = Model(online=False)

                # Для сравнения на шаге 29 нужны только записи исходного синтеза.
                # Последующие ответы для обеих веток оставляем пустыми.
                def ask(prompt, game=game, cache=cache, **kwargs):
                    return cache(prompt, **kwargs) if len(game.history) == 29 else {"objects": {}}

                result = research(game, strategy, ask, seed=42)
                programs = result["snapshots"][29]
                reports.append((programs, score(world, programs, game.history[:29])))
            self.assertEqual(reports[0], reports[1])

    def test_cached_seed_42(self):
        report = run(42, "structured", "epig", online=False)
        self.assertTrue(all(call["cached"] for call in report["calls"]))
        self.assertEqual(set(report["snapshots"]), {29, 40, 50})
        self.assertEqual([e["step"] for e in report["trace"]], list(range(30, 51)))
        # Применяем только записанные действия, метрики пересчитываем по префиксам.
        world = generate_world(42)
        game = Game(world)
        scout(game)
        for event in report["trace"]:
            game.step(event["action"])
        for step, programs in report["snapshots"].items():
            prefix = game.history[:step]
            self.assertEqual(report["scores"][step], score(world, programs, prefix))
            for obj, expr in programs.items():
                table = predictions(expr)
                for before, action, after in prefix:
                    if action == obj:
                        self.assertEqual(table[before], after)
        self.assertEqual(report["player"]["result"], "WIN")


if __name__ == "__main__":
    unittest.main()
