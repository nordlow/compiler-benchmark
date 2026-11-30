"""Language support for lean.

Self-contained block: runner(s) + register_language call. To add a new language,
drop a new module here and it is picked up automatically by the engine.
"""
import argparse
import copy
import os
import shutil
import tempfile
from shutil import which

from ..types import (
    Lang, Exec, FileExt, TypeName, LangSupport, Results, register_language,
    make_func_emitter, plain_call, function_name, lisp_let_middle,
    _default_leaf, _default_chain, _no_limits, _no_text, _defs_then_header,
    _always_native, _never_native, VersionSpec, DEFAULT_PROGRAM_NAME,
)
from ..version import resolve_compiler_path, find_compiler_versions, get_compiler_version
from ..compiler import benchmark_compiler_op, build_compiler_cmd, out_directory, out_binary

LEAN_MAX_TOTAL_FUNCS = 10_000
LEAN_CAPPED_DIM = 100


def _lean_limits(args: argparse.Namespace) -> list[str]:
    if args.function_count * args.function_depth > LEAN_MAX_TOTAL_FUNCS:
        msg = (f"Warning: Capping Lean function count/depth from {args.function_count}x{args.function_depth} "
               f"to {LEAN_CAPPED_DIM}x{LEAN_CAPPED_DIM} due to Lean elaborator scaling limits")
        args.function_count = LEAN_CAPPED_DIM
        args.function_depth = LEAN_CAPPED_DIM
        return [msg]
    return []


def bm_Lean(results: Results, code_paths, args: argparse.Namespace, op, templated: bool):
    lang = 'Lean'
    cexe = resolve_compiler_path(args, lang, 'lean')
    if not cexe:
        return None

    if op == 'check':
        # Full elaboration / semantic checking without emitting any artifact.
        cexe_flags = []
        out_flag_and_exe = []
        exec_cmd = False
    elif op == 'build':
        # `lean --run <file>` elaborates (semantic check) and executes `main`.
        cexe_flags = ['--run']
        out_flag_and_exe = []
        exec_cmd = False
    else:
        return None

    version = get_compiler_version(cexe)
    benchmark_compiler_op(code_paths,
                          out_flag_and_exe=out_flag_and_exe,
                          cexe=cexe,
                          exec_cmd=exec_cmd,
                          cexe_flags=cexe_flags,
                          args=args,
                          op=op,
                          compiler_version=version,
                          lang=lang,
                          templated=templated,
                          results=results)


register_language(LangSupport(
    name=Lang('Lean'), exes=[Exec('lean')], extension=FileExt('lean'), int_type=TypeName('Int'),
    runners=[bm_Lean],
    ops=('check', 'build'),
    templated_variants=(False,),
    aliases=('lean4',),
    tier=2,
    limit_args=_lean_limits,
    versions=[VersionSpec(('lean',), ['--version'])],
    func_emitter=make_func_emitter(
        define=lambda fname, typ, expr, t: f"def {fname} (x : Int) : Int := {expr}\n",
        leaf=lambda typ, t, c: f"x + {c}",
        chain=lambda typ, t, prev, c: f"x + ({prev} x) + {c}",
    ),
    prefix=lambda program_name, t: '#lang lean4\n\n',
    main_header=lambda types, t: 'def main : IO Unit := do\n',
    var_decl=lambda typ, t: '',
    main_middle=lambda types: '',
    call=lambda i, typ, t: (f"  let {typ}_sum := add_{typ}_n{i} {i}" if i == 0
                            else f"  let {typ}_sum := {typ}_sum + add_{typ}_n{i} {i}"),
    call_terminator='\n',
    postfix=lambda types: f"  IO.println (toString {types[0]}_sum)\n  IO.Process.exit 0\n",
))
