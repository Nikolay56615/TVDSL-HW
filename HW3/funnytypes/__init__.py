from HW2.funnyparse import parse
from .checker import CheckResult, Diagnostic, check_ast


def check(source, table=None, *, implicit_locals=False, extended_types=False):
    """Сначала HW2, затем HW3"""
    parsed = parse(source, table, extended_types=extended_types)
    result = check_ast(parsed.ast, implicit_locals=implicit_locals, extended_types=extended_types)
    result.diagnostics = list(parsed.diagnostics) + result.diagnostics
    return result


__all__ = ["check", "check_ast", "CheckResult", "Diagnostic"]
