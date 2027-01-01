"""Opt-in live AI provider smoke test supporting scenarios 1-5 (never prints secrets).

Run from backend/:
    $env:PYTHONPATH="."; .\.venv\Scripts\python.exe scripts/live_ai_smoke_test.py --scenario 1
    $env:PYTHONPATH="."; .\.venv\Scripts\python.exe scripts/live_ai_smoke_test.py --scenario all
"""

from __future__ import annotations

import argparse
import asyncio

from app.agent.orchestrator import AgentOrchestrator
from app.config import settings
from app.db.seed_demo import seed_kerala_demo
from app.db.session import SessionLocal, init_db
from app.providers.provider_router import ProviderRouter
from app.schemas.agent import ChatRequest

SCENARIOS = {
    "1": "How much money can we spend without touching our emergency reserve?",
    "2": "What activities are scheduled on Day 2?",
    "3": "Our train is delayed by six hours. Fix our itinerary without affecting confirmed bookings.",
    "4": "What happens if we reduce the total budget to INR 32,500?",
}


async def main() -> None:
    parser = argparse.ArgumentParser(description="Opt-in live AI smoke test for Reroute AI.")
    parser.add_argument("--scenario", default="1", help="Scenario 1, 2, 3, 4, 5, or 'all'")
    args = parser.parse_args()

    router = ProviderRouter.from_settings(settings)
    status = router.get_status_summary()
    print("AI Status Summary:", status)

    if not status["ai_available"]:
        print("LIVE_VERIFICATION: NOT VERIFIED (no GEMINI_API_KEY or GROQ_API_KEY configured).")
        return

    init_db()
    with SessionLocal() as db:
        trip = seed_kerala_demo(db)
        orch = AgentOrchestrator(router=router)

        selected = ["1", "2", "3", "4", "5"] if args.scenario == "all" else [args.scenario]
        conv_id: str | None = None

        for sc in selected:
            if sc == "5":
                if conv_id is None:
                    r_pre = await orch.handle_chat(db, trip.id, ChatRequest(message=SCENARIOS["2"]))
                    conv_id = r_pre.conversation_id
                prompt = "What if the second one gets cancelled?"
            else:
                prompt = SCENARIOS.get(sc, SCENARIOS["1"])

            res = await orch.handle_chat(
                db,
                trip.id,
                ChatRequest(message=prompt, conversation_id=conv_id if sc == "5" else None),
            )
            if sc == "2":
                conv_id = res.conversation_id

            print(f"\n=== LIVE SCENARIO {sc} ===")
            print(f"Provider/Model: {res.provider_used} / {res.model_used} | Status: {res.ai_status}")
            print(f"Tools: {[t.tool_name for t in res.tools_executed]}")
            print(f"Latency Breakdown (ms): {res.latency_breakdown.model_dump()}")
            print(f"Proposal ID: {res.proposal_id} | Active State Modified: {res.active_state_modified}")
            print(f"Answer: {res.answer}")


if __name__ == "__main__":
    asyncio.run(main())
