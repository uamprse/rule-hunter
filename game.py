"""Mystery Grid. Одно действие — одно взаимодействие с объектом."""

from dataclasses import dataclass
from random import Random

FAMILIES = ("structured", "exception", "independent")


@dataclass(frozen=True)
class State:
    hp: int = 3
    x: bool = False
    y: bool = False


@dataclass(frozen=True)
class Rule:
    kind: str  # hp, toggle или exit
    value: int = 0  # изменение HP или порог победы
    key: str | None = None  # X, Y или отсутствие условия


def generate_world(seed: int, family: str = "structured") -> dict[str, Rule]:
    """Лаборатория и тестовый уровень используют один набор правил."""
    rng = Random(seed)
    if family == "independent":
        keys = [rng.choice("XY") for _ in range(4)]
    elif family in ("structured", "exception"):
        common = rng.choice("XY")
        keys = [common] * 4
        if family == "exception":
            keys[rng.randrange(4)] = "Y" if common == "X" else "X"
    else:
        raise ValueError(f"Неизвестное семейство: {family}")

    rules = [
        Rule("hp", 1),
        Rule("hp", -1),
        Rule("toggle", key="X"),
        Rule("toggle", key="Y"),
        Rule("exit", rng.choice([4, 5])),
    ]
    for k, key in zip((1, -1, 2, -2), keys):
        rules.append(Rule("hp", k, key))
    rng.shuffle(rules)
    return dict(zip("ABCDEFGHI", rules))


def transition(state: State, rule: Rule) -> State | str:
    """Вычисляет исход действия без изменения состояния игры."""
    hp, x, y = state.hp, state.x, state.y
    if rule.kind == "exit":
        return "WIN" if hp >= rule.value else state
    if rule.kind == "toggle":
        return State(hp, not x, y) if rule.key == "X" else State(hp, x, not y)
    if rule.kind != "hp":
        raise ValueError(f"Неизвестное правило: {rule.kind}")

    delta = rule.value
    if (rule.key == "X" and not x) or (rule.key == "Y" and not y):
        delta = -delta
    hp += delta
    return "LOSE" if hp <= 0 else State(min(hp, 5), x, y)


class Game:
    def __init__(self, world: dict[str, Rule], *, test: bool = False):
        self.test = test
        self._start = State()
        self._rules = world.copy()
        if test:
            threshold = next(r.value for r in world.values() if r.kind == "exit")
            self._start = State(threshold - 1)
            self._rules = {
                name: r
                for name, r in world.items()
                if r.kind in ("toggle", "exit") or (r.kind == "hp" and r.key and r.value == 1)
            }
        self.objects = tuple(sorted(self._rules))
        self.state = self._start
        self.remaining = 3 if test else 50
        self.history = []

    def step(self, action: str) -> State | str:
        if self.remaining == 0:
            raise ValueError("Бюджет действий исчерпан")
        if action == "RESET":
            if self.test:
                raise ValueError("В тесте нет сброса")
            result = self._start
        else:
            if not isinstance(self.state, State):
                raise ValueError("Партия завершена")
            if action not in self._rules:
                raise ValueError(f"Объект {action} недоступен")
            result = transition(self.state, self._rules[action])

        self.history.append((self.state, action, result))
        self.state = result
        self.remaining -= 1
        return result
