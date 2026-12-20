"""Focused regression tests for College examination scheduling rules."""
from college_academics import _times_overlap


def test_adjacent_exams_do_not_overlap():
    assert not _times_overlap('09:00', '10:00', '10:00', '11:00')


def test_partial_overlap_is_detected():
    assert _times_overlap('09:00', '10:30', '10:00', '11:00')


def test_contained_interval_is_detected():
    assert _times_overlap('09:00', '12:00', '10:00', '11:00')


def test_separate_intervals_do_not_overlap():
    assert not _times_overlap('08:00', '09:00', '09:01', '10:00')
