# rnx and Go: eight tricks

Small jobs where rnx's defaults behave differently from Go's. Each one is the
same program in [`rn/`](rn) and in [`go/`](go), run on default settings except
where noted:

| Program | What it does |
|---|---|
| `serve` | A web handler that loops forever. Three visitors wait 3 s each; then the server's CPU use is sampled for 2 s. |
| `edit.rn`, written by `tricks.py` | One line changes before each of 20 runs, timed until the process exits. Go uses `go run` with its build cache warm. |
| `child` | Runs `sh` with a 1 s limit; the shell starts `sleep 12.25` in the background and waits. |
| `hang` | Fetches from a local server that accepts the connection and never answers. Go is stopped at 90 s. |
| `bigint` | Parses `{"id": 9007199254740993}` without a declared type and writes it back. |
| `ovf` | Adds 1 to the largest `i64`. |
| `rename` | Renames `draft.txt` onto an existing `final.txt`. |
| `sum` | Fills 100,000,000 f64 values and reports the best of 10 sums: `x.sum()` in rnx, a plain loop or one goroutine per chunk in Go. Runs on 1, 4 and all CPUs with `taskset`. rnx needs `--budget` for the fill. |
| `fib` | A 200-million-step integer loop, five runs each. rnx needs `--budget`. |

`tricks.py` also drives `rnx repl` on a pseudo-terminal, interrupts `loop { }`
with Ctrl-C and checks that the session's bindings survive.

## Run

Build `rnx` at the published revision with
[`duckdb_showdown/build.sh`](../duckdb_showdown/README.md#prepare-the-runners-on-nano).
Download the Go release tarball from go.dev, check it against the sha256 in
`https://go.dev/dl/?mode=json` and unpack it. Then, from a new empty run
directory:

```sh
h=$HOME/work/rnx-bench/scripts/go_tricks
python3 -B "$h/tricks.py" "$rnx" "$go_root"
python3 -B "$h/report.py" . > report.md
```

The run takes about four minutes, most of it the 30 s and 90 s waits of `hang`.
It uses ports 3911, 3912 and 3920 on 127.0.0.1. Builds, caches, scratch files
and `results.json` stay in the run directory; Go's caches too
(`GOCACHE`, `GOPATH`, `GOTOOLCHAIN=local`, `GOENV=off`).
`report.py` checks every outcome it reports and stops if one differs.

## Graphic

[`poster.py`](poster.py) fills [`poster.html`](poster.html) with the run's
numbers, checks the outcomes it shows, renders the page with
`chrome-headless-shell` (Playwright's build works) and crops the image to the
content. The page loads its fonts from Google Fonts.

```sh
python3 -B "$h/poster.py" . figure.png --chrome "$chrome_headless_shell"
```
