from types import SimpleNamespace
from academic_records import latest_attempts, latest_approved_attempts, earned_credits

def row(module_id, attempt, grade, approved=True, ident=None, credits=3):
    enrolment = SimpleNamespace(module_id=module_id, attempt=attempt, grade=grade,
                                approved_at=object() if approved else None, id=ident)
    module = SimpleNamespace(id=module_id, credits=credits)
    return enrolment, module

def test_latest_attempt_replaces_earlier_pass():
    latest = latest_attempts([row(1, 1, 'B', ident=1), row(1, 2, 'C', ident=2)])
    assert len(latest) == 1
    assert latest[0][0].attempt == 2

def test_latest_failed_attempt_does_not_count_old_passed_credits():
    latest = latest_attempts([row(1, 1, 'B', ident=1), row(1, 2, 'F', ident=2)])
    assert earned_credits(latest) == 0

def test_credits_are_not_double_counted_for_repeats():
    latest = latest_attempts([row(1, 1, 'F', ident=1), row(1, 2, 'B', ident=2), row(2, 1, 'C', ident=3, credits=6)])
    assert earned_credits(latest) == 9

def test_pending_new_attempt_does_not_erase_last_approved_result():
    history = [row(1, 1, 'B', ident=1), row(1, 2, 'A', approved=False, ident=2)]
    latest = latest_approved_attempts(history)
    assert latest[0][0].attempt == 1
    assert earned_credits(latest) == 3

def test_unapproved_only_module_does_not_count():
    latest = latest_approved_attempts([row(1, 1, 'A', approved=False, ident=1)])
    assert earned_credits(latest) == 0
