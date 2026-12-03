# Results: Windows adapter

Run 2026-12-03 11:51 UTC on Windows-11-10.0.26300-SP0, Python 3.12.10. Hook installed 5 times (refreshed every 60 s).

Redacted pastes: 173. Re-sent because the window never asked for the text: 4. Clipboard busy just before the paste: 3 (held by explorer.exe). Text read by: (no window). Time from paste to read, p95: 3 ms.

| Check | Result | Pass |
|---|---|---|
| Routing: redacted text to the target, original to the other window | 514/514 | pass |
| Clipboard holds the original after every paste | 514/514 | pass |
| Original text reached the target | 0 | pass |
| Copy-out puts values back | yes | pass |
| Hook callback time, p99 | 0.17 ms | pass |
| Added paste delay, p95 | 37 ms | pass |
| Hook lost during a 500-paste soak | no | pass |

## Cases

| Fixture | Window | Routed | Clipboard restored | Arrived after |
|---|---|---|---|---|
| sample: Support ticket | target | yes | yes | 44 ms |
| sample: Support ticket | not a target | yes | yes | 11 ms |
| sample: .env file | target | yes | yes | 45 ms |
| sample: .env file | not a target | yes | yes | 11 ms |
| sample: Server log | target | yes | yes | 44 ms |
| sample: Server log | not a target | yes | yes | 14 ms |
| sample: KYC sheet | target | yes | yes | 41 ms |
| sample: KYC sheet | not a target | yes | yes | 12 ms |
| nothing sensitive | target | yes | yes | 20 ms |
| nothing sensitive | not a target | yes | yes | 11 ms |
| 100 KB paste | target | yes | yes | 173 ms |
| 100 KB paste | not a target | yes | yes | 8 ms |
| sample with HTML on the clipboard | target | yes | yes | 47 ms |
| sample with HTML on the clipboard | not a target | yes | yes | 9 ms |

Real AI apps are checked by hand: [docs/windows-manual-check.md](../../docs/windows-manual-check.md).
