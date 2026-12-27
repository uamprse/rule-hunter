"""Общая разведка в лаборатории. Три этапа занимают 29 действий."""

from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from game import Game, State


class Observations(TypedDict, total=False):
    start: State
    empty: dict[str, State]
    full: dict[str, State]
    exit_result: str


def scout(game: Game) -> Observations:
    if game.test or game.history:
        raise ValueError("Разведка начинается в новой лаборатории")

    def scan(_):
        empty = {}
        for obj in game.objects:
            empty[obj] = game.step(obj)
            game.step("RESET")
        return {"empty": empty}

    def compare(data):
        empty = data["empty"]
        items = [obj for obj, s in empty.items() if s.x or s.y]
        strongest = sorted(empty, key=lambda obj: -abs(empty[obj].hp - data["start"].hp))
        full = {}
        for obj in strongest[:2]:
            for item in items:
                game.step(item)
            full[obj] = game.step(obj)
            game.step("RESET")
        return {"full": full}

    def check_exit(data):
        empty = data["empty"]
        healing = max(empty, key=lambda obj: empty[obj].hp)
        candidate = next(obj for obj, s in empty.items() if s == data["start"])
        game.step(healing)
        result = game.step(candidate)
        game.step("RESET")
        return {"exit_result": result}

    graph = StateGraph(Observations)
    graph.add_sequence([scan, compare, check_exit])
    graph.add_edge(START, "scan")
    graph.add_edge("check_exit", END)
    return graph.compile().invoke({"start": game.state})
