Seven workflow checks on the gated head `b5c1f2992e1f88615ec4603f415b71cbf2f77426`: 7 check runs, 7 success, 0 red, 0 still running at snapshot time.

| check | status | conclusion |
|---|---|---|
| `typecheck (apps/web)` | completed | success |
| `typecheck (apps/desktop)` | completed | success |
| `typecheck (apps/client-sync)` | completed | success |
| `test (3.13)` | completed | success |
| `test (3.12)` | completed | success |
| `typecheck (apps/mobile)` | completed | success |
| `test (3.11)` | completed | success |

Commit statuses (the Status API, not check-runs - Vercel reports here and is invisible above):

| context | state | description |
|---|---|---|
| `Vercel – cubi-web-preview` | failure | Deployment rate limited — retry in 24 hours. |

Combined status: `failure`. The Vercel entry is account rate-limit state, reproduced on other lines' heads, and is not this diff.

## Why the CI witness certification carries to this head

The two served-browser legs were certified on `1794f36ccf35f28fc7558381407e4d7f776e7e7e` (runs 50542556982 and 50542563934, both `WITNESS_ACCEPTABLE`). The head carries only docs-only commits past that tree, so instead of burning another CI cycle the witness inputs are compared blob by blob:

| input | blob on the witnessed tree | blob on the gated head | carry |
|---|---|---|---|
| `apps/web/e2e/witness-boot.mjs` | 5de3d3f574ea21ad5d3fe4ebfd0f891c97219273 | 5de3d3f574ea21ad5d3fe4ebfd0f891c97219273 | SAME |
| `apps/web/e2e/top-down-estimation-v26.mjs` | bbdc9ae1e31e2271e0c17cae671f3e57131f0930 | bbdc9ae1e31e2271e0c17cae671f3e57131f0930 | SAME |
| `apps/web/e2e/level-resources-v26.mjs` | 3d3ceac3ee03a0487025bc121b2ddcd48aac6148 | 3d3ceac3ee03a0487025bc121b2ddcd48aac6148 | SAME |
| `docs/qa/tools/v26-help-parity-audit/ci-witness-verdict.mjs` | 646cccaeb603068e0df7773d1ebac9970a94d1be | 646cccaeb603068e0df7773d1ebac9970a94d1be | SAME |
| `tests/test_witness_report_gate_contract.py` | d785de685026f7e84c873fde8ed0509d5014daab | d785de685026f7e84c873fde8ed0509d5014daab | SAME |

All five inputs are the same blobs, so the certification covers the code the gated head carries. Measured with `git rev-parse <rev>:<path>`, not asserted.
