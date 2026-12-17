"""Language support for Zed.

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


def bm_Zed(results: Results, code_paths, args: argparse.Namespace, op: str, templated: bool):
    lang = 'Zed'
    cexe = resolve_compiler_path(args, lang, 'zedc')
    if not cexe:
        home_local_zed = os.path.expanduser('~/.local/zedc/target/release/zedc')
        for candidate in ['../zedc/target/release/zedc', '../zedc/target/debug/zedc', home_local_zed, 'zedc']:
            if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                cexe = os.path.abspath(candidate)
                break
    if not cexe:
        return

    cexe = os.path.abspath(cexe)

    if op == 'check':
        cexe_flags = ['check', '--dot-assign']
        out_flag_and_exe = []
        exec_cmd = False
    elif op == 'build':
        cexe_flags = ['build', '--dot-assign']
        out_flag_and_exe = ['-o', out_binary(lang)]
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


def _zed_parse_version(out: str, default: str) -> str | None:
    parts = out.split()
    if len(parts) >= 2 and parts[0] == 'zedc':
        return parts[1]
    return default


register_language(LangSupport(
    name=Lang('Zed'),
    exes=[Exec('zedc')],
    extension=FileExt('zed'),
    int_type=TypeName('int'),
    runners=[bm_Zed],
    ops=('check', 'build'),
    templated_variants=(False,),
    aliases=('zed', 'zedc'),
    tier=2,
    out_binary=DEFAULT_PROGRAM_NAME,
    versions=[VersionSpec(('zedc',), ['info'], _zed_parse_version)],
    func_emitter=make_func_emitter(
        define=lambda fname, typ, expr, _t: f"{fname}(x: {typ}) -> {typ} = {expr};\n",
        leaf=lambda _typ, _t, c: f"x + {c}",
        chain=lambda _typ, _t, prev, c: f"x + {prev}(x) + {c}",
    ),
    prefix=lambda _program_name, _t: '',
    main_header=lambda _types, _t: 'main(m: MainArgs) {\n',
    var_decl=lambda _typ, _t: '  sum = [\n',
    call=lambda i, typ, _t: f"    {function_name(typ, i)}({i})",
    call_terminator=',',
    postfix=lambda _types: '  ].sum;\n  m.stdout <- "${sum}";\n}\n',
))
