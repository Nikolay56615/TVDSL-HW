import contextlib
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from PROJECT.funnyjvm import check_source
from PROJECT.funnyjvm.cli import main
from PROJECT.funnyjvm.verification import verify, z3


EXAMPLES = Path(__file__).resolve().parents[1] / "examples" / "verification"


@unittest.skipIf(z3 is None, "нужен z3-solver")
class VerificationTests(unittest.TestCase):
    def checked(self, source):
        result = check_source(source)
        self.assertTrue(result.ok, result.diagnostics)
        return result.ast

    def verify_source(self, source):
        return verify(self.checked(source))[0]

    def test_examples_and_smtlib_agree(self):
        for path in sorted(EXAMPLES.glob("*.funny")):
            with self.subTest(path=path.name):
                ast = self.checked(path.read_text(encoding="utf-8"))
                report, query = verify(ast)
                expected = "unsat" if path.name.startswith("good") else "sat"
                self.assertEqual(report["status"], expected)
                solver = z3.Solver()
                solver.from_string(query.removesuffix("(check-sat)\n"))
                self.assertEqual(str(solver.check()), expected)
                if expected == "sat":
                    self.assertTrue(report["functions"][0]["counterexample"])

    def test_precondition_at_call_and_results_of_a_tuple(self):
        pair = """pair(x:int, b:bool) returns y:int, ok:bool
            requires x > 0 ensures y == x and ok == b {y=x; ok=b;}"""
        good = pair + """ main(x:int) returns r:bool requires x > 0 ensures r {
            n, ok = pair(x, true);
            r = ok and n > 0;
        }"""
        bad = good.replace("returns r:bool requires x > 0", "returns r:bool")
        self.assertEqual(self.verify_source(good)["status"], "unsat")
        result = self.verify_source(bad)["functions"][1]
        self.assertEqual(result["status"], "sat")
        self.assertLessEqual(result["counterexample"]["x"], 0)

    def test_assert_and_assume_are_different(self):
        assume = "main(b:bool) returns r:bool ensures r {assume b; r=b;}"
        self.assertEqual(self.verify_source(assume)["status"], "unsat")
        report = self.verify_source(assume.replace("assume", "assert"))
        self.assertEqual(report["functions"][0]["counterexample"], {"b": False})

    def test_wraparound_and_short_circuit(self):
        overflow = "main(x:int) returns r:int ensures r > x {r=x+1;}"
        report = self.verify_source(overflow)
        self.assertEqual(report["functions"][0]["counterexample"], {"x": 2**31 - 1})
        guarded = "main(x:int) returns r:bool {r = x != 0 and 1/x > 0;}"
        self.assertEqual(self.verify_source(guarded)["status"], "unsat")
        unguarded = guarded.replace("x != 0 and ", "")
        self.assertEqual(self.verify_source(unguarded)["functions"][0]["counterexample"], {"x": 0})

    def test_invalid_array_index_and_uninitialized_return(self):
        report = self.verify_source("main(a:array<int>) returns r:int {r=a[0];}")
        model = report["functions"][0]["counterexample"]
        self.assertEqual(model, {"a": []})
        result = self.verify_source("main(x:bool) returns r:bool {if (x) {r=x;}}")
        self.assertEqual(result["functions"][0]["counterexample"], {"x": False})

    def test_growing_array_length_padding_and_original(self):
        source = """main(a:int[]) returns b:int[], empty:int[]
            requires length(a)==1
            ensures length(b)==4 and b[0]==a[0] and b[1]==0 and b[2]==0 and b[3]==7
                and length(empty)==0 { b=a; b[3]=7; }"""
        report, query = verify(self.checked(source))
        self.assertEqual(report["status"], "unsat", report)
        solver = z3.Solver()
        solver.from_string(query.removesuffix("(check-sat)\n"))
        self.assertEqual(solver.check(), z3.unsat)
        bad = source.replace("b[1]==0", "b[1]==1")
        self.assertEqual(self.verify_source(bad)["status"], "sat")

    def test_empty_and_growing_bool_arrays(self):
        good = """main() returns a:array<bool>
            ensures length(a)==3 and not a[0] and not a[1] and a[2] {a[2]=true;}"""
        self.assertEqual(self.verify_source(good)["status"], "unsat")
        for index in ("-1", "2147483647"):
            bad = f"main() returns a:array<bool> {{a[{index}]=true;}}"
            self.assertEqual(self.verify_source(bad)["status"], "sat")

    def test_explicit_false_is_checked_and_missing_postcondition_checks_safety(self):
        source = "main() returns r:int {r=42;}"
        self.assertEqual(self.verify_source(source)["status"], "unsat")
        self.assertEqual(self.verify_source(source.replace(" {", " ensures false {"))["status"], "sat")

    def test_formula_and_bool_quantifier(self):
        source = """both(a:bool, b:bool) => a and b;
            main(v:bool) returns r:bool
            ensures forall(p:bool | both(r,p) == (v and p)) {r=v;}"""
        self.assertEqual(self.verify_source(source)["status"], "unsat")

    def test_cli_batch_and_export(self):
        good, bad = EXAMPLES / "good_branch.funny", EXAMPLES / "bad_post.funny"
        with TemporaryDirectory() as temporary:
            query = Path(temporary) / "query.smt2"
            with contextlib.redirect_stdout(StringIO()) as output:
                status = main(["verify", str(good), "--smt-out", str(query)])
            self.assertEqual(status, 0)
            self.assertEqual(json.loads(output.getvalue())["status"], "unsat")
            self.assertTrue(query.read_text(encoding="utf-8").endswith("(check-sat)\n"))
        with contextlib.redirect_stdout(StringIO()) as output:
            status = main(["verify", str(good), str(bad)])
        self.assertEqual(status, 1)
        self.assertEqual([report["status"] for report in json.loads(output.getvalue())],
                         ["unsat", "sat"])
