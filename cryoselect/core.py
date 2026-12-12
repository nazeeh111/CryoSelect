"""Shape-constrained DC identification. Units throughout: mV, microamperes.

No fitting library, prior, circuit result or evaluation label enters this module.
Biases are positive magnitudes. For pMOS the measured drain current is negated,
not rectified. Source and body are at the same potential.
"""

import math
from dataclasses import dataclass
from fractions import Fraction
from functools import lru_cache
from itertools import combinations


@lru_cache(maxsize=65536)
def _endpoints(absolute, relative, cap, y):
    # For the declared grid, every endpoint is an integer multiple of
    # 1/200 uA. Form this integer before rounding to a float. Computing
    # y +/- (a + r*abs(y)) in binary can turn a shared endpoint into a gap.
    if absolute == 0.25 and relative == 0.05 and abs(y) <= 10000:
        q = round(10 * y)
        if q / 10 == y:
            return max(0.0, (20 * q - 50 - abs(q)) / 200), min(cap, (20 * q + 50 + abs(q)) / 200)
    # Other decimal inputs and the unrounded diagnostic use a rational
    # calculation before the single conversion for display and storage.
    x = Fraction(str(y))
    radius = Fraction(str(absolute)) + Fraction(str(relative)) * abs(x)
    return float(max(0, x - radius)), float(min(Fraction(str(cap)), x + radius))


@lru_cache(maxsize=65536)
def normalized(current, weight):
    """Preserve decimal threshold ties such as 0.3 / 0.1 == 3."""
    if weight in (1.0, 0.25):
        return current / weight
    return float(Fraction(str(current)) / Fraction(str(weight)))


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key {key}")
        result[key] = value
    return result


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
            any(type(v) is not int or v not in self.drains for v in self.available)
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
        return min(normalized(grid[i][j], w) for i, j, w in self.modes)

    def interval(self, y):
        if not number(y):
            raise ValueError("reading must be finite")
        return _endpoints(self.absolute, self.relative, self.cap, y)


@dataclass
class Box:
    lower: list
    upper: list
    lo: float | None
    hi: float | None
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


def advice(spec, box, *, request=None, point_only=False, proved_refusal=False):
    """Turn an identification interval into the next action and regret bounds.

    The primary rule requires unanimous feasibility. The price of refusal is
    reported for transparency, not used to override a missing certificate.
    """
    valid = box.status != "mismatch"
    definite = box.status in ("single", "fallback")
    if request is not None and (request not in spec.menu or box.status != "ambiguous"):
        raise ValueError("only an unresolved decision can request a menu column")
    if proved_refusal and (box.status != "ambiguous" or request is not None):
        raise ValueError("only an ambiguous stopped interval can be a proven refusal")
    if point_only and definite:
        return dict(
            action=box.status,
            certified=False,
            worst_loss=None,
            reason="point estimate without an uncertainty certificate",
        )
    risk = None
    if valid:
        risk = dict(
            single=min(1.0, max(0.0, 1.0 - box.lo / spec.target)),
            fallback=min(1.0, max(0.0, box.hi / spec.target - 1.0)),
            abstain=spec.refusal,
        )
    if definite:
        action = box.status
        reason = "all feasible surfaces agree"
    elif request is not None:
        action = "measure"
        reason = "interval straddles the requirement"
    elif proved_refusal:
        action = "abstain"
        reason = "all feasible full-menu continuations still straddle the requirement"
    else:
        action = "abstain"
        reason = (
            "no jointly feasible surface" if not valid else "ambiguous at the acquisition limit"
        )
    return dict(action=action, certified=definite, worst_loss=risk, reason=reason)
