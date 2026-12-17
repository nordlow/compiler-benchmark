"""Language support for Gig.

Self-contained block: runner(s) + register_language call. To add a new language,
drop a new module here and it is picked up automatically by the engine.
"""
import argparse
import os

from ..compiler import benchmark_compiler_op, out_binary
from ..types import (
    DEFAULT_PROGRAM_NAME,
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

GIG_MAX_TOTAL_FUNCS = 2_500
GIG_CAPPED_DIM = 50


def _gig_limits(args: argparse.Namespace) -> list[str]:
    if args.function_count * args.function_depth > GIG_MAX_TOTAL_FUNCS:
        msg = (f"Warning: Capping Gig function count/depth from {args.function_count}x{args.function_depth} "
               f"to {GIG_CAPPED_DIM}x{GIG_CAPPED_DIM} due to compilation scaling and cache limits")
        args.function_count = GIG_CAPPED_DIM
        args.function_depth = GIG_CAPPED_DIM
        return [msg]
    return []


def bm_Gig(results: Results, code_paths, args: argparse.Namespace, op: str, templated: bool):
    lang = 'Gig'
    cexe = resolve_compiler_path(args, lang, 'gig')
    if not cexe:
        home_local_gig = os.path.expanduser('~/.local/gig/zig-out/bin/gig')
        for candidate in ['../gig/zig-out/bin/gig', home_local_gig, 'gig']:
            if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                cexe = os.path.abspath(candidate)
                break
    if not cexe:
        return

    cexe = os.path.abspath(cexe)

    lib_dir = None
    candidate_libs = [
        os.path.join(os.path.dirname(cexe), '../lib'),
        os.path.join(os.path.dirname(os.path.dirname(cexe)), 'lib'),
        os.path.expanduser('~/.local/gig/lib'),
        '../gig/lib',
    ]
    for d in candidate_libs:
        if os.path.isdir(d):
            lib_dir = os.path.abspath(d)
            break

    lib_flags = ['--zig-lib-dir', lib_dir] if lib_dir else []

    if op == 'check':
        cexe_flags = ['ast-check']
        out_flag_and_exe = []
        exec_cmd = False
    elif op == 'build':
        cexe_flags = ['build-exe', '-fstrip'] + lib_flags
        out_flag_and_exe = ['-femit-bin=' + out_binary(lang)]
        exec_cmd = True
    else:
        return

    try:
        version = get_compiler_version(cexe)
    except OSError:
        version = 'unknown'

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
    name=Lang('Gig'),
    exes=[Exec('gig')],
    extension=FileExt('gig'),
    int_type=TypeName('u64'),
    runners=[bm_Gig],
    ops=('check', 'build'),
    templated_variants=(False, True),
    aliases=('gig',),
    tier=2,
    out_binary=DEFAULT_PROGRAM_NAME,
    limit_args=_gig_limits,
    versions=[VersionSpec(('gig',), ['version'])],
    func_emitter=make_func_emitter(
        define=lambda fname, typ, expr, t: (
            f"fn {fname}(comptime T: type, x: T) T {{ return {expr}; }}\n" if t
            else f"fn {fname}(x: {typ}) {typ} {{ return {expr}; }}\n"),
        chain=lambda typ, t, prev, c: (f"x + {prev}({typ}, x) + {c}" if t else f"x + {prev}(x) + {c}"),
    ),
    prefix=lambda _program_name, _t: 'const std = @import("std");\n\n',
    main_header=lambda _types, _t: 'pub fn main() void {\n    const arr = [_]u64{\n',
    var_decl=lambda _typ, _t: '',
    call=lambda i, typ, t: (
        f"        {function_name(typ, i)}({typ}, {i})" if t
        else f"        {function_name(typ, i)}({i})"
    ),
    call_terminator=',',
    postfix=lambda _types: '    };\n    _ = arr;\n}\n',
))
