# Devpost Submission Copy

## Project Name

Doorman: A Human Decision Gate for Strands Agents

## Tagline

Capability is not authority. Interrupt humans only when a real decision is
required.

## Track

Professional Agents

## Source Code

https://github.com/DannyBaanks/doorman-sdk

## What It Does

Doorman is a small SDK and policy layer for Strands agents. Before a selected
tool executes, Doorman checks whether the agent has explicit authority,
whether required evidence exists, whether the proposal is ambiguous, and
whether policy requires a human decision.

It returns one of five outcomes: `AUTO_EXECUTE`, `HUMAN_REQUIRED`, `DENIED`,
`NEEDS_EVIDENCE`, or `AMBIGUOUS`. Human-required actions use Strands' native
interrupt/resume flow. Every gated outcome produces a SHA-256-sealed receipt
recording what was proposed, what authority was present, what evidence was
used, whether execution occurred, and its result status.

## Who It Is For

Professionals and small teams automating repetitive, judgment-heavy workflows
such as invoice review, document processing, and external communications.

## Why It Matters

Human-in-the-loop systems commonly choose between interrupting people for
every step and granting agents broad implied permission. Doorman demonstrates
a narrower alternative: continue autonomous work while policy is satisfied,
and surface only the decision a person must actually make.

## Demo

The included invoice agent processes four fixtures end to end. It processes a
valid invoice autonomously, routes an arithmetic mismatch to human review,
denies a payment when `finance.payment` authority is absent, and refuses to
overclaim when a document lacks evidence.

A local 48-second demo video was produced (`video/build/doorman-demo.mp4`,
SHA-256 `E589FFB7EC35048B13E831055972AC944A32D7CC7E358ACB57B694FE063BFB6E`).
Its visuals are a terminal animation rendered from the real captured demo
output with Piper narration — not a live screen recording.

Public demo video: https://youtu.be/H8m3ZkMrdBI

## How We Built It

- Python dataclasses for capability, authority, evidence, decision, and receipt models
- YAML/dictionary policy configuration
- Strands `BeforeToolCallEvent` for policy enforcement and native interrupts
- Strands `AfterToolCallEvent` for truthful execution receipts
- Canonical JSON plus SHA-256 for result and receipt mutation detection
- Property-focused pytest suite, including a real Strands interrupt/resume invocation

## Challenges

The main design challenge was preserving a strict seam between the model's
proposal and execution. A model message saying "done" cannot become evidence,
and human approval cannot manufacture authority that policy did not grant.

## Accomplishments

- Existing tools cannot execute without required authority
- Native Strands human pause/resume is tested
- Successful, failed, denied, and human-rejected calls emit receipts
- The demo communicates all decision boundaries without OCR or a dashboard

## What We Learned

Strands' public hook and interrupt APIs are sufficient for policy enforcement
without monkeypatching the agent loop. Keeping evidence and authority separate
also makes failure states much easier to explain to humans.

## What's Next

Application-specific policy validation, durable receipt stores, asynchronous
approval channels, and an optional AgentCore deployment. These are future
directions, not claims of the current prototype.

## Submission Fields Still Requiring the Entrant

- Paste the AWS Builder ID (`dannybaanks`) into the Devpost form
- Final Devpost form review and submission

Public demo video URL: https://youtu.be/H8m3ZkMrdBI
