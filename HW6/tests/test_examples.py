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


def sum_to_pre(n):
    return 0 <= n <= 65536


def sum_to_post(n, r):
    return n >= 0 and r == n * (n - 1) // 2


def divide_pre(x, d):
    return x >= 0 and d > 0


def divide_post(x, d, q, rem):
    return d > 0 and q >= 0 and 0 <= rem < d and x == d * q + rem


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
                        results = execute(module, name, args, max_steps=2_000_000)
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
            "sum_to", [(0,), (1,), (2,), (6,), (65536,)],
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
            ("sum_to", sum_to_pre, [(-1,), (65537,)]),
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


if __name__ == "__main__":
    unittest.main()
