"""Сравнение стратегий на шести мирах с бюджетом в 50 действий."""

import argparse
import csv
import json
from pathlib import Path
from statistics import mean

from game import FAMILIES, Game, generate_world, transition
from hypotheses import STATES, predictions
from model import Model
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
STRATEGIES = ("random", "local", "shared", "epig")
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


def run(seed, family, strategy, online=False, show=False, *, ask=None):
    if ask is None:
        ask = Model(online)
    world = generate_world(seed, family)
    game = Game(world)
    result = research(game, strategy, ask, seed, show)
    scores = {
        step: score(world, programs, game.history[:step])
        for step, programs in result["snapshots"].items()
    }
    player = play(world, result["manual"], ask)
    return dict(
        seed=seed,
        family=family,
        strategy=strategy,
        score=scores[50],
        scores=scores,
        player=player,
        calls=ask.calls,
        **result,
    )


def evaluate(seed, online=False):
    family = CASES[seed]
    rows = []
    RESULTS.mkdir(exist_ok=True)
    for strategy in STRATEGIES:
        print(f"{seed} {family} · {strategy}", flush=True)
        result = run(seed, family, strategy, online)
        (RESULTS / f"{seed}-{strategy}.json").write_text(json.dumps(result, ensure_ascii=False))
        events = result["trace"]
        calls = result["calls"]
        rows.append(
            dict(
                seed=seed,
                family=family,
                strategy=strategy,
                core29=result["scores"][29]["core"],
                core40=result["scores"][40]["core"],
                **result["score"],
                win=int(result["player"]["result"] == "WIN"),
                probes=sum(e["probe"] for e in events),
                different=sum(e["different"] for e in events),
                templates=len(result["templates"]),
                calls=len(calls),
                model_seconds=round(sum(c["seconds"] for c in calls), 2),
                tokens=sum(c["usage"]["input_tokens"] + c["usage"]["output_tokens"] for c in calls),
            )
        )
    world = generate_world(seed, family)
    ask = Model(online)
    controls = {"blind": play(world, {}, ask), "oracle": play(world, "oracle", ask)}
    controls["calls"] = ask.calls
    (RESULTS / f"{seed}-controls.json").write_text(json.dumps(controls, ensure_ascii=False))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--online", action="store_true", help="Запрашивать недостающие ответы через Codex CLI"
    )
    parser.add_argument("--seed", type=int, help="Один мир вместо полного сравнения")
    parser.add_argument("--family", choices=FAMILIES)
    parser.add_argument("--strategy", choices=STRATEGIES, default="epig")
    args = parser.parse_args()
    if args.seed is not None:
        family = args.family or CASES.get(args.seed, "structured")
        result = run(args.seed, family, args.strategy, args.online)
        for event in result["trace"]:
            print(event["step"], event["action"], "→", event["after"])
        print("Оценка", result["score"])
        print("Игрок", result["player"]["plan"], result["player"]["result"])
        return
    rows = [row for seed in CASES for row in evaluate(seed, args.online)]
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


if __name__ == "__main__":
    main()
