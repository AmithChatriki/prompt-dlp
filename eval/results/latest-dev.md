# Results: dev set

Leak rate 11.0% (72 of 654 pastes with sensitive values let at least one through). False positives: 0.0% of ordinary benign pastes, 2.9% of look-alikes. Gates passed: 18 of 19.

Run 2026-12-02 10:24 UTC, engine commit uncommitted, dataset ae489829cf17, 1363 pastes.

## Gates

| Gate | Value | n | Threshold | Result |
|---|---|---|---|---|
| recall checksum clean | 100.0% | 95 | 99.0% | pass |
| recall checksum obfuscated | 100.0% | 103 | 95.0% | pass |
| recall checksum split | 93.6% | 94 | 90.0% | pass |
| recall prefix_secret clean | 100.0% | 237 | 99.0% | pass |
| recall prefix_secret obfuscated | 100.0% | 255 | 90.0% | pass |
| recall prefix_secret split | 94.1% | 221 | 90.0% | pass |
| recall format_only clean | 100.0% | 156 | 97.0% | pass |
| recall format_only obfuscated | 98.8% | 173 | 90.0% | pass |
| recall format_only split | 98.7% | 154 | 85.0% | pass |
| recall contextual_secret clean | 97.0% | 99 | 85.0% | pass |
| recall contextual_secret obfuscated | 93.3% | 105 | 75.0% | pass |
| recall contextual_secret split | 94.0% | 83 | 70.0% | pass |
| recall person clean | 78.0% | 91 | 80.0% | FAIL |
| recall address clean | 96.3% | 54 | 70.0% | pass |
| recall address split | 61.7% | 47 | 60.0% | pass |
| false positives ordinary | 0.0% | 468 | 2.0% | pass |
| false positives lookalike | 2.9% | 241 | 10.0% | pass |
| spill past the value | 1.1% | 1898 | 3.0% | pass |
| p95 latency 10 KB (ms) | 17.0 | 30 | 30 | pass |

## Recall by segment

### Entity type

| Segment | Caught | Recall | 95% interval |
|---|---|---|---|
| AADHAAR | 91/91 | 100.0% | 95.9% to 100.0% |
| ADDRESS_IN | 81/101 | 80.2% | 71.4% to 86.8% |
| ANTHROPIC_KEY | 97/99 | 98.0% | 92.9% to 99.4% |
| AWS_KEY | 93/96 | 96.9% | 91.2% to 98.9% |
| AWS_SECRET | 96/97 | 99.0% | 94.4% to 99.8% |
| CARD | 103/107 | 96.3% | 90.8% to 98.5% |
| CONN_STRING | 101/101 | 100.0% | 96.3% to 100.0% |
| EMAIL | 94/94 | 100.0% | 96.1% to 100.0% |
| GENERIC_SECRET | 75/89 | 84.3% | 75.3% to 90.4% |
| GITHUB_TOKEN | 104/105 | 99.0% | 94.8% to 99.8% |
| GSTIN | 92/94 | 97.9% | 92.6% to 99.4% |
| IFSC | 93/94 | 98.9% | 94.2% to 99.8% |
| JWT | 109/110 | 99.1% | 95.0% to 99.8% |
| OPENAI_KEY | 102/102 | 100.0% | 96.4% to 100.0% |
| PAN | 104/104 | 100.0% | 96.4% to 100.0% |
| PERSON | 71/91 | 78.0% | 68.5% to 85.3% |
| PHONE_IN | 93/95 | 97.9% | 92.6% to 99.4% |
| PRIVATE_KEY | 99/105 | 94.3% | 88.1% to 97.4% |
| SLACK_TOKEN | 96/96 | 100.0% | 96.2% to 100.0% |
| UPI_ID | 95/96 | 99.0% | 94.3% to 99.8% |

### Context

| Segment | Caught | Recall | 95% interval |
|---|---|---|---|
| prose | 495/529 | 93.6% | 91.2% to 95.4% |
| code | 472/480 | 98.3% | 96.7% to 99.2% |
| logs | 449/478 | 93.9% | 91.4% to 95.7% |
| tables | 473/480 | 98.5% | 97.0% to 99.3% |

### Difficulty

| Segment | Caught | Recall | 95% interval |
|---|---|---|---|
| clean | 707/732 | 96.6% | 95.0% to 97.7% |
| obfuscated | 627/636 | 98.6% | 97.3% to 99.3% |
| split | 555/599 | 92.7% | 90.3% to 94.5% |

Type label correct on 99.9% of caught values. 1.1% of findings in pastes with sensitive values (20 of 1898) reach past the labelled value.

## False positives

| Benign kind | Flagged | Rate |
|---|---|---|
| ordinary | 0/468 | 0.0% |
| lookalike | 7/241 | 2.9% |

| Detector | False hits |
|---|---|
| PHONE_IN | 7 |

## Scan latency, pattern tier

| Paste size | p50 ms | p95 ms |
|---|---|---|
| 1kb | 1.54 | 1.60 |
| 10kb | 14.19 | 17.03 |
| 100kb | 144.62 | 176.27 |

## Examples

Synthetic values, shown escaped. Three per detector.

| Missed | Value |
|---|---|
| ADDRESS_IN | `H.No. 743\nLal Circle\nKota\n-423641` |
| ADDRESS_IN | `79/765\nPingle Marg, Durg\r\n-597758` |
| ADDRESS_IN | `H.No. 232\nBhardwaj Path\n\r\nNandyal 825021` |
| ANTHROPIC_KEY | `sk-ant-api03-Qc\nM7hjZHnkbDg0l_sYgFYJfnfdvoyp1w34nHvAaCWfPcy` |
| ANTHROPIC_KEY | `sk-ant-api03-B-yqc2MzYZWCD2LzwvDh6D_3\n  JzJoP9iUQ0FZhsL4Gh8` |
| AWS_KEY | `ASIAZ\r\nUWUP3M4U5P3GCYB` |
| AWS_KEY | `ASIAFHOQBRUXLN\r\nXYGS4W` |
| AWS_KEY | `ASIADOKFYRU5RSI\r\nWKJXO` |
| AWS_SECRET | `21cV+wZQNMaw+j2yAvqbC\n  Bu8D816K2gHdtFjZeLE` |
| CARD | `4719\r\n 6846 3649 6072` |
| CARD | `5541 \n  1339 2167 8904` |
| CARD | `5117 2729 \n9746 2621` |
| GENERIC_SECRET | `\uff03\uff54\uff21\uff58\uff41\uff56\uff31\uff4d\uff2a\uff2e` |
| GENERIC_SECRET | `\uff33\uff31\uff29\uff4d\uff59\uff13\uff48\uff4f\uff2a\uff19` |
| GENERIC_SECRET | `\uff23\uff19\uff35\uff35\uff55\uff28\uff48\uff25\uff03\uff47` |
| GITHUB_TOKEN | `ghp_vTlaZLSDn0gURhbqSoqXwD1aJVBgf\r\nVawyFRX` |
| GSTIN | `25BIXG\nM4277W6Z4` |
| GSTIN | `06PRIP\r\nZ4194M1ZG` |
| IFSC | `HDF\nC0393392` |
| JWT | `eyJhbGciOiAiSFMyN\nTYiLCAidHlwIjogIkpXVCJ9.eyJzdWIiOiAiOTc0O` |
| PERSON | `Adya Srinivas` |
| PERSON | `Jairaj Nair` |
| PERSON | `Krishna Halder` |
| PHONE_IN | `757 - 385 - 361 - 6` |
| PHONE_IN | `975 644 170 2` |
| PRIVATE_KEY | `-----BEGIN PRIVAT\nE KEY-----\nxiOE/4hR2/QMTG3ReQvW6WpYehZpI` |
| PRIVATE_KEY | `-----BEGIN PRIVATE KEY-----\nM6S+y9l7cSUERTdk/5+PNeErSIw0Dmw` |
| PRIVATE_KEY | `-----BEGIN EC PRIVATE KEY-----\nT/hLqi6wEAWYqn4gHBKi02Hg1eol` |
| UPI_ID | `harshil5@okhdfcb\nank` |

| False hit | Text |
|---|---|
| PHONE_IN | `9862390192` |
| PHONE_IN | `6450696573` |
| PHONE_IN | `6870217236` |
