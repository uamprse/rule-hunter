"""Генерация локальных гипотез и общих правил по наблюдениям."""

import json

from hypotheses import check_hypotheses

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


def local_proposals(history, ask):
    prompt = (
        LANGUAGE
        + (
            "\n"
            "Infer plausible programs for EACH object from before/after pairs. Return "
            '{"objects":{"A":["expr","expr",...],...}} for all objects. Give up to FIVE behaviorally '
            "distinct explanations per object, in best-first order. First three should be diverse "
            "plausible simple mechanisms. Include alternatives that account for changes when one "
            "observable varies but others stay constant. When a behavior reverses, propose different "
            "explanations for what triggers the reversal. For every object check every observed "
            "transition. Do not copy expressions that disagree with the observations.\n"
        )
        + observations(history)
    )
    return ask(prompt)["objects"]


def valid(obj, expressions, history):
    return check_hypotheses(obj, {e: e for e in expressions if isinstance(e, str)}, history)[0]


def shared_proposals(history, local, ask):
    prompt = (
        LANGUAGE
        + (
            "\n"
            "Find TWO different shared mechanisms that can explain a salient relation across "
            "objects. Look for an informative pair of objects with multiple observed contexts and "
            "related but different effects. Pick two source objects with evidence in multiple "
            "contexts. For each mechanism select one existing program PER SOURCE EXACTLY as given "
            "(may be different for the two sources). Transfer this relation to other objects by "
            "analogical changes of parameters, including plausible transfers to objects only seen "
            "once. Include all compatible transfers. The two mechanisms should disagree on "
            "unobserved inputs, using different underlying dependencies. Never contradict an "
            "observation. Your output schema:\n"
            '{"templates":[{"rule":"one short '
            'description","sources":["letter","letter"],"objects":{"letter":"expression", ...}}, ...]}\n'
            "Only include participants in each shared mechanism. Include its two sources plus at "
            "least one new object. Return concrete executable expressions, no placeholders.\n"
            "Pairs: "
        )
        + observations(history)
        + "\nCandidates: "
        + json.dumps(local)
    )
    return ask(prompt, kind="templates").get("templates", [])[:2]


def prepare(game, ask, shared):
    """Собирает начальный набор гипотез после разведки."""
    history = game.history
    raw = local_proposals(history, ask)
    local = {o: list(valid(o, raw.get(o, []), history))[:5] for o in game.objects}
    if not shared:
        return local, []
    templates = []
    for template in shared_proposals(history, local, ask):
        bindings = {}
        sources = set(template["sources"])
        for obj, expr in template["objects"].items():
            if obj not in local:
                continue
            table = valid(obj, [expr], history).get(expr)
            if table is None:
                continue
            if obj in sources and table not in valid(obj, local[obj], history).values():
                continue
            bindings[obj] = expr
        if len(sources) >= 2 and sources < set(bindings):
            templates.append(
                {"rule": template["rule"], "sources": sorted(sources), "objects": bindings}
            )
    # Общие правила первыми занимают места в списке из пяти гипотез.
    for obj, expressions in local.items():
        linked = [t["objects"][obj] for t in templates if obj in t["objects"]]
        chosen = list(valid(obj, linked + expressions, history).values())[:5]
        local[obj] = [
            expr for expr, table in valid(obj, expressions, history).items() if table in chosen
        ]
        if not local[obj]:
            local[obj] = list(valid(obj, linked, history))
    return local, templates
