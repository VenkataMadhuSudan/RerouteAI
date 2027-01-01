"""Grounded evidence extraction and provenance verification."""

from __future__ import annotations

from typing import Any

from app.agent.tool_executor import ToolExecutionRecord


class GroundingVerifier:
    """Extracts authoritative structured evidence and provenance from executed tools."""

    @staticmethod
    def build_evidence(records: list[ToolExecutionRecord]) -> tuple[dict[str, Any], list[str], str | None, list[str]]:
        evidence: dict[str, Any] = {}
        provenance_set: set[str] = set()
        proposal_id: str | None = None
        ordered_activities: list[dict[str, Any]] = []

        for rec in records:
            if rec.error:
                continue
            for p in rec.provenance:
                provenance_set.add(p)

            res = rec.result
            if rec.tool_name == "get_budget":
                evidence["budget"] = {
                    "currency": res.get("currency"),
                    "total_budget_minor": res.get("total_budget_minor"),
                    "projected_total_expenditure_minor": res.get("projected_total_expenditure_minor"),
                    "remaining_budget_minor": res.get("remaining_budget_minor"),
                    "protected_emergency_reserve_minor": res.get("protected_emergency_reserve_minor"),
                    "discretionary_remaining_minor": res.get("discretionary_remaining_minor"),
                }
            elif rec.tool_name == "get_day_schedule":
                acts = res.get("activities", [])
                ordered_activities = acts
                evidence["day_schedule"] = {
                    "day_index": res.get("day_index"),
                    "within_trip_dates": res.get("within_trip_dates"),
                    "activities": acts,
                }
            elif rec.tool_name == "recover_itinerary":
                if res.get("proposal_id"):
                    proposal_id = res["proposal_id"]
                evidence["recovery"] = {
                    "solver_status": res.get("solver_status"),
                    "validation_is_valid": res.get("validation_is_valid"),
                    "proposal_id": proposal_id,
                    "active_state_modified": res.get("active_state_modified", False),
                    "requires_user_approval": res.get("requires_user_approval", False),
                }
            elif rec.tool_name == "simulate_scenario":
                evidence["simulation"] = {
                    "simulation_id": res.get("simulation_id"),
                    "solver_status": res.get("solver_status"),
                    "validation_is_valid": res.get("validation_is_valid"),
                    "active_state_modified": res.get("active_state_modified", False),
                    "comparison": res.get("comparison"),
                }
            elif rec.tool_name == "validate_itinerary":
                evidence["validation"] = {
                    "is_valid": res.get("is_valid"),
                    "summary": res.get("summary"),
                }

        return evidence, sorted(provenance_set), proposal_id, ordered_activities
