# Documentation Guidelines

This file defines how technical documentation should be created in this repository.

## Purpose

- Keep documentation consistent without forcing every change into a large design package.
- Scale documentation depth to the size and risk of the work.
- Make sure important sections are never missed.
- Ensure architecture documentation is stored in a predictable location.

## Core Principles

- Write the smallest document that fully explains the change.
- Prefer one accurate, maintainable document over multiple shallow documents.
- Documentation must explain `why`, `what`, and `how`.
- Separate current implementation facts from assumptions or future intent.
- Be concise by default. Add detail only where it changes understanding, operation, or risk.

## Required Rock Sections

These sections must not be skipped for technical documentation, even in shorter docs:

- `Context / Problem`
  - What problem, risk, or gap is being addressed.
- `Scope`
  - What is included and what is explicitly excluded.
- `Decision / Implementation Summary`
  - What was built, changed, or decided.
- `Architecture / Flow`
  - How the system, feature, or rule works.
- `Verification`
  - What was validated and how.
- `Limitations / Risks`
  - Current gaps, assumptions, known issues, false positives/negatives, or follow-up work.

## Documentation Levels

Use one of the following levels based on change size and impact.

### Level 1: Change Note

Use for:

- small or local code changes
- low-risk fixes
- focused implementation notes

Required sections:

- Title
- Context / Problem
- Scope
- Implementation Summary
- Verification
- Limitations / Risks

### Level 2: Architecture Note

Use for:

- framework changes
- platform or infra changes
- cross-cutting engineering work
- static analyzers, build plugins, shared libraries, enforcement rules

This is the default level for repository-wide engineering changes unless the user asks for a larger design package.

Required sections:

- Title
- Status
- Context / Problem
- Goals
- Non-goals
- Architecture Overview
- Key Components
- Flow / Behavior Model
- Extensibility / How to change it
- Verification
- Limitations / Risks

Optional sections:

- Alternatives considered
- Rollout notes
- Diagram
- Open questions

### Level 3: Full Design + Implementation Package

Use for:

- major new systems
- user-facing platforms
- high-risk migrations
- distributed systems with rollout or rollback complexity

Required sections:

- Problem Clarification / Requirements
- Background / Context
- Goals and Success Criteria
- Out of Scope / Non-goals
- Strategy and Architecture
- High-Level Design
- Low-Level Design, where useful
- Alternatives Considered and Tradeoffs
- Assumptions
- Implementation Summary
- Setup / Configuration / Usage
- Limitations / Known Issues
- Deployment / Rollout / Rollback
- Testing / Validation

Do not use this level by default for normal engineering changes.

## How To Choose The Level

- Use `Level 1` for narrow local changes.
- Use `Level 2` for shared architecture, analyzer, plugin, framework, integration, or flow documentation.
- Use `Level 3` only when the change introduces a meaningful lifecycle beyond the code itself.

If uncertain, choose `Level 2`.

## Inference and Clarification Rules

When information is missing, use the following rules.

Infer from code when possible for:

- purpose and current behavior
- major components and responsibilities
- control flow and data flow
- dependencies and integration points
- test coverage and verification paths
- known limitations visible from the implementation

Do not silently infer for:

- business commitments
- rollout promises
- SLAs, QPS guarantees, latency guarantees
- support or ownership agreements
- backward compatibility guarantees
- future roadmap statements

If information in the second list is required and not present, ask the user.

If an inference is reasonable but not certain, mark it explicitly as an `Assumption`.

## Output Locations

- Architecture documents must be stored in `docs/architecture`.
- Use file names of the form `<name>-architecture.md` for architecture notes unless the user asks for a different name.

Examples:

- `docs/architecture/ext-api-client-guard-architecture.md`

## Architecture Document Format

For `Level 2` architecture notes, use this structure unless the user specifies otherwise:

- `# <Name> Architecture`
- `Status`
- `Context / Problem`
- `Goals`
- `Non-goals`
- `Architecture Overview`
- `Key Components`
- `Flow / Behavior`
- `Extensibility`
- `Verification`
- `Limitations / Risks`

If a diagram materially improves understanding, include a Mermaid block directly in the markdown.

For architecture notes about existing systems, prefer the style and structure in `docs/architecture/ARCHITECTURE.md`.

## Writing Guidance

- Optimize for clarity and fast comprehension.
- Prefer concrete component names over vague abstractions.
- Use short bullets or short paragraphs.
- Avoid duplicating code verbatim unless a small snippet is necessary.
- Document how the system behaves today before documenting future improvements.
- If the implementation differs from the original intention, say so directly.

## Agent Expectations

When an agent is asked to create technical documentation:

- follow this file first
- choose the smallest correct documentation level
- infer from code where allowed
- ask the user only when critical information cannot be responsibly inferred
- store architecture outputs in `docs/architecture`
