"""Response times are measured in steps. None means unavailable or not reached."""
from metrics import mean_defined
from traffic import finite_number


def _first_window(values, threshold, persistence):
    """Offset of the start of the first qualifying window, including offset zero."""
    streak = 0
    for offset, value in enumerate(values):
        streak = streak + 1 if value is not None and value <= threshold else 0
        if streak == persistence:
            return offset + 1 - persistence
    return None


def _peak(values):
    return max((v for v in values if v is not None), default=None)


def summarize_hotspot(runs, start, end, *, target_pct=10, recovery_margin=.1,
                      target_window=2, recovery_window=2):
    """Analyze equal-length histories for the same topology and [start, end) surge.

    Reaction is the first applied change from a decision during the surge.
    It is a timing observation, not proof of causation. Target uses the percent
    of links above 80% utilization. Recovery uses each run's pre-surge mean
    delay plus a fractional margin. Missing values break persistence.
    All three peak statistics span the full timeline, like the original figure.
    """
    if not runs or not runs[0] or any(len(r) != len(runs[0]) for r in runs):
        raise ValueError("Supply nonempty runs with equal lengths")
    if not (type(start) is int and type(end) is int and 0 <= start < end <= len(runs[0])):
        raise ValueError("Invalid hotspot window")
    if not (finite_number(target_pct) and 0 <= target_pct <= 100
            and finite_number(recovery_margin) and recovery_margin >= 0):
        raise ValueError("Invalid hotspot threshold")
    if any(type(w) is not int or w < 1 for w in (target_window, recovery_window)):
        raise ValueError("Persistence windows must be positive integers")

    curve = [mean_defined(row["avg_delay_ms"] for row in step) for step in zip(*runs)]
    peaks = [_peak(row["avg_delay_ms"] for row in run) for run in runs]
    responses = []
    for run in runs:
        baseline = mean_defined(row["avg_delay_ms"] for row in run[:start])
        # A change measured at start was selected before the surge.
        reaction = next((t - start for t in range(start + 1, min(end + 1, len(run)))
                         if run[t]["route_changes"]), None)
        target = _first_window((r["congested_links_pct"] for r in run[start:end]),
                               target_pct, target_window)
        recovery = None
        if baseline is not None:
            recovery = _first_window((r["avg_delay_ms"] for r in run[end:]),
                                     baseline * (1 + recovery_margin), recovery_window)
        responses.append({"reaction_steps": reaction, "target_steps": target,
                          "recovery_steps": recovery})

    def during(key):
        return mean_defined(row[key] for run in runs for row in run[start:end])

    summary = {
        "pre_delay_ms": mean_defined(curve[:start]),
        "delay_during_hotspot_ms": mean_defined(curve[start:end]),
        "post_delay_ms": mean_defined(curve[end:]),
        "peak_mean_curve_ms": _peak(curve),
        "mean_run_peak_ms": mean_defined(peaks),
        "absolute_peak_ms": _peak(peaks),
        "during_congested_link_time_pct": during("congested_links_pct"),
        "during_overloaded_link_time_pct": during("overloaded_links_pct"),
        "during_mean_excess_mbps": during("excess_load_mbps"),
        "route_changes_per_step": mean_defined(r["route_changes"] for run in runs for r in run),
        "runs": len(runs),
        "target_pct": target_pct, "recovery_margin": recovery_margin,
        "target_window": target_window, "recovery_window": recovery_window,
    }
    for key in responses[0]:
        values = [row[key] for row in responses]
        summary["mean_" + key] = mean_defined(values)
        summary[key + "_observed_runs"] = sum(v is not None for v in values)
    return summary, curve, responses
