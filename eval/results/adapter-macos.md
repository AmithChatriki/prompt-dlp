# Results: macOS adapter

Run 2026-12-03 18:23 UTC on macOS 27.2.1 (arm64), Python 3.12.10.

Redacted pastes: 173. Re-sent because the window never asked for the text: 0. Promised text read before the paste was sent (a clipboard watcher): 0. Time from paste to read, p95: 5 ms.

| Check | Result | Pass |
|---|---|---|
| Routing: redacted text to the target, original to the other window | 514/514 | pass |
| Pasteboard holds the original after every paste | 514/514 | pass |
| Original text reached the target | 0 | pass |
| Copy-out puts values back | yes | pass |
| Event tap callback time, p99 | 0.93 ms | pass |
| Added paste delay, p95 | 55 ms | pass |
| Event tap disabled by macOS | 0 | pass |
| Leak during a 500-paste soak | no | pass |

## Cases

| Fixture | Window | Routed | Pasteboard restored | Arrived after |
|---|---|---|---|---|
| sample: Support ticket | target | yes | yes | 73 ms |
| sample: Support ticket | not a target | yes | yes | 9 ms |
| sample: .env file | target | yes | yes | 61 ms |
| sample: .env file | not a target | yes | yes | 9 ms |
| sample: Server log | target | yes | yes | 66 ms |
| sample: Server log | not a target | yes | yes | 15 ms |
| sample: KYC sheet | target | yes | yes | 64 ms |
| sample: KYC sheet | not a target | yes | yes | 8 ms |
| nothing sensitive | target | yes | yes | 8 ms |
| nothing sensitive | not a target | yes | yes | 8 ms |
| 100 KB paste | target | yes | yes | 154 ms |
| 100 KB paste | not a target | yes | yes | 7 ms |
| sample with HTML on the pasteboard | target | yes | yes | 62 ms |
| sample with HTML on the pasteboard | not a target | yes | yes | 7 ms |
