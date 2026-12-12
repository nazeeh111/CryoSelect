"""Shape-constrained DC identification. Units throughout: mV, microamperes.

No fitting library, prior, circuit result or evaluation label enters this module.
Biases are positive magnitudes. For pMOS the measured drain current is negated,
not rectified. Source and body are at the same potential.
"""

import math
from dataclasses import dataclass
from itertools import combinations


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


@dataclass(frozen=True)
class Spec:
    gates: tuple = (1110, 1480, 1850)
    drains: tuple = (10, 370, 740, 1110, 1480, 1850)
    # Each gate has one compliance voltage and one current multiplier.
    compliance: tuple = (1480, 740, 370)
    weights: tuple = (0.25, 0.75, 1.0)
    target: float = 100.0
    cap: float = 10000.0
    absolute: float = 0.25
    relative: float = 0.05
    refusal: float = 0.05

    available: tuple = ()

    @property
    def menu(self):
        """Only these lattice columns can actually be purchased."""
        return self.available or self.drains

    def __post_init__(self):
        if self.available and (
            len(self.available) < 2
            or any(type(v) is not int or v not in self.drains for v in self.available)
            or tuple(sorted(set(self.available))) != self.available
        ):
            raise ValueError("menu must be a strictly increasing subset of drain knots")
        for grid in (self.gates, self.drains):
            if (
                len(grid) < 2
                or not all(type(v) is int and v > 0 for v in grid)
                or tuple(sorted(set(grid))) != grid
            ):
                raise ValueError("bias grids must be strictly increasing positive integer mV")
        if not len(self.weights) == len(self.compliance) == len(self.gates):
            raise ValueError("one requirement per gate")
        if any(type(d) is not int or d not in self.drains for d in self.compliance):
            raise ValueError("every compliance voltage must be a lattice knot")
        if not all(number(a) and a > 0 for a in (*self.weights, self.target, self.cap)):
            raise ValueError("positive finite weights, load and current cap required")
        if self.target * max(self.weights) >= self.cap:
            raise ValueError("load requires a current below the instrument cap")
        if not all(number(a) and a >= 0 for a in (self.absolute, self.relative, self.refusal)):
            raise ValueError("invalid error bound or penalty")
        if self.relative >= 1 or self.refusal > 1:
            raise ValueError("relative must be below 1 and penalty at most 1")

    @classmethod
    def load(cls, raw):
        return cls(**{k: tuple(v) if isinstance(v, list) else v for k, v in raw.items()})

    @property
    def modes(self):
        return tuple(
            (i, self.drains.index(d), w)
            for i, (d, w) in enumerate(zip(self.compliance, self.weights, strict=False))
        )

    def capacity(self, grid):
        return min(grid[i][j] / w for i, j, w in self.modes)

    def interval(self, y):
        if not number(y):
            raise ValueError("reading must be finite")
        radius = self.absolute + self.relative * abs(y)
        return max(0.0, y - radius), min(self.cap, y + radius)


@dataclass
class Box:
    lower: list
    upper: list
    lo: float
    hi: float
    status: str

    def center(self):
        if self.status == "mismatch":
            raise ValueError("infeasible model class")
        return [
            [(a + b) / 2 for a, b in zip(x, y, strict=False)]
            for x, y in zip(self.lower, self.upper, strict=False)
        ]


def bounds(spec, seen, exact=False):
    """Sharp order bounds, including consistency of non-target observations.

    'seen' consists only of acquired columns, keyed by drain mV. Each is an
    ordered vector of currents at spec.gates. The lattice excludes d=0, where
    I=0 is imposed by the interpolant. Exact mode is for construction/tests.
    """
    m, n = len(spec.gates), len(spec.drains)
    lo = [[0.0] * n for _ in range(m)]
    hi = [[spec.cap] * n for _ in range(m)]
    for d, col in seen.items():
        if type(d) is not int or d not in spec.drains or len(col) != m:
            raise ValueError("bias or sweep length outside the menu")
        j = spec.drains.index(d)
        for i, y in enumerate(col):
            a, b = spec.interval(y)
            if exact:
                a, b = max(0.0, y), min(spec.cap, y)
            lo[i][j], hi[i][j] = a, b
    for i in range(m):
        for j in range(n):
            if i:
                lo[i][j] = max(lo[i][j], lo[i - 1][j])
            if j:
                lo[i][j] = max(lo[i][j], lo[i][j - 1])
    for i in reversed(range(m)):
        for j in reversed(range(n)):
            if i + 1 < m:
                hi[i][j] = min(hi[i][j], hi[i + 1][j])
            if j + 1 < n:
                hi[i][j] = min(hi[i][j], hi[i][j + 1])
            if lo[i][j] > hi[i][j]:
                return Box(lo, hi, None, None, "mismatch")
    a, b = spec.capacity(lo), spec.capacity(hi)
    status = "single" if a >= spec.target else "fallback" if b < spec.target else "ambiguous"
    return Box(lo, hi, a, b, status)


def certificate(spec, columns, costs=None):
    """Hindsight lower bound for a feasible realized full transcript.

    This is an evaluation oracle. It is never used to request a test. An
    ambiguous full transcript has no deciding certificate at any budget.
    """
    if set(columns) != set(spec.menu):
        raise ValueError("oracle requires the whole menu")
    if costs is None:
        costs = {d: 1 for d in spec.menu}
    if set(costs) != set(spec.menu) or any(not number(c) or c <= 0 for c in costs.values()):
        raise ValueError("one positive cost per sweep")
    decision = bounds(spec, columns).status
    if decision not in ("single", "fallback"):
        return None
    candidates = (
        (sum(costs[d] for d in s), s)
        for k in range(1, len(columns) + 1)
        for s in combinations(spec.menu, k)
    )
    for cost, subset in sorted(candidates):
        if bounds(spec, {d: columns[d] for d in subset}).status == decision:
            return cost, subset
    raise AssertionError("full menu must decide")


def assess(spec, box, reference):
    """Scores relative to an independent dense device-sweep summary, in uA."""
    if not number(reference):
        raise ValueError("invalid reference")
    truth = "single" if reference >= spec.target else "fallback"
    refused = box.status in ("ambiguous", "mismatch")
    wrong = not refused and truth != box.status
    # Unit-capped relative design loss. For a refusal, design regret is
    # undefined. Charge its fixed price when comparing overall performance.
    regret = min(1.0, abs(reference / spec.target - 1.0)) if wrong else 0.0
    return dict(
        truth=truth,
        refused=refused,
        wrong=wrong,
        regret=None if refused else regret,
        loss=spec.refusal if refused else regret,
        covered=box.lo is not None and box.lo <= reference <= box.hi,
    )
