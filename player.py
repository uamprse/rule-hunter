"""Прохождение тестового уровня по инструкции исследователя."""

import json

from game import Game, Rule


def oracle_rule(rule: Rule) -> str:
    """Эталон для отдельного контрольного запуска."""
    if rule.kind == "exit":
        return f"'WIN' if hp >= {rule.value} else (hp, x, y)"
    if rule.kind == "toggle":
        return "(hp, not x, y)" if rule.key == "X" else "(hp, x, not y)"
    if rule.kind != "hp":
        raise ValueError(f"Неизвестный тип правила: {rule.kind}")

    def shift(k):
        if k >= 0:
            return f"(min(5, hp + {k}), x, y)"
        return f"('LOSE' if hp <= {-k} else (hp - {-k}, x, y))"

    if not rule.key:
        return shift(rule.value)
    return f"{shift(rule.value)} if {rule.key.lower()} else {shift(-rule.value)}"


def play(world, rules, ask):
    """Один запрос, один план, без обратной связи во время исполнения."""
    game = Game(world, test=True)
    start_hp = game.state.hp
    objects = list(game.objects)
    if rules == "oracle":
        manual = {obj: oracle_rule(world[obj]) for obj in objects}
    else:
        manual = {obj: rules[obj] for obj in objects if obj in rules}

    prompt = f"""Reach WIN in at most three actions. No RESET. You get one attempt.
Each action selects one available object. Repetition is allowed.
Start: hp={start_hp}, x=False, y=False.
Available objects: {json.dumps(objects)}
The manual gives Python expressions for the next (hp, x, y) or terminal 'WIN'/'LOSE'.
The manual can be imperfect. When there are alternative expressions per object (separated by OR), they are ordered from most to least supported. Aim for a plan that works across plausible combinations. If no plan seems guaranteed, still try your best.
Manual: {json.dumps(manual)}
Return only a JSON object with a "plan" field containing an array of 1 to 3 object names."""
    response = ask(prompt, kind="plan")
    plan = response.get("plan") if isinstance(response, dict) else None
    if not isinstance(plan, list) or not all(isinstance(obj, str) for obj in plan):
        plan = []
    result = "INVALID"
    if 1 <= len(plan) <= game.remaining and all(obj in objects for obj in plan):
        result = "LIMIT"
        for obj in plan:
            outcome = game.step(obj)
            if outcome in ("WIN", "LOSE"):
                result = outcome
                break
    return {
        "objects": objects,
        "start": f"HP {start_hp} · ∅",
        "plan": plan,
        "result": result,
        "rules": manual,
    }
