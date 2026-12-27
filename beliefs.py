"""Байесовское обновление весов гипотез после эксперимента."""

from collections import Counter

from hypotheses import predictions
from synthesis import LANGUAGE, observations, valid


def uniform(tables):
    return [(1 / len(tables), t) for t in tables]


class Beliefs:
    def __init__(self, local, templates):
        self.tables = {}
        independent = {}
        for obj, expressions in local.items():
            tables = {expr: predictions(expr) for expr in expressions}
            independent[obj] = uniform(list(tables.values()))
            self.tables[obj] = tables

        # В общей модели оставляем 20% вероятности на индивидуальные правила объекта.
        self.models = [(0.5 if templates else 1.0, independent)]
        for template in templates:
            version = independent.copy()
            for obj, expr in template["objects"].items():
                table = predictions(expr)
                self.tables[obj][expr] = table
                if independent[obj]:
                    version[obj] = [(0.8, table)] + [(0.2 * p, t) for p, t in independent[obj]]
                else:
                    version[obj] = [(1.0, table)]
            self.models.append((0.5 / len(templates), version))

    def observe(self, before, obj, after):
        # P(версия | опыт) пропорциональна P(версия) * P(ответ | версия).
        updated = []
        for weight, version in self.models:
            matches = [(p, t) for p, t in version[obj] if t[before] == after]
            likelihood = sum(p for p, _ in matches)
            if likelihood:
                version[obj] = [(p / likelihood, t) for p, t in matches]
                updated.append((weight * likelihood, version))
        total = sum(w for w, _ in updated)
        if total:
            self.models = [(w / total, v) for w, v in updated]
        else:
            # Если все прогнозы ошибочны, сбрасываем гипотезы только для этого объекта.
            for _, version in self.models:
                version[obj] = []

    def programs(self, obj):
        """Суммируем веса одинаковых по поведению программ."""
        weights = Counter()
        for w, version in self.models:
            for p, table in version[obj]:
                name = next(e for e, t in self.tables[obj].items() if t == table)
                weights[name] += w * p
        return sorted(weights, key=lambda e: (-round(weights[e], 12), len(e), e))

    def forecast(self, obj, state):
        result = Counter()
        for w, version in self.models:
            for p, table in version[obj]:
                result[table[state]] += w * p
        return result

    def repair(self, history, ask):
        """На шаге 40 ищем альтернативы, на шаге 50 запрашиваем только недостающие правила."""
        weak = [o for o in self.tables if len(self.programs(o)) <= (1 if len(history) == 40 else 0)]
        if not weak:
            return []
        pairs = observations([row for row in history if row[1] in weak])
        survivors = {o: self.programs(o) for o in weak}
        prompt = (
            LANGUAGE
            + (
                "\n"
                "Only zero or one program per object survived. Propose up to three OTHER plausible "
                "programs for EACH object that satisfy all before/after pairs. Seek alternative "
                "conditional mechanisms and allow differences at the boundary, including terminal "
                "outcomes. In particular consider whether changing one input might reverse an effect. A "
                'single surviving program is not proof. Return {"objects":{"letter":["expr", ...]}}.\n'
                "Observations: "
            )
            + pairs
            + "\nSurvivors: "
            + str(survivors)
        )
        new = ask(prompt).get("objects", {})
        for obj in weak:
            tables = valid(obj, survivors[obj] + new.get(obj, [])[:3], history)
            self.tables[obj] = tables
            for _, version in self.models:
                version[obj] = uniform(list(tables.values()))
        return weak
