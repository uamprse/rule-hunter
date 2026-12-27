"""Интерпретатор гипотез и проверка прогнозов по журналу игры."""

import ast
import operator
from itertools import product

from game import State

STATES = [State(hp, x, y) for hp, x, y in product(range(1, 6), (False, True), (False, True))]
MATH = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Mod: operator.mod}
COMPARE = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
}


def _run(node, variables, depth=0):
    """Интерпретирует разрешённые узлы синтаксического дерева."""
    if depth > 16:
        raise ValueError("Слишком глубокое выражение")

    def run(child):
        return _run(child, variables, depth + 1)

    match node:
        case ast.Name(id=name) if name in variables:
            return variables[name]
        case ast.Constant(value=v) if type(v) in (int, bool) or v in ("WIN", "LOSE"):
            return v
        case ast.Tuple(elts=[hp, x, y]):
            return State(run(hp), run(x), run(y))
        case ast.IfExp(test=test, body=yes, orelse=no):
            return run(yes) if run(test) else run(no)
        case ast.UnaryOp(op=ast.Not(), operand=a):
            return not run(a)
        case ast.UnaryOp(op=ast.USub(), operand=a):
            return -run(a)
        case ast.BoolOp(op=ast.And(), values=values):
            return all(run(v) for v in values)
        case ast.BoolOp(op=ast.Or(), values=values):
            return any(run(v) for v in values)
        case ast.Compare(left=a, ops=[op], comparators=[b]) if type(op) in COMPARE:
            return COMPARE[type(op)](run(a), run(b))
        case ast.BinOp(left=a, op=op, right=b) if type(op) in MATH:
            left, right = run(a), run(b)
            if type(left) is not int or type(right) is not int:
                raise ValueError("В арифметике нужны целые числа")
            return MATH[type(op)](left, right)
        case ast.Call(func=ast.Name(id=name), args=[a, b], keywords=[]) if name in ("min", "max"):
            return (min if name == "min" else max)(run(a), run(b))
    raise ValueError(f"Недопустимое выражение: {ast.unparse(node)}")


def predictions(expr: str) -> dict[State, State | str]:
    """Один раз вычисляем прогнозы для 20 состояний, не тратя игровые действия."""
    if not isinstance(expr, str) or len(expr) > 400:
        raise ValueError("Ожидается выражение до 400 символов")
    try:
        tree = ast.parse(expr.strip(), mode="eval").body
    except SyntaxError as error:
        raise ValueError("Ошибка синтаксиса") from error
    nodes = list(ast.walk(tree))
    if len(nodes) > 100:
        raise ValueError("Слишком большое выражение")
    # Проверяем и те ветви, которые ни разу не понадобятся на 20 входах.
    allowed = (
        ast.Name,
        ast.Load,
        ast.Constant,
        ast.Tuple,
        ast.IfExp,
        ast.Call,
        ast.UnaryOp,
        ast.Not,
        ast.USub,
        ast.BoolOp,
        ast.And,
        ast.Or,
        ast.Compare,
        ast.BinOp,
        *MATH,
        *COMPARE,
    )
    for node in nodes:
        if type(node) not in allowed:
            raise ValueError(f"Недоступная операция: {type(node).__name__}")
        if isinstance(node, ast.Name) and node.id not in ("hp", "x", "y", "min", "max"):
            raise ValueError(f"Неизвестное имя: {node.id}")

    table = {}
    for s in STATES:
        try:
            result = _run(tree, {"hp": s.hp, "x": s.x, "y": s.y})
        except (ArithmeticError, TypeError) as error:
            raise ValueError(f"Ошибка вычисления при {s}: {error}") from error
        if result not in ("WIN", "LOSE"):
            if not isinstance(result, State):
                raise ValueError("Ожидается (hp, x, y), 'WIN' или 'LOSE'")
            if type(result.hp) is not int or not 1 <= result.hp <= 5:
                raise ValueError(f"Недопустимое HP {result.hp} при {s}")
            if type(result.x) is not bool or type(result.y) is not bool:
                raise ValueError("X и Y должны быть булевыми")
        table[s] = result
    return table


def check_hypotheses(obj: str, candidates: dict[str, str], history):
    """Оставляем разные по поведению программы, согласные со всем журналом объекта."""
    accepted, rejected = {}, {}
    seen = {}
    for name, expr in candidates.items():
        try:
            table = predictions(expr)
        except ValueError as error:
            rejected[name] = str(error)
            continue

        for before, action, after in history:
            if action == obj and table[before] != after:
                rejected[name] = f"При {before} прогноз {table[before]}, наблюдение {after}"
                break
        else:
            signature = tuple(table.values())
            if signature in seen:
                rejected[name] = f"Дубликат {seen[signature]}"
            else:
                seen[signature] = name
                accepted[name] = table
    return accepted, rejected
