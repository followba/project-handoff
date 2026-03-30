# Project Handoff Schema

The `project-handoff` CLI reads JSON from stdin for `save` and `checkpoint`.

## Payload Shape

```json
{
  "current_goal": "Fix profile refresh after login",
  "summary": "Session handling is fixed; cache invalidation still needs work.",
  "status": "in_progress",
  "confidence": "medium",
  "completed": ["Updated session fetch flow"],
  "in_progress": ["Tracing stale query key mismatch"],
  "blockers": ["Need to confirm cache invalidation path"],
  "verified": ["Login works locally"],
  "not_verified": ["Account switching regression not tested"],
  "next_steps": [
    "Compare query keys between login and profile refresh",
    "Run a switch-account smoke test"
  ],
  "important_context": [
    "User asked for a bug fix only, no opportunistic refactor",
    "Do not change the approved UI"
  ],
  "key_files": [
    {"path": "web/profile.tsx", "note": "Profile refresh logic"},
    {"path": "api/session.ts", "note": "Session fetch path"}
  ],
  "commands": ["npm run dev", "npm test -- profile"],
  "memory_updates": {
    "facts": ["Profile data is fetched after login via session bootstrap"],
    "constraints": ["Keep diffs minimal on this branch"],
    "preferences": ["Prefer explicit state transitions over clever abstractions"],
    "commands": ["npm test -- profile"]
  },
  "decisions": [
    {
      "decision": "Keep the fix inside the existing session flow",
      "reason": "Smallest safe diff for this branch",
      "status": "active"
    }
  ]
}
```

## Field Semantics

- `current_goal`
  One sentence describing the current objective.
- `summary`
  Short narrative status line.
- `status`
  Recommended values: `in_progress`, `blocked`, `ready_for_review`, `done`.
- `confidence`
  Recommended values: `low`, `medium`, `high`.
- `completed`, `in_progress`, `blockers`, `verified`, `not_verified`,
  `next_steps`, `important_context`, `commands`
  Lists of short strings.
- `key_files`
  Either strings or objects with `path` and optional `note`.
- `memory_updates`
  Durable information that may be merged into `project-memory.md`.
- `decisions`
  Important choices with a short reason. Use only for decisions worth carrying
  across future sessions.

## What Gets Written

The script writes to the target repository:

```text
.ai/
  handoff.md
  checkpoint.md
  project-memory.md
  decisions.md
  state.json
  handoffs/
  checkpoints/
```

## Guidance

- Keep every item short and precise.
- Prefer verified facts over guesses.
- Put temporary debugging details in `checkpoint`, not durable memory.
- Never include secrets, tokens, cookies, or private credentials.
