import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from HW4.funnyir import execute
from PROJECT.funnyjvm import compile_source, emit_classes
from PROJECT.funnyjvm.cli import _jdk_tool, build_runtime, encode_arguments, launch


EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
SAMPLE = (EXAMPLES / "types_and_tuple.funny").read_text(encoding="utf-8")


class ExtendedTypeTests(unittest.TestCase):
    def test_inference_and_arrays_in_ir(self):
        source = """main(a:array<bool>, b:array<int>) returns r:bool, n:int, updated:array<bool> {
            temp = a;
            condition = true;
            while (condition) {
                temp[0] = false;
                condition = temp[0];
            }
            r = a[0] != temp[0];
            n = b[0];
            updated = temp;
        }"""
        result = compile_source(source)
        self.assertTrue(result.ok, result.diagnostics)
        function = result.before["functions"][0]
        self.assertEqual(function["types"]["v:condition"], "bool")
        self.assertEqual(function["types"]["v:temp"], "bool[]")
        for module in (result.before, result.after):
            self.assertEqual(execute(module, "main", [[True, True], [6]]), [True, 6, [False, True]])

    def test_bool_and_int_remain_distinct(self):
        for source in (
            "main() returns r:bool {r=1;}",
            "main(b:bool) returns r:int {r=b+1;}",
            "main(a:array<bool>) returns r:bool {r=a[true];}",
            "main(a:array<int>) returns r:array<int> {r=a; r[0]=true;}",
            "main(a:array<bool>) returns r:array<int> {r=a;}",
            "main(b:bool) returns r:bool {r=b==1;}",
            "main(b:bool) returns r:int {r=length(b);}",
        ):
            with self.subTest(source=source):
                result = compile_source(source)
                self.assertFalse(result.ok)
                self.assertIn("type_mismatch", {error.code for error in result.diagnostics})

    def test_cli_argument_encoder_rejects_wrong_element_type(self):
        params = [{"name": "a", "type": "bool[]"}, {"name": "b", "type": "bool"}]
        self.assertEqual(encode_arguments([[True, False], True], params), "true,false\ntrue\n")
        with self.assertRaises(ValueError):
            encode_arguments([[1], True], params)
        with self.assertRaises(ValueError):
            encode_arguments([[], 1], params)


class PojoJVMTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        try:
            _jdk_tool("java")
            _jdk_tool("javac")
        except ValueError as error:
            raise unittest.SkipTest(str(error)) from error
        temporary = TemporaryDirectory()
        cls.addClassCleanup(temporary.cleanup)
        cls.directory = Path(temporary.name)
        build_runtime(cls.directory)

    def check_run(self, module, function, args, expected, *, pojo, name):
        classes = emit_classes(module, name, tuple_pojo=pojo)
        for owner, data in classes.items():
            (self.directory / (owner + ".class")).write_bytes(data)
        declaration = next(item for item in module["functions"] if item["name"] == function)
        inputs = encode_arguments(args, declaration["params"])
        result = launch(self.directory, name, function, inputs)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout), expected)
        return set(classes)

    def test_pojo_pair_fields_and_call_order(self):
        checked = compile_source("""pair(x:int) returns z:int, a:int {z=x; a=x+1;}
            main(x:int) returns r:int {z,a=pair(x); r=z-a;}""")
        self.assertTrue(checked.ok, checked.diagnostics)
        classes = self.check_run(checked.after, "pair", [8], [8, 9], pojo=True, name="Pair")
        self.assertEqual(classes, {"Pair", "Pair$Tuple$pair"})
        self.check_run(checked.after, "main", [8], [-1], pojo=True, name="Pair")
        default = self.check_run(checked.after, "pair", [8], [8, 9], pojo=False, name="Default")
        self.assertEqual(default, {"Default"})

    def test_mixed_triple_in_both_abis_and_ir_versions(self):
        checked = compile_source(SAMPLE)
        self.assertTrue(checked.ok, checked.diagnostics)
        for module in (checked.before, checked.after):
            for pojo in (False, True):
                with self.subTest(pojo=pojo, optimized=module is checked.after):
                    name = "Pojo" if pojo else "Mixed"
                    args = [[4, 2], [True, False], True]
                    self.check_run(module, "triple", args, [2, True, [False, False]], pojo=pojo, name=name)
                    self.check_run(module, "main", args, [True], pojo=pojo, name=name)
                    self.check_run(module, "main", [[], [], False], [False], pojo=pojo, name=name)
