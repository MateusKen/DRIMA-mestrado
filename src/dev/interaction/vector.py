import math

ALIGNMENT_TOLERANCE = 1e-7


def _dot(u, v):
    return math.fsum(a * b for a, b in zip(u, v, strict=True))


def _norm(vector):
    return math.hypot(*vector)


def _require_kappa(kappa):
    if not 0.0 <= kappa <= 1.0:
        raise ValueError(f"kappa must be in [0, 1], got {kappa}")


def resultant(patterns):
    patterns = list(patterns)
    if not patterns:
        raise ValueError("resultant needs at least one pattern")
    totals = [math.fsum(column) for column in zip(*patterns, strict=True)]
    total = math.fsum(totals)
    if total <= 0.0:
        raise ValueError("the components of the patterns must have a positive sum")
    return [value / total for value in totals]


def angle_between(u, v):
    norm_u = _norm(u)
    norm_v = _norm(v)
    if norm_u == 0.0 or norm_v == 0.0:
        raise ValueError("the angle with a zero vector is undefined")
    cosine = _dot(u, v) / (norm_u * norm_v)
    return math.acos(max(-1.0, min(1.0, cosine)))


def rotate_keeping_length(pattern, target, kappa):
    _require_kappa(kappa)
    alpha = angle_between(pattern, target)
    if alpha < ALIGNMENT_TOLERANCE:
        return list(pattern)
    sin_alpha = math.sin(alpha)
    a = math.sin(kappa * alpha) / sin_alpha
    b = _norm(pattern) / _norm(target) * math.sin((1.0 - kappa) * alpha) / sin_alpha
    return [a * p + b * v for p, v in zip(pattern, target, strict=True)]


def rotate_towards(pattern, target, kappa):
    _require_kappa(kappa)
    if angle_between(pattern, target) < ALIGNMENT_TOLERANCE:
        return list(pattern)
    rotated = [max(value, 0.0) for value in rotate_keeping_length(pattern, target, kappa)]
    total = math.fsum(rotated)
    return [value / total for value in rotated]


def next_pattern(pattern, neighbor_patterns, kappa):
    _require_kappa(kappa)
    neighbor_patterns = list(neighbor_patterns)
    if not neighbor_patterns:
        return list(pattern)
    return rotate_towards(pattern, resultant(neighbor_patterns), kappa)
