"""Начальная разведка. Каждую букву проверяем из одного и того же состояния."""

from typing import TypedDict

from game import Game, State


class Observations(TypedDict):
    start: State
    empty: dict[str, State]


def scout(game: Game) -> Observations:
    if game.test or game.history:
        raise ValueError("Разведка начинается в новой лаборатории")

    start = game.state
    empty = {}
    for obj in game.objects:
        empty[obj] = game.step(obj)
        game.step("RESET")
    return {"start": start, "empty": empty}
