# Recovery Rules

`resume` should classify saved state conservatively.

## Freshness Levels

### `fresh`

Use when:

- current branch matches the saved branch
- current commit matches the saved commit, or there have been no new commits
  since the save point

### `stale`

Use when:

- the branch matches
- but there are newer commits or uncommitted changes since the saved state

This means the handoff is still useful, but should not be treated as perfectly
up to date.

### `diverged`

Use when:

- the current branch differs from the saved branch
- or the repository appears to have moved in a materially different direction

This means the saved handoff may still contain useful context, but it is no
longer a safe, authoritative description of the current worktree.

## Resume Behavior

When freshness is not `fresh`:

- say so explicitly
- avoid speaking as if the saved state is certainly current
- keep using the handoff as context, but re-validate before making strong claims

## Safety Rule

When in doubt, degrade the freshness level rather than overstating certainty.
