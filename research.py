"""Разведка, проверка версий мира и передача инструкции игроку."""

from collections import Counter
from random import Random
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from game import State
from hypotheses import STATES
from planner import choose, entropy, outcomes
from scout import scout
from synthesis import programs, propose, table

MAX_BATCHES = 4  # Оставляем пятый запрос игроку.


def label(s):
    if isinstance(s, str):
        return s
    return f"HP {s.hp} · {('X' if s.x else '') + ('Y' if s.y else '') or '∅'}"


def display(game, worlds, event):
    seen = {(s, o) for s, o, _ in game.history}

    def uncertainty(s, o):
        if (s, o) in seen:
            return 0
        if worlds:
            return entropy(outcomes(worlds, o, s))

    return dict(
        **event,
        state=label(game.state),
        hypotheses=programs(worlds, event["obj"]) if event.get("obj") else [],
        heat=[[uncertainty(s, o) for o in game.objects] for s in STATES],
        observed=[[(s, o) in seen for o in game.objects] for s in STATES],
    )


class Progress(TypedDict):
    step: int


def research(game, strategy, ask, seed, show=False):
    rng = Random(seed)
    trace, frames = [], []
    worlds = []
    last_batch = []
    batches = 0

    def start(_):
        scout(game)
        return {"step": len(game.history)}

    def generate(_):
        nonlocal worlds, batches, last_batch
        worlds = propose(game, ask)
        if worlds:
            last_batch = worlds
        batches += 1
        if trace:
            trace[-1].update(regenerated=True, versions=len(worlds))
        if show:
            if trace:
                frames[-1] = display(game, worlds, trace[-1])
            else:
                frames.append(
                    display(game, worlds, {"step": len(game.history), "versions": len(worlds)})
                )
        return {"step": len(game.history)}

    def experiment(_):
        nonlocal worlds
        plan = choose(game, worlds, strategy, rng)
        path = plan["path"] if plan else ["RESET"]
        for i, action in enumerate(path):
            before = game.state
            predictions = (State(),) if action == "RESET" else outcomes(worlds, action, before)
            forecast = " / ".join(
                f"{label(end)} ({n / len(predictions):.0%})"
                for end, n in Counter(predictions).items()
            )
            after = game.step(action)
            probe = action != "RESET" and i == len(path) - 1
            previous = worlds
            if probe:
                worlds = [w for w in worlds if table(w[action])[before] == after]
            event = {
                "step": len(game.history),
                "action": action,
                "before": label(before),
                "after": label(after),
                "forecast": forecast,
                "probe": probe,
                "previous": len(previous),
                "versions": len(worlds),
            }
            if plan:
                reason = plan["reason"] if probe else "Подготовка к опыту. " + " → ".join(path[i:])
                event.update(obj=plan["obj"], reason=reason, local=plan["local"], epig=plan["epig"])
            trace.append(event)
            if show:
                frame = display(game, worlds, event)
                if worlds and len(worlds) < len(previous):
                    frame["transfer"] = [
                        o
                        for o in game.objects
                        if o != action and len(programs(worlds, o)) < len(programs(previous, o))
                    ]
                frames.append(frame)
        return {"step": len(game.history)}

    def after_experiment(state):
        if not worlds and batches < MAX_BATCHES:
            return "generate"
        return "experiment" if state["step"] < 50 else END

    graph = StateGraph(Progress)
    graph.add_sequence([start, generate])
    graph.add_node("experiment", experiment)
    graph.add_conditional_edges("generate", lambda s: "experiment" if s["step"] < 50 else END)
    graph.add_edge(START, "start")
    graph.add_conditional_edges("experiment", after_experiment)
    graph.compile().invoke({"step": 0}, {"recursion_limit": 60})
    # Если опровергнуты все версии, у отдельных объектов могут остаться верные правила.
    manual = {}
    for obj in game.objects:
        for expr in programs(worlds or last_batch, obj):
            if all(table(expr)[s] == end for s, o, end in game.history if o == obj):
                manual[obj] = expr
                break
    return {"trace": trace, "frames": frames, "manual": manual, "batches": batches}
