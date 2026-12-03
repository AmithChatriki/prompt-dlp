# Results: test set

Leak rate 10.1% (29 of 287 pastes with sensitive values let at least one through). False positives: 0.0% of ordinary benign pastes, 2.8% of look-alikes. Gates passed: 19 of 19.

Run 2026-12-02 10:24 UTC, engine commit uncommitted, dataset ae489829cf17, 628 pastes.

## Gates

| Gate | Value | n | Threshold | Result |
|---|---|---|---|---|
| recall checksum clean | 100.0% | 49 | 99.0% | pass |
| recall checksum obfuscated | 100.0% | 41 | 95.0% | pass |
| recall checksum split | 92.1% | 38 | 90.0% | pass |
| recall prefix_secret clean | 100.0% | 99 | 99.0% | pass |
| recall prefix_secret obfuscated | 100.0% | 81 | 90.0% | pass |
| recall prefix_secret split | 96.6% | 87 | 90.0% | pass |
| recall format_only clean | 100.0% | 84 | 97.0% | pass |
| recall format_only obfuscated | 100.0% | 67 | 90.0% | pass |
| recall format_only split | 100.0% | 66 | 85.0% | pass |
| recall contextual_secret clean | 91.1% | 45 | 85.0% | pass |
| recall contextual_secret obfuscated | 89.7% | 39 | 75.0% | pass |
| recall contextual_secret split | 95.9% | 49 | 70.0% | pass |
| recall person clean | 81.6% | 49 | 80.0% | pass |
| recall address clean | 88.9% | 18 | 70.0% | pass |
| recall address split | 66.7% | 21 | 60.0% | pass |
| false positives ordinary | 0.0% | 232 | 2.0% | pass |
| false positives lookalike | 2.8% | 109 | 10.0% | pass |
| spill past the value | 0.7% | 802 | 3.0% | pass |
| p95 latency 10 KB (ms) | 10.5 | 30 | 30 | pass |

## Recall by segment

### Entity type

| Segment | Caught | Recall | 95% interval |
|---|---|---|---|
| AADHAAR | 49/49 | 100.0% | 92.7% to 100.0% |
| ADDRESS_IN | 30/39 | 76.9% | 61.7% to 87.4% |
| ANTHROPIC_KEY | 41/41 | 100.0% | 91.4% to 100.0% |
| AWS_KEY | 44/44 | 100.0% | 92.0% to 100.0% |
| AWS_SECRET | 43/43 | 100.0% | 91.8% to 100.0% |
| CARD | 31/33 | 93.9% | 80.4% to 98.3% |
| CONN_STRING | 39/39 | 100.0% | 91.0% to 100.0% |
| EMAIL | 46/46 | 100.0% | 92.3% to 100.0% |
| GENERIC_SECRET | 41/51 | 80.4% | 67.5% to 89.0% |
| GITHUB_TOKEN | 34/35 | 97.1% | 85.5% to 99.5% |
| GSTIN | 45/46 | 97.8% | 88.7% to 99.6% |
| IFSC | 46/46 | 100.0% | 92.3% to 100.0% |
| JWT | 29/30 | 96.7% | 83.3% to 99.4% |
| OPENAI_KEY | 38/38 | 100.0% | 90.8% to 100.0% |
| PAN | 36/36 | 100.0% | 90.4% to 100.0% |
| PERSON | 40/49 | 81.6% | 68.6% to 90.0% |
| PHONE_IN | 45/45 | 100.0% | 92.1% to 100.0% |
| PRIVATE_KEY | 34/35 | 97.1% | 85.5% to 99.5% |
| SLACK_TOKEN | 44/44 | 100.0% | 92.0% to 100.0% |
| UPI_ID | 44/44 | 100.0% | 92.0% to 100.0% |

### Context

| Segment | Caught | Recall | 95% interval |
|---|---|---|---|
| prose | 157/171 | 91.8% | 86.7% to 95.1% |
| code | 219/220 | 99.5% | 97.5% to 99.9% |
| logs | 206/222 | 92.8% | 88.6% to 95.5% |
| tables | 217/220 | 98.6% | 96.1% to 99.5% |

### Difficulty

| Segment | Caught | Recall | 95% interval |
|---|---|---|---|
| clean | 329/344 | 95.6% | 92.9% to 97.3% |
| obfuscated | 224/228 | 98.2% | 95.6% to 99.3% |
| split | 246/261 | 94.3% | 90.7% to 96.5% |

Type label correct on 100.0% of caught values. 0.7% of findings in pastes with sensitive values (6 of 802) reach past the labelled value.

## False positives

| Benign kind | Flagged | Rate |
|---|---|---|
| ordinary | 0/232 | 0.0% |
| lookalike | 3/109 | 2.8% |

| Detector | False hits |
|---|---|
| PHONE_IN | 3 |

## Scan latency, pattern tier

| Paste size | p50 ms | p95 ms |
|---|---|---|
| 1kb | 1.06 | 1.14 |
| 10kb | 10.02 | 10.48 |
| 100kb | 149.97 | 185.61 |

## Examples

Synthetic values, shown escaped. Three per detector.

| Missed | Value |
|---|---|
| ADDRESS_IN | `H.N\no. 68\nSathe Street\nArrah 388014` |
| ADDRESS_IN | `12/515, Walla Chowk\nRamgarh 7\r\n50444` |
| ADDRESS_IN | `63\nParikh Ganj, Katihar 829585` |
| CARD | `5502 4893 6355 \n  4269` |
| CARD | `4225 9396 6791 \n2091` |
| GENERIC_SECRET | `pLOZO\u200bnXpSJOtVyrZlG&\u200bIuwcN` |
| GENERIC_SECRET | `eaYEeKVaHrbUOX8*We*GyFI` |
| GENERIC_SECRET | `\uff2e\uff56\uff11\uff5a\uff29\uff45\uff57\uff10\uff2b\uff55` |
| GITHUB_TOKEN | `github_pat_\r\nez8125rsv0WcDlFqm0ygJb_gel7PwJlc4HdvEmcKFItcx` |
| GSTIN | `10NI\n  XAB8186T6ZO` |
| JWT | `eyJhbGciOiAiSFMyNTYiLCAidHlwIjogIkpXVCJ9.eyJzdWIiOiAiOTM0OTE` |
| PERSON | `Amara Panchal` |
| PERSON | `Mahika Basak` |
| PERSON | `Tanveer Varghese` |
| PRIVATE_KEY | `-----BEGIN PRIVATE KEY-----\ncSJgNU6aSEnLpy/p1YkzWL67iwFM/zQ` |

| False hit | Text |
|---|---|
| PHONE_IN | `6307138784` |
| PHONE_IN | `8572083560` |
| PHONE_IN | `6559382453` |
