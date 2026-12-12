"""Can any feasible, quantized continuation still give a certificate?

The design class here is slightly more specific than the basic order bounds.
Permitted future reports lie on the signed 0.1 uA grid inside the current
range, with a band wide enough to cover all possible latent currents. There
are no extra restrictions on combinations of errors. We require agreement
with the result of buying the full menu on every *consistent* transcript.
"""

from bisect import bisect_left, bisect_right
from dataclasses import dataclass
from functools import lru_cache
from itertools import combinations

from .core import Box, Spec, bounds, certificate, normalized, number
from .policy import decision_next


@dataclass
class Completion:
    box: Box
    active: tuple
    passing: dict | None
    failing: dict | None

    @property
    def exhausted(self):
        return self.box.status == "ambiguous" and not self.active

    def summary(self):
        return dict(
            active_drains_mv=list(self.active),
            single_certificate_possible=self.passing is not None,
            fallback_certificate_possible=self.failing is not None,
            proved_full_menu_refusal=self.exhausted,
        )


@lru_cache(maxsize=65536)
def extreme(spec, value, largest):
    """Largest/smallest signed tenth whose band contains a given true current."""
    units = round(10 * spec.cap)
    grid = range(-units, units + 1)
    if largest:
        j = bisect_right(grid, value, key=lambda k: spec.interval(k / 10)[0]) - 1
    else:
        j = bisect_left(grid, value, key=lambda k: spec.interval(k / 10)[1])
    if not 0 <= j < len(grid):
        raise ValueError("report grid fails to cover latent current")
    y = grid[j] / 10
    a, b = spec.interval(y)
    if not a <= value <= b:
        raise ValueError("report grid fails to cover latent current")
    return y


def inspect(spec, seen):
    """Identify remaining columns that can supply an additional witness.

    passing/failing hold constructive continuations, never archive forecasts.
    None means that a certificate of that sign is impossible in a feasible
    completion. For a mismatch the prefix itself has no completion.
    """
    if spec.absolute < 0.05 or round(10 * spec.cap) / 10 != spec.cap:
        raise ValueError("need a cap on the 0.1 uA grid and absolute error >= 0.05 uA")
    if set(seen) - set(spec.menu) or any(
        not number(x) or x != round(x, 1) or abs(x) > spec.cap for col in seen.values() for x in col
    ):
        raise ValueError("expected in-menu columns of signed 0.1 uA readings in range")
    box = bounds(spec, seen)
    if box.status == "mismatch":
        return Completion(box, (), None, None)
    remaining = tuple(d for d in spec.menu if d not in seen)

    def extend(grid, largest):
        return {
            d: tuple(extreme(spec, row[spec.drains.index(d)], largest) for row in grid)
            for d in remaining
        }

    high, low = extend(box.upper, True), extend(box.lower, False)
    best = bounds(spec, {**seen, **high})
    worst = bounds(spec, {**seen, **low})
    if "mismatch" in (best.status, worst.status):
        raise RuntimeError("constructed continuation not jointly feasible")
    passing = high if best.status == "single" else None
    failing = low if worst.status == "fallback" else None
    if box.status != "ambiguous":
        return Completion(box, (), passing, failing)

    unresolved = [
        (i, j, w) for i, j, w in spec.modes if normalized(box.lower[i][j], w) < spec.target
    ]
    active = []
    for d in remaining:
        # Check whether a column can fail any mode, or supply a missing part
        # of a possible passing certificate. Anything else can be omitted.
        can_fail = failing is not None and bounds(spec, {d: low[d]}).status == "fallback"
        can_pass = False
        if passing is not None:
            trial = bounds(spec, {d: high[d]})
            can_pass = any(
                normalized(trial.lower[i][j], w) >= spec.target for i, j, w in unresolved
            )
        if can_fail or can_pass:
            active.append(d)
    if bool(active) != (passing is not None or failing is not None):
        raise RuntimeError("continuation lacks a witness")
    return Completion(box, tuple(active), passing, failing)


def nearest(spec, state):
    """Prioritize the closest active column to an unresolved crossing."""
    unknown = [
        spec.drains[j]
        for i, j, w in spec.modes
        if normalized(state.box.lower[i][j], w) < spec.target
    ]
    return min(state.active, key=lambda d: (min(abs(d - v) for v in unknown), d))


def choose(spec, seen, state, pool=(), first=None):
    """Keep the ordinary order whenever the proposed column is active.

    A fixed first two columns can also be supplied for retrospective
    comparison. The filter never sees a future report.
    """
    if not state.active:
        return None
    if first is not None:
        return next((d for d in first if d in state.active), nearest(spec, state))
    d = decision_next(spec, seen, pool)
    return d if d in state.active else nearest(spec, state)


def minimum(spec, columns, costs=None):
    """Minimum cost to identify the full menu verdict, including a refusal.

    For a full ambiguous transcript we also return a contrary full completion
    for every cheaper subset. These are explicit necessity witnesses.
    """
    if set(columns) != set(spec.menu):
        raise ValueError("need a complete transcript for the hindsight bound")
    full = inspect(spec, columns)
    if full.box.status == "mismatch":
        raise ValueError("the theorem requires a feasible transcript")
    costs = {d: 1 for d in spec.menu} if costs is None else costs
    if set(costs) != set(spec.menu) or any(not number(c) or c <= 0 for c in costs.values()):
        raise ValueError("invalid costs")
    if full.box.status != "ambiguous":
        cost, subset = certificate(spec, columns, costs)
        return cost, subset, []
    witnesses = []
    candidates = sorted(
        (sum(costs[d] for d in q), q)
        for k in range(len(columns) + 1)
        for q in combinations(spec.menu, k)
    )
    for cost, subset in candidates:
        prefix = {d: columns[d] for d in subset}
        state = inspect(spec, prefix)
        if state.exhausted:
            return cost, subset, [w for w in witnesses if w["cost"] < cost]
        other = state.passing if state.passing is not None else state.failing
        status = bounds(spec, {**prefix, **other}).status
        if status not in ("single", "fallback") or set(other) != set(columns) - set(subset):
            raise RuntimeError("bad alternative completion")
        witnesses.append(dict(cost=cost, seen_mv=subset, alternative_ua=other, verdict=status))
    raise RuntimeError("full menu cannot fail to identify its own result")


def polarity_order(spec, pol):
    """Comparator chosen after inspection of the archives. No training."""
    if pol not in ("n", "p"):
        raise ValueError("expected n or p polarity")
    if spec.menu == (100, 1800):
        pair = (100, 1800)
    elif spec.menu == Spec().menu:
        pair = (370, 1480)
    else:
        raise ValueError("the retrospective comparator is specific to the study menus")
    return pair if pol == "n" else pair[::-1]


def run(spec, reveal, pool=(), *, first=None, budget=None):
    """Acquire one quantized column at a time, filtering inactive actions."""
    limit = len(spec.menu) if budget is None else budget
    if type(limit) is not int or not 0 <= limit <= len(spec.menu):
        raise ValueError("invalid budget")
    seen, steps = {}, []
    state = inspect(spec, seen)
    while len(seen) < limit and state.active:
        active = state.active
        d = choose(spec, seen, state, pool, first)
        if d not in active or d in seen:
            raise RuntimeError("illegal measurement request")
        seen[d] = tuple(reveal(d))
        state = inspect(spec, seen)
        b = state.box
        steps.append(dict(drain_mv=d, status=b.status, lo=b.lo, hi=b.hi, active_before_mv=active))
    return state, steps, seen
