"""Разведка, проверка ручных гипотез или игра в терминале."""

import argparse

from game import FAMILIES, Game, generate_world


def board(game):
    # Путь по пустым клеткам бесплатный, координаты нужны только для показа.
    cells = [["·"] * 7 for _ in range(7)]
    cells[3][3] = "@"
    if game.test:
        positions = [(0, 3), (3, 0), (3, 6), (6, 3)]
    else:
        positions = [(0, 1), (0, 3), (0, 5), (2, 0), (2, 6), (4, 0), (4, 6), (6, 1), (6, 5)]
    for obj, (row, col) in zip(game.objects, positions):
        cells[row][col] = obj
    return "\n".join(" ".join(row) for row in cells)


def describe(state):
    if isinstance(state, str):
        return state
    items = ("X" if state.x else "") + ("Y" if state.y else "")
    return f"HP {state.hp}/5   предметы {items or '—'}"


def play(game):
    actions = " ".join(game.objects) + ("" if game.test else " RESET")
    while game.remaining:
        try:
            action = input(f"Ход [{actions}] или Q для выхода > ").strip().upper()
            if action == "Q":
                return
            result = game.step(action)
        except ValueError as error:
            print(error)
            continue
        except EOFError:
            return
        print(describe(result), "  осталось действий", game.remaining)
        if result in ("WIN", "LOSE"):
            if game.test:
                return
            if game.remaining:
                print("Введите RESET для новой партии.")
    print("Бюджет действий исчерпан.")


def try_hypotheses(game, data):
    from hypotheses import check_hypotheses

    # По журналу выбираем объект, который без предметов отнял 2 HP.
    empty = data["empty"]
    obj = min(empty, key=lambda name: empty[name].hp)
    print(
        f"\nОбъект {obj} при HP=3. Без предметов → {empty[obj].hp}, с X и Y → {data['full'][obj].hp}."
    )
    print("Когда он лечит на 2, а когда наносит 2 урона?")

    heal = "(min(5, hp + 2), x, y)"
    damage = "('LOSE' if hp <= 2 else (hp - 2, x, y))"
    candidates = {
        "Есть X": f"{heal} if x else {damage}",
        "Есть Y": f"{heal} if y else {damage}",
        "Есть хотя бы один предмет": f"{heal} if x or y else {damage}",
    }
    active, _ = check_hypotheses(obj, candidates, game.history)
    print("После разведки подходят", len(active), "гипотезы.")

    # Проверим X и Y по отдельности. Прогнозы печатаем до взаимодействия.
    for item in ("x", "y"):
        if game.state != data["start"]:
            game.step("RESET")
        pickup = next(name for name, state in empty.items() if getattr(state, item))
        game.step(pickup)
        print(f"\nОпыт {pickup} → {obj}. Перед проверкой", describe(game.state))
        for name, table in active.items():
            print(f"  {name} → {describe(table[game.state])}")
        print("Наблюдение →", describe(game.step(obj)))
        previous = active
        active, _ = check_hypotheses(obj, candidates, game.history)
        for name in previous:
            if name not in active:
                print("Опровергнута гипотеза «" + name + "»")

    print("\nОсталось гипотез", len(active))
    for name in active:
        print(f"  «{name}» — {candidates[name]}")
    print("Осталось действий", game.remaining)


def main():
    parser = argparse.ArgumentParser(description="Mystery Grid")
    parser.add_argument(
        "mode", choices=("scout", "hypotheses", "lab", "test"), nargs="?", default="scout"
    )
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--family", choices=FAMILIES, default="structured")
    args = parser.parse_args()

    game = Game(generate_world(args.seed, args.family), test=args.mode == "test")
    print(board(game))
    print("Старт @  ", describe(game.state), "  бюджет", game.remaining)
    if args.mode in ("lab", "test"):
        play(game)
        return

    from scout import scout

    data = scout(game)
    if args.mode == "hypotheses":
        try_hypotheses(game, data)
        return
    print("\n1. Каждый объект с пустым инвентарём")
    for obj, state in data["empty"].items():
        print(obj, "→", describe(state))
    print("\n2. Два самых сильных эффекта с обоими предметами")
    for obj, state in data["full"].items():
        print(obj, "→", describe(state))
    print("\n3. Проверка выхода при полном здоровье")
    print(game.history[-3][1], "→", game.history[-2][1], "→", data["exit_result"])
    print(f"После сброса потрачено {len(game.history)} действий, осталось {game.remaining}.")


if __name__ == "__main__":
    main()
