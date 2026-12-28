import unittest
from itertools import product

from game import FAMILIES, Game, Rule, State, generate_world, transition
from scout import scout


def all_worlds():
    """По одному примеру на каждое сочетание четырёх ключей и двух порогов."""
    worlds = {}
    for seed in range(512):
        world = generate_world(seed, "independent")
        keys = sorted((r.value, r.key) for r in world.values() if r.kind == "hp" and r.key)
        threshold = next(r.value for r in world.values() if r.kind == "exit")
        worlds.setdefault((tuple(keys), threshold), world)
        if len(worlds) == 32:
            break
    return worlds


class GameTests(unittest.TestCase):
    def test_families(self):
        for family in FAMILIES:
            for seed in range(20):
                world = generate_world(seed, family)
                self.assertEqual(world, generate_world(seed, family))
                keys = [r.key for r in world.values() if r.kind == "hp" and r.key]
                self.assertEqual(len(keys), 4)
                if family == "structured":
                    self.assertEqual(len(set(keys)), 1)
                if family == "exception":
                    self.assertIn(keys.count("X"), (1, 3))
        with self.assertRaises(ValueError):
            generate_world(0, "unknown")

    def test_effects(self):
        rule = Rule("hp", 2, "X")
        self.assertEqual(transition(State(3), rule), State(1))
        self.assertEqual(transition(State(4, True), rule), State(5, True))
        self.assertEqual(transition(State(2), rule), "LOSE")
        self.assertEqual(transition(State(3), Rule("exit", 4)), State(3))
        self.assertEqual(transition(State(4), Rule("exit", 4)), "WIN")
        self.assertEqual(transition(State(3, True), Rule("toggle", key="X")), State())

    def test_budget_and_reset(self):
        world = generate_world(1)
        game = Game(world)
        damage = next(obj for obj, rule in world.items() if rule == Rule("hp", -1))
        for _ in range(3):
            game.step(damage)
        self.assertEqual(game.state, "LOSE")
        with self.assertRaises(ValueError):
            game.step(damage)
        self.assertEqual(game.step("RESET"), State())
        self.assertEqual(game.remaining, 46)
        for _ in range(46):
            game.step("RESET")
        with self.assertRaises(ValueError):
            game.step("RESET")

    def test_level_restrictions(self):
        game = Game(generate_world(1), test=True)
        self.assertEqual(len(game.objects), 4)
        with self.assertRaises(ValueError):
            game.step("RESET")
        with self.assertRaises(ValueError):
            game.step("Z")
        self.assertEqual(game.remaining, 3)

    def test_all_32_worlds(self):
        worlds = all_worlds()
        self.assertEqual(len(worlds), 32)
        for case, world in worlds.items():
            with self.subTest(case=case):
                # Из старта любой активный вход достижим максимум за четыре шага.
                states = {State()}
                for _ in range(4):
                    for state in states.copy():
                        for rule in world.values():
                            result = transition(state, rule)
                            if isinstance(result, State):
                                states.add(result)
                self.assertEqual(len(states), 20)

                lab = Game(world)
                data = scout(lab)
                self.assertEqual((len(lab.history), lab.remaining, lab.state), (18, 32, State()))
                self.assertEqual(data["start"], State())
                self.assertEqual(tuple(data["empty"]), lab.objects)
                for i, obj in enumerate(lab.objects):
                    result = transition(State(), world[obj])
                    self.assertEqual(data["empty"][obj], result)
                    self.assertEqual(lab.history[2 * i], (State(), obj, result))
                    self.assertEqual(lab.history[2 * i + 1], (result, "RESET", State()))

                # Перебираем планы длиной до трёх действий, не продолжая терминальные.
                wins = []
                objects = Game(world, test=True).objects
                for length in (1, 2, 3):
                    for plan in product(objects, repeat=length):
                        game = Game(world, test=True)
                        for action in plan:
                            if game.step(action) in ("WIN", "LOSE"):
                                break
                        if game.state == "WIN" and len(game.history) == length:
                            wins.append(plan)
                self.assertEqual(len(wins), 1)
                self.assertEqual(len(wins[0]), 3)


if __name__ == "__main__":
    unittest.main()
