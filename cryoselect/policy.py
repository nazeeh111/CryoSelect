"""Acquisition policies. Only the replay harness has access to unrevealed columns."""

from collections import defaultdict
from functools import lru_cache
from itertools import permutations
from statistics import mean

from .core import Box, bounds, normalized, number

METHODS = (
    "grid",
    "direct",
    "fixed-trained",
    "elr",
    "elr-guarded",
    "uncertainty",
    "decision",
    "dense",
)


def token(spec, drain, readings):
    """Bits certified by one sweep. -1 denotes a proof of failure."""
    proof = bounds(spec, {drain: readings})
    if proof.status == "mismatch":
        return -2
    if proof.status == "fallback":
        return -1
    return sum(1 << i for i, j, w in spec.modes if normalized(proof.lower[i][j], w) >= spec.target)


def catalogue(spec, donors):
    """Each donor is an acquisition-only mapping. Exclude inconsistent donors."""
    rows = []
    for cols in donors:
        if set(cols) != set(spec.menu):
            raise ValueError("donor has a different acquisition menu")
        frozen = tuple(tuple(cols[d]) for d in spec.menu)
        row = _symbols(spec, frozen)
        if row is not None:
            rows.append(row)
    return tuple(rows)


@lru_cache(maxsize=4096, typed=True)
def _symbols(spec, values):
    """Cache a training record by its numeric inputs, never by its identifier."""
    cols = dict(zip(spec.menu, values, strict=True))
    if bounds(spec, cols).status == "mismatch":
        return None
    return tuple(token(spec, d, cols[d]) if d in spec.menu else -2 for d in spec.drains)


def space_filling(drains):
    order = [drains[0], drains[-1]]
    while len(order) < len(drains):
        order.append(
            max((d for d in drains if d not in order), key=lambda d: min(abs(d - x) for x in order))
        )
    return tuple(order)


def stopping_cost(order, symbols, full):
    mask = 0
    for k, j in enumerate(order, 1):
        if symbols[j] == -1:
            return k
        mask |= symbols[j]
        if mask == full:
            return k
    return len(order)


@lru_cache(maxsize=4096)
def fixed_order(spec, pool):
    """Best static permutation on training columns, with the same early stops."""
    if not pool:
        return space_filling(spec.menu)
    if len(spec.menu) > 8:
        raise ValueError("exhaustive fixed baseline is limited to eight sweeps")
    full = (1 << len(spec.gates)) - 1

    def total(order):
        return sum(stopping_cost(order, row, full) for row in pool)

    best = min(permutations(spec.drains.index(d) for d in spec.menu), key=total)
    return tuple(spec.drains[j] for j in best)


def decision_next(spec, seen, pool):
    """Solve a finite empirical decision tree over *proof* outcomes.

    A matching training row affects the order only. An unseen outcome falls
    back to a deterministic direct test. Exhaust noncertified direct tests
    first, then try any remaining columns that can tighten a bound.
    """
    full = (1 << len(spec.gates)) - 1
    bits = 0
    for d, col in seen.items():
        a = token(spec, d, col)
        if a < 0:
            raise ValueError("cannot continue after a negative proof or mismatch")
        bits |= a
        k = spec.drains.index(d)
        pool = tuple(row for row in pool if row[k] == a)

    @lru_cache(None)
    def solve(mask, available, rows):
        if mask == full or not available:
            return 0.0, None
        direct = {j for i, j, _ in spec.modes if not (mask >> i) & 1}
        moves = [j for j in available if j in direct] or list(available)
        if not rows:
            # First unresolved mode in specification order, then nearest bias.
            return float(len(available)), min(
                moves,
                key=lambda j: (
                    min(abs(spec.drains[j] - spec.drains[k]) for k in direct),
                    next((i for i, k, _ in spec.modes if k == j), len(spec.gates)),
                    j,
                ),
            )

        def cost(j):
            groups = defaultdict(list)
            for row in rows:
                if row[j] >= 0:
                    groups[row[j]].append(row)
            rest = tuple(k for k in available if k != j)
            return 1.0 + sum(
                len(block) * solve(mask | a, rest, tuple(block))[0] for a, block in groups.items()
            ) / len(rows)

        # Prefer smaller drain voltage on a tie. All menu actions cost one.
        return min((cost(j), j) for j in moves)

    available = tuple(j for j, d in enumerate(spec.drains) if d in spec.menu and d not in seen)
    _, j = solve(bits, available, pool)
    if j is None:
        raise ValueError("nothing left to request")
    return spec.drains[j]


def next_sweep(method, spec, seen, pool=()):
    """Pure action selection. Call only after checking the stopping rule."""
    available = [d for d in spec.menu if d not in seen]
    if not available:
        raise ValueError("menu exhausted")
    if method == "decision":
        return decision_next(spec, seen, pool)
    if method == "uncertainty":
        box = bounds(spec, seen)

        def spread(d):
            j = spec.drains.index(d)
            width = sum((u[j] - low[j]) ** 2 for low, u in zip(box.lower, box.upper, strict=False))
            return width, -abs(j - (len(spec.drains) - 1) / 2), -d

        return max(available, key=spread)
    if method == "fixed-trained":
        order = fixed_order(spec, pool)
    elif method in ("grid", "elr", "elr-guarded"):
        order = space_filling(spec.menu)
    elif method == "direct":
        order = space_filling(sorted(set(spec.compliance))) + tuple(spec.drains)
    elif method == "high-first":
        order = tuple(reversed(spec.menu))
    elif method == "dense":
        order = spec.menu
    else:
        raise ValueError(f"unknown policy {method}")
    return next(d for d in order if d in available)


def extract_elr(vd, gate_mv, current_ua, half=5):
    """Maximum-slope extrapolation in the linear region with a local OLS window.

    Current = beta * vd * (vg - vt - vd/2) in mV and uA. For the
    standard baseline only. No claim that square law holds at 77 K.
    """
    if (
        len(gate_mv) != len(current_ua)
        or len(gate_mv) < 2 * half + 1
        or not number(vd)
        or vd <= 0
        or half < 1
        or not all(number(x) for x in (*gate_mv, *current_ua))
        or any(a >= b for a, b in zip(gate_mv, gate_mv[1:], strict=False))
    ):
        raise ValueError("invalid low-drain transfer curve")
    best = None
    for k in range(half, len(gate_mv) - half):
        x = gate_mv[k - half : k + half + 1]
        y = current_ua[k - half : k + half + 1]
        xm, ym = mean(x), mean(y)
        slope = sum((a - xm) * (b - ym) for a, b in zip(x, y, strict=False)) / sum(
            (a - xm) ** 2 for a in x
        )
        if slope > 0 and (best is None or slope > best[0]):
            best = slope, xm - ym / slope - vd / 2
    if best is None:
        return None
    return dict(beta=round(best[0] / vd, 12), vt_mv=round(best[1], 5))


def elr_grid(spec, params):
    def current(g, d):
        drive = max(0.0, g - params["vt_mv"])
        x = min(drive, d)
        return max(0.0, min(spec.cap, params["beta"] * x * (drive - x / 2)))

    return [[current(g, d) for d in spec.drains] for g in spec.gates]


def run(method, spec, reveal, pool=(), budget=None):
    """Only the requested column and (at the first bias) its ELR summary cross
    the callback boundary. Labels and future currents are never arguments.
    """
    limit = len(spec.menu) if budget is None else budget
    if (
        method not in (*METHODS, "high-first")
        or type(limit) is not int
        or not 0 <= limit <= len(spec.menu)
    ):
        raise ValueError("invalid policy or budget")
    seen, steps = {}, []
    box = bounds(spec, seen)
    predicted = None
    for _ in range(limit):
        if method == "elr-guarded" and predicted is not None:
            pending = [
                (predicted[i][j] / w, spec.drains[j])
                for i, j, w in spec.modes
                if spec.drains[j] in spec.menu
                and spec.drains[j] not in seen
                and normalized(box.lower[i][j], w) < spec.target
            ]
            d = min(pending)[1] if pending else next_sweep(method, spec, seen, pool)
        else:
            d = next_sweep(method, spec, seen, pool)
        vec, elr = reveal(d)
        seen[d] = tuple(vec)
        box = bounds(spec, seen)
        if method == "elr-guarded" and elr is not None:
            predicted = elr_grid(spec, elr)
        if method == "elr":
            if elr is None:
                box = Box([], [], None, None, "mismatch")
            else:
                grid = elr_grid(spec, elr)
                c = spec.capacity(grid)
                box = Box(grid, grid, c, c, "single" if c >= spec.target else "fallback")
        steps.append(dict(drain_mv=d, status=box.status, lo=box.lo, hi=box.hi))
        if method == "elr" or (method != "dense" and box.status != "ambiguous"):
            break
    return box, steps
