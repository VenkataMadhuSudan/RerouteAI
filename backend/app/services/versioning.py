"""Immutable Itinerary Versioning Service with optimistic locking."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import ItineraryVersion, ScheduledActivity, Trip
from app.schemas.common import DataProvenance
from app.schemas.versioning import CreateVersionRequest, ItineraryVersionResponse, ScheduledActivitySchema


class VersionConflictError(Exception):
    """Raised when base_version_id does not match the trip's active_version_id."""


class VersionNotFoundError(Exception):
    """Raised when a requested itinerary version does not exist."""


class VersioningService:
    """Manages immutable ItineraryVersion creation and atomic activation."""

    @staticmethod
    def list_versions(db: Session, trip_id: str) -> list[ItineraryVersionResponse]:
        versions = (
            db.execute(
                select(ItineraryVersion)
                .where(ItineraryVersion.trip_id == trip_id)
                .options(selectinload(ItineraryVersion.scheduled_activities))
                .order_by(ItineraryVersion.version_number.asc())
            )
            .scalars()
            .all()
        )
        return [VersioningService._to_response(v) for v in versions]

    @staticmethod
    def get_version(db: Session, trip_id: str, version_id: str) -> ItineraryVersionResponse:
        version = (
            db.execute(
                select(ItineraryVersion)
                .where(ItineraryVersion.trip_id == trip_id, ItineraryVersion.id == version_id)
                .options(selectinload(ItineraryVersion.scheduled_activities))
            )
            .scalar_one_or_none()
        )
        if version is None:
            raise VersionNotFoundError(f"Itinerary version '{version_id}' not found for trip '{trip_id}'.")
        return VersioningService._to_response(version)

    @staticmethod
    def create_and_activate_version(
        db: Session,
        trip: Trip,
        req: CreateVersionRequest,
    ) -> ItineraryVersionResponse:
        """Create a new immutable version and atomically activate it.

        Enforces optimistic locking when trip already has an active_version_id.
        """
        if trip.active_version_id is not None:
            if req.base_version_id != trip.active_version_id:
                raise VersionConflictError(
                    f"Stale base_version_id '{req.base_version_id}'; "
                    f"active version is '{trip.active_version_id}'."
                )

        existing_versions = (
            db.execute(
                select(ItineraryVersion)
                .where(ItineraryVersion.trip_id == trip.id)
                .order_by(ItineraryVersion.version_number.desc())
            )
            .scalars()
            .all()
        )
        next_number = (existing_versions[0].version_number + 1) if existing_versions else 1

        # Deactivate previous active versions without mutating their snapshots
        for ver in existing_versions:
            if ver.is_active:
                ver.is_active = False

        snapshot_payload = [item.model_dump(mode="json") for item in req.scheduled_activities]

        new_version = ItineraryVersion(
            trip_id=trip.id,
            parent_version_id=req.base_version_id or trip.active_version_id,
            version_number=next_number,
            creation_reason=req.creation_reason,
            scheduled_activity_snapshot=snapshot_payload,
            constraint_snapshot=req.constraint_snapshot,
            validation_status=req.validation_status,
            provenance=req.provenance.value,
            is_active=True,
        )
        db.add(new_version)
        db.flush()

        for act in req.scheduled_activities:
            db.add(
                ScheduledActivity(
                    version_id=new_version.id,
                    activity_id=act.activity_id,
                    name=act.name,
                    category=act.category,
                    day_index=act.day_index,
                    start_min=act.start_min,
                    end_min=act.end_min,
                    duration_min=act.duration_min,
                    travel_time_from_prev_min=act.travel_time_from_prev_min,
                    cost_total_minor=act.cost_total_minor,
                    currency=act.currency,
                    lat=act.lat,
                    lon=act.lon,
                    is_locked=act.is_locked,
                    is_outdoor=act.is_outdoor,
                    status=act.status,
                    provenance=act.provenance.value,
                )
            )

        trip.active_version_id = new_version.id
        db.commit()

        return VersioningService.get_version(db, trip.id, new_version.id)

    @staticmethod
    def _to_response(ver: ItineraryVersion) -> ItineraryVersionResponse:
        activities = [ScheduledActivitySchema.model_validate(a) for a in ver.scheduled_activities]
        return ItineraryVersionResponse(
            id=ver.id,
            trip_id=ver.trip_id,
            parent_version_id=ver.parent_version_id,
            version_number=ver.version_number,
            creation_reason=ver.creation_reason,
            scheduled_activities=activities,
            constraint_snapshot=ver.constraint_snapshot or {},
            validation_status=ver.validation_status,
            provenance=DataProvenance(ver.provenance),
            is_active=ver.is_active,
            created_at=ver.created_at,
        )
