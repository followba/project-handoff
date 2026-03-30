---
name: project-handoff
description: Structured save and restore of coding-work context for Codex and Claude Code. Use when switching threads, pausing work, handing off to another agent, resuming a repository after restart, preserving decisions/blockers/next steps in repo-local `.ai/` files, or checking whether saved handoff state is still fresh enough to trust.
---

# Project Handoff

Use this skill through the agent, not by asking the user to run scripts manually.
Your job is to prepare a compact structured payload, call the bundled CLI, and
explain the result clearly.

## Quick Start

### 1. Locate the installed skill directory

Resolve the skill root before running the bundled script:

```bash
if [ -d "$HOME/.codex/skills/project-handoff" ]; then
  SKILL_DIR="$HOME/.codex/skills/project-handoff"
elif [ -d "$HOME/.claude/skills/project-handoff" ]; then
  SKILL_DIR="$HOME/.claude/skills/project-handoff"
else
  echo "project-handoff skill directory not found" >&2
  exit 1
fi
```

### 2. Treat the current repository as the target repo

Assume the current working directory is the repository whose state should be
saved or restored unless the user explicitly says otherwise.

### 3. Choose one mode

- `save`
- `checkpoint`
- `resume`
- `doctor`

## Modes

### `save`

Use when the user is pausing work, changing threads, or wants progress recorded.

1. Read [references/schema.md](references/schema.md).
2. Build a compact JSON payload from the current work.
3. Include only high-signal items.
4. Write the payload to stdin and run:

```bash
printf '%s' "$PAYLOAD_JSON" | python3 "$SKILL_DIR/scripts/project_handoff.py" save
```

5. If the command reports that git is missing or the repo has no commit yet,
   explain that handoff saving requires a git repository with at least one
   commit.
6. Report which files were updated and summarize the latest state in plain
   English.

### `checkpoint`

Use when the thread is getting long or the debugging trail is worth preserving
in more detail than a normal handoff.

1. Read [references/schema.md](references/schema.md).
2. Include fuller state, especially blockers, hypotheses, and what was already
   ruled out.
3. Run:

```bash
printf '%s' "$PAYLOAD_JSON" | python3 "$SKILL_DIR/scripts/project_handoff.py" checkpoint
```

4. If the command reports that git is missing or the repo has no commit yet,
   explain that checkpoint saving requires a git repository with at least one
   commit.

### `resume`

Use when the user wants to continue prior work from saved state.

1. Run:

```bash
python3 "$SKILL_DIR/scripts/project_handoff.py" resume
```

2. Read the output.
3. Re-ground the user on:
   - current goal
   - freshness (`fresh`, `stale`, or `diverged`)
   - blockers
   - next steps
4. If freshness is not `fresh`, say so explicitly before proceeding.

### `doctor`

Use when installation or saved state appears broken or confusing.

```bash
python3 "$SKILL_DIR/scripts/project_handoff.py" doctor
```

Explain any warnings simply and tell the user what still works.

## Payload Rules

When building a payload for `save` or `checkpoint`, use the schema in
[references/schema.md](references/schema.md).

Prefer these fields:

- `current_goal`
- `summary`
- `status`
- `completed`
- `in_progress`
- `blockers`
- `verified`
- `not_verified`
- `next_steps`
- `important_context`
- `key_files`
- `commands`
- `memory_updates`
- `decisions`

## What Belongs in Memory

Good candidates:

- explicit user constraints
- stable repo conventions
- durable architectural facts
- repeatable commands worth reusing
- important decisions and why they were made

Bad candidates:

- full transcripts
- raw logs
- speculative ideas presented as facts
- low-value command output
- secrets, tokens, cookies, or private keys

If something is likely temporary, keep it in `handoff` or `checkpoint`, not in
`project-memory`.

## References

- [references/schema.md](references/schema.md) — payload schema and file roles
- [references/examples.md](references/examples.md) — concrete usage examples
- [references/recovery-rules.md](references/recovery-rules.md) — how freshness
  should be interpreted during `resume`
