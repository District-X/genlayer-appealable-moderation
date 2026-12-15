# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }

# AppealableModeration — bonded content moderation with one appeal round
# for GenLayer.
#
# Problem: a community that wants its posted content judged against its
# own written rules normally needs a trusted moderator. A single
# automated verdict is also not enough: moderation calls are exactly the
# kind of judgement that deserves a second look before money moves.
#
# This contract is that primitive:
#   1. A poster locks a bond in GEN together with a content URL, a
#      content hash (so the judged artefact is identifiable), the
#      community rules text, a challenge deadline and an appeal window.
#      There is deliberately no cancel: a poster cannot dodge a
#      challenge by withdrawing early.
#   2. Before the deadline anyone except the poster may challenge by
#      locking exactly the same bond and stating a reason. If nobody
#      challenges by the deadline, the poster's bond is refunded.
#   3. Anyone may then trigger resolution: the contract fetches the
#      content, an LLM judges it against the stored rules and the
#      challenge reason, and validators reach consensus through the
#      equivalence principle. The consensus payload is a single
#      enumerable verdict ("violation" / "compliant" / "undecidable")
#      so strict equality can hold across validators. "undecidable"
#      (content missing, unreachable or genuinely ambiguous) refunds
#      both bonds and closes the case, so funds are never hostage to
#      unjudgeable content.
#   4. A decisive verdict is only provisional. During the appeal
#      window the losing side — and only the losing side — may appeal
#      once by locking an appeal bond of exactly 2x the original bond
#      and stating grounds. A second, fresh LLM judgement then decides:
#      confirming the verdict pays the whole pot (both bonds plus the
#      appeal bond) to the provisional winner; overturning it pays the
#      whole pot to the appellant; "undecidable" on appeal refunds
#      every bond to whoever locked it. If the window lapses with no
#      appeal, anyone may finalize and the provisional winner receives
#      both bonds.
#   5. A pull-payment fallback (claimable balances) applies if a push
#      transfer ever fails.
#
# How this differs from the sibling primitives: MilestoneEscrow is a
# payer/worker schedule, BountyEscrow is an open single-winner race,
# PredictionPot settles a symmetric yes/no question in one verdict.
# AppealableModeration judges content against stored community rules
# and adds a bonded, loser-only appeal round before payout is final.
#
# Value is GEN (wei, 1 GEN = 10^18 wei). Amounts use u256 throughout.
# Network target: GenLayer Studio (61999) / Studio Next (61997).
# Author: Malaka (District-X) — Builder contribution, Dec 2026.

import json
from datetime import datetime

from dataclasses import dataclass
from genlayer import *


@allow_storage
@dataclass
class Case:
    id: str
    poster: Address
    challenger: str  # hex address, "" until challenged
    content_url: str
    content_hash: str
    rules: str
    challenge_reason: str
    bond: u256
    challenge_deadline: u256
    appeal_window: u256  # seconds
    status: str  # open | challenged | provisional | appealed | final | refunded
    verdict: str  # "" | "violation" | "compliant" | "undecidable"
    appeal_verdict: str  # "" | "violation" | "compliant" | "undecidable"
    provisional_winner: str  # hex address, "" until a decisive verdict
    appeal_deadline: u256
    appellant: str  # hex address, "" until appealed
    appeal_reason: str


class AppealableModeration(gl.Contract):
    cases: TreeMap[str, Case]
    claimable: TreeMap[str, u256]
    case_count: u256

    def __init__(self):
        self.case_count = 0

    # -- internal helpers -------------------------------------------------

    def _now(self) -> int:
        raw = gl.message_raw["datetime"]
        if isinstance(raw, (int, float)):
            return int(raw)
        return int(datetime.fromisoformat(str(raw).replace("Z", "+00:00")).timestamp())

    def _get_case(self, case_id: str) -> Case:
        if case_id not in self.cases:
            raise gl.vm.UserError("Case not found")
        return self.cases[case_id]

    def _pay(self, recipient: Address, amount: u256) -> None:
        if amount <= 0:
            return
        try:
            gl.get_contract_at(recipient).emit_transfer(value=u256(int(amount)))
        except Exception:
            key = recipient.as_hex
            self.claimable[key] = self.claimable.get(key, 0) + amount

    def _judge(self, case: Case, appeal: bool) -> str:
        content_url = case.content_url
        content_hash = case.content_hash
        rules = case.rules
        reason = case.appeal_reason if appeal else case.challenge_reason
        stage = "appeal" if appeal else "initial"

        def judge() -> str:
            web_data = gl.nondet.web.render(content_url, mode="text")
            task = f"""
Judge a content moderation case ({stage} round) against the community rules.

Community rules:
{rules}

Content URL: {content_url}
Content hash claimed by the poster: {content_hash}

Content page:
{web_data}

Reason given by the party requesting this judgement:
{reason}

Respond in JSON:
{{
    "verdict": str // exactly one of: "violation" (the content clearly breaks the rules above), "compliant" (the content clearly does not break the rules above), "undecidable" (the content is missing, unreachable, or the rules do not clearly decide this case)
}}

It is mandatory that you respond only using the JSON format above,
nothing else. Don't include any other words or characters,
your output must be only JSON without any formatting prefix or suffix.
This result should be perfectly parsable by a JSON parser without errors.
        """
            result = gl.nondet.exec_prompt(task, response_format="json")
            return json.dumps(result, sort_keys=True)

        verdict = json.loads(gl.eq_principle.strict_eq(judge))
        outcome = str(verdict.get("verdict", ""))
        if outcome not in ("violation", "compliant", "undecidable"):
            outcome = "undecidable"
        return outcome

    # -- case lifecycle -----------------------------------------------------

    @gl.public.write.payable
    def post_content(
        self,
        content_url: str,
        content_hash: str,
        rules: str,
        bond: u256,
        challenge_deadline: u256,
        appeal_window: u256,
    ) -> str:
        if gl.message.value != bond:
            raise gl.vm.UserError("Sent value must equal the bond")
        if bond <= 0:
            raise gl.vm.UserError("Bond must be positive")
        if content_url == "" or content_hash == "" or rules == "":
            raise gl.vm.UserError("Content URL, content hash and rules are required")
        if appeal_window <= 0 or appeal_window > 2592000:
            raise gl.vm.UserError("Appeal window must be between 1 second and 30 days")
        if challenge_deadline <= self._now():
            raise gl.vm.UserError("Challenge deadline must be in the future")

        case_id = f"case_{self.case_count}"
        self.case_count += 1
        self.cases[case_id] = Case(
            id=case_id,
            poster=gl.message.sender_address,
            challenger="",
            content_url=content_url,
            content_hash=content_hash,
            rules=rules,
            challenge_reason="",
            bond=bond,
            challenge_deadline=challenge_deadline,
            appeal_window=appeal_window,
            status="open",
            verdict="",
            appeal_verdict="",
            provisional_winner="",
            appeal_deadline=u256(0),
            appellant="",
            appeal_reason="",
        )
        return case_id

    @gl.public.write.payable
    def challenge(self, case_id: str, reason: str) -> None:
        # Anyone except the poster locks exactly the same bond.
        case = self._get_case(case_id)
        if case.status != "open":
            raise gl.vm.UserError("Case is no longer open to challenge")
        if gl.message.sender_address == case.poster:
            raise gl.vm.UserError("Poster cannot challenge their own content")
        if self._now() > int(case.challenge_deadline):
            raise gl.vm.UserError("Challenge deadline has passed")
        if reason == "":
            raise gl.vm.UserError("Challenge reason is required")
        if gl.message.value != case.bond:
            raise gl.vm.UserError("Sent value must equal the bond exactly")

        case.challenger = gl.message.sender_address.as_hex
        case.challenge_reason = reason
        case.status = "challenged"

    @gl.public.write
    def reclaim_uncontested(self, case_id: str) -> None:
        # After the challenge deadline with no challenger, anyone may
        # trigger the poster's refund (funds can only go to poster).
        case = self._get_case(case_id)
        if case.status != "open":
            raise gl.vm.UserError("Case is not awaiting a challenger")
        if self._now() <= int(case.challenge_deadline):
            raise gl.vm.UserError("Challenge deadline has not passed yet")
        case.status = "refunded"
        self._pay(case.poster, case.bond)

    @gl.public.write
    def resolve(self, case_id: str) -> None:
        # Anyone may trigger the initial judgement once challenged. A
        # decisive verdict is provisional until the appeal window ends.
        case = self._get_case(case_id)
        if case.status != "challenged":
            raise gl.vm.UserError("Case is not awaiting resolution")

        verdict = self._judge(case, appeal=False)
        case.verdict = verdict
        challenger = Address(case.challenger)
        if verdict == "undecidable":
            case.status = "refunded"
            self._pay(case.poster, case.bond)
            self._pay(challenger, case.bond)
            return

        case.status = "provisional"
        case.provisional_winner = (
            case.challenger if verdict == "violation" else case.poster.as_hex
        )
        case.appeal_deadline = u256(self._now() + int(case.appeal_window))

    @gl.public.write.payable
    def appeal(self, case_id: str, reason: str) -> None:
        # Only the provisional loser, only inside the window, exactly
        # 2x the original bond, exactly once (status moves on).
        case = self._get_case(case_id)
        if case.status != "provisional":
            raise gl.vm.UserError("Case has no provisional verdict to appeal")
        sender = gl.message.sender_address
        if sender.as_hex == case.provisional_winner:
            raise gl.vm.UserError("The provisional winner cannot appeal")
        if sender != case.poster and sender.as_hex != case.challenger:
            raise gl.vm.UserError("Only the losing party can appeal")
        if self._now() > int(case.appeal_deadline):
            raise gl.vm.UserError("Appeal window has closed")
        if reason == "":
            raise gl.vm.UserError("Appeal reason is required")
        if gl.message.value != u256(int(case.bond) * 2):
            raise gl.vm.UserError("Sent value must equal exactly 2x the bond")

        case.appellant = sender.as_hex
        case.appeal_reason = reason
        case.status = "appealed"

    @gl.public.write
    def resolve_appeal(self, case_id: str) -> None:
        # Fresh second judgement. Confirm: provisional winner takes the
        # whole pot (both bonds + appeal bond). Overturn: appellant
        # takes the whole pot. Undecidable: every bond is refunded.
        case = self._get_case(case_id)
        if case.status != "appealed":
            raise gl.vm.UserError("Case is not awaiting an appeal verdict")

        verdict = self._judge(case, appeal=True)
        case.appeal_verdict = verdict
        poster = case.poster
        challenger = Address(case.challenger)
        appellant = Address(case.appellant)
        if verdict == "undecidable":
            case.status = "refunded"
            self._pay(poster, case.bond)
            self._pay(challenger, case.bond)
            self._pay(appellant, u256(int(case.bond) * 2))
            return

        appeal_winner = case.challenger if verdict == "violation" else poster.as_hex
        pot = u256(int(case.bond) * 4)
        case.status = "final"
        if appeal_winner == case.provisional_winner:
            self._pay(Address(case.provisional_winner), pot)
        else:
            self._pay(appellant, pot)

    @gl.public.write
    def finalize(self, case_id: str) -> None:
        # No appeal inside the window: provisional winner takes both
        # bonds. Anyone may trigger; funds can only go to the winner.
        case = self._get_case(case_id)
        if case.status != "provisional":
            raise gl.vm.UserError("Case has no provisional verdict to finalize")
        if self._now() <= int(case.appeal_deadline):
            raise gl.vm.UserError("Appeal window has not closed yet")
        case.status = "final"
        self._pay(Address(case.provisional_winner), u256(int(case.bond) * 2))

    @gl.public.write
    def claim(self) -> None:
        sender = gl.message.sender_address
        key = sender.as_hex
        amount = self.claimable.get(key, 0)
        if amount <= 0:
            raise gl.vm.UserError("Nothing to claim")
        self.claimable[key] = 0
        gl.get_contract_at(sender).emit_transfer(value=u256(int(amount)))

    # -- views --------------------------------------------------------------

    @gl.public.view
    def get_case(self, case_id: str) -> dict:
        case = self._get_case(case_id)
        return {
            "id": case.id,
            "poster": case.poster.as_hex,
            "challenger": case.challenger,
            "content_url": case.content_url,
            "content_hash": case.content_hash,
            "rules": case.rules,
            "challenge_reason": case.challenge_reason,
            "bond": int(case.bond),
            "challenge_deadline": int(case.challenge_deadline),
            "appeal_window": int(case.appeal_window),
            "status": case.status,
            "verdict": case.verdict,
            "appeal_verdict": case.appeal_verdict,
            "provisional_winner": case.provisional_winner,
            "appeal_deadline": int(case.appeal_deadline),
            "appellant": case.appellant,
            "appeal_reason": case.appeal_reason,
        }

    @gl.public.view
    def get_claimable(self, account: str) -> int:
        return int(self.claimable.get(Address(account).as_hex, 0))

    @gl.public.view
    def get_case_count(self) -> int:
        return int(self.case_count)

    @gl.public.view
    def get_contract_balance(self) -> int:
        return int(self.balance)
