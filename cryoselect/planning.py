"""Exact, offline planning for decimal JSON jobs.

The archived blind protocol binds eight source files. Keep its numerical path
unchanged and pass an exact specification through the same order propagation.
"""

import json
import math
from decimal import Decimal
from fractions import Fraction

from .completion import Completion, polarity_order
from .core import Spec, advice, bounds, unique_object
from .policy import next_sweep


def _number(value):
    if type(value) not in (int, float, Fraction) or not math.isfinite(value):
        raise ValueError("expected a finite number")
    return value if isinstance(value, Fraction) else Fraction(str(value))


class DecimalSpec(Spec):
    def __post_init__(self):
        # Reuse all geometry and menu rules. Validate the numeric fields before
        # comparing them, including when the demand is almost equal to the cap.
        Spec(
            gates=self.gates,
            drains=self.drains,
            available=self.available,
            compliance=self.compliance,
            weights=(1,) * len(self.weights),
        )
        for key in ("absolute", "relative", "refusal", "target", "cap"):
            object.__setattr__(self, key, _number(getattr(self, key)))
        object.__setattr__(self, "weights", tuple(map(_number, self.weights)))
        if min(*self.weights, self.target) <= 0 or self.target * max(self.weights) >= self.cap:
            raise ValueError("positive weights and target required with demand below the cap")
        if self.absolute < 0 or not 0 <= self.relative < 1 or not 0 <= self.refusal <= 1:
            raise ValueError("invalid error bound or refusal penalty")

    def interval(self, y):
        x = _number(y)
        radius = self.absolute + self.relative * abs(x)
        return max(0, x - radius), min(self.cap, x + radius)

    def capacity(self, grid):
        return min(Fraction(grid[i][j]) / w for i, j, w in self.modes)

    def missing(self, box):
        return {i for i, j, w in self.modes if box.lower[i][j] < self.target * w}

    def extreme(self, current, high):
        """Invert the report band at current, then round toward the allowed tenth."""
        x = Fraction(current)
        if high:
            limit = (x + self.absolute) / (1 - self.relative)
            return min(self.cap, Fraction(math.floor(10 * limit), 10))
        slope = 1 + self.relative if x >= self.absolute else 1 - self.relative
        limit = (x - self.absolute) / slope
        return max(-self.cap, Fraction(math.ceil(10 * limit), 10))


def _screen(spec, seen, box):
    if spec.absolute < Fraction(1, 20) or (10 * spec.cap).denominator != 1:
        raise ValueError("need a cap on the 0.1 uA grid and absolute error >= 0.05 uA")
    if any(abs(x) > spec.cap or (10 * x).denominator != 1 for col in seen.values() for x in col):
        raise ValueError("expected signed 0.1 uA readings in range")
    if box.status == "mismatch":
        return Completion(box, (), None, None)
    remaining = [d for d in spec.menu if d not in seen]

    def continuation(grid, high, status):
        extra = {
            d: tuple(spec.extreme(row[spec.drains.index(d)], high) for row in grid)
            for d in remaining
        }
        completed = bounds(spec, {**seen, **extra})
        if completed.status == "mismatch":
            raise ValueError("inconsistent continuation")
        return extra if completed.status == status else None

    passing = continuation(box.upper, True, "single")
    failing = continuation(box.lower, False, "fallback")
    active = []
    if box.status == "ambiguous":
        missing = spec.missing(box)
        for d in remaining:
            if failing and bounds(spec, {d: failing[d]}).status == "fallback":
                active.append(d)
            elif passing and missing - spec.missing(bounds(spec, {d: passing[d]})):
                active.append(d)
        if bool(active) != bool(passing or failing):
            raise ValueError("continuation lacks a witness")
    return Completion(box, tuple(active), passing, failing)


def _choose(spec, seen, box, state, preferred):
    """The released no-donor order, comparing outstanding demands exactly."""
    available = [d for d in spec.menu if d not in seen]
    direct = {spec.compliance[i] for i in spec.missing(box)}

    def distance(d):
        return min(abs(d - v) for v in direct)

    def rank(d):
        index = spec.compliance.index(d) if d in spec.compliance else len(spec.gates)
        return distance(d), index, d

    if state is None:
        return min(available, key=rank)
    if not state.active:
        return None
    choices = preferred or (min(available, key=rank),)
    return next(
        (d for d in choices if d in state.active), min(state.active, key=lambda d: (distance(d), d))
    )


def _uncertainty(spec, seen, box):
    """Keep the pooled column widths exact, including the inherited 0.0 floor."""

    def rank(j):
        total = sum(
            (Fraction(high[j]) - Fraction(low[j])) ** 2
            for low, high in zip(box.lower, box.upper, strict=True)
        )
        # Twice the distance from the lattice center avoids a fractional tie key.
        return total, -abs(2 * j - (len(spec.drains) - 1)), -j

    candidates = (spec.drains.index(d) for d in spec.menu if d not in seen)
    return spec.drains[max(candidates, key=rank)]


def decimal_token(token):
    """Decode before binary rounding. Keep a finite display range for JSON clients."""
    value = Decimal(token)
    if not math.isfinite(float(value)) or (value and not float(value)):
        raise ValueError("expected a finite, displayable decimal")
    return Fraction(value)


def endpoint(value, direction):
    """Round the numeric field outward if its displayed decimal would narrow the interval."""
    if value is None:
        return None
    shown = float(value)
    delta = Fraction(str(shown)) - value
    if (direction < 0 and delta > 0) or (direction > 0 and delta < 0):
        shown = math.nextafter(shown, direction)
    if not math.isfinite(shown):
        raise ValueError("capacity outside the finite display range")
    return shown


def plan(stream, method):
    """Return a request or decision using only the supplied numeric tokens."""
    job = json.load(
        stream,
        object_pairs_hook=unique_object,
        parse_float=decimal_token,
        parse_constant=decimal_token,
    )
    if not isinstance(job, dict) or not isinstance(job.get("seen"), dict):
        raise ValueError("expected an object with spec and seen")
    if not all(isinstance(column, list) for column in job["seen"].values()):
        raise ValueError("each seen column must be an array")
    if not isinstance(job.get("spec"), dict):
        raise ValueError("spec must be an object")
    if "available" in job["spec"]:
        menu = job["spec"]["available"]
        if not isinstance(menu, list) or not menu:
            raise ValueError("spec.available must be a nonempty array. Omit it for all drains.")
    spec = DecimalSpec.load(job["spec"])
    seen = {int(k): v for k, v in job["seen"].items()}
    if any(str(d) not in job["seen"] for d in seen) or len(seen) != len(job["seen"]):
        raise ValueError("expected distinct canonical mV keys")
    if set(seen) - set(spec.menu):
        raise ValueError("acquired bias is not in the menu")
    b = bounds(spec, seen)
    budget = job.get("budget", len(spec.menu))
    if type(budget) is not int or not len(seen) <= budget <= len(spec.menu):
        raise ValueError("invalid budget")
    action = None
    state = None
    if method in ("screened", "polarity"):
        state = _screen(spec, seen, b)
        first = polarity_order(spec, job["polarity"]) if method == "polarity" else None
        if b.status == "ambiguous" and len(seen) < budget:
            action = _choose(spec, seen, b, state, first)
    elif b.status == "ambiguous" and len(seen) < budget:
        if method == "decision":
            action = _choose(spec, seen, b, None, None)
        elif method == "uncertainty":
            action = _uncertainty(spec, seen, b)
        else:
            action = next_sweep(method, spec, seen)
    result = advice(spec, b, request=action, proved_refusal=state is not None and state.exhausted)
    if result["worst_loss"] is not None:
        # Subtract before display conversion, including a small positive regret.
        result["worst_loss"] = dict(
            single=float(min(1, max(0, 1 - b.lo / spec.target))),
            fallback=float(min(1, max(0, b.hi / spec.target - 1))),
            abstain=float(spec.refusal),
        )
    return dict(
        status=b.status,
        interval_ua=[endpoint(b.lo, -math.inf), endpoint(b.hi, math.inf)],
        interval_ua_exact=[str(v) if v is not None else None for v in (b.lo, b.hi)],
        target_ua_exact=str(spec.target),
        request_drain_mv=action,
        stop=action is None,
        **result,
        **(state.summary() if state else {}),
    )
