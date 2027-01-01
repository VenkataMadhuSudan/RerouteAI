"""SQLAlchemy 2.x ORM models for the Reroute AI Trip Digital Twin."""

from __future__ import annotations

from datetime import date, datetime
from typing import Any
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, utc_now


def _uuid() -> str:
    return str(uuid4())


class Trip(Base):
    """Top-level Trip Digital Twin aggregate root."""

    __tablename__ = "trips"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    origin: Mapped[str] = mapped_column(String(120), nullable=False)
    destination: Mapped[str] = mapped_column(String(120), nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    num_travellers: Mapped[int] = mapped_column(Integer, nullable=False)
    total_budget_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    active_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    is_demo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    demo_key: Mapped[str | None] = mapped_column(String(64), nullable=True, unique=True)
    provenance: Mapped[str] = mapped_column(String(32), nullable=False, default="curated")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False
    )

    __table_args__ = (
        CheckConstraint("num_travellers >= 1", name="ck_trip_travellers_positive"),
        CheckConstraint("total_budget_minor >= 0", name="ck_trip_budget_nonneg"),
        CheckConstraint("end_date >= start_date", name="ck_trip_dates_valid"),
    )

    preferences: Mapped[TripPreferences | None] = relationship(
        back_populates="trip", cascade="all, delete-orphan", uselist=False
    )
    bookings: Mapped[list[Booking]] = relationship(back_populates="trip", cascade="all, delete-orphan")
    expenses: Mapped[list[Expense]] = relationship(back_populates="trip", cascade="all, delete-orphan")
    versions: Mapped[list[ItineraryVersion]] = relationship(
        back_populates="trip",
        cascade="all, delete-orphan",
        order_by="ItineraryVersion.version_number",
    )
    disruptions: Mapped[list[Disruption]] = relationship(back_populates="trip", cascade="all, delete-orphan")
    risk_assessments: Mapped[list[RiskAssessment]] = relationship(back_populates="trip", cascade="all, delete-orphan")
    decision_logs: Mapped[list[DecisionLog]] = relationship(back_populates="trip", cascade="all, delete-orphan")
    simulation_results: Mapped[list[SimulationResult]] = relationship(
        back_populates="trip", cascade="all, delete-orphan"
    )
    agent_messages: Mapped[list[AgentMessage]] = relationship(back_populates="trip", cascade="all, delete-orphan")
    proposals: Mapped[list[Proposal]] = relationship(back_populates="trip", cascade="all, delete-orphan")


class TripPreferences(Base):
    """Structured traveller preferences and constraints."""

    __tablename__ = "trip_preferences"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    trip_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    transport_preference: Mapped[str] = mapped_column(String(50), nullable=False, default="any")
    accommodation_tier: Mapped[str] = mapped_column(String(50), nullable=False, default="budget")
    interests: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    pace: Mapped[str] = mapped_column(String(32), nullable=False, default="moderate")
    dietary_notes: Mapped[str | None] = mapped_column(String(255), nullable=True)
    accessibility_notes: Mapped[str | None] = mapped_column(String(255), nullable=True)

    trip: Mapped[Trip] = relationship(back_populates="preferences")


class Activity(Base):
    """Destination-independent activity catalog item."""

    __tablename__ = "activities"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    slug: Mapped[str] = mapped_column(String(100), nullable=False, unique=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    destination: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    area: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    open_min: Mapped[int] = mapped_column(Integer, nullable=False, default=540)
    close_min: Mapped[int] = mapped_column(Integer, nullable=False, default=1080)
    duration_min: Mapped[int] = mapped_column(Integer, nullable=False, default=90)
    cost_per_person_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    is_outdoor: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    weather_sensitive: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_backup_candidate: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    provenance: Mapped[str] = mapped_column(String(32), nullable=False, default="curated")

    __table_args__ = (
        CheckConstraint("duration_min > 0", name="ck_activity_duration_pos"),
        CheckConstraint("cost_per_person_minor >= 0", name="ck_activity_cost_nonneg"),
        CheckConstraint("open_min >= 0 AND close_min <= 1440 AND close_min > open_min", name="ck_activity_hours"),
    )


class Booking(Base):
    """Transportation, accommodation, or fixed activity booking."""

    __tablename__ = "bookings"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    trip_id: Mapped[str] = mapped_column(String(36), ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    booking_type: Mapped[str] = mapped_column(String(32), nullable=False)  # transport, accommodation, activity
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    provider_ref: Mapped[str | None] = mapped_column(String(120), nullable=True)
    origin: Mapped[str | None] = mapped_column(String(120), nullable=True)
    destination: Mapped[str | None] = mapped_column(String(120), nullable=True)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    lon: Mapped[float | None] = mapped_column(Float, nullable=True)
    cost_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    is_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_refundable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="planned")  # planned, booked, delayed, cancelled
    delay_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    provenance: Mapped[str] = mapped_column(String(32), nullable=False, default="estimated")

    __table_args__ = (
        CheckConstraint("cost_minor >= 0", name="ck_booking_cost_nonneg"),
        CheckConstraint("delay_minutes >= 0", name="ck_booking_delay_nonneg"),
        CheckConstraint("end_at >= start_at", name="ck_booking_dates_valid"),
    )

    trip: Mapped[Trip] = relationship(back_populates="bookings")


class Expense(Base):
    """Exact integer-minor-unit expense ledger supporting estimated, committed, paid, cancelled, and refunded."""

    __tablename__ = "expenses"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    trip_id: Mapped[str] = mapped_column(String(36), ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    booking_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("bookings.id", ondelete="SET NULL"), nullable=True
    )
    category: Mapped[str] = mapped_column(
        String(32), nullable=False
    )  # transport, accommodation, food, activity, misc, emergency_reserve
    description: Mapped[str] = mapped_column(String(255), nullable=False)
    day_index: Mapped[int | None] = mapped_column(Integer, nullable=True)
    amount_minor: Mapped[int] = mapped_column(Integer, nullable=False)
    refunded_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="estimated"
    )  # estimated, committed, paid, cancelled, refunded
    is_non_refundable: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_per_person: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    provenance: Mapped[str] = mapped_column(String(32), nullable=False, default="estimated")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    __table_args__ = (
        CheckConstraint("amount_minor >= 0", name="ck_expense_amount_nonneg"),
        CheckConstraint("refunded_minor >= 0", name="ck_expense_refund_nonneg"),
    )

    trip: Mapped[Trip] = relationship(back_populates="expenses")


class ItineraryVersion(Base):
    """Immutable snapshot of an itinerary version."""

    __tablename__ = "itinerary_versions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    trip_id: Mapped[str] = mapped_column(String(36), ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    parent_version_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("itinerary_versions.id", ondelete="SET NULL"), nullable=True
    )
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    creation_reason: Mapped[str] = mapped_column(String(255), nullable=False)
    scheduled_activity_snapshot: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    constraint_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    validation_status: Mapped[str] = mapped_column(String(32), nullable=False, default="unvalidated")
    provenance: Mapped[str] = mapped_column(String(32), nullable=False, default="curated")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    __table_args__ = (
        UniqueConstraint("trip_id", "version_number", name="uq_trip_version_number"),
        Index("ix_trip_active_version", "trip_id", "is_active"),
    )

    trip: Mapped[Trip] = relationship(back_populates="versions")
    scheduled_activities: Mapped[list[ScheduledActivity]] = relationship(
        back_populates="version", cascade="all, delete-orphan", order_by="ScheduledActivity.day_index, ScheduledActivity.start_min"
    )


class ScheduledActivity(Base):
    """Scheduled activity instance belonging to an immutable ItineraryVersion."""

    __tablename__ = "scheduled_activities"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    version_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("itinerary_versions.id", ondelete="CASCADE"), nullable=False, index=True
    )
    activity_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("activities.id", ondelete="SET NULL"), nullable=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)
    day_index: Mapped[int] = mapped_column(Integer, nullable=False)
    start_min: Mapped[int] = mapped_column(Integer, nullable=False)
    end_min: Mapped[int] = mapped_column(Integer, nullable=False)
    duration_min: Mapped[int] = mapped_column(Integer, nullable=False)
    travel_time_from_prev_min: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    cost_total_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="INR")
    lat: Mapped[float] = mapped_column(Float, nullable=False)
    lon: Mapped[float] = mapped_column(Float, nullable=False)
    is_locked: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_outdoor: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="scheduled")
    provenance: Mapped[str] = mapped_column(String(32), nullable=False, default="curated")

    __table_args__ = (
        CheckConstraint("day_index >= 0", name="ck_sched_day_nonneg"),
        CheckConstraint("start_min >= 0 AND end_min <= 1440 AND end_min > start_min", name="ck_sched_time_valid"),
        CheckConstraint("duration_min > 0", name="ck_sched_duration_pos"),
        CheckConstraint("cost_total_minor >= 0", name="ck_sched_cost_nonneg"),
    )

    version: Mapped[ItineraryVersion] = relationship(back_populates="scheduled_activities")


class Disruption(Base):
    """Recorded trip disruption event."""

    __tablename__ = "disruptions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    trip_id: Mapped[str] = mapped_column(String(36), ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    disruption_type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, default="medium")
    description: Mapped[str] = mapped_column(Text, nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="active")
    provenance: Mapped[str] = mapped_column(String(32), nullable=False, default="simulated")
    detected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    trip: Mapped[Trip] = relationship(back_populates="disruptions")


class RiskAssessment(Base):
    """Stored risk assessment & health indicator record."""

    __tablename__ = "risk_assessments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    trip_id: Mapped[str] = mapped_column(String(36), ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    risk_type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(32), nullable=False, default="low")
    description: Mapped[str] = mapped_column(Text, nullable=False)
    mitigation: Mapped[str | None] = mapped_column(Text, nullable=True)
    provenance: Mapped[str] = mapped_column(String(32), nullable=False, default="estimated")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    trip: Mapped[Trip] = relationship(back_populates="risk_assessments")


class Proposal(Base):
    """Pending or resolved itinerary modification proposal with optimistic locking."""

    __tablename__ = "proposals"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    trip_id: Mapped[str] = mapped_column(String(36), ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    base_version_id: Mapped[str] = mapped_column(String(36), nullable=False)
    trigger_type: Mapped[str] = mapped_column(String(64), nullable=False)
    summary: Mapped[str] = mapped_column(Text, nullable=False)
    proposed_items_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    diff_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")  # pending, approved, rejected
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    trip: Mapped[Trip] = relationship(back_populates="proposals")


class DecisionLog(Base):
    """Explainable decision audit record."""

    __tablename__ = "decision_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    trip_id: Mapped[str] = mapped_column(String(36), ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    proposal_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("proposals.id", ondelete="SET NULL"), nullable=True
    )
    trigger: Mapped[str] = mapped_column(String(120), nullable=False)
    input_data: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    tools_executed: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    affected_activities: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    proposed_changes: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    constraint_validation: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    cost_delta_minor: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    source_provenance: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    approval_status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    trip: Mapped[Trip] = relationship(back_populates="decision_logs")


class SimulationResult(Base):
    """Stored non-destructive What-If simulation output."""

    __tablename__ = "simulation_results"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    trip_id: Mapped[str] = mapped_column(String(36), ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    base_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    scenario_type: Mapped[str] = mapped_column(String(64), nullable=False)
    parameters: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    comparison_diff: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    provenance: Mapped[str] = mapped_column(String(32), nullable=False, default="simulated")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    trip: Mapped[Trip] = relationship(back_populates="simulation_results")


class AgentMessage(Base):
    """Persisted AI assistant conversation turn."""

    __tablename__ = "agent_messages"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    trip_id: Mapped[str] = mapped_column(String(36), ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(32), nullable=False)  # user, assistant, tool
    content: Mapped[str] = mapped_column(Text, nullable=False)
    tool_calls_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    trip: Mapped[Trip] = relationship(back_populates="agent_messages")


class IdempotencyRecord(Base):
    """Persistent DB-backed idempotency record surviving restarts and multiple workers."""

    __tablename__ = "idempotency_records"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_uuid)
    trip_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("trips.id", ondelete="CASCADE"), nullable=False, index=True
    )
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    request_id: Mapped[str] = mapped_column(String(128), nullable=False)
    response_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)

    __table_args__ = (
        UniqueConstraint("trip_id", "operation", "request_id", name="uq_idempotency_trip_op_req"),
    )
