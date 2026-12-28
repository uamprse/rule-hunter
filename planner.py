"""Выбор эксперимента по прогнозам равновероятных версий мира."""

from collections import Counter, deque
from functools import cache
from math import log2

from game import State
from hypotheses import STATES
from synthesis import table


def paths_from(state, seen, objects, remaining):
    """По известным переходам ищем кратчайшие пути, оставляя ход на опыт."""
    paths = {state: []}
    queue = deque([state])
    while queue:
        start = queue.popleft()
        if len(paths[start]) + 1 >= remaining:
            continue
        for action in ("RESET", *objects):
            end = State() if action == "RESET" else seen.get((start, action))
            if isinstance(end, State) and end not in paths:
                paths[end] = paths[start] + [action]
                queue.append(end)
    return paths


def outcomes(worlds, obj, state):
    return tuple(table(w[obj])[state] for w in worlds)


def entropy(values):
    counts = Counter(values)
    return sum(n / len(values) * log2(len(values) / n) for n in counts.values())


def information(left, right):
    """Одна позиция в обоих списках соответствует одной и той же версии мира."""
    return entropy(left) + entropy(right) - entropy(list(zip(left, right)))


def choose(game, worlds, strategy, rng):
    if strategy not in ("random", "local", "epig"):
        raise ValueError(f"Неизвестная стратегия: {strategy}")
    seen = {(s, o): end for s, o, end in game.history if o != "RESET"}
    paths = paths_from(game.state, seen, game.objects, game.remaining)
    options = [(o, s) for o in game.objects for s in STATES if s in paths and (s, o) not in seen]
    if not options or not game.remaining:
        return None

    # Если все версии согласны, наблюдение не изменит прогноз. Знаменатель остаётся общим.
    disputed = {}
    for o in game.objects:
        for s in STATES:
            answers = outcomes(worlds, o, s)
            if len(set(answers)) > 1:
                disputed[o, s] = answers

    @cache
    def gains(obj, answers):
        if not answers:
            return 0.0, 0.0
        local = total = 0.0
        for (other, _), predictions in disputed.items():
            bits = information(answers, predictions)
            total += bits
            if other == obj:
                local += bits
        return local / len(STATES), total / (len(STATES) * len(game.objects))

    def priority(pair):
        local, epig = gains(pair[0], disputed.get(pair))
        cost = len(paths[pair[1]]) + 1
        gain = epig if strategy == "epig" else local
        return round(gain / cost, 12), -cost

    if strategy == "random":
        chosen = rng.choice(options)
        reason = "Случайная непроверенная пара в пределах бюджета"
    elif any(pair in disputed for pair in options):
        chosen = max(options, key=priority)
        scope = "по всему миру" if strategy == "epig" else "по объекту"
        reason = f"Максимальный прирост информации {scope} на одно действие"
    else:
        counts = Counter(o for _, o in seen)
        chosen = min(options, key=lambda pair: (counts[pair[0]], len(paths[pair[1]])))
        reason = "Нет спорных прогнозов в пределах бюджета. Ищем контрпример."

    obj, state = chosen
    local, epig = gains(obj, disputed.get(chosen))
    return {
        "obj": obj,
        "path": paths[state] + [obj],
        "local": local,
        "epig": epig,
        "reason": reason,
    }
