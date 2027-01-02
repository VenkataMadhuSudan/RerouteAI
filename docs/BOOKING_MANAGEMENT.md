# Manual Booking & Custom Activity Management (`BookingService`)

`BookingService` (`backend/app/services/booking_service.py`) lets travellers add, edit, and delete their own transportation, accommodation, and custom activity bookings in any trip:

- **Endpoints:**
  - `POST /api/v1/trips/{trip_id}/bookings`
  - `PATCH /api/v1/trips/{trip_id}/bookings/{booking_id}`
  - `DELETE /api/v1/trips/{trip_id}/bookings/{booking_id}`
- **Non-Duplicating Financial Sync:** Each booking maintains a single linked `Expense` row (`Expense.booking_id == booking.id`). Creating, updating cost/status, or deleting a booking updates or removes that linked expense atomically—never double-counting.
- **CP-SAT Integration:** `ProblemBuilder.build()` (`backend/app/services/problem_builder.py`) converts non-cancelled `snapshot.activity_bookings` into `CandidateActivity` items (and locked ones into `OriginalAssignment` anchors), while skipping `ExpenseCategory.ACTIVITY` from `fixed_non_activity_minor` so CP-SAT prices them cleanly.
- **Post-Mutation Revalidation:** When an active itinerary exists, `BookingService` runs `ConstraintValidator.validate()` and returns `needs_replan: true` + `validation_report` if the new or edited booking introduces a conflict.
- **Cross-Day Continuity:** `ConstraintValidator.validate()` checks consecutive days for > 80 km geographical jumps and surfaces non-blocking `cross_day_geographical_continuity` warnings.
