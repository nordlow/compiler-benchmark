"""Language support for zerolang.

Self-contained block: runner(s) + register_language call. To add a new language,
drop a new module here and it is picked up automatically by the engine.
"""
import argparse
import os

from .. import compiler as _compiler
from ..compiler import benchmark_compiler_op, out_binary
from ..types import (
    Exec,
    FileExt,
    Lang,
    LangSupport,
    Results,
    TypeName,
    VersionSpec,
    function_name,
    make_func_emitter,
    register_language,
)
from ..version import get_compiler_version, resolve_compiler_path

# Zerolang is graph-first: `zero check`/`zero build` reject `.0` projections
# (BLD002) and only accept `zero.graph` stores. The timed command therefore
# runs `zero import --out <src>.graph <src>.0` first, via this small wrapper
# written into the language output dir, so the projection parse/validate cost
# is part of the measured check/build (like single-file compilers).
# argv: <wrapper> <zero> <check|build> [op flags] <src.0>
_ZERO_WRAPPER = """#!/bin/sh
zero=$1
op=$2
shift 2
for src; do :; done
graph="${src}.graph"
"$zero" import --out "$graph" "$src" >/dev/null || exit $?
case "$op" in
    check) exec "$zero" check "$graph" >/dev/null ;;
    build) exec "$zero" build --emit exe --out "$4" "$graph" >/dev/null ;;
esac
exit 2
"""

ZEROLANG_MAX_TOTAL_FUNCS = 2_500
ZEROLANG_CAPPED_DIM = 50


def _zerolang_limits(args: argparse.Namespace) -> list[str]:
    # `zero import` graph validation scales superlinearly and exceeds the
    # harness timeout at 100x100 functions; 50x50 stays within budget.
    if args.function_count * args.function_depth > ZEROLANG_MAX_TOTAL_FUNCS:
        msg = (f"Warning: Capping Zerolang function count/depth from {args.function_count}x{args.function_depth} "
               f"to {ZEROLANG_CAPPED_DIM}x{ZEROLANG_CAPPED_DIM} due to graph import scaling limits")
        args.function_count = ZEROLANG_CAPPED_DIM
        args.function_depth = ZEROLANG_CAPPED_DIM
        return [msg]
    return []


def _write_wrapper() -> str:
    # Stable path (not per-worker `out_directory`): results are keyed by exe
    # path, so a per-pid wrapper path would split rows across workers.
    wrapper_dir = os.path.join(_compiler.ROOT_PATH, 'zerolang-wrap')
    os.makedirs(wrapper_dir, exist_ok=True)
    wrapper = os.path.join(wrapper_dir, 'zero')
    tmp = f'{wrapper}.tmp{os.getpid()}'
    with open(tmp, 'w') as f:
        f.write(_ZERO_WRAPPER)
    os.chmod(tmp, 0o755)
    os.replace(tmp, wrapper)
    return wrapper


def bm_Zerolang(results: Results, code_paths, args: argparse.Namespace, op, templated: bool):
    lang = 'Zerolang'
    cexe = resolve_compiler_path(args, lang, 'zero')
    if not cexe:
        return

    if op == 'check':
        cexe_flags = [cexe, 'check']
        out_flag_and_exe = []
        exec_cmd = False
    elif op == 'build':
        cexe_flags = [cexe, 'build', '--emit', 'exe']
        out_flag_and_exe = ['--out', out_binary(lang)]
        exec_cmd = True
    else:
        return

    version = get_compiler_version(cexe)
    benchmark_compiler_op(code_paths,
                          out_flag_and_exe=out_flag_and_exe,
                          cexe=_write_wrapper(),
                          exec_cmd=exec_cmd,
                          cexe_flags=cexe_flags,
                          args=args,
                          op=op,
                          compiler_version=version,
                          lang=lang,
                          templated=templated,
                          results=results)


register_language(LangSupport(
    name=Lang('Zerolang'), exes=[Exec('zero')], extension=FileExt('0'), int_type=TypeName('i64'),
    runners=[bm_Zerolang],
    ops=('check', 'build'),
    templated_variants=(False, True),
    aliases=('zero',),
    limit_args=_zerolang_limits,
    versions=[VersionSpec(('zero',), ['--version'])],
    func_emitter=make_func_emitter(
        define=lambda fname, typ, expr, t: (
            f"fn {fname}<T: Type>(x: T) -> T {{ return {expr} }}\n" if t
            else f"fn {fname}(x: {typ}) -> {typ} {{ return {expr} }}\n"),
        # Arithmetic on an unconstrained generic `T` is rejected (TYP002),
        # and generic forwarding chains blow the borrow-provenance work
        # budget (BOR003) beyond tiny sizes, so templated bodies are identity.
        leaf=lambda typ, t, c: "x" if t else f"x + {c}",
        chain=lambda typ, t, prev, c: ("x" if t else f"x + {prev}(x) + {c}"),
    ),
    main_header=lambda types, t: 'export c fn main() -> i32 {\n',
    var_decl=lambda typ, t: f"    var {typ}_sum: {typ} = 0\n",
    call=lambda i, typ, t: f"    {typ}_sum = {typ}_sum + {function_name(typ, i)}{'<' + typ + '>' if t else ''}({i})",
    call_terminator='',
    postfix=lambda types: f"    return {types[0]}_sum as i32\n}}\n",
))
