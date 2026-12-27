"""Выбор следующего эксперимента с учётом затрат на подготовку."""

from collections import Counter, deque
from functools import cache
from math import log2

from game import State
from hypotheses import STATES


def _paths(state, seen, objects, remaining):
    """Поиск в ширину. Оставляем одно действие на сам эксперимент."""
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


def _pattern(models, obj, state):
    """Для энтропии важны совпадения исходов. Нумеруем их в порядке появления."""
    labels = {}
    versions = []
    for _, by_obj in models:
        if not by_obj[obj]:
            return ()  # пока нет модели
        version = []
        for p, table in by_obj[obj]:
            outcome = labels.setdefault(table[state], len(labels))
            version.append((p, outcome))
        versions.append(tuple(version))
    return tuple(versions) if len(labels) > 1 else ()


def _information(weights, first, second, same_object):
    """Взаимная информация двух прогнозов в битах."""
    joint = Counter()
    for weight, left, right in zip(weights, first, second):
        if same_object:
            # Одна и та же программа предсказывает оба исхода.
            for (p, x), (_, y) in zip(left, right):
                joint[x, y] += weight * p
        else:
            # Внутри версии мира выбор программ разных объектов независим.
            for p, x in left:
                for q, y in right:
                    joint[x, y] += weight * p * q
    px, py = Counter(), Counter()
    for (x, y), p in joint.items():
        px[x] += p
        py[y] += p
    return max(0.0, sum(p * log2(p / (px[x] * py[y])) for (x, y), p in joint.items() if p > 0))


def choose(state, history, remaining, models, strategy, rng):
    """Вернуть кратчайший известный путь с проверкой в конце, либо None."""
    if strategy not in ("random", "local", "shared", "epig", "explore"):
        raise ValueError(f"Неизвестная стратегия: {strategy}")
    if remaining < 1 or not models:
        return None
    objects = sorted(models[0][1])
    seen = {(s, obj): end for s, obj, end in history if obj != "RESET"}
    paths = _paths(state, seen, objects, remaining)
    options = [(obj, s) for obj in objects for s in STATES if s in paths and (s, obj) not in seen]
    if not options:
        return None

    # Если программы одинаково группируются по исходам, взаимная информация совпадает.
    weights = [w for w, _ in models]
    patterns = {
        (obj, s): _pattern(models, obj, s)
        for obj in objects
        for s in STATES
        if (s, obj) not in seen
    }
    counts = Counter((obj, pat) for (obj, _), pat in patterns.items() if pat)

    @cache
    def gains(obj, pattern):
        local = other = 0.0
        if pattern:
            for (name, target), count in counts.items():
                if name == obj:
                    local += count * _information(weights, pattern, target, True)
                elif len(models) > 1:
                    other += count * _information(weights, pattern, target, False)
        # У проверенных пар и пар без модели вклад нулевой, знаменатель фиксирован.
        return local / len(STATES), (local + other) / (len(STATES) * len(objects))

    def priority(pair):
        obj, s = pair
        local, total = gains(obj, patterns[pair])
        score = total * len(objects) if strategy == "epig" else local
        cost = len(paths[s]) + 1
        return round(score / cost, 12), -cost

    def exploration(pair):
        obj, s = pair
        known = [old for old, name in seen if name == obj]
        adjacent = any((s.hp != t.hp) + (s.x != t.x) + (s.y != t.y) == 1 for t in known)
        has_model = all(by_obj[obj] for _, by_obj in models)
        return has_model, len(known), not adjacent, len(paths[s])

    if strategy in ("local", "shared", "epig"):
        chosen = max(options, key=priority)
        if priority(chosen)[0] == 0:
            strategy = "explore"
    if strategy == "random":
        chosen = rng.choice(options)
        reason = "Случайная непроверенная пара в пределах бюджета"
    elif strategy == "explore":
        chosen = min(options, key=exploration)
        reason = "Поиск контрпримера для слабо изученного объекта"
    else:
        scope = "по всей таблице" if strategy == "epig" else "по объекту"
        reason = f"Максимальный прирост информации {scope} на одно действие"
    obj, s = chosen
    local, total = gains(obj, patterns[chosen])
    return {
        "obj": obj,
        "target": s,
        "path": paths[s] + [obj],
        "local": local,
        "global": total,
        "reason": reason,
    }
