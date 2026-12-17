# rnx and Go: eight tricks · optiplex · 2026-12-17

Measured on optiplex (12th Gen Intel(R) Core(TM) i7-12700K, 16 CPUs, Linux 7.0.0-48-generic, package power limited to 100 W) with rnx built from `71a663ae` (rnx 0.0.0) and go1.27.5 linux/amd64. Each trick is the same small program in [`rn/`](../scripts/go_tricks/rn) and [`go/`](../scripts/go_tricks/go), run by [`tricks.py`](../scripts/go_tricks/tricks.py) on default settings unless a row says otherwise. [`report.py`](../scripts/go_tricks/report.py) wrote this page from the run's `results.json` and checks each outcome stated here.

| Trick | Go | rnx | Go's usual fix |
|---|---|---|---|
| A handler loops forever; three visitors wait 3 s each | visitors gave up at 3.0 s (TimeoutError), 3.0 s (TimeoutError), 3.0 s (TimeoutError); 3.0 cores still busy afterwards | answered 8.2 ms (HTTP 500), 15.5 ms (HTTP 500), 8.0 ms (HTTP 500); 0.0 cores busy afterwards | check the request's context inside the loop |
| Edit one line and run the file again (median of 20) | `go run` 53.7 ms | `rnx run` 5.3 ms | none: `go run` compiles and links |
| Run `sh` with a 1 s limit; it starts `sleep 12.25` in the background | returned after 12.25 s | returned after 1.01 s, `timed_out=true`, the background job ended | set `Cmd.WaitDelay` |
| Fetch from a server that accepts and never answers | still waiting when stopped at 90 s | `Err` after 30.0 s: the deadline of 30000 ms was exceeded | a `http.Client` with `Timeout` |
| Parse `{"id": 9007199254740993}` and write it back, untyped | `9007199254740992` | `9007199254740993` | a typed struct or `Decoder.UseNumber` |
| Add 1 to `9223372036854775807` | `-9223372036854775808`, no error | runtime error: numerical overflow in `i64` addition, with line and column | check before adding |
| Rename `draft.txt` onto an existing `final.txt` | no error; the old `final.txt` is gone | `Err`: destination already exists; `final.txt` unchanged | `os.Link`, then `os.Remove` |

In a live session (`rnx repl`), Ctrl-C ended `loop { }` in 0.2 ms and the session kept its bindings: `total(rows) + 36` then printed 42. Go has no live session to compare.

## Adding 100,000,000 f64 values

[`sum.rn`](../scripts/go_tricks/rn/sum.rn) fills an array with `((i * 37 % 1000) + 0.1) / 7` and times `x.sum()`; [`go/sum`](../scripts/go_tricks/go/sum/main.go) fills a slice the same way and times either a plain loop or one goroutine per equal chunk. Each program reports the best of 10 sums, pinned with `taskset`. The exact total of the stored inputs is 7,137,142,857.142858. rnx used `--budget` because filling the array takes more than two million work units.

| CPUs | Program | Best of 10 (ms) | Total | Off by |
|---:|---|---:|---:|---:|
| 1 | rnx `x.sum()` | 32.7 | 7,137,142,857.142848 | -9.35589e-06 |
| 1 | Go loop | 50.3 | 7,137,142,858.742609 | +1.59975 |
| 1 | Go, 4 goroutines | 50.3 | 7,137,142,856.747033 | -0.395824 |
| 1 | Go, 16 goroutines | 50.3 | 7,137,142,857.243178 | +0.100321 |
| 4 | rnx `x.sum()` | 16.2 | 7,137,142,857.142848 | -9.35589e-06 |
| 4 | Go loop | 50.8 | 7,137,142,858.742609 | +1.59975 |
| 4 | Go, 4 goroutines | 17.3 | 7,137,142,856.747033 | -0.395824 |
| 4 | Go, 16 goroutines | 17.2 | 7,137,142,857.243178 | +0.100321 |
| 16 | rnx `x.sum()` | 11.7 | 7,137,142,857.142848 | -9.35589e-06 |
| 16 | Go loop | 50.5 | 7,137,142,858.742609 | +1.59975 |
| 16 | Go, 4 goroutines | 15.4 | 7,137,142,856.747033 | -0.395824 |
| 16 | Go, 16 goroutines | 11.6 | 7,137,142,857.243178 | +0.100321 |

rnx adds in one fixed order whatever the number of threads, so its total is the same in every row. Go's total changes with the number of goroutines.

## Where Go still wins

- A 200-million-step integer loop ([`fib.rn`](../scripts/go_tricks/rn/fib.rn)): Go best 0.622 s, median 0.623 s; rnx best 0.651 s, median 0.653 s, both over 5 runs. rnx needs `--budget` for it: by default it stops a script after two million work units (`halted: 2000000 work units exceeded; --budget N raises it`).
- Size: a Go hello-world binary is 2.3 MB and runs alone; an rnx script needs the 63 MB `rnx` executable.
- Go is released for Linux, macOS and Windows; rnx is 0.0.0 and has only been run on Linux.
- Go serves HTTPS and HTTP/2 itself; `rnx serve` speaks plain HTTP/1 and needs a reverse proxy for TLS.
