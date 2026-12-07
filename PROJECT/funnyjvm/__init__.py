"""Перевод типизированного IR из HW4 в JVM .class."""

from HW4.funnyir import compile_source as compile_ir
from HW3.funnytypes import check

from .backend import emit_class, emit_classes


def compile_source(source, *, optimize=True):
    """Проверить исходник проекта и построить IR с выводом локальных переменных."""
    return compile_ir(source, optimize=optimize, implicit_locals=True, extended_types=True,
                      grow_arrays=True)


def check_source(source):
    return check(source, implicit_locals=True, extended_types=True)


__all__ = ["compile_source", "check_source", "emit_class", "emit_classes"]
