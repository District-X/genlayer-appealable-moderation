# Submission package — AppealableModeration (Intelligent Contracts, 0–500 PTS)

Title: AppealableModeration — bonded content moderation with one appeal round

Notes draft (fill deploy address after author-signed deploy):
AppealableModeration is a bonded content-moderation primitive for GenLayer: a poster locks GEN with a content URL, content hash and the community rules text; anyone else may challenge before the deadline with an equal bond (uncontested posts are refunded; there is no cancel, so a challenge cannot be dodged). Validators judge the content against the stored rules by LLM consensus with an enumerable violation/compliant/undecidable outcome under strict equality; undecidable refunds both bonds. A decisive verdict is provisional — the losing side alone may appeal once with a 2x bond for a fresh judgement that confirms, overturns, or refunds all bonds. Includes finalize-after-window and pull-payment fallback. 17 direct tests pass, genvm-lint clean. Distinct from my MilestoneEscrow, BountyEscrow and PredictionPot primitives.

Evidence (after deploy): GitHub repo URL + Explorer contract URL.
Status: LOCAL BUILD ONLY 15 Dec 2026 — not published, not deployed, not submitted. Awaiting user approval; deploy must be signed by user's Rabby 0xE652dB539508F19AE0D2A62aFE66476bA1394cD0 via CLI --wallet browser.
