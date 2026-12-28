"""Версия мира задаёт по одной исполняемой программе для каждого объекта."""

import json
from collections import Counter
from functools import lru_cache

from hypotheses import predictions

LANGUAGE = (
    "A deterministic game. Each object maps (hp,x,y) to a new (hp,x,y) or terminal 'WIN' or "
    "'LOSE'. hp is an integer 1..5, x and y are booleans. States are fully observable. An "
    "expression must be valid on ALL 20 states. Use a single Python expression with hp,x,y, "
    "tuples of 3, integers, True, False, 'WIN', 'LOSE', if/else, + - * %, == != < > <= >=, "
    "not and or, min(a,b), max(a,b). No custom names, assignments, attributes, chained "
    "comparisons or helper functions. A value of hp outside 1..5 is invalid. No automatic "
    "corrections. Preserve all unchanged fields. Prefer simplest explanations; no memorizing "
    "individual examples."
)


def describe(s):
    if isinstance(s, str):
        return s
    return [s.hp, s.x, s.y]


def observations(history):
    records = {}
    for start, obj, end in history:
        if obj != "RESET":
            entry = [describe(start), describe(end)]
            group = records.setdefault(obj, [])
            if entry not in group:
                group.append(entry)
    return json.dumps(records, separators=(",", ":"))


def world_prompt(history):
    return (
        LANGUAGE
        + """
Infer up to SIX distinct possible worlds from the before/after pairs below.
Each world must explain EVERY observation. Give exactly one expression per object A to I.
Consider simple mechanisms that several objects may share, exceptions, and alternative
conditions for effects that are still ambiguous. Vary predictions on unobserved inputs.
Return a JSON object {"worlds":[{"A":"expression", ..., "I":"expression"}, ...]}.
Observations: """
        + observations(history)
    )


@lru_cache(maxsize=1024)
def table(expr):
    return predictions(expr)


def propose(game, ask):
    candidates = ask(world_prompt(game.history))["worlds"]
    worlds = []
    signatures = set()
    for world in candidates[:6]:
        if set(world) != set(game.objects):
            continue
        try:
            tables = {o: table(world[o]) for o in game.objects}
        except ValueError:
            continue
        if any(tables[o][s] != end for s, o, end in game.history if o != "RESET"):
            continue
        signature = tuple(tuple(t.values()) for t in tables.values())
        if signature not in signatures:
            worlds.append(world)
            signatures.add(signature)
    return worlds


def programs(worlds, obj):
    """Равнозначные выражения голосуют за одно правило."""
    examples, votes = {}, Counter()
    for world in worlds:
        expr = world[obj]
        behavior = tuple(table(expr).values())
        votes[examples.setdefault(behavior, expr)] += 1
    return [expr for expr, _ in votes.most_common()]
