# Submission package — AppealableModeration (Intelligent Contracts, 0–500 PTS)

Title: AppealableModeration — bonded content moderation with one appeal round

Notes (final):
AppealableModeration is a bonded content-moderation primitive for GenLayer: a poster locks GEN with a content URL, content hash and the community rules text; anyone else may challenge before the deadline with an equal bond (uncontested posts are refunded; there is no cancel, so a challenge cannot be dodged). Validators judge the content against the stored rules by LLM consensus with an enumerable violation/compliant/undecidable outcome under strict equality; undecidable refunds both bonds. A decisive verdict is provisional — the losing side alone may appeal once with a 2x bond for a fresh judgement that confirms, overturns, or refunds all bonds. Includes finalize-after-window and pull-payment fallback. 17 direct tests pass, genvm-lint clean. Distinct from my MilestoneEscrow, BountyEscrow and PredictionPot primitives.

Evidence:
1. GitHub Repository — https://github.com/District-X/genlayer-appealable-moderation
2. GenLayer Explorer Contract — https://explorer-studio.genlayer.com/address/0xC4E4d21392A0f365b1a0E91826f5e5C88FEB3395
Status: PUBLISHED + DEPLOYED 15 Dec 2026 from author's Rabby 0xE652dB539508F19AE0D2A62aFE66476bA1394cD0 via CLI --wallet browser. Tx 0x541434e7ed133f8b27d6552f40d7adc9b45a32dccfd5e009cc29f21bc044c5ca, ACCEPTED (3 AGREE / 2 IDLE). Deployed code verified byte-identical to repo file (14,862 bytes). Portal submission pending.
