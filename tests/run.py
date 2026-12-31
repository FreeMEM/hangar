#!/usr/bin/env python3
"""Hangar client test runner (copied from Tachyon's tests/run.py, MIT).

Compiles tests/test_*.dash with Dash ($DASH, default ~/Projects/FreeMEMLang) for a 68020
and runs the ones with "# expect-out:" lines in FS-UAE (Dash's tools/emu_run.py),
comparing what they print, line by line.

    python3 tests/run.py               # all
    python3 tests/run.py url           # only tests whose name contains "url"
    python3 tests/run.py --no-emu      # compile only
    python3 tests/run.py --memcheck    # compile with ./dash --memcheck
    python3 tests/run.py -v            # show the output of failing tests in full

Lines a test can have:
    # expect-out: <line>        expected output, one per printed line, in order
    # expect-out-31: <line>     the same, only true on AmigaOS 3.1: with $HANGAR_MAQUINA set to anything else (32),
                                that line can say anything and the result tells so
    # memcheck                 always compiled with --memcheck (its summary line is in the expect-out)
    # dash-flags: <flags>       extra ./dash options (e.g. --stack 65536)
    # cflags: <flags>           extra gcc options/objects (DASH_CFLAGS), paths relative to the repo
    # emu-config: key = value   extra FS-UAE option (e.g. bsdsocket_library = 1); tests with
                                the same options share one boot
    # emu-system: VARIABLE      run with the Workbench files in $VARIABLE instead (skip if unset)
    # emu-needs: x.library      skip on the emulator when $DASH_EMU_SYS has no Libs/x.library;
                                amisslmaster.library: the system is $DASH_EMU_SYS_SSL (AmiSSL)
    # emu-server: script.py PORT  the test uses the network: FS-UAE gets bsdsocket.library (the PC's
                                network) and tests/servers/script.py PORT runs on the PC meanwhile

Environment: $DASH_KICKSTART (A1200 Kickstart 3.1; without it FS-UAE uses AROS and the
results do not count) and $DASH_EMU_SYS (Workbench files), as in Dash.
"""

import argparse
import os
import shlex
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DASH = Path(os.environ.get("DASH", Path.home() / "Projects" / "FreeMEMLang"))
BUILD = ROOT / "build" / "tests"
EMU_BASE = ""


def directives(src: Path, key: str):
    tag = f"# {key}:"
    return [l.split(tag, 1)[1].strip() for l in src.read_text().splitlines() if l.strip().startswith(tag)]


def expected_lines(src: Path):
    """The expected output, and the numbers (from 1) of the lines that do not apply to this machine"""
    on_31 = os.environ.get("HANGAR_MAQUINA", "31") == "31"
    lines, not_here = [], []
    for l in src.read_text().splitlines():
        l = l.strip()
        for tag, applies in (("# expect-out:", True), ("# expect-out-31:", on_31)):
            if l.startswith(tag):
                lines.append(l.split(tag, 1)[1].strip())
                if not applies:
                    not_here.append(len(lines))
    return lines, not_here


def compile_test(src: Path, memcheck: bool):
    exe = BUILD / src.stem
    # $HANGAR_DASH_OPCIONES: las mismas opciones que tools/paquete.sh (--gcc --cpu 68020)
    cmd = [sys.executable, str(DASH / "dash")] + os.environ.get("HANGAR_DASH_OPCIONES", "").split() + [str(src), "-o", str(exe)]
    if memcheck or any(l.strip() == "# memcheck" for l in src.read_text().splitlines()):
        cmd.append("--memcheck")
    for f in directives(src, "dash-flags"):
        cmd += shlex.split(f)
    # ./dash runs "python3 -m compiler.main" and writes build/ in the current directory:
    # the compiler comes from $DASH, build/ is ours (imports: relative to the test file)
    env = dict(os.environ, PYTHONPATH=str(DASH) + os.pathsep + os.environ.get("PYTHONPATH", ""))
    extra = " ".join(directives(src, "cflags"))
    if extra:
        env["DASH_CFLAGS"] = (env.get("DASH_CFLAGS", "") + " " + extra).strip()
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=ROOT, env=env)
    if r.returncode != 0 or not exe.exists():
        return None, (r.stdout + r.stderr).strip()
    return exe, None


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("filter", nargs="?")
    ap.add_argument("--no-emu", action="store_true")
    ap.add_argument("--memcheck", action="store_true")
    # (the tests with the same emulator config run in one session: it gets this plus 20 s per test)
    ap.add_argument("--timeout", type=float, default=600)
    ap.add_argument("-v", "--verbose", action="store_true")
    args = ap.parse_args()

    if not (DASH / "dash").exists():
        print(f"Dash not found in {DASH} (set $DASH)", file=sys.stderr)
        return 2
    sys.path.insert(0, str(DASH / "tools"))
    from emu_run import run_programs

    tests = sorted((ROOT / "tests").glob("test_*.dash"))
    if args.filter:
        tests = [t for t in tests if args.filter in t.stem]
    # the program must compile too (it is not run: it waits for the user)
    programas = [] if args.filter else [ROOT / "src" / "hangar.dash"]
    BUILD.mkdir(parents=True, exist_ok=True)
    results = {}          # name -> (ok, message)
    to_run = {}           # emu config -> [(src, exe, expected)]
    sysdir = os.environ.get("DASH_EMU_SYS", "")
    t0 = time.time()
    for prog in programas:
        exe, err = compile_test(prog, args.memcheck)
        results["src/" + prog.stem] = (False, "compile failed:\n" + err) if err else (True, "compiled")
    for src in tests:
        exe, err = compile_test(src, args.memcheck)
        if err:
            results[src.stem] = (False, "compile failed:\n" + err)
            continue
        expected, not_here = expected_lines(src)
        system = os.environ.get("DASH_EMU_SYS_SSL", "") if "amisslmaster.library" in directives(src, "emu-needs") else sysdir
        # emu-system: VARIABLE   another emulated system ($VARIABLE: a whole Workbench, with C:Execute...); skipped
        # when that variable is not set
        for var in directives(src, "emu-system"):
            system = os.environ.get(var, "")
        missing = [lib for lib in directives(src, "emu-needs")
                   if not any((Path(system) / d / lib).exists() for d in ("Libs", "AmiSSL/Libs"))]
        if directives(src, "emu-system") and not system:
            missing = ["$" + directives(src, "emu-system")[0]]
        if not expected or args.no_emu:
            results[src.stem] = (True, "compiled")
        elif missing:
            results[src.stem] = (True, f"compiled (emulator skipped: no {', '.join(missing)})")
        else:
            cfg = EMU_BASE + "".join(c + "\n" for c in directives(src, "emu-config"))
            if directives(src, "emu-server"):
                cfg += "bsdsocket_library = 1\n"
            to_run.setdefault((cfg, system), []).append((src, exe, expected, not_here))

    if to_run and not os.environ.get("DASH_KICKSTART"):
        print("warning: $DASH_KICKSTART not set, FS-UAE uses AROS: results do not count", file=sys.stderr)
    for (cfg, system), group in to_run.items():
        servers = [subprocess.Popen([sys.executable, str(ROOT / "tests" / "servers" / d.split()[0])] + d.split()[1:],
                                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                   for src, *_ in group for d in directives(src, "emu-server")]
        if servers:
            time.sleep(1)       # let them listen
        try:
            outs = run_programs([exe for _, exe, *_ in group], timeout=args.timeout + 20 * len(group),
                                kickstart=os.environ.get("DASH_KICKSTART"), extra_config=cfg, system=system or None)
        except RuntimeError as e:
            for src, *_ in group:
                results[src.stem] = (False, f"emulator: {e}")
            continue
        finally:
            for server in servers:
                server.kill()
                server.wait()
        for (src, _, expected, not_here), out in zip(group, outs):
            got = (out.output or "").replace("\r", "").splitlines()
            for i in not_here:
                if i <= len(got):
                    expected[i - 1] = got[i - 1]
            leak = None
            if args.memcheck and not any(e.startswith("memcheck:") for e in expected):
                # --memcheck adds a summary line: nothing alive and no errors, or it fails
                summary = [g for g in got if g.startswith("memcheck:")]
                got = [g for g in got if not g.startswith("memcheck:")]
                # (a program that allocates nothing has no memory runtime and prints none)
                if summary and ("vivos 0 objetos y 0 strings" not in summary[-1] or "errores 0" not in summary[-1]):
                    leak = summary[-1]
            if leak:
                results[src.stem] = (False, "memcheck: " + leak)
            elif out.timed_out:
                results[src.stem] = (False, "TIMEOUT\n" + "\n".join(got))
            elif got == expected and out.rc == 0:
                skipped = f"; line {', '.join(map(str, not_here))}: only on 3.1, not checked" if not_here else ""
                results[src.stem] = (True, "ok (emulator)" + skipped)
            else:
                diff = [f"  line {i + 1}: expected {e!r}, got {g!r}"
                        for i, (e, g) in enumerate(zip(expected + [None] * len(got), got + [None] * len(expected)))
                        if e != g and not (e is None and g is None)]
                results[src.stem] = (False, f"RC={out.rc}\n" + "\n".join(diff[:10]) +
                                     ("\n--- output:\n" + "\n".join(got) if args.verbose else ""))

    failed = 0
    names = ["src/" + p.stem for p in programas] + [t.stem for t in tests]
    for name in names:
        ok, msg = results[name]
        failed += not ok
        first, _, rest = msg.partition("\n")
        print(f"{'PASS' if ok else 'FAIL'}  {name}: {first}")
        if not ok and rest:
            print("\n".join("      " + l for l in rest.splitlines()))
    print(f"\n{len(names) - failed}/{len(names)} passed ({time.time() - t0:.0f} s)")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
