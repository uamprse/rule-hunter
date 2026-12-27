"""Граф исследования мира и журнал экспериментов."""

from math import log2
from random import Random
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from beliefs import Beliefs
from game import State
from hypotheses import STATES
from planner import choose
from scout import scout
from synthesis import prepare


def label(s):
    if isinstance(s, str):
        return s
    return f"HP {s.hp} · {('X' if s.x else '') + ('Y' if s.y else '') or '∅'}"


def display(game, beliefs, plan=None, forecast=None, action=""):
    """Кадр интерфейса содержит только то, что известно исследователю."""
    seen = {(s, o) for s, o, _ in game.history}

    def entropy(s, o):
        if (s, o) in seen:
            return 0
        dist = beliefs.forecast(o, s)
        if dist:
            return -sum(p * log2(p) for p in dist.values() if p)

    obj = plan["obj"] if plan else ""
    reason = plan["reason"] if plan else ""
    if plan and len(plan["path"]) > 1:
        reason = f"Подготовка к опыту с {obj}. Путь: " + " → ".join(plan["path"])
    return dict(
        step=len(game.history),
        state=label(game.state),
        obj=obj,
        action=action,
        before=label(game.history[-1][0]) if action else label(game.state),
        forecast=" / ".join(f"{label(k)} ({p:.0%})" for k, p in (forecast or {}).items()),
        after=label(game.state),
        reason=reason,
        local=plan["local"] if plan else None,
        **{"global": plan["global"] if plan else None},
        hypotheses=beliefs.programs(obj) if obj else [],
        heat=[[entropy(s, o) for o in game.objects] for s in STATES],
        observed=[[(s, o) in seen for o in game.objects] for s in STATES],
    )


class Progress(TypedDict):
    step: int


def research(game, strategy, ask, seed, show=False):
    """Возвращает инструкцию игроку и историю исследования."""
    rng = Random(seed)
    trace, frames, snapshots = [], [], {}
    beliefs = None
    templates = []
    count = 0

    def snapshot():
        snapshots[len(game.history)] = {
            obj: programs[0] for obj in game.objects if (programs := beliefs.programs(obj))
        }

    def start(_):
        scout(game)
        return {"step": len(game.history)}

    def synthesize(_):
        nonlocal beliefs, templates
        local, templates = prepare(game, ask, strategy in ("shared", "epig"))
        beliefs = Beliefs(local, templates)
        snapshot()
        if show:
            frames.append(display(game, beliefs))
        return {"step": len(game.history)}

    def experiment(_):
        nonlocal count
        policy = "explore" if strategy != "random" and count % 5 == 4 else strategy
        args = game.state, game.history, game.remaining, beliefs.models
        plan = choose(*args, policy, rng)
        different = False
        if plan and policy == "epig":
            other = choose(*args, "shared", rng)
            different = (plan["obj"], plan["target"]) != (other["obj"], other["target"])
        # Все переходы до последнего шага уже есть в журнале.
        path = plan["path"] if plan else ["RESET"]
        for i, action in enumerate(path):
            before = game.state
            forecast = {State(): 1} if action == "RESET" else beliefs.forecast(action, before)
            after = game.step(action)
            probe = plan and i == len(path) - 1
            if probe:
                count += 1
                beliefs.observe(before, action, after)
            step = len(game.history)
            repaired = []
            if step == 40:
                snapshot()
            if step in (40, 50):
                repaired = beliefs.repair(game.history, ask)
            event = {
                "step": step,
                "before": label(before),
                "action": action,
                "after": label(after),
                "predictions": {label(k): round(p, 5) for k, p in forecast.items()},
                "probe": bool(probe),
                "different": bool(probe and different),
                "weights": [round(w, 5) for w, _ in beliefs.models],
                "repair": repaired,
            }
            if plan:
                event.update(
                    obj=plan["obj"],
                    target=label(plan["target"]),
                    local=plan["local"],
                    epig=plan["global"],
                    reason=plan["reason"],
                )
            trace.append(event)
            if show:
                current = dict(plan, path=path[i:]) if plan else None
                frames.append(display(game, beliefs, current, forecast, action))
            if repaired and step < 50:
                break
        return {"step": len(game.history)}

    def freeze(_):
        snapshot()
        return {"step": len(game.history)}

    graph = StateGraph(Progress)
    graph.add_sequence([start, synthesize, experiment])
    graph.add_edge(START, "start")
    graph.add_node("freeze", freeze)
    graph.add_conditional_edges(
        "experiment", lambda s: "experiment" if s["step"] < 50 else "freeze"
    )
    graph.add_edge("freeze", END)
    graph.compile().invoke({"step": 0}, {"recursion_limit": 60})
    # В оценке участвует лучшая гипотеза, игроку передаём ещё и вторую.
    manual = {o: " OR ".join(beliefs.programs(o)[:2]) for o in game.objects if beliefs.programs(o)}
    return {
        "snapshots": snapshots,
        "frames": frames,
        "trace": trace,
        "templates": templates,
        "manual": manual,
    }
