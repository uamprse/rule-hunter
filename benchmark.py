"""Сравнение стратегий на шести мирах с бюджетом в 50 действий."""

import argparse
import csv
import os
from pathlib import Path
from statistics import mean

from game import FAMILIES, Game, generate_world, transition
from hypotheses import STATES, predictions
from model import DEFAULT_API_MODEL, Model
from player import play
from research import research

CASES = {
    101: "structured",
    102: "structured",
    103: "exception",
    104: "exception",
    105: "independent",
    106: "independent",
}
STRATEGIES = ("random", "local", "epig")
RESULTS = Path(__file__).parent / "results"


def score(world, programs, history):
    """Для объектов без гипотез засчитываются только уже известные переходы."""
    hits, core = [], []
    for obj, rule in world.items():
        table = (
            predictions(programs[obj])
            if obj in programs
            else {s: end for s, action, end in history if action == obj}
        )
        count = sum(table.get(s) == transition(s, rule) for s in STATES)
        hits.append(count)
        if rule.kind == "hp" and rule.key:
            core.append(count)
    return {"core": sum(core) / 80, "total": sum(hits) / 180, "exact": hits.count(20)}


def run(seed, family, strategy, show=False, ask=None):
    if ask is None:
        ask = Model()
    world = generate_world(seed, family)
    game = Game(world)
    result = research(game, strategy, ask, seed, show)
    scores = score(world, result["manual"], game.history)
    player = play(world, result["manual"], ask)
    return dict(
        seed=seed,
        family=family,
        strategy=strategy,
        score=scores,
        player=player,
        calls=ask.calls,
        **result,
    )


def evaluate():
    rows = []
    blind = oracle = 0
    for seed, family in CASES.items():
        world = generate_world(seed, family)
        blind += play(world, {}, Model())["result"] == "WIN"
        oracle += play(world, "oracle", Model())["result"] == "WIN"
        for strategy in STRATEGIES:
            result = run(seed, family, strategy)
            rows.append(
                dict(
                    seed=seed,
                    family=family,
                    strategy=strategy,
                    **result["score"],
                    win=int(result["player"]["result"] == "WIN"),
                    probes=sum(event["probe"] for event in result["trace"]),
                    batches=result["batches"],
                    calls=len(result["calls"]),
                )
            )
    RESULTS.mkdir(exist_ok=True)
    with (RESULTS / "scores.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print("Стратегия  | 80 пар | 180 пар | правил из 9 | победы")
    for strategy in STRATEGIES:
        group = [r for r in rows if r["strategy"] == strategy]
        core, total, exact = [mean(r[k] for r in group) for k in ("core", "total", "exact")]
        wins = sum(r["win"] for r in group)
        print(f"{strategy:10} | {core:6.1%} | {total:7.1%} | {exact:11.2f} | {wins}/{len(group)}")
    print(
        f"Игрок без инструкции · {blind}/{len(CASES)}, с верными правилами · {oracle}/{len(CASES)}"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, help="Один мир вместо полного сравнения")
    parser.add_argument("--family", choices=FAMILIES)
    parser.add_argument("--strategy", choices=STRATEGIES, default="epig")
    parser.add_argument(
        "--openai", action="store_true", help="Запросить недостающие ответы через OpenAI API"
    )
    args = parser.parse_args()
    if args.seed is None:
        if args.openai:
            parser.error("Для запуска с OpenAI укажите номер мира через --seed.")
        evaluate()
    else:
        family = args.family or CASES.get(args.seed, "structured")
        model = (
            Model(api_model=os.getenv("OPENAI_MODEL") or DEFAULT_API_MODEL)
            if args.openai
            else Model()
        )
        try:
            result = run(args.seed, family, args.strategy, ask=model)
        except RuntimeError as error:
            parser.error(str(error))
        for event in result["trace"]:
            print(
                event["step"], event["action"], "→", event["after"], "· версий", event["versions"]
            )
        print("Оценка", result["score"])
        print("Игрок", result["player"]["plan"], result["player"]["result"])
