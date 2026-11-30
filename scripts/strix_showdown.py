#!/usr/bin/env python3
"""Self-contained Strix source-to-completion showdown driver (Deno deprecated/omitted;
full 11-cell compute + AWFY matrix across rnx, LuaJIT, Lua 5.4, Bun, Node, Python,
Julia, Perl, Haskell (runghc + GHC -O2), Kotlin, and Scala 3).
"""
import argparse
import fcntl
import json
import os
import platform
import random
import shutil
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import compute_matrix

KERNELS = [
    ("fib", 16),
    ("loops", 16),
    ("numeric_calls", 16),
    ("awfy_sieve", 16),
    ("awfy_permute", 16),
    ("vec_iter_i64", 16),
    ("vec_iter_bool", 16),
    ("vec_append_million_i64", 1),
    ("vec_append_million_bool", 1),
]


def thermal(cpu: int) -> dict:
    counters = Path(f"/sys/devices/system/cpu/cpu{cpu}/thermal_throttle")
    if not counters.is_dir():
        return {}
    return {p.name: int(p.read_text()) for p in counters.glob("*throttle_count")}


def build_rnx(rnx_src: Path, target: Path, base_env: dict) -> Path:
    env = dict(base_env, CARGO_TARGET_DIR=str(target), CARGO_INCREMENTAL="0")
    subprocess.run(
        ["cargo", "+1.98.1", "build", "--locked", "--release", "--bin", "rnx"],
        cwd=rnx_src,
        env=env,
        check=True,
    )
    binary = target / "release/rnx"
    assert binary.is_file(), binary
    return binary


def version_of(cmd: list[str], env: dict) -> str:
    p = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=30)
    lines = [ln.strip() for ln in (p.stdout + "\n" + p.stderr).splitlines() if ln.strip()]
    if not lines:
        return "unknown"
    if len(lines) >= 2 and lines[0].startswith("rnx ") and lines[1].startswith("rune "):
        return f"{lines[0]} / {lines[1]}"
    return lines[0]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rnx-src", type=Path, required=True)
    ap.add_argument("--rev", required=True)
    ap.add_argument("--scripts-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--extra-bin", type=Path, default=None)
    ap.add_argument("--julia", type=Path, default=None)
    ap.add_argument("--julia-depot", type=Path, default=None)
    ap.add_argument("--haskell-dir", type=Path, default=None)
    ap.add_argument("--jvm-dir", type=Path, default=None)
    ap.add_argument("--cpu", type=int, default=4)
    ap.add_argument("--blocks", type=int, default=12)
    ap.add_argument("--warmups", type=int, default=2)
    ap.add_argument("--seed", type=int, default=20261130)
    ap.add_argument("--md", type=Path, default=None)
    args = ap.parse_args()

    rnx_src = args.rnx_src.resolve()
    scripts = args.scripts_dir.resolve()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    fixtures = out / "fixtures"
    fixtures.mkdir(exist_ok=True)

    path_parts = []
    if args.extra_bin:
        path_parts.append(str(args.extra_bin.resolve()))
    path_parts += [
        str(Path.home() / ".cargo/bin"),
        str(Path.home() / ".bun/bin"),
        str(Path.home() / ".juliaup/bin"),
        str(Path.home() / ".local/bin"),
        os.environ.get("PATH", ""),
    ]
    path_env = ":".join(path_parts)
    base_env = dict(
        os.environ,
        PATH=path_env,
        RNX_CONFIG="",
        NO_COLOR="1",
        PYTHONDONTWRITEBYTECODE="1",
        BUN_RUNTIME_TRANSPILER_CACHE_PATH="0",
        NODE_DISABLE_COMPILE_CACHE="1",
        JULIAUP_NO_SELFUPDATE="1",
        LUA_PATH=str(scripts / "?.lua") + ";;",
    )
    if args.julia_depot:
        base_env["JULIA_DEPOT_PATH"] = str(args.julia_depot.resolve())

    def exe(name: str) -> str | None:
        return shutil.which(name, path=path_env)

    print(f"Building rnx {args.rev[:8]} on {platform.node()}...")
    rnx_bin = str(build_rnx(rnx_src, out / "rnx-target", base_env))

    # Copy pure-Lua json.lua next to scripts if needed (from Nov 19 input).
    if not (scripts / "json.lua").is_file() and args.extra_bin:
        cand = args.extra_bin.resolve().parent / "input/json.lua"
        if cand.is_file():
            shutil.copy2(cand, scripts / "json.lua")

    runtimes: dict[str, dict] = {}
    for label, flags in [
        ("rnx", []),
        ("rnx native off", ["--native=off"]),
        ("rnx legacy", ["--engine=legacy"]),
    ]:
        runtimes[label] = dict(
            lang="rune",
            bare=[[rnx_bin, "--color=never", "run", *flags, str(scripts / "bare.rn")]],
            json=[[rnx_bin, "--color=never", "run", *flags, str(scripts / "json.rn")]],
            run_prefix=[rnx_bin, "--color=never", "run", *flags, "--budget", str(2**40 - 1)],
            ver=[rnx_bin, "version"],
        )

    if (luajit := exe("luajit")):
        bare_lua = fixtures / "bare.lua"
        bare_lua.write_text("print(42)\n")
        runtimes["LuaJIT"] = dict(
            lang="lua",
            bare=[[luajit, str(bare_lua)]],
            json=[[luajit, str(scripts / "json_pure.lua")]],
            run_prefix=[luajit],
            ver=[luajit, "-v"],
        )
    if (lua54 := exe("lua54") or exe("lua5.4")):
        bare_lua = fixtures / "bare.lua"
        bare_lua.write_text("print(42)\n")
        runtimes["Lua 5.4"] = dict(
            lang="lua",
            bare=[[lua54, str(bare_lua)]],
            json=[[lua54, str(scripts / "json_pure.lua")]],
            run_prefix=[lua54],
            ver=[lua54, "-v"],
        )
    if (bun := exe("bun")):
        bare_js = fixtures / "bare.js"
        bare_js.write_text("console.log(42);\n")
        runtimes["Bun"] = dict(
            lang="javascript",
            bare=[[bun, str(bare_js)]],
            json=[[bun, str(scripts / "json.js")]],
            run_prefix=[bun],
            ver=[bun, "--version"],
        )
    if (node := exe("node")):
        bare_js = fixtures / "bare.js"
        bare_js.write_text("console.log(42);\n")
        runtimes["Node"] = dict(
            lang="javascript",
            bare=[[node, str(bare_js)]],
            json=[[node, str(scripts / "json.js")]],
            run_prefix=[node],
            ver=[node, "--version"],
        )
    if (py := exe("python3")):
        bare_py = fixtures / "bare.py"
        bare_py.write_text("print(42)\n")
        runtimes["Python"] = dict(
            lang="python",
            bare=[[py, "-B", str(bare_py)]],
            json=[[py, "-B", str(scripts / "bench_json.py")]],
            run_prefix=[py, "-B"],
            ver=[py, "--version"],
        )
    julia_bin = str(args.julia.resolve()) if args.julia else exe("julia")
    if julia_bin:
        bare_jl = fixtures / "bare.jl"
        bare_jl.write_text("println(42)\n")
        runtimes["Julia"] = dict(
            lang="julia",
            bare=[[julia_bin, "--startup-file=no", str(bare_jl)]],
            json=[[julia_bin, "--startup-file=no", str(scripts / "json.jl")]],
            run_prefix=[julia_bin, "--startup-file=no"],
            ver=[julia_bin, "--version"],
        )
    if (perl := exe("perl")):
        bare_pl = fixtures / "bare.pl"
        bare_pl.write_text('print "42\\n";\n')
        runtimes["Perl"] = dict(
            lang="perl",
            bare=[[perl, str(bare_pl)]],
            json=[[perl, str(scripts / "json.pl")]],
            run_prefix=[perl],
            ver=[perl, "-e", 'print "$^V\\n"'],
        )
    if args.haskell_dir and (args.haskell_dir / "ghc-local").is_file():
        ghc = str(args.haskell_dir / "ghc-local")
        runghc = str(next((args.haskell_dir / "root/usr/lib/ghc/bin").glob("runghc-*")))
        hs_dir = scripts / "haskell/from-source"
        if (hs_dir / "bare.hs").is_file():
            runtimes["Haskell (runghc)"] = dict(
                lang="haskell_runghc",
                bare=[[runghc, "-f", ghc, str(hs_dir / "bare.hs")]],
                json=None,
                ghc=ghc,
                runghc=runghc,
                hs_dir=hs_dir,
                ver=[ghc, "--version"],
            )
            runtimes["Haskell (GHC -O2)"] = dict(
                lang="haskell_ghc",
                bare=[
                    [ghc, "-v0", "-O2", "-fforce-recomp", "-outputdir", "{out}", "-o", "{out}/program", str(hs_dir / "bare.hs")],
                    ["{out}/program"],
                ],
                json=None,
                ghc=ghc,
                hs_dir=hs_dir,
                ver=[ghc, "--version"],
            )
    if args.jvm_dir and (args.jvm_dir / "kotlinc/bin/kotlinc").is_file():
        java = exe("java") or "/usr/bin/java"
        kotlinc = str(args.jvm_dir / "kotlinc/bin/kotlinc")
        klib = str(args.jvm_dir / "kotlinc/lib/kotlin-stdlib.jar")
        kjson = str(args.jvm_dir / "input/json.jar")
        kcp = f"{klib}:{kjson}"
        runtimes["Kotlin"] = dict(
            lang="kotlin",
            bare=[
                [kotlinc, str(args.jvm_dir / "input/bare.kt"), "-classpath", kjson, "-d", "{out}"],
                [java, "-cp", "{out}:" + kcp, "BareKt"],
            ],
            json=[
                [kotlinc, str(args.jvm_dir / "input/json.kt"), "-classpath", kjson, "-d", "{out}"],
                [java, "-cp", "{out}:" + kcp, "JsonKt"],
            ],
            kotlinc=kotlinc,
            klib=klib,
            java=java,
            ver=["cat", str(args.jvm_dir / "kotlinc/build.txt")],
        )
    if args.jvm_dir and (args.jvm_dir / "scalac").is_dir():
        java = exe("java") or "/usr/bin/java"
        scp = os.pathsep.join(map(str, sorted((args.jvm_dir / "scalalib").glob("*.jar"))))
        scalac_cp = str(args.jvm_dir / "scalac/*")
        runtimes["Scala"] = dict(
            lang="scala",
            bare=[
                [java, "-cp", scalac_cp, "dotty.tools.dotc.Main", "-classpath", scp, "-d", "{out}", str(args.jvm_dir / "input/bare.scala")],
                [java, "-cp", "{out}:" + scp, "Bare"],
            ],
            json=[
                [java, "-cp", scalac_cp, "dotty.tools.dotc.Main", "-classpath", scp, "-d", "{out}", str(args.jvm_dir / "input/json.scala")],
                [java, "-cp", "{out}:" + scp, "Json"],
            ],
            scalac_cp=scalac_cp,
            scp=scp,
            java=java,
            ver=[java, "-cp", scalac_cp, "dotty.tools.dotc.Main", "-version"],
        )

    # Build jobs table.
    kernels_dir = rnx_src / "tools/routing-bench/kernels"
    million_dir = rnx_src / "rune/crates/rune/src/experimental_core/region/fixtures"
    jobs: dict[str, dict[str, list[list[str]]]] = {"startup": {}, "json": {}}
    for rname, rinfo in runtimes.items():
        if rinfo["bare"]:
            jobs["startup"][rname] = rinfo["bare"]
        if rinfo["json"]:
            jobs["json"][rname] = rinfo["json"]

    for kname, rounds in KERNELS:
        jobs[kname] = {}
        rn_src = (million_dir if "million" in kname else kernels_dir) / f"{kname}.rn"
        rn_out = fixtures / f"{kname}.rn"
        rn_out.write_text(
            rn_src.read_text()
            + f"\npub fn main(args) {{let checksum=0;for i in 0..{rounds} {{checksum=(checksum+kernel(i%97+1))%1000000007;}}checksum}}\n"
        )
        lua_base = f"vec_iter_{kname.rsplit('_', 1)[1]}" if "million" in kname else kname
        lua_src = kernels_dir / f"{lua_base}.lua"
        lua_text = lua_src.read_text()
        if "million" in kname:
            lua_text = lua_text.replace("for i=0,9999 do", "for i=0,999999 do", 1)
        lua_out = fixtures / f"{kname}.lua"
        lua_out.write_text(
            lua_text
            + f'\nlocal checksum=0 for i=0,{rounds-1} do checksum=(checksum+kernel(i%97+1))%1000000007 end io.write(string.format("%.0f\\n",checksum))\n'
        )
        lang_files = {"rune": rn_out, "lua": lua_out}
        for lang, ext in [
            ("python", "py"),
            ("javascript", "js"),
            ("julia", "jl"),
            ("perl", "pl"),
            ("kotlin", "kt"),
            ("scala", "scala"),
        ]:
            p = fixtures / f"{kname}.{ext}"
            p.write_text(compute_matrix.port(kname, lang, rounds))
            lang_files[lang] = p

        for rname, rinfo in runtimes.items():
            lang = rinfo["lang"]
            if lang in ("rune", "lua", "python", "javascript", "julia", "perl"):
                jobs[kname][rname] = [[*rinfo["run_prefix"], str(lang_files[lang])]]
            elif lang == "haskell_runghc":
                hs_file = rinfo["hs_dir"] / f"{kname}.hs"
                if hs_file.is_file():
                    jobs[kname][rname] = [[rinfo["runghc"], "-f", rinfo["ghc"], str(hs_file), str(rounds)]]
            elif lang == "haskell_ghc":
                hs_file = rinfo["hs_dir"] / f"{kname}.hs"
                if hs_file.is_file():
                    jobs[kname][rname] = [
                        [rinfo["ghc"], "-v0", "-O2", "-fforce-recomp", "-outputdir", "{out}", "-o", "{out}/program", str(hs_file)],
                        ["{out}/program", str(rounds)],
                    ]
            elif lang == "kotlin":
                kt_file = lang_files["kotlin"]
                main_cls = kt_file.stem.capitalize().replace("_", "_")
                # Kotlin file `foo_bar.kt` generates `Foo_barKt`
                cls = kt_file.stem[0].upper() + kt_file.stem[1:] + "Kt"
                jobs[kname][rname] = [
                    [rinfo["kotlinc"], str(kt_file), "-d", "{out}"],
                    [rinfo["java"], "-cp", "{out}:" + rinfo["klib"], cls],
                ]
            elif lang == "scala":
                sc_file = lang_files["scala"]
                jobs[kname][rname] = [
                    [rinfo["java"], "-cp", rinfo["scalac_cp"], "dotty.tools.dotc.Main", "-classpath", rinfo["scp"], "-d", "{out}", str(sc_file)],
                    [rinfo["java"], "-cp", "{out}:" + rinfo["scp"], "Bench"],
                ]

    lease = open("/tmp/rnx-runtime-bench.lock", "a+")
    fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
    os.sched_setaffinity(0, {args.cpu})

    versions = {rname: version_of(rinfo["ver"], base_env) for rname, rinfo in runtimes.items()}
    verified: dict[str, object] = {}

    rnx_installed_cache = out / "rnx-installed-cache"
    rnx_installed_cache.mkdir(exist_ok=True)

    def run_cell(key: str, runtime: str) -> tuple[int, int | None]:
        with tempfile.TemporaryDirectory(dir=out) as scratch:
            stages = [[a.replace("{out}", scratch) for a in cmd] for cmd in jobs[key][runtime]]
            cache_dir = str(rnx_installed_cache) if runtimes[runtime]["lang"] == "rune" else f"{scratch}/cache"
            env = dict(base_env, XDG_CACHE_HOME=cache_dir, TMPDIR=scratch)
            start = time.perf_counter_ns()
            boundaries = []
            for cmd in stages:
                res = subprocess.run(
                    cmd, stdin=subprocess.DEVNULL, capture_output=True, env=env, cwd=scripts, timeout=300
                )
                end = time.perf_counter_ns()
                if res.returncode != 0:
                    raise RuntimeError((key, runtime, cmd, res.returncode, res.stderr.decode()[-2000:]))
                boundaries.append(end)
            val = json.loads(res.stdout) if key == "json" else int(res.stdout.strip())
            if key not in verified:
                verified[key] = val
            elif verified[key] != val:
                raise ValueError(f"checksum mismatch on {key}/{runtime}: {val} != {verified[key]}")
            compiled = boundaries[0] - start if len(stages) == 2 else None
            return end - start, compiled

    cases = [(k, r) for k, rs in jobs.items() for r in rs]
    print(f"Verifying {len(cases)} cells across {len(runtimes)} runtimes...")
    for k, r in cases:
        run_cell(k, r)
    print(f"All {len(cases)} cells verified! Running {args.warmups} warmup + {args.blocks} timed blocks...")

    rng = random.Random(args.seed)
    samples = []
    before = thermal(args.cpu)
    t0 = time.time()
    for block in range(-args.warmups, args.blocks):
        order = cases.copy()
        rng.shuffle(order)
        for idx, (k, r) in enumerate(order):
            ns, c_ns = run_cell(k, r)
            samples.append([block, idx, k, r, ns, c_ns])
        if block >= 0:
            print(f"  completed block {block + 1}/{args.blocks}", flush=True)
    after = thermal(args.cpu)

    receipt = dict(
        status="PASS",
        revision=args.rev,
        host=platform.node(),
        kernel=platform.release(),
        cpu=args.cpu,
        seed=args.seed,
        warmup_blocks=args.warmups,
        measured_blocks=args.blocks,
        started_unix=t0,
        finished_unix=time.time(),
        thermal_before=before,
        thermal_after=after,
        versions=versions,
        verified=verified,
        sample_columns=["block", "index", "fixture", "runtime", "source_to_exit_ns", "compile_link_ns"],
        samples=samples,
    )
    result_path = out / "RESULT.json"
    result_path.write_text(json.dumps(receipt, indent=1) + "\n")
    print(f"PASS {result_path}")

    medians: dict[tuple[str, str], float] = {}
    for k, r in cases:
        vals = [s[4] / 1e6 for s in samples if s[0] >= 0 and s[2] == k and s[3] == r]
        medians[(k, r)] = statistics.median(vals)

    def fmt(k: str, r: str) -> str:
        return f"{medians[(k, r)]:,.2f}" if (k, r) in medians else "—"

    cols1 = [
        ("startup", "Print 42"),
        ("json", "10k JSON"),
        ("fib", "Fib"),
        ("loops", "Loops"),
        ("numeric_calls", "Numeric calls"),
        ("awfy_sieve", "AWFY Sieve"),
        ("awfy_permute", "AWFY Permute"),
    ]
    cols2 = [
        ("vec_iter_i64", "List i64"),
        ("vec_iter_bool", "List bool"),
        ("vec_append_million_i64", "1M i64"),
        ("vec_append_million_bool", "1M bool"),
    ]
    lines = [
        f"# Source to completion on {platform.node()} · {time.strftime('%Y-%m-%d')}",
        "",
        f"Measured on {platform.node()} (CPU {args.cpu}) using published rnx `{args.rev[:8]}`. Values are **milliseconds from source to exit, median of {args.blocks} samples** (lower is faster). Deno is deprecated and omitted.",
        "",
        "| Runtime | " + " | ".join(h for _, h in cols1) + " |",
        "|---|" + "|".join("---:" for _ in cols1) + "|",
    ]
    for r in runtimes:
        lines.append(f"| {r} | " + " | ".join(fmt(k, r) for k, _ in cols1) + " |")
    lines += [
        "",
        "| Runtime | " + " | ".join(h for _, h in cols2) + " |",
        "|---|" + "|".join("---:" for _ in cols2) + "|",
    ]
    for r in runtimes:
        lines.append(f"| {r} | " + " | ".join(fmt(k, r) for k, _ in cols2) + " |")
    lines += [
        "",
        "## Versions & Thermal",
        "",
        f"- Thermal throttle counters (CPU {args.cpu}): `{before}` → `{after}`",
    ]
    for r, v in versions.items():
        lines.append(f"- **{r}**: `{v}`")
    report = "\n".join(lines) + "\n"
    if args.md:
        args.md.write_text(report)
        print(f"Wrote {args.md}")
    print("\n" + report)


if __name__ == "__main__":
    main()
