import math
from dataclasses import dataclass


@dataclass
class Rate:
    hits: int
    total: int

    @property
    def value(self) -> float:
        return self.hits / self.total if self.total else float("nan")

    def wilson(self, z: float = 1.96) -> tuple[float, float]:
        n = self.total
        if n == 0:
            return float("nan"), float("nan")
        p = self.hits / n
        centre = (p + z * z / (2 * n)) / (1 + z * z / n)
        half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
        return max(0.0, centre - half), min(1.0, centre + half)


def covered(spans: list[tuple[int, int]], start: int, end: int) -> bool:
    """True only if every character of [start, end) sits inside some span.
    Half a redacted key is still a leaked key."""
    pos = start
    for s, e in sorted(spans):
        if s > pos:
            break
        pos = max(pos, e)
        if pos >= end:
            return True
    return pos >= end


def percentile(samples: list[float], q: float) -> float:
    ordered = sorted(samples)
    k = (len(ordered) - 1) * q
    lo, hi = math.floor(k), math.ceil(k)
    return ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo)
