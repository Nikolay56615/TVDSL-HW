import json
from math import isqrt
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from HW4.funnyir import execute
from PROJECT.funnyjvm import compile_source, emit_class
from PROJECT.funnyjvm.cli import build_runtime, encode_arguments, launch


PROJECT = Path(__file__).resolve().parents[1]
EXAMPLES = PROJECT / "examples" / "additional"
ORIGINALS = PROJECT / "tests" / "additional" / "original"
MAX_INT = 2**31 - 1


def compile_file(path):
    return compile_source(path.read_text(encoding="utf-8"))


class AdditionalExamplesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temporary = TemporaryDirectory(prefix="funny-additional-tests-")
        cls.addClassCleanup(temporary.cleanup)
        cls.directory = Path(temporary.name)
        build_runtime(cls.directory)

    def check_results(self, path, cases):
        compiled = compile_file(path)
        self.assertTrue(compiled.ok, compiled.diagnostics)
        class_path = self.directory / "AdditionalExample.class"
        for phase, module in (("before", compiled.before), ("after", compiled.after)):
            class_path.write_bytes(emit_class(module, "AdditionalExample"))
            main = next(function for function in module["functions"] if function["name"] == "main")
            for arguments, expected in cases:
                with self.subTest(source=path.name, phase=phase, args=arguments):
                    self.assertEqual(execute(module, "main", arguments, max_steps=2_000_000), expected)
                    inputs = encode_arguments(arguments, main["params"])
                    process = launch(self.directory, "AdditionalExample", "main", inputs)
                    self.assertEqual(process.returncode, 0, process.stderr)
                    self.assertEqual(json.loads(process.stdout), expected)

    def test_reverse(self):
        arrays = ([9], [1, 2], [1, 2, 3], [1, 2, 3, 4], [MAX_INT, -1, -1, 0, -2**31])
        self.check_results(EXAMPLES / "reverse.txt",
                           [([array, len(array)], [list(reversed(array))]) for array in arrays])

    def test_sqrt(self):
        values = (0, 1, 2, 15, 16, 17, 46340**2 - 1, 46340**2, MAX_INT)
        self.check_results(EXAMPLES / "sqrt.txt", [([n], [isqrt(n)]) for n in values])

    def test_original_sqrt_on_small_inputs(self):
        self.check_results(ORIGINALS / "sqrt.txt", [([0], [0]), ([17], [4])])


class AdditionalSourceTests(unittest.TestCase):
    def test_original_reverse_redeclares_quantifier_name(self):
        result = compile_file(ORIGINALS / "reverse.txt")
        self.assertFalse(result.ok)
        self.assertEqual([diagnostic.code for diagnostic in result.diagnostics], ["duplicate_name"])
