"""Separate synthetic stress cases. No identities or name pairs from the benchmark."""
import pytest

from app.domain.names import name_match


@pytest.mark.parametrize("a,b", [
    ("Asha Kumari", "आशा कुमारी"), ("Shri Mohan Das", "मोहन दास"),
    ("Smt. Radha Devi", "श्रीमती राधा देवी"), ("Ajit Rai", " AJIT   RAI "),
    ("Naveen Shah", "Navin Shah"), ("Neelam Devi", "नीलम देवी"),
    ("Deepak Mahto", "दीपक महतो"), ("Ritu Singh", "Ritu Singh"),
    ("Parvati Gupta", "Parvati  Gupta"), ("Meena Kumari", "मीना कुमारी"),
])
def test_agreement(a, b):
    for x, y in ((a, b), (b, a)):
        assert name_match(x, y).can_clear


@pytest.mark.parametrize("a,b", [
    ("Maya Rai", "Daya Rai"), ("Kiran Sen", "Kishan Sen"),
    ("Radha Singh", "Radha Sinha"), ("Aman Das", "Arman Das"),
    ("Karan Mehta", "Kiran Mehta"), ("Naman Rai", "Naman Roy"),
    ("Neha Gupta", "Sneha Gupta"), ("Reena Bose", "Meena Bose"),
    ("सुमन देवी", "कुमन देवी"), ("Abhay Dev", "Abhishek Dev"),
    ("Vimal Patel", "Vijay Patel"), ("Rohan Das", "Rohan Paul"),
    ("Rakhi Sharma", "Rakhi Verma"), ("Nitin Jain", "Nutan Jain"),
    ("Arun Singh", "Varun Singh"), ("Mina Kumari", "Mona Kumari"),
])
def test_distinct_never_pass(a, b):
    for x, y in ((a, b), (b, a)):
        result = name_match(x, y)
        assert result.result != "MATCH"
        assert not result.can_clear


@pytest.mark.parametrize("a,b", [
    ("A. Singh", "Asha Singh"), ("A Singh", "Anil Singh"),
    ("Asha P. Sen", "Asha P Sen"), ("Ajit Rao", "Ajit K Rao"),
    ("J. Das", "J Das"), ("Neha K", "Neha Kapoor"),
    ("Aman Sahu", "Aman Sao"), ("Sunil Mahto", "Sunil Mahato"),
    ("Sudha", "Sudha Sen"), ("Ashi9 Kumar", "Ashi Kumar"),
    ("Suman Devi", "सुमनabc देवी"), ("Anil Ram Sen", "Anil Om Sen"),
    ("Sohan Babu Singh", "Sohan Singh"), ("Mina Devi", "Mina ❓ Devi"),
])
def test_ambiguous_needs_full_document(a,b):
    for x, y in ((a, b), (b, a)):
        result = name_match(x,y)
        assert result.review_required and not result.can_clear
        assert result.a == x and result.b == y


def test_original_benchmark_scores_both_directions_and_checks_document_gate():
    from bench.mismatch import PAIRS
    assert len(PAIRS) == 40
    for a, b, truth in PAIRS:
        direct = name_match(a,b)
        reverse = name_match(b,a)
        assert direct.result == reverse.result == truth
        assert direct.can_clear == reverse.can_clear
        if truth == "MISMATCH":
            assert not direct.can_clear


def test_benchmark_document_clearance_is_separate():
    from bench.run_all import clearance_counts
    assert clearance_counts() == {
        "clear": 22, "review_compatible": 4, "blocked_other": 14, "wrongly_cleared": 0,
    }


def test_broken_ocr_field_does_not_clear_or_hang():
    assert not name_match("a"*10000, "Arun Sen").can_clear
    assert not name_match(["Arun", "Sen"], "Arun Sen").can_clear
