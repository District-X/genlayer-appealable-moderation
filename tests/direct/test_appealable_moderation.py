"""Direct-mode tests for AppealableModeration.

Run: PYTHONPATH=. pytest tests/direct/ -v (requires genlayer-test).
Covers posting/funding, equal-bond challenge, uncontested refund,
LLM verdicts (mocked) for violation/compliant/undecidable, the
loser-only 2x-bond appeal round (confirm/overturn/undecidable),
finalize after the appeal window, and access guards. Balance movement
to EOAs and multi-validator consensus are Studio integration scope,
as with the sibling escrow primitives.
"""

import json
import sys

import pytest

from tests.direct.conftest import to_hex

ONE_GEN = 10**18
DEADLINE = 4102444800        # 2100-01-01
APPEAL_WINDOW = 86400        # 1 day, in seconds
AFTER_DEADLINE_ISO = "2100-01-02T00:00:00Z"
# Resolution happens at the warped time below; appeal deadline is then
# resolution + 1 day, so +2 days is safely past the window.
RESOLVE_ISO = "2099-12-31T00:00:00Z"
AFTER_APPEAL_ISO = "2100-01-02T00:00:01Z"


def _warp(direct_vm, iso):
    direct_vm.warp(iso)
    gl = sys.modules.get("genlayer.gl")
    if gl is not None and hasattr(gl, "message_raw"):
        gl.message_raw["datetime"] = iso


def _post(direct_vm, contract, poster, bond=ONE_GEN):
    direct_vm.sender = poster
    direct_vm.value = bond
    return contract.post_content(
        "https://example.com/post/1",
        "sha256:abc123",
        "No spam, no impersonation, no undisclosed paid promotion.",
        bond, DEADLINE, APPEAL_WINDOW,
    )


def _challenge(direct_vm, contract, challenger, bond=ONE_GEN):
    direct_vm.sender = challenger
    direct_vm.value = bond
    contract.challenge("case_0", "Undisclosed paid promotion.")


def _mock_verdict(direct_vm, verdict, stage="initial"):
    direct_vm.mock_web(r".*example\.com/post/1.*",
                       {"status": 200, "body": "Buy now! (paid link, undisclosed)"})
    direct_vm.mock_llm(rf".*moderation case \({stage} round\).*",
                       json.dumps({"verdict": verdict}))


def _provisional(direct_vm, contract, alice, bob, verdict="violation"):
    _post(direct_vm, contract, alice)
    _challenge(direct_vm, contract, bob)
    _mock_verdict(direct_vm, verdict)
    _warp(direct_vm, RESOLVE_ISO)
    contract.resolve("case_0")


def test_post_locks_bond(direct_vm, direct_deploy, direct_alice):
    c = direct_deploy("contracts/appealable_moderation.py")
    cid = _post(direct_vm, c, direct_alice)
    assert cid == "case_0"
    case = c.get_case(cid)
    assert case["poster"] == to_hex(direct_alice)
    assert case["status"] == "open" and case["bond"] == ONE_GEN
    assert c.get_case_count() == 1


def test_post_value_mismatch_and_bad_inputs_rejected(direct_vm, direct_deploy, direct_alice):
    c = direct_deploy("contracts/appealable_moderation.py")
    direct_vm.sender = direct_alice
    direct_vm.value = ONE_GEN - 1
    with pytest.raises(Exception):
        c.post_content("https://example.com/p", "h", "rules",
                       ONE_GEN, DEADLINE, APPEAL_WINDOW)
    direct_vm.value = ONE_GEN
    with pytest.raises(Exception):  # empty rules
        c.post_content("https://example.com/p", "h", "",
                       ONE_GEN, DEADLINE, APPEAL_WINDOW)
    with pytest.raises(Exception):  # appeal window too long
        c.post_content("https://example.com/p", "h", "rules",
                       ONE_GEN, DEADLINE, 2592001)


def test_challenge_locks_equal_bond(direct_vm, direct_deploy, direct_alice, direct_bob):
    c = direct_deploy("contracts/appealable_moderation.py")
    _post(direct_vm, c, direct_alice)
    _challenge(direct_vm, c, direct_bob)
    case = c.get_case("case_0")
    assert case["status"] == "challenged"
    assert case["challenger"] == to_hex(direct_bob)


def test_challenge_wrong_bond_self_and_reason_rejected(direct_vm, direct_deploy, direct_alice, direct_bob):
    c = direct_deploy("contracts/appealable_moderation.py")
    _post(direct_vm, c, direct_alice)
    with pytest.raises(Exception):
        _challenge(direct_vm, c, direct_bob, bond=ONE_GEN // 2)
    with pytest.raises(Exception):
        _challenge(direct_vm, c, direct_alice)
    direct_vm.sender = direct_bob
    direct_vm.value = ONE_GEN
    with pytest.raises(Exception):
        c.challenge("case_0", "")


def test_reclaim_uncontested_after_deadline(direct_vm, direct_deploy, direct_alice, direct_bob):
    c = direct_deploy("contracts/appealable_moderation.py")
    _post(direct_vm, c, direct_alice)
    with pytest.raises(Exception):
        c.reclaim_uncontested("case_0")
    _warp(direct_vm, AFTER_DEADLINE_ISO)
    direct_vm.sender = direct_bob  # anyone may trigger; refund goes to poster
    c.reclaim_uncontested("case_0")
    assert c.get_case("case_0")["status"] == "refunded"


def test_challenge_after_deadline_rejected(direct_vm, direct_deploy, direct_alice, direct_bob):
    c = direct_deploy("contracts/appealable_moderation.py")
    _post(direct_vm, c, direct_alice)
    _warp(direct_vm, AFTER_DEADLINE_ISO)
    with pytest.raises(Exception):
        _challenge(direct_vm, c, direct_bob)


def test_resolve_violation_challenger_provisional_winner(direct_vm, direct_deploy, direct_alice, direct_bob):
    c = direct_deploy("contracts/appealable_moderation.py")
    _provisional(direct_vm, c, direct_alice, direct_bob, "violation")
    case = c.get_case("case_0")
    assert case["status"] == "provisional" and case["verdict"] == "violation"
    assert case["provisional_winner"] == to_hex(direct_bob)
    assert case["appeal_deadline"] > 0


def test_resolve_compliant_poster_provisional_winner(direct_vm, direct_deploy, direct_alice, direct_bob):
    c = direct_deploy("contracts/appealable_moderation.py")
    _provisional(direct_vm, c, direct_alice, direct_bob, "compliant")
    case = c.get_case("case_0")
    assert case["status"] == "provisional"
    assert case["provisional_winner"] == to_hex(direct_alice)


def test_resolve_undecidable_refunds_both(direct_vm, direct_deploy, direct_alice, direct_bob):
    c = direct_deploy("contracts/appealable_moderation.py")
    _post(direct_vm, c, direct_alice)
    _challenge(direct_vm, c, direct_bob)
    _mock_verdict(direct_vm, "undecidable")
    c.resolve("case_0")
    case = c.get_case("case_0")
    assert case["status"] == "refunded" and case["provisional_winner"] == ""


def test_resolve_before_challenge_rejected(direct_vm, direct_deploy, direct_alice):
    c = direct_deploy("contracts/appealable_moderation.py")
    _post(direct_vm, c, direct_alice)
    with pytest.raises(Exception):
        c.resolve("case_0")


def test_finalize_after_appeal_window(direct_vm, direct_deploy, direct_alice, direct_bob):
    c = direct_deploy("contracts/appealable_moderation.py")
    _provisional(direct_vm, c, direct_alice, direct_bob, "violation")
    with pytest.raises(Exception):  # window still open
        c.finalize("case_0")
    _warp(direct_vm, AFTER_APPEAL_ISO)
    c.finalize("case_0")
    assert c.get_case("case_0")["status"] == "final"
    with pytest.raises(Exception):  # double finalize
        c.finalize("case_0")


def test_appeal_only_loser_with_double_bond(direct_vm, direct_deploy, direct_alice, direct_bob):
    c = direct_deploy("contracts/appealable_moderation.py")
    _provisional(direct_vm, c, direct_alice, direct_bob, "violation")
    direct_vm.sender = direct_bob  # provisional winner cannot appeal
    direct_vm.value = 2 * ONE_GEN
    with pytest.raises(Exception):
        c.appeal("case_0", "grounds")
    direct_vm.sender = direct_alice  # loser, but wrong appeal bond
    direct_vm.value = ONE_GEN
    with pytest.raises(Exception):
        c.appeal("case_0", "grounds")
    direct_vm.value = 2 * ONE_GEN
    c.appeal("case_0", "Disclosure was in the pinned comment.")
    case = c.get_case("case_0")
    assert case["status"] == "appealed"
    assert case["appellant"] == to_hex(direct_alice)
    with pytest.raises(Exception):  # no second appeal
        c.appeal("case_0", "again")


def test_appeal_after_window_rejected(direct_vm, direct_deploy, direct_alice, direct_bob):
    c = direct_deploy("contracts/appealable_moderation.py")
    _provisional(direct_vm, c, direct_alice, direct_bob, "violation")
    _warp(direct_vm, AFTER_APPEAL_ISO)
    direct_vm.sender = direct_alice
    direct_vm.value = 2 * ONE_GEN
    with pytest.raises(Exception):
        c.appeal("case_0", "too late")


def test_appeal_confirmed_finalizes(direct_vm, direct_deploy, direct_alice, direct_bob):
    c = direct_deploy("contracts/appealable_moderation.py")
    _provisional(direct_vm, c, direct_alice, direct_bob, "violation")
    direct_vm.sender = direct_alice
    direct_vm.value = 2 * ONE_GEN
    c.appeal("case_0", "grounds")
    _mock_verdict(direct_vm, "violation", stage="appeal")
    c.resolve_appeal("case_0")
    case = c.get_case("case_0")
    assert case["status"] == "final" and case["appeal_verdict"] == "violation"


def test_appeal_overturned_finalizes(direct_vm, direct_deploy, direct_alice, direct_bob):
    c = direct_deploy("contracts/appealable_moderation.py")
    _provisional(direct_vm, c, direct_alice, direct_bob, "violation")
    direct_vm.sender = direct_alice
    direct_vm.value = 2 * ONE_GEN
    c.appeal("case_0", "grounds")
    _mock_verdict(direct_vm, "compliant", stage="appeal")
    c.resolve_appeal("case_0")
    case = c.get_case("case_0")
    assert case["status"] == "final" and case["appeal_verdict"] == "compliant"


def test_appeal_undecidable_refunds_all(direct_vm, direct_deploy, direct_alice, direct_bob):
    c = direct_deploy("contracts/appealable_moderation.py")
    _provisional(direct_vm, c, direct_alice, direct_bob, "compliant")
    direct_vm.sender = direct_bob  # challenger lost, appeals
    direct_vm.value = 2 * ONE_GEN
    c.appeal("case_0", "grounds")
    _mock_verdict(direct_vm, "undecidable", stage="appeal")
    c.resolve_appeal("case_0")
    assert c.get_case("case_0")["status"] == "refunded"


def test_unknown_case_rejected(direct_vm, direct_deploy):
    c = direct_deploy("contracts/appealable_moderation.py")
    with pytest.raises(Exception):
        c.get_case("case_99")
