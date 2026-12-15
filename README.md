# AppealableModeration — bonded content moderation with one appeal round for GenLayer

A poster locks a GEN bond together with a content URL, a content hash and
the community rules text. Anyone except the poster may challenge before
the deadline by locking exactly the same bond; if nobody challenges, the
poster is refunded. A challenged case is judged by GenLayer validators
through LLM consensus against the stored rules (enumerable
violation/compliant/undecidable outcome under strict equality).
"Undecidable" refunds both bonds. A decisive verdict is only provisional:
during the appeal window the losing side — and only the losing side — may
appeal once with an appeal bond of exactly 2x the original bond, and a
second fresh judgement confirms (provisional winner takes both bonds plus
the appeal bond), overturns (appellant takes the whole pot), or refunds
every bond if undecidable. No appeal means anyone can finalize after the
window. There is deliberately no cancel, so a poster cannot dodge a
challenge. Pull-payment `claim()` fallback included.

Distinct from MilestoneEscrow (payer/worker schedule), BountyEscrow (open
single-winner race) and PredictionPot (symmetric yes/no question, single
verdict): this primitive judges content against stored community rules
and adds a bonded, loser-only appeal round before payout is final.

Lifecycle: `post_content` → `challenge` → `resolve` → (`appeal` →
`resolve_appeal` | `finalize`); safety valves `reclaim_uncontested`,
`claim`.

Tests: `PYTHONPATH=. pytest tests/direct/ -v` — 17 direct-mode tests.
Lint: `genvm-lint check contracts/appealable_moderation.py` — passed,
12 methods (4 view, 8 write).

Author: Malaka (District-X), Dec 2026. Network: GenLayer Studio (61999).
Deployment (Studio 61999): contract 0xC4E4d21392A0f365b1a0E91826f5e5C88FEB3395, tx 0x541434e7ed133f8b27d6552f40d7adc9b45a32dccfd5e009cc29f21bc044c5ca, ACCEPTED 15 Dec 2026, deployed by author wallet via CLI --wallet browser; deployed code verified byte-identical to this repo.
