"""Performance benchmark for CP-SAT initial optimization and minimum-change recovery.

Run from backend/:
    .\\.venv\\Scripts\\python.exe scripts/benchmark_optimizer.py
"""

from __future__ import annotations

import time
from app.core.optimizer import (
    CPSATItineraryOptimizer,
    CandidateActivity,
    OptimizationProblem,
    OptimizerConfig,
    OriginalAssignment,
)
from app.core.travel_matrix import GeoLocation, TravelTimeMatrix
from app.schemas.optimization import OptimizationMode


def _generate_problem(num_candidates: int, mode: OptimizationMode) -> OptimizationProblem:
    candidates: list[CandidateActivity] = []
    locations: list[GeoLocation] = []
    for i in range(num_candidates):
        aid = f"cand_{i}"
        lat = 9.90 + (i % 5) * 0.04
        lon = 76.24 + (i // 5) * 0.04
        candidates.append(
            CandidateActivity(
                activity_id=aid,
                name=f"Activity {i}",
                category="nature" if i % 2 == 0 else "culture",
                lat=lat,
                lon=lon,
                open_min=480,
                close_min=1200,
                duration_min=90,
                cost_total_minor=(i % 4) * 50000,
                currency="INR",
                is_outdoor=(i % 2 == 0),
                weather_sensitive=(i % 2 == 0),
                preference_score=60 + (i % 35),
                is_available=(i != 0 or mode == OptimizationMode.INITIAL),
            )
        )
        locations.append(GeoLocation(aid, f"Activity {i}", lat, lon))

    matrix = TravelTimeMatrix(locations)
    originals = []
    if mode == OptimizationMode.MINIMUM_CHANGE_RECOVERY:
        for i in range(min(6, num_candidates)):
            originals.append(
                OriginalAssignment(
                    activity_id=f"cand_{i}",
                    day_index=i // 2,
                    start_min=540 if i % 2 == 0 else 780,
                )
            )

    return OptimizationProblem(
        duration_days=5,
        total_budget_minor=3750000,
        fixed_non_activity_cost_minor=2000000,
        emergency_reserve_minor=250000,
        candidates=candidates,
        travel_matrix=matrix,
        original_assignments=originals,
    )


def main() -> None:
    sizes = [5, 10, 20, 30]
    print(f"{'Mode':<26} {'N':>3} {'Build(ms)':>10} {'Solve(ms)':>10} {'Total(ms)':>10} {'Status':<10} {'Sel':>4} {'Viol':>4} {'Obj':>10}")
    print("-" * 96)
    for mode in [OptimizationMode.INITIAL, OptimizationMode.MINIMUM_CHANGE_RECOVERY]:
        for n in sizes:
            prob = _generate_problem(n, mode)
            cfg = OptimizerConfig(mode=mode, timeout_seconds=5.0, random_seed=42)
            t0 = time.perf_counter()
            res = CPSATItineraryOptimizer(cfg).solve(prob)
            total_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            obj_str = f"{res.objective_value:.0f}" if res.objective_value is not None else "N/A"
            print(
                f"{mode.value:<26} {n:>3} {res.model_build_ms:>10.2f} {res.solver_runtime_ms:>10.2f} "
                f"{total_ms:>10.2f} {res.solver_status.value:<10} {len(res.scheduled_activities):>4} "
                f"{len(res.validation_report.violations):>4} {obj_str:>10}"
            )


if __name__ == "__main__":
    main()
