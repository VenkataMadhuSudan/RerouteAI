"""Persistent conversation memory with trip isolation and version-drift tracking."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import AgentMessage
from app.providers.llm_base import LLMMessage

MAX_RECENT_MESSAGES = 12


class ConversationMemory:
    """Manages trip-isolated AgentMessage history, ordered references, and idempotency."""

    @staticmethod
    def ensure_conversation_id(conversation_id: str | None) -> str:
        return conversation_id.strip() if conversation_id and conversation_id.strip() else str(uuid4())

    @staticmethod
    def find_cached_response_by_request_id(
        db: Session,
        trip_id: str,
        request_id: str,
    ) -> AgentMessage | None:
        """Return existing assistant message if request_id was already processed for this trip."""
        if not request_id:
            return None
        rows = (
            db.execute(
                select(AgentMessage)
                .where(AgentMessage.trip_id == trip_id, AgentMessage.role == "assistant")
                .order_by(AgentMessage.created_at.desc())
                .limit(30)
            )
            .scalars()
            .all()
        )
        for row in rows:
            for item in row.tool_calls_json or []:
                if isinstance(item, dict) and item.get("request_id") == request_id:
                    return row
        return None

    @staticmethod
    def load_recent_history(
        db: Session,
        trip_id: str,
        conversation_id: str,
        *,
        current_active_version_id: str | None,
        limit: int = MAX_RECENT_MESSAGES,
    ) -> tuple[list[LLMMessage], dict[str, Any]]:
        """Load bounded conversation turns for this trip + conversation_id only."""
        rows = (
            db.execute(
                select(AgentMessage)
                .where(AgentMessage.trip_id == trip_id)
                .order_by(AgentMessage.created_at.asc())
            )
            .scalars()
            .all()
        )
        conv_rows = [
            r
            for r in rows
            if any(
                isinstance(meta, dict) and meta.get("conversation_id") == conversation_id
                for meta in (r.tool_calls_json or [])
            )
        ][-limit:]

        messages: list[LLMMessage] = []
        last_ordered_activities: list[dict[str, Any]] = []
        last_version_id: str | None = None
        version_changed = False

        for r in conv_rows:
            is_failed = any(isinstance(meta, dict) and meta.get("failed_turn") for meta in (r.tool_calls_json or []))
            if is_failed:
                continue
            messages.append(LLMMessage(role=r.role if r.role in {"user", "assistant"} else "assistant", content=r.content))
            for meta in r.tool_calls_json or []:
                if isinstance(meta, dict):
                    if "ordered_activities" in meta and meta["ordered_activities"]:
                        last_ordered_activities = meta["ordered_activities"]
                    if "active_version_id" in meta and meta["active_version_id"]:
                        last_version_id = meta["active_version_id"]

        if last_version_id and current_active_version_id and last_version_id != current_active_version_id:
            version_changed = True

        memory_meta = {
            "last_ordered_activities": last_ordered_activities,
            "last_version_id": last_version_id,
            "version_changed_since_last_turn": version_changed,
        }
        return messages, memory_meta

    @staticmethod
    def list_conversations(db: Session, trip_id: str) -> list[dict[str, Any]]:
        rows = (
            db.execute(
                select(AgentMessage)
                .where(AgentMessage.trip_id == trip_id)
                .order_by(AgentMessage.created_at.asc())
            )
            .scalars()
            .all()
        )
        convs: dict[str, dict[str, Any]] = {}
        for r in rows:
            cid = None
            for meta in r.tool_calls_json or []:
                if isinstance(meta, dict) and meta.get("conversation_id"):
                    cid = meta["conversation_id"]
                    break
            if not cid:
                continue
            if cid not in convs:
                convs[cid] = {
                    "conversation_id": cid,
                    "trip_id": trip_id,
                    "message_count": 0,
                    "created_at": r.created_at.isoformat(),
                    "last_message_at": r.created_at.isoformat(),
                }
            convs[cid]["message_count"] += 1
            convs[cid]["last_message_at"] = r.created_at.isoformat()
        return list(convs.values())

    @staticmethod
    def get_conversation_messages(db: Session, trip_id: str, conversation_id: str) -> list[dict[str, Any]]:
        rows = (
            db.execute(
                select(AgentMessage)
                .where(AgentMessage.trip_id == trip_id)
                .order_by(AgentMessage.created_at.asc())
            )
            .scalars()
            .all()
        )
        out = []
        for r in rows:
            if any(isinstance(m, dict) and m.get("conversation_id") == conversation_id for m in (r.tool_calls_json or [])):
                out.append(
                    {
                        "id": r.id,
                        "trip_id": r.trip_id,
                        "conversation_id": conversation_id,
                        "role": r.role,
                        "content": r.content,
                        "metadata": r.tool_calls_json,
                        "created_at": r.created_at.isoformat(),
                    }
                )
        return out

    @staticmethod
    def append_turn(
        db: Session,
        *,
        trip_id: str,
        conversation_id: str,
        request_id: str,
        user_message: str,
        assistant_message: str,
        metadata: dict[str, Any],
    ) -> str:
        """Persist user & assistant turns atomically and return assistant message ID."""
        u_row = AgentMessage(
            trip_id=trip_id,
            role="user",
            content=user_message,
            tool_calls_json=[{"conversation_id": conversation_id, "request_id": request_id}],
        )
        a_row = AgentMessage(
            trip_id=trip_id,
            role="assistant",
            content=assistant_message,
            tool_calls_json=[{"conversation_id": conversation_id, "request_id": request_id, **metadata}],
        )
        db.add_all([u_row, a_row])
        db.commit()
        db.refresh(a_row)
        return a_row.id
