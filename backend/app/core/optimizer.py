"""Google OR-Tools CP-SAT Itinerary Optimizer.

Separates:
1. Data preparation & deterministic infeasibility prechecks
2. CP-SAT model construction (per-day AddCircuit for sequence-dependent travel)
3. Solver execution with deterministic seed & bounded timeout
4. Solution extraction & independent ConstraintValidator verification
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field

from ortools.sat.python import cp_model

from app.core.travel_matrix import TravelTimeMatrix
from app.core.validator import ConstraintValidator, ValidationContext
from app.schemas.common import DataProvenance
from app.schemas.optimization import (
    OptimizationMode,
    OptimizationResult,
    SolverStatus,
    ValidationReport,
)
from app.schemas.versioning import ScheduledActivitySchema


@dataclass(frozen=True)
class CandidateActivity:
    """Normalized candidate activity input for CP-SAT."""

    activity_id: str
    name: str
    category: str
    lat: float | None
    lon: float | None
    open_min: int
    close_min: int
    duration_min: int
    cost_total_minor: int
    currency: str
    is_outdoor: bool
    weather_sensitive: bool
    preference_score: int = 50  # 0..100 integer relevance
    is_available: bool = True
    is_mandatory: bool = False
    is_repeatable: bool = False
    provenance: DataProvenance = DataProvenance.CURATED


@dataclass(frozen=True)
class OriginalAssignment:
    """Prior scheduled activity used for minimum-change recovery penalties & locks."""

    activity_id: str
    day_index: int
    start_min: int
    is_locked: bool = False
    is_completed: bool = False


@dataclass
class OptimizerConfig:
    """Configurable solver and objective weights."""

    mode: OptimizationMode = OptimizationMode.INITIAL
    pace: str = "moderate"  # relaxed (max 2/day), moderate (max 3/day), packed (max 4/day)
    allow_expansion: bool = False
    timeout_seconds: float = 5.0
    random_seed: int = 42
    num_search_workers: int = 1
    candidate_limit: int = 20
    min_activities_required: int = 0
    # Initial planning weights
    weight_preference: int = 100
    weight_travel_min: int = 5
    weight_cost_per_100_inr: int = 2
    weight_balance_dev: int = 150
    weight_outdoor_risk: int = 80
    # Hierarchical minimum-change recovery rewards/penalties
    reward_retain_original: int = 100000
    reward_same_day: int = 20000
    penalty_shift_per_min: int = 5
    penalty_add_new: int = 200


@dataclass
class OptimizationProblem:
    """Complete input bundle for CP-SAT optimization."""

    duration_days: int
    total_budget_minor: int
    fixed_non_activity_cost_minor: int
    emergency_reserve_minor: int
    candidates: list[CandidateActivity]
    travel_matrix: TravelTimeMatrix
    day_start_min: dict[int, int] = field(default_factory=dict)
    day_end_min: dict[int, int] = field(default_factory=dict)
    day_anchor_ids: dict[int, str] = field(default_factory=dict)
    day_end_anchor_ids: dict[int, str] = field(default_factory=dict)
    original_assignments: list[OriginalAssignment] = field(default_factory=list)
    pinned_activity_ids: set[str] = field(default_factory=set)
    weather_risk_days: set[int] = field(default_factory=set)
    candidate_pool_pruned: bool = False


class CPSATItineraryOptimizer:
    """Constraint Programming itinerary scheduler and minimum-change reoptimizer."""

    def __init__(self, config: OptimizerConfig | None = None) -> None:
        self.config = config or OptimizerConfig()

    def solve(self, problem: OptimizationProblem) -> OptimizationResult:
        t0 = time.perf_counter()

        # 1. Deterministic prechecks
        precheck_errors, relaxations = self._run_prechecks(problem)
        if precheck_errors:
            elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return OptimizationResult(
                solver_status=SolverStatus.INFEASIBLE,
                scheduled_activities=[],
                projected_total_cost_minor=problem.fixed_non_activity_cost_minor,
                solver_runtime_ms=elapsed_ms,
                model_build_ms=elapsed_ms,
                validation_report=ValidationReport(
                    is_valid=False,
                    checks_run=[],
                    violations=[],
                    summary="Precheck detected infeasibility before solver execution.",
                ),
                infeasibility_diagnostics=precheck_errors,
                suggested_relaxations=relaxations,
                provenance=DataProvenance.ESTIMATED,
            )

        # 2. Pre-solve candidate filtering (keeps originals & mandatory; drops impossible non-originals)
        filtered_problem = self._presolve_filter(problem)

        # 3. Build CP-SAT model
        build_start = time.perf_counter()
        model, vars_ctx = self._build_model(filtered_problem)
        build_ms = round((time.perf_counter() - build_start) * 1000.0, 2)

        # 4. Execute solver
        solver = cp_model.CpSolver()
        solver.parameters.max_time_in_seconds = self.config.timeout_seconds
        solver.parameters.random_seed = self.config.random_seed
        solver.parameters.num_search_workers = self.config.num_search_workers

        solve_start = time.perf_counter()
        raw_status = solver.Solve(model)
        solve_ms = round((time.perf_counter() - solve_start) * 1000.0, 2)

        status = self._map_status(raw_status)
        warnings: list[str] = []
        if filtered_problem.candidate_pool_pruned:
            warnings.append(
                f"Candidate pool was pruned to {len(filtered_problem.candidates)} items; "
                "optimality/feasibility applies to the pruned candidate set."
            )

        if status not in {SolverStatus.OPTIMAL, SolverStatus.FEASIBLE}:
            diagnostics = self._diagnose_failure(status, filtered_problem)
            return OptimizationResult(
                solver_status=status,
                scheduled_activities=[],
                projected_total_cost_minor=filtered_problem.fixed_non_activity_cost_minor,
                solver_runtime_ms=solve_ms,
                model_build_ms=build_ms,
                validation_report=ValidationReport(
                    is_valid=False,
                    checks_run=[],
                    violations=[],
                    summary=f"Solver returned {status.value}; no schedule extracted.",
                ),
                warnings=warnings,
                infeasibility_diagnostics=diagnostics,
                suggested_relaxations=self._suggest_relaxations(filtered_problem),
                provenance=DataProvenance.ESTIMATED,
            )

        # 5. Extract solution in route order & independently validate against full problem context
        extracted, total_travel = self._extract_solution(solver, filtered_problem, vars_ctx)
        act_cost = sum(a.cost_total_minor for a in extracted)
        projected_cost = filtered_problem.fixed_non_activity_cost_minor + act_cost

        val_ctx = self._build_validation_context(problem)
        val_report = ConstraintValidator.validate(extracted, val_ctx)
        if not val_report.is_valid:
            warnings.append("Extracted schedule failed independent ConstraintValidator check.")

        obj_val = float(solver.ObjectiveValue()) if status in {SolverStatus.OPTIMAL, SolverStatus.FEASIBLE} else None
        best_bound = float(solver.BestObjectiveBound()) if status == SolverStatus.OPTIMAL else None

        return OptimizationResult(
            solver_status=status,
            scheduled_activities=extracted,
            total_travel_time_min=total_travel,
            estimated_activity_cost_minor=act_cost,
            projected_total_cost_minor=projected_cost,
            objective_value=obj_val,
            best_objective_bound=best_bound,
            solver_runtime_ms=solve_ms,
            model_build_ms=build_ms,
            validation_report=val_report,
            warnings=warnings,
            provenance=DataProvenance.ESTIMATED,
        )

    def _presolve_filter(self, problem: OptimizationProblem) -> OptimizationProblem:
        """Drop provably impossible non-original candidates to shrink the AddCircuit graph."""
        orig_ids = {o.activity_id for o in problem.original_assignments}
        allowed_act_budget = max(
            0,
            problem.total_budget_minor - problem.emergency_reserve_minor - problem.fixed_non_activity_cost_minor,
        )
        kept: list[CandidateActivity] = []
        for c in problem.candidates:
            if c.activity_id in orig_ids or c.is_mandatory:
                kept.append(c)
                continue
            if not c.is_available or c.cost_total_minor > allowed_act_budget:
                continue
            # Check if feasible on at least one day
            fits_any_day = False
            for d in range(problem.duration_days):
                d_start = problem.day_start_min.get(d, 480)
                d_end = problem.day_end_min.get(d, 1320)
                if max(d_start, c.open_min) + c.duration_min <= min(d_end, c.close_min):
                    fits_any_day = True
                    break
            if fits_any_day:
                kept.append(c)

        return OptimizationProblem(
            duration_days=problem.duration_days,
            total_budget_minor=problem.total_budget_minor,
            fixed_non_activity_cost_minor=problem.fixed_non_activity_cost_minor,
            emergency_reserve_minor=problem.emergency_reserve_minor,
            candidates=kept,
            travel_matrix=problem.travel_matrix,
            day_start_min=problem.day_start_min,
            day_end_min=problem.day_end_min,
            day_anchor_ids=problem.day_anchor_ids,
            original_assignments=problem.original_assignments,
            pinned_activity_ids=problem.pinned_activity_ids,
            weather_risk_days=problem.weather_risk_days,
            candidate_pool_pruned=problem.candidate_pool_pruned,
        )

    def _run_prechecks(self, problem: OptimizationProblem) -> tuple[list[str], list[str]]:
        errors: list[str] = []
        relaxations: list[str] = []

        allowed_budget = problem.total_budget_minor - problem.emergency_reserve_minor
        if problem.fixed_non_activity_cost_minor > allowed_budget:
            shortfall = problem.fixed_non_activity_cost_minor - allowed_budget
            errors.append(
                f"Fixed non-activity costs ({problem.fixed_non_activity_cost_minor} minor) exceed "
                f"allowed budget ({allowed_budget} minor) by {shortfall} minor."
            )
            relaxations.append(f"Increase total budget by at least {shortfall} minor units.")
            relaxations.append("Reduce flexible accommodation, food, or transport estimates.")

        if problem.duration_days <= 0:
            errors.append("Trip duration_days must be >= 1.")

        cand_map = {c.activity_id: c for c in problem.candidates}
        for orig in problem.original_assignments:
            if orig.is_locked or orig.is_completed:
                cand = cand_map.get(orig.activity_id)
                if cand is None or not cand.is_available:
                    errors.append(
                        f"Locked/completed activity '{orig.activity_id}' is unavailable or missing."
                    )
                    relaxations.append(f"Unlock or cancel '{orig.activity_id}' to allow recovery.")
                    continue
                d_start = problem.day_start_min.get(orig.day_index, 480)
                d_end = problem.day_end_min.get(orig.day_index, 1320)
                if orig.start_min < max(d_start, cand.open_min) or (orig.start_min + cand.duration_min) > min(d_end, cand.close_min):
                    errors.append(
                        f"Locked activity '{cand.name}' at {orig.start_min} conflicts with day/opening window."
                    )
                    relaxations.append(f"Unlock '{cand.name}' so it can be rescheduled or replaced.")

        for c in problem.candidates:
            if c.is_mandatory and not c.is_available:
                errors.append(f"Mandatory activity '{c.name}' is marked unavailable.")

        return errors, relaxations

    def _build_model(self, problem: OptimizationProblem) -> tuple[cp_model.CpModel, dict]:
        model = cp_model.CpModel()
        num_days = problem.duration_days
        cands = problem.candidates
        n = len(cands)

        x: dict[tuple[int, int], cp_model.IntVar] = {}
        y: dict[int, cp_model.IntVar] = {}
        s: dict[tuple[int, int], cp_model.IntVar] = {}
        e: dict[tuple[int, int], cp_model.IntVar] = {}
        z: dict[tuple[int, int, int], cp_model.IntVar] = {}

        for i, cand in enumerate(cands):
            y[i] = model.new_bool_var(f"y_{i}")
            day_vars = []
            for d in range(num_days):
                x[i, d] = model.new_bool_var(f"x_{i}_{d}")
                day_vars.append(x[i, d])

                d_start = problem.day_start_min.get(d, 480)
                d_end = problem.day_end_min.get(d, 1320)
                eff_open = max(d_start, cand.open_min)
                eff_close = min(d_end, cand.close_min)

                if not cand.is_available or eff_open + cand.duration_min > eff_close:
                    model.add(x[i, d] == 0)
                    s[i, d] = model.new_int_var(0, 1440, f"s_{i}_{d}")
                    e[i, d] = model.new_int_var(0, 1440, f"e_{i}_{d}")
                else:
                    s[i, d] = model.new_int_var(eff_open, eff_close - cand.duration_min, f"s_{i}_{d}")
                    e[i, d] = model.new_int_var(eff_open + cand.duration_min, eff_close, f"e_{i}_{d}")
                    model.add(e[i, d] == s[i, d] + cand.duration_min).only_enforce_if(x[i, d])

                model.new_optional_interval_var(s[i, d], cand.duration_min, e[i, d], x[i, d], f"iv_{i}_{d}")

            if not cand.is_repeatable:
                model.add(sum(day_vars) <= 1)
            model.add(y[i] == sum(day_vars))

            if not cand.is_available:
                model.add(y[i] == 0)
            if cand.is_mandatory:
                model.add(y[i] == 1)

        # Minimum service / non-empty requirement
        if self.config.min_activities_required > 0:
            model.add(sum(y[i] for i in range(n)) >= self.config.min_activities_required)

        # Budget hard constraint (exact integer minor units)
        allowed_budget = problem.total_budget_minor - problem.emergency_reserve_minor
        model.add(
            problem.fixed_non_activity_cost_minor + sum(cands[i].cost_total_minor * y[i] for i in range(n))
            <= allowed_budget
        )

        # Initial planning travel-pace density cap (only in INITIAL mode)
        pace_caps = {"relaxed": 2, "moderate": 3, "packed": 4}
        max_per_day = pace_caps.get(self.config.pace, 3)
        if self.config.mode == OptimizationMode.INITIAL and n > 0:
            for d in range(num_days):
                model.add(sum(x[i, d] for i in range(n)) <= max_per_day)

        # Per-day AddCircuit for sequence-dependent travel times with impossible-arc pruning
        # Node 0 = depot_d; Nodes 1..n = candidate activities 0..n-1
        travel_expr_terms = []
        for d in range(num_days):
            d_start = problem.day_start_min.get(d, 480)
            d_end = problem.day_end_min.get(d, 1320)
            anchor_id = problem.day_anchor_ids.get(d)
            arcs = []

            empty_day = model.new_bool_var(f"empty_day_{d}")
            z[0, 0, d] = empty_day
            arcs.append((0, 0, empty_day))
            for i in range(n):
                model.add(x[i, d] == 0).only_enforce_if(empty_day)

            for i in range(n):
                node_i = i + 1
                z[node_i, node_i, d] = x[i, d].Not()
                arcs.append((node_i, node_i, z[node_i, node_i, d]))

                eff_open_i = max(d_start, cands[i].open_min)
                eff_close_i = min(d_end, cands[i].close_min)
                i_feasible_d = cands[i].is_available and (eff_open_i + cands[i].duration_min <= eff_close_i)

                # Depot -> activity i
                dep_to_i_dur = 0
                dep_to_i_avail = True
                if anchor_id and anchor_id in problem.travel_matrix.location_ids and cands[i].activity_id in problem.travel_matrix.location_ids:
                    seg = problem.travel_matrix.get_segment(anchor_id, cands[i].activity_id)
                    dep_to_i_avail = seg.available
                    dep_to_i_dur = seg.duration_min or 0

                if i_feasible_d and dep_to_i_avail and (d_start + dep_to_i_dur + cands[i].duration_min <= eff_close_i):
                    arc_0_i = model.new_bool_var(f"z_0_{node_i}_{d}")
                    z[0, node_i, d] = arc_0_i
                    arcs.append((0, node_i, arc_0_i))
                    model.add(s[i, d] >= d_start + dep_to_i_dur).only_enforce_if(arc_0_i)
                    if dep_to_i_dur > 0:
                        travel_expr_terms.append(dep_to_i_dur * arc_0_i)

                # Activity i -> Depot (return arc: enforce end-of-day anchor without wrapping to d_start!)
                end_anchor_id = problem.day_end_anchor_ids.get(d)
                i_to_end_dur = 0
                i_to_end_avail = True
                if end_anchor_id and end_anchor_id in problem.travel_matrix.location_ids and cands[i].activity_id in problem.travel_matrix.location_ids:
                    seg_end = problem.travel_matrix.get_segment(cands[i].activity_id, end_anchor_id)
                    i_to_end_avail = seg_end.available
                    i_to_end_dur = seg_end.duration_min or 0

                if i_feasible_d and i_to_end_avail and (eff_open_i + cands[i].duration_min + i_to_end_dur <= eff_close_i):
                    arc_i_0 = model.new_bool_var(f"z_{node_i}_0_{d}")
                    z[node_i, 0, d] = arc_i_0
                    arcs.append((node_i, 0, arc_i_0))
                    if i_to_end_dur > 0:
                        model.add(e[i, d] + i_to_end_dur <= d_end).only_enforce_if(arc_i_0)
                        travel_expr_terms.append(i_to_end_dur * arc_i_0)

                # Activity i -> Activity j (prune provably impossible arcs!)
                if not i_feasible_d:
                    continue
                for j in range(n):
                    if i == j:
                        continue
                    eff_open_j = max(d_start, cands[j].open_min)
                    eff_close_j = min(d_end, cands[j].close_min)
                    if not cands[j].is_available or (eff_open_j + cands[j].duration_min > eff_close_j):
                        continue

                    node_j = j + 1
                    seg = problem.travel_matrix.get_segment(cands[i].activity_id, cands[j].activity_id)
                    if not seg.available or seg.duration_min is None:
                        continue
                    if eff_open_i + cands[i].duration_min + seg.duration_min + cands[j].duration_min > eff_close_j:
                        continue

                    arc_i_j = model.new_bool_var(f"z_{node_i}_{node_j}_{d}")
                    z[node_i, node_j, d] = arc_i_j
                    arcs.append((node_i, node_j, arc_i_j))
                    model.add(e[i, d] + seg.duration_min <= s[j, d]).only_enforce_if(arc_i_j)
                    if seg.duration_min > 0:
                        travel_expr_terms.append(seg.duration_min * arc_i_j)

            model.add_circuit(arcs)

        # Locks, completed/pinned activities, solution hints, and separated Planning vs Recovery objective
        orig_by_id = {o.activity_id: o for o in problem.original_assignments}
        orig_indices: list[int] = []
        new_indices: list[int] = []
        obj_terms = []

        for i, cand in enumerate(cands):
            orig = orig_by_id.get(cand.activity_id)
            if orig is None:
                new_indices.append(i)
                continue
            orig_indices.append(i)

            is_pinned = orig.is_locked or orig.is_completed or (cand.activity_id in problem.pinned_activity_ids)
            if is_pinned:
                if 0 <= orig.day_index < num_days:
                    model.add(x[i, orig.day_index] == 1)
                    model.add(s[i, orig.day_index] == orig.start_min)
            elif 0 <= orig.day_index < num_days and cand.is_available:
                # Provide warm-start hint for original assignments
                model.add_hint(x[i, orig.day_index], 1)
                d_start = problem.day_start_min.get(orig.day_index, 480)
                d_end = problem.day_end_min.get(orig.day_index, 1320)
                eff_o = max(d_start, cand.open_min)
                eff_c = min(d_end, cand.close_min)
                if eff_o <= orig.start_min <= eff_c - cand.duration_min:
                    model.add_hint(s[i, orig.day_index], orig.start_min)

        if self.config.mode == OptimizationMode.INITIAL:
            # INITIAL PLANNING OBJECTIVE: preference + balance - travel - cost - weather_risk
            for i, cand in enumerate(cands):
                obj_terms.append(self.config.weight_preference * cand.preference_score * y[i])
                cost_units = cand.cost_total_minor // 10000
                if cost_units > 0:
                    obj_terms.append(-self.config.weight_cost_per_100_inr * cost_units * y[i])
                if cand.is_outdoor and cand.weather_sensitive:
                    for d in problem.weather_risk_days:
                        if 0 <= d < num_days:
                            obj_terms.append(-self.config.weight_outdoor_risk * x[i, d])
        else:
            # RECOVERY / REOPTIMIZE OBJECTIVE:
            # 1. Prevent unrelated additions unless replacing removed/unavailable originals
            if not self.config.allow_expansion and orig_indices:
                removed_orig_count = sum(1 - y[i] for i in orig_indices)
                # Also allow replacing original assignments that were filtered out before model build
                filtered_out_origs = max(0, len(problem.original_assignments) - len(orig_indices))
                model.add(sum(y[j] for j in new_indices) <= removed_orig_count + filtered_out_origs)

            # 2. Lexicographic-style bounded retention rewards >> replacement relevance >> travel/cost
            for i in orig_indices:
                cand = cands[i]
                orig = orig_by_id[cand.activity_id]
                obj_terms.append(self.config.reward_retain_original * y[i])
                if 0 <= orig.day_index < num_days:
                    same_day = x[i, orig.day_index]
                    obj_terms.append(self.config.reward_same_day * same_day)

                    shift_abs = model.new_int_var(0, 1440, f"shift_{i}")
                    model.add(shift_abs >= s[i, orig.day_index] - orig.start_min).only_enforce_if(same_day)
                    model.add(shift_abs >= orig.start_min - s[i, orig.day_index]).only_enforce_if(same_day)
                    model.add(shift_abs == 0).only_enforce_if(same_day.Not())
                    obj_terms.append(-self.config.penalty_shift_per_min * shift_abs)

                cost_units = cand.cost_total_minor // 10000
                if cost_units > 0:
                    obj_terms.append(-self.config.weight_cost_per_100_inr * cost_units * y[i])

            for j in new_indices:
                cand = cands[j]
                # Replacement relevance: positive so removed/unavailable slots get replaced,
                # yet strictly dominated by reward_retain_original (100,000) and bounded by sum(new) <= sum(removed)
                obj_terms.append((500 + cand.preference_score) * y[j])
                cost_units = cand.cost_total_minor // 10000
                if cost_units > 0:
                    obj_terms.append(-self.config.weight_cost_per_100_inr * cost_units * y[j])
                if cand.is_outdoor and cand.weather_sensitive:
                    for d in problem.weather_risk_days:
                        if 0 <= d < num_days:
                            obj_terms.append(-self.config.weight_outdoor_risk * x[j, d])

        for term in travel_expr_terms:
            obj_terms.append(-self.config.weight_travel_min * term)

        model.maximize(sum(obj_terms) if obj_terms else 0)

        vars_ctx = {"x": x, "y": y, "s": s, "e": e, "z": z}
        return model, vars_ctx

    @staticmethod
    def _map_status(raw: int) -> SolverStatus:
        if raw == cp_model.OPTIMAL:
            return SolverStatus.OPTIMAL
        if raw == cp_model.FEASIBLE:
            return SolverStatus.FEASIBLE
        if raw == cp_model.INFEASIBLE:
            return SolverStatus.INFEASIBLE
        if raw == cp_model.MODEL_INVALID:
            return SolverStatus.MODEL_INVALID
        return SolverStatus.UNKNOWN

    @staticmethod
    def _diagnose_failure(status: SolverStatus, problem: OptimizationProblem) -> list[str]:
        if status == SolverStatus.UNKNOWN:
            return [
                "Solver reached timeout or stopped before finding a feasible solution (UNKNOWN); "
                "this does not prove global infeasibility."
            ]
        if status == SolverStatus.MODEL_INVALID:
            return ["CP-SAT model formulation was invalid."]
        msgs = ["No feasible schedule satisfies all active hard constraints simultaneously."]
        if problem.candidate_pool_pruned:
            msgs.append("Note: Candidate pool was pruned; infeasibility may be due to candidate limit.")
        return msgs

    @staticmethod
    def _suggest_relaxations(problem: OptimizationProblem) -> list[str]:
        suggestions = []
        allowed = problem.total_budget_minor - problem.emergency_reserve_minor
        if problem.fixed_non_activity_cost_minor >= allowed * 0.9:
            suggestions.append("Increase trip budget or reduce flexible accommodation/food estimates.")
        if any(o.is_locked for o in problem.original_assignments):
            suggestions.append("Unlock one or more fixed bookings to allow rescheduling.")
        suggestions.append("Expand daily planning windows or reduce required minimum activities.")
        return suggestions

    def _extract_solution(
        self,
        solver: cp_model.CpSolver,
        problem: OptimizationProblem,
        vars_ctx: dict,
    ) -> tuple[list[ScheduledActivitySchema], int]:
        x = vars_ctx["x"]
        s = vars_ctx["s"]
        e = vars_ctx["e"]
        z = vars_ctx["z"]
        cands = problem.candidates
        n = len(cands)
        orig_by_id = {o.activity_id: o for o in problem.original_assignments}

        scheduled: list[ScheduledActivitySchema] = []
        total_travel_min = 0

        for d in range(problem.duration_days):
            if solver.value(z[0, 0, d]) == 1:
                continue

            # Follow circuit from node 0 (depot)
            curr = 0
            visited = set()
            while True:
                next_node = None
                for nxt in range(n + 1):
                    if nxt == curr:
                        continue
                    if (curr, nxt, d) in z and solver.value(z[curr, nxt, d]) == 1:
                        next_node = nxt
                        break
                if next_node is None or next_node == 0 or next_node in visited:
                    break
                visited.add(next_node)

                idx = next_node - 1
                cand = cands[idx]
                travel_min = 0
                if curr == 0:
                    anchor_id = problem.day_anchor_ids.get(d)
                    if anchor_id and anchor_id in problem.travel_matrix.location_ids and cand.activity_id in problem.travel_matrix.location_ids:
                        travel_min = problem.travel_matrix.get_duration_min(anchor_id, cand.activity_id) or 0
                else:
                    prev_cand = cands[curr - 1]
                    travel_min = problem.travel_matrix.get_duration_min(prev_cand.activity_id, cand.activity_id) or 0

                total_travel_min += travel_min
                orig = orig_by_id.get(cand.activity_id)

                scheduled.append(
                    ScheduledActivitySchema(
                        activity_id=cand.activity_id,
                        name=cand.name,
                        category=cand.category,
                        day_index=d,
                        start_min=int(solver.value(s[idx, d])),
                        end_min=int(solver.value(e[idx, d])),
                        duration_min=cand.duration_min,
                        travel_time_from_prev_min=travel_min,
                        cost_total_minor=cand.cost_total_minor,
                        currency=cand.currency,
                        lat=cand.lat if cand.lat is not None else 0.0,
                        lon=cand.lon if cand.lon is not None else 0.0,
                        is_locked=orig.is_locked if orig else False,
                        is_outdoor=cand.is_outdoor,
                        status="scheduled",
                        provenance=cand.provenance,
                    )
                )
                curr = next_node

        return scheduled, total_travel_min

    @staticmethod
    def _build_validation_context(problem: OptimizationProblem) -> ValidationContext:
        orig_by_id = {o.activity_id: o for o in problem.original_assignments}
        locked_list: list[ScheduledActivitySchema] = []
        completed_list: list[ScheduledActivitySchema] = []
        for cand in problem.candidates:
            orig = orig_by_id.get(cand.activity_id)
            if orig and (orig.is_locked or orig.is_completed):
                item = ScheduledActivitySchema(
                    activity_id=cand.activity_id,
                    name=cand.name,
                    category=cand.category,
                    day_index=orig.day_index,
                    start_min=orig.start_min,
                    end_min=orig.start_min + cand.duration_min,
                    duration_min=cand.duration_min,
                    cost_total_minor=cand.cost_total_minor,
                    currency=cand.currency,
                    lat=cand.lat if cand.lat is not None else 0.0,
                    lon=cand.lon if cand.lon is not None else 0.0,
                    is_locked=orig.is_locked,
                    is_outdoor=cand.is_outdoor,
                )
                if orig.is_locked:
                    locked_list.append(item)
                if orig.is_completed:
                    completed_list.append(item)

        return ValidationContext(
            duration_days=problem.duration_days,
            total_budget_minor=problem.total_budget_minor,
            fixed_non_activity_cost_minor=problem.fixed_non_activity_cost_minor,
            emergency_reserve_minor=problem.emergency_reserve_minor,
            day_start_min=problem.day_start_min,
            day_end_min=problem.day_end_min,
            day_start_anchor_ids=problem.day_anchor_ids,
            day_end_anchor_ids=problem.day_end_anchor_ids,
            opening_hours_by_activity_id={c.activity_id: (c.open_min, c.close_min) for c in problem.candidates},
            unavailable_activity_ids={c.activity_id for c in problem.candidates if not c.is_available},
            locked_activities=locked_list,
            completed_activities=completed_list,
            mandatory_activity_ids={c.activity_id for c in problem.candidates if c.is_mandatory},
            travel_matrix=problem.travel_matrix,
        )
