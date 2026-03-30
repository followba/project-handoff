# Examples

## Save before changing threads

User:

> Save a handoff for this repo before we switch threads.

Agent behavior:

1. Extract current goal, completed work, blockers, and next steps.
2. Build a JSON payload.
3. Run:

```bash
printf '%s' "$PAYLOAD_JSON" | python3 "$SKILL_DIR/scripts/project_handoff.py" save
```

4. Tell the user which files were updated.

## Checkpoint during deep debugging

User:

> The thread is getting long. Checkpoint everything important.

Agent behavior:

1. Include richer state than a normal handoff:
   - hypotheses
   - ruled-out paths
   - partial conclusions
2. Run:

```bash
printf '%s' "$PAYLOAD_JSON" | python3 "$SKILL_DIR/scripts/project_handoff.py" checkpoint
```

## Resume in a new session

User:

> Resume from the latest handoff.

Agent behavior:

1. Run:

```bash
python3 "$SKILL_DIR/scripts/project_handoff.py" resume
```

2. Explain:
   - what the task is
   - whether the saved state is `fresh`, `stale`, or `diverged`
   - what to do next

## Diagnose state issues

User:

> Handoff feels broken. Diagnose it.

Agent behavior:

1. Run:

```bash
python3 "$SKILL_DIR/scripts/project_handoff.py" doctor
```

2. Summarize warnings simply.
