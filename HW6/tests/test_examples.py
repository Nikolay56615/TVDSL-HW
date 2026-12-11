import unittest
from functools import cache
from pathlib import Path

from HW4.funnyir import compile_source, execute


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
MIN_INT = -(2**31)
MAX_INT = 2**31 - 1


@cache
def compile_example(name):
    source = (EXAMPLES / f"{name}.funny").read_text(encoding="utf-8")
    return compile_source(source)


def absolute_pre(x):
    return x != MIN_INT


def absolute_post(x, r):
    return r == abs(x)


def sort_pair_pre(a, b):
    return True


def sort_pair_post(a, b, low, high):
    return low <= high and (low, high) in ((a, b), (b, a))


def sum_to_domain(a, n):
    return 0 <= n <= len(a) and all(value >= 0 for value in a[:n])


def sum_to_pre(a, n):
    return sum_to_domain(a, n) and sum(a[:n]) <= MAX_INT


def sum_to_post(a, n, r):
    return sum_to_domain(a, n) and r == sum(a[:n])


def divide_pre(x, y):
    return x >= 0 and y > 0


def divide_post(x, y, q, r):
    return 0 <= r < y and x == y * q + r


class ProofExamplesTests(unittest.TestCase):
    def check_cases(self, name, cases, pre, post):
        compilation = compile_example(name)
        self.assertTrue(compilation.ok, compilation.diagnostics)
        for args in cases:
            with self.subTest(function=name, args=args):
                self.assertTrue(pre(*args), "Нарушено предусловие")
                for version in ("before", "after"):
                    with self.subTest(version=version):
                        module = getattr(compilation, version)
                        results = execute(module, name, args)
                        self.assertTrue(
                            post(*args, *results),
                            f"Нарушено постусловие, результат {results}",
                        )

    def test_absolute(self):
        self.check_cases(
            "absolute", [(0,), (7,), (-7,), (MAX_INT,), (-MAX_INT,)],
            absolute_pre, absolute_post,
        )

    def test_sort_pair(self):
        self.check_cases(
            "sort_pair", [(2, 8), (8, 2), (-4, -4), (MAX_INT, MIN_INT)],
            sort_pair_pre, sort_pair_post,
        )

    def test_sum_to(self):
        self.check_cases(
            "sum_to", [([], 0), ([7], 1), ([2, 5, 9], 2), ([2, 5, 9], 3),
                       ([4, -8], 1), ([MAX_INT - 2, 2], 2)],
            sum_to_pre, sum_to_post,
        )

    def test_divide(self):
        self.check_cases(
            "divide", [(0, 7), (3, 5), (7, 7), (12, 3), (17, 5), (6, 1),
                       (MAX_INT, 2**30), (MAX_INT, MAX_INT)],
            divide_pre, divide_post,
        )

    def test_outside_precondition(self):
        for name, pre, rejected in (
            ("absolute", absolute_pre, [(MIN_INT,)]),
            ("sum_to", sum_to_pre, [([], 1), ([1], -1), ([-1], 1), ([MAX_INT, 1], 2)]),
            ("divide", divide_pre, [(-1, 3), (7, 0), (7, -1)]),
        ):
            for args in rejected:
                with self.subTest(function=name, args=args):
                    self.assertFalse(pre(*args))

    def test_absolute_overflow_outside_precondition(self):
        compilation = compile_example("absolute")
        self.assertTrue(compilation.ok, compilation.diagnostics)
        result = execute(compilation.before, "absolute", [MIN_INT])
        self.assertEqual(result, [MIN_INT])
        self.assertFalse(absolute_post(MIN_INT, *result))

    def test_sum_overflow_outside_precondition(self):
        compilation = compile_example("sum_to")
        self.assertTrue(compilation.ok, compilation.diagnostics)
        args = ([MAX_INT, 1], 2)
        result = execute(compilation.before, "sum_to", args)
        self.assertEqual(result, [MIN_INT])
        self.assertFalse(sum_to_post(*args, *result))


if __name__ == "__main__":
    unittest.main()
