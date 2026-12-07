"""Вывод условий корректности из типизированного дерева Funny."""

from dataclasses import dataclass
from functools import partial

from HW3.funnytypes.types import ARRAY_ELEMENTS

try:
    import z3
except ImportError:
    z3 = None


@dataclass(frozen=True)
class Array:
    data: object
    length: object


@dataclass(frozen=True)
class Binding:
    value: object
    defined: object = True


def _sort(kind):
    return z3.BoolSort() if kind == "bool" else z3.BitVecSort(32)


def _padding(array_type):
    return z3.BoolVal(False) if ARRAY_ELEMENTS[array_type] == "bool" else z3.BitVecVal(0, 32)


def _quantified(quantifier, variables, body):
    return quantifier(variables, body) if variables else body


def _written(node):
    if node is None:
        return set()
    kind = node["kind"]
    if kind == "Assign":
        return {target["name"] for target in node["targets"]}
    if kind == "Block":
        return set().union(*(_written(child) for child in node["statements"]))
    if kind == "If":
        return _written(node["then"]) | _written(node.get("else"))
    if kind == "While":
        return _written(node["body"])
    return set()


class _Generator:
    def __init__(self, declarations, function):
        self.declarations = declarations
        self.function = function
        self.types = {var["name"]: var["inferred_type"]
                      for group in ("params", "returns", "locals") for var in function[group]}
        self.serial = 0

    def _fresh(self, kind, hint):
        self.serial += 1
        name = f"{self.function['name']}${hint}${self.serial}"
        if kind in ARRAY_ELEMENTS:
            data = z3.Array(name, _sort("int"), _sort(ARRAY_ELEMENTS[kind]))
            length = z3.BitVec(name + "$length", 32)
            return Array(data, length), [data, length], length >= 0
        value = z3.Const(name, _sort(kind))
        return value, [value], z3.BoolVal(True)

    @staticmethod
    def _unsupported(node, message):
        pos = node["pos"]
        raise ValueError(f"{pos['line']}:{pos['col']}: {message}")

    def _arguments(self, nodes, state, continuation, predicate, formulas):
        values = []

        def append(index, value):
            values.append(value)
            try:
                return visit(index + 1)
            finally:
                values.pop()

        def visit(index):
            if index == len(nodes):
                return continuation(tuple(values))
            return self._expression(nodes[index], state, partial(append, index), predicate, formulas)

        return visit(0)

    def _call(self, node, state, continuation, predicate=False, formulas=()):
        name = node["name"]

        def invoke(args):
            if name == "length":
                return continuation((args[0].length,))
            callee = self.declarations[name]
            params = {var["name"]: Binding(value) for var, value in zip(callee["params"], args)}
            if callee["kind"] == "Formula":
                if name in formulas:
                    self._unsupported(node, f"Рекурсивная формула {name} в verify")
                return self._expression(callee["predicate"], params,
                                        lambda value: continuation((value,)), True, (*formulas, name))
            if predicate:
                self._unsupported(node, f"В verify вызов функции {name} допустим только в теле")

            values, variables, domain = [], [], []
            scope = dict(params)
            for var in callee["returns"]:
                value, symbols, valid = self._fresh(var["inferred_type"], name + "$out")
                scope[var["name"]] = Binding(value)
                values.append(value)
                variables.extend(symbols)
                domain.append(valid)
            guarantee = self._postcondition(callee, scope)
            after = _quantified(z3.ForAll, variables,
                                z3.Implies(z3.And(*domain, guarantee), continuation(tuple(values))))
            return z3.And(self._predicate(callee["requires"], params), after)

        return self._arguments(node["args"], state, invoke, predicate, formulas)

    def _expression(self, node, state, continuation, predicate=False, formulas=()):
        kind = node["kind"]
        visit = partial(self._expression, state=state, predicate=predicate, formulas=formulas)
        if kind == "Int":
            return continuation(z3.BitVecVal(node["value"], 32))
        if kind == "Bool":
            return continuation(z3.BoolVal(node["value"]))
        if kind == "Name":
            binding = state[node["name"]]
            return z3.And(binding.defined, continuation(binding.value))
        if kind == "Call":
            return self._call(node, state, lambda values: continuation(values[0]), predicate, formulas)
        if kind == "Unary":
            operation = z3.Not if node["op"] == "not" else lambda value: -value
            return visit(node["operand"], continuation=lambda value: continuation(operation(value)))
        if kind == "Binary":
            operator = node["op"]

            def right(left):
                evaluated = visit(node["right"], continuation=lambda value: continuation(value)
                                  if operator in {"and", "or", "->"} else
                                  self._binary(operator, left, value, continuation))
                if operator == "and":
                    return z3.If(left, evaluated, continuation(z3.BoolVal(False)))
                if operator == "or":
                    return z3.If(left, continuation(z3.BoolVal(True)), evaluated)
                if operator == "->":
                    return z3.If(left, evaluated, continuation(z3.BoolVal(True)))
                return evaluated

            return visit(node["left"], continuation=right)
        if kind in {"Index", "ArrayUpdate"}:
            def index(base):
                def access(offset):
                    if kind == "Index":
                        return z3.And(offset >= 0, offset < base.length,
                                      continuation(z3.Select(base.data, offset)))

                    in_bounds = offset < base.length
                    length = z3.If(in_bounds, base.length, offset + 1)
                    cell = z3.FreshConst(_sort("int"), prefix="cell")
                    padded = z3.Lambda(cell, z3.If(cell < base.length, z3.Select(base.data, cell),
                                                  _padding(node["inferred_type"])))
                    data = z3.If(in_bounds, base.data, padded)
                    result = visit(node["value"], continuation=lambda value:
                                   continuation(Array(z3.Store(data, offset, value), length)))
                    return z3.And(offset >= 0, offset < 2**31 - 1, result)

                return visit(node["index"], continuation=access)

            return visit(node["base"], continuation=index)
        if kind == "Quantifier":
            variable = node["variable"]
            value, symbols, domain = self._fresh(variable["inferred_type"], variable["name"])
            scope = dict(state, **{variable["name"]: Binding(value)})
            body = node["predicate"]
            safe = self._expression(body, scope, lambda value: z3.BoolVal(True), True, formulas)
            test = self._expression(body, scope, lambda value: value, True, formulas)
            defined = z3.ForAll(symbols, z3.Implies(domain, safe))
            truth = (z3.ForAll(symbols, z3.Implies(domain, test)) if node["quantifier"] == "forall"
                     else z3.Exists(symbols, z3.And(domain, test)))
            return z3.And(defined, continuation(truth))
        self._unsupported(node, f"verify не поддерживает выражение {kind}")

    @staticmethod
    def _binary(operator, left, right, continuation):
        operations = {
            "+": lambda: left + right, "-": lambda: left - right,
            "*": lambda: left * right, "/": lambda: left / right,
            "==": lambda: left == right, "!=": lambda: left != right,
            "<": lambda: left < right, "<=": lambda: left <= right,
            ">": lambda: left > right, ">=": lambda: left >= right,
        }
        result = continuation(operations[operator]())
        return z3.And(right != 0, result) if operator == "/" else result

    def _predicate(self, node, state, *, safe_only=False):
        return self._expression(node, state, (lambda value: z3.BoolVal(True))
                                if safe_only else (lambda value: value), True)

    def _postcondition(self, function, state):
        if not function.get("has_ensures", True):
            return z3.BoolVal(True)
        return self._predicate(function["ensures"], state)

    def _wp(self, node, state, post):
        if node is None:
            return post(state)
        kind = node["kind"]
        if kind == "Block":
            for statement in reversed(node["statements"]):
                post = partial(self._wp, statement, post=post)
            return post(state)
        if kind == "Assign":
            def assigned(values):
                updated = {target["name"]: Binding(value)
                           for target, value in zip(node["targets"], values)}
                return post(dict(state, **updated))

            value = node["value"]
            if value["kind"] == "Call":
                return self._call(value, state, assigned)
            return self._expression(value, state, lambda result: assigned((result,)))
        if kind == "If":
            return self._expression(node["condition"], state, lambda test: z3.If(
                test, self._wp(node["then"], state, post), self._wp(node.get("else"), state, post)))
        if kind in {"Assert", "Assume"}:
            return self._expression(node["predicate"], state, lambda test:
                                    z3.And(test, post(state)) if kind == "Assert" else
                                    z3.Implies(test, post(state)), True)
        if kind == "While":
            # Свежие символы нужны только для переменных, изменяемых телом цикла.
            head = dict(state)
            symbols, domain = [], []
            for name in sorted(_written(node["body"])):
                value, variables, valid = self._fresh(self.types[name], name + "$loop")
                defined, flags, _ = self._fresh("bool", name + "$defined")
                head[name] = Binding(value, defined)
                symbols.extend(variables + flags)
                domain.extend([valid, z3.Implies(state[name].defined, defined)])

            invariant = partial(self._predicate, node["invariant"])
            step = self._expression(node["condition"], head, lambda test: z3.If(
                test, self._wp(node["body"], head, invariant), post(head)))
            obligation = z3.Implies(z3.And(*domain, invariant(head)), step)
            return z3.And(invariant(state), _quantified(z3.ForAll, symbols, obligation))
        self._unsupported(node, f"verify не поддерживает оператор {kind}")

    def build(self):
        function = self.function
        state, inputs, domain = {}, {}, []
        for var in function["params"]:
            value, _, valid = self._fresh(var["inferred_type"], var["name"])
            state[var["name"]] = Binding(value)
            inputs[var["name"]] = value
            domain.append(valid)
        for var in function["returns"] + function["locals"]:
            kind = var["inferred_type"]
            if kind in ARRAY_ELEMENTS:
                data = z3.K(_sort("int"), _padding(kind))
                state[var["name"]] = Binding(Array(data, z3.BitVecVal(0, 32)))
            else:
                value, _, _ = self._fresh(kind, var["name"])
                state[var["name"]] = Binding(value, False)

        def post(final):
            defined = [final[var["name"]].defined for var in function["returns"]]
            return z3.And(*defined, self._postcondition(function, final))

        requirement = function["requires"]
        safe = self._predicate(requirement, state, safe_only=True)
        pre = self._predicate(requirement, state)
        correct = z3.And(safe, z3.Implies(pre, self._wp(function["body"], state, post)))
        return inputs, z3.simplify(z3.And(*domain, z3.Not(correct)))


def _model_value(model, value):
    if isinstance(value, Array):
        length = _model_value(model, value.length)
        if 0 <= length <= 12:
            return [_model_value(model, z3.Select(value.data, index)) for index in range(length)]
        return {"length": length, "elements": str(model.eval(value.data, model_completion=True))}
    result = model.eval(value, model_completion=True)
    if z3.is_bool(result):
        return z3.is_true(result)
    return result.as_signed_long()


def verify(ast, *, timeout=5_000):
    """Проверить условия корректности функций и вернуть отчёт и запрос SMT-LIB."""
    if z3 is None:
        raise ValueError("Для verify установите z3-solver: python -m pip install z3-solver")
    declarations = {node["name"]: node for node in ast["declarations"]}
    checks, violations = [], []
    for function in declarations.values():
        if function["kind"] != "Function":
            continue
        try:
            inputs, violation = _Generator(declarations, function).build()
        except RecursionError as error:
            raise ValueError(f"{function['name']}: слишком сложное тело или контракт для verify") from error
        violations.append(violation)
        solver = z3.Solver()
        solver.set(timeout=timeout)
        solver.add(violation)
        status = solver.check()
        check = {"function": function["name"], "status": str(status)}
        if status == z3.sat:
            model = solver.model()
            check["counterexample"] = {name: _model_value(model, value) for name, value in inputs.items()}
        elif status == z3.unknown:
            check["reason"] = solver.reason_unknown()
        checks.append(check)
    combined = z3.Solver()
    combined.add(z3.Or(*violations))
    overall = next((status for status in ("sat", "unknown")
                    if any(check["status"] == status for check in checks)), "unsat")
    return {"status": overall, "functions": checks}, combined.sexpr() + "(check-sat)\n"
