"""Pure academic-record calculations shared by the portals and test suite."""


def latest_attempts(rows):
    """Return one (enrolment, module) pair per module, selecting the highest attempt.

    Earlier attempts remain in the visible record, but must not be double-counted
    in earned credits or CGPA. When attempt numbers tie in legacy data, the later
    database record wins deterministically.
    """
    latest = {}
    for enrolment, module in rows:
        current = latest.get(enrolment.module_id)
        if current is None or (enrolment.attempt, enrolment.id or 0) > (
            current[0].attempt, current[0].id or 0
        ):
            latest[enrolment.module_id] = (enrolment, module)
    return list(latest.values())


def latest_approved_attempts(rows):
    """Select the latest approved result per module, ignoring pending newer attempts."""
    return latest_attempts([row for row in rows if row[0].approved_at])


def earned_credits(latest_rows):
    """Credits from the latest approved passing attempt of each module."""
    return sum(
        module.credits
        for enrolment, module in latest_rows
        if enrolment.approved_at and enrolment.grade and enrolment.grade != "F"
    )
