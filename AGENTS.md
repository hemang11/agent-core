# agent-core Instructions

This repository contains agent-core's own agent guidance, skills, documentation, and automation support files.

## Repository Role

Other repositories or local environments may choose to consume material from agent-core, but that integration behavior is external to this repository and should not be encoded here as a required precedence model.

## Default Behavior

When working in a repository:
- apply shared guidance from this repository first
- apply repository-local `AGENTS.md` if present
- If there is a conflict:
  - Prefer repository-local `AGENTS.md` for repository-specific behavior, including Jira workflow, tools, collaboration rules, memory, and operational constraints.
  - Continue using `agent-core` for shared standards, reusable skills, templates, and general coding practices unless explicitly overridden here.


## Routing

Use the following locations based on task type:

- `agents/` for reusable agent definitions and agent-family-specific instruction sets
- `standards/` for shared coding guidelines and language-specific engineering standards
- `skills/` for reusable task workflows
- `templates/` for reusable output templates
- `docs/DOCUMENTATION.md` for documentation guidance and documentation-generation rules
- `configs/` for routing and configuration support files
- `scripts/` for static helper scripts
- `resources/` for static reference material


## Documentation Rules

For documentation tasks, follow `docs/DOCUMENTATION.md` unless the local repository explicitly overrides documentation behavior.

## Skills

When a task matches an available skill, prefer the relevant skill from `skills/` instead of inventing a new workflow.

## Language Standards

Apply relevant files from `standards/` when working in a matching language or domain.

Examples:
- Java work should follow `standards/java.md` unless the local repository overrides it


## Working Rules

- Keep top-level documents short and route deeper detail into dedicated files.
- Prefer predictable paths such as `docs/`, `skills/`, `scripts/`, and `configs/`.
- Treat this repository as a maintained source of truth, not a dumping ground.
- When content may be published later, keep private/internal material clearly separated.

## Expected Growth

As the repository evolves, organize content into purpose-based directories so skills, docs, scripts, and configs remain independently maintainable.
