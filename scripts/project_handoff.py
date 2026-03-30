#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from datetime import datetime, timezone
from typing import Any

SCHEMA_VERSION = 1
AI_DIRNAME = ".ai"


def iso_now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def run_command(args: list[str], cwd: Path) -> tuple[int, str]:
    try:
        completed = subprocess.run(
            args,
            cwd=str(cwd),
            check=False,
            capture_output=True,
            text=True,
        )
    except FileNotFoundError:
        return 127, ""
    output = completed.stdout.strip() or completed.stderr.strip()
    return completed.returncode, output


def find_repo_root(start: Path) -> Path:
    code, output = run_command(["git", "rev-parse", "--show-toplevel"], start)
    if code == 0 and output:
        return Path(output).resolve()
    return start.resolve()


def read_payload(input_path: str | None) -> dict[str, Any]:
    if input_path:
        text = Path(input_path).read_text(encoding="utf-8").strip()
        return json.loads(text) if text else {}
    if not sys.stdin.isatty():
        text = sys.stdin.read().strip()
        return json.loads(text) if text else {}
    return {}


def ensure_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        value = [value]
    if not isinstance(value, list):
        raise ValueError(f"Expected list or string, got {type(value).__name__}")
    result: list[str] = []
    for item in value:
        text = str(item).strip()
        if text:
            result.append(text)
    return result


def ensure_key_files(value: Any) -> list[dict[str, str]]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError("key_files must be a list")
    files: list[dict[str, str]] = []
    for item in value:
        if isinstance(item, str):
            path = item.strip()
            if path:
                files.append({"path": path, "note": ""})
            continue
        if isinstance(item, dict):
            path = str(item.get("path", "")).strip()
            note = str(item.get("note", "")).strip()
            if path:
                files.append({"path": path, "note": note})
            continue
        raise ValueError("key_files entries must be strings or objects")
    return files


def normalize_decisions(value: Any) -> list[dict[str, str]]:
    if value is None:
        return []
    if not isinstance(value, list):
        raise ValueError("decisions must be a list")
    decisions: list[dict[str, str]] = []
    for item in value:
        if not isinstance(item, dict):
            raise ValueError("decisions entries must be objects")
        decision = str(item.get("decision", "")).strip()
        if not decision:
            continue
        decisions.append(
            {
                "decision": decision,
                "reason": str(item.get("reason", "")).strip(),
                "status": str(item.get("status", "active")).strip() or "active",
            }
        )
    return decisions


def normalize_memory_updates(value: Any) -> dict[str, list[str]]:
    if value is None:
        return {"facts": [], "constraints": [], "preferences": [], "commands": []}
    if not isinstance(value, dict):
        raise ValueError("memory_updates must be an object")
    return {
        "facts": ensure_list(value.get("facts")),
        "constraints": ensure_list(value.get("constraints")),
        "preferences": ensure_list(value.get("preferences")),
        "commands": ensure_list(value.get("commands")),
    }


def normalize_payload(raw: dict[str, Any]) -> dict[str, Any]:
    return {
        "current_goal": str(raw.get("current_goal", "")).strip(),
        "summary": str(raw.get("summary", "")).strip(),
        "status": str(raw.get("status", "in_progress")).strip() or "in_progress",
        "confidence": str(raw.get("confidence", "medium")).strip() or "medium",
        "completed": ensure_list(raw.get("completed")),
        "in_progress": ensure_list(raw.get("in_progress")),
        "blockers": ensure_list(raw.get("blockers")),
        "verified": ensure_list(raw.get("verified")),
        "not_verified": ensure_list(raw.get("not_verified")),
        "next_steps": ensure_list(raw.get("next_steps")),
        "important_context": ensure_list(raw.get("important_context")),
        "commands": ensure_list(raw.get("commands")),
        "key_files": ensure_key_files(raw.get("key_files")),
        "memory_updates": normalize_memory_updates(raw.get("memory_updates")),
        "decisions": normalize_decisions(raw.get("decisions")),
    }


def git_snapshot(repo_root: Path) -> dict[str, Any]:
    branch_code, branch = run_command(["git", "rev-parse", "--abbrev-ref", "HEAD"], repo_root)
    commit_code, commit = run_command(["git", "rev-parse", "HEAD"], repo_root)
    short_code, short_commit = run_command(["git", "rev-parse", "--short", "HEAD"], repo_root)
    status_code, porcelain = run_command(["git", "status", "--porcelain"], repo_root)
    changed_files: list[str] = []
    dirty = False
    if status_code == 0 and porcelain:
        dirty = True
        for line in porcelain.splitlines():
            if len(line) >= 4:
                candidate = line[3:].strip()
                if " -> " in candidate:
                    candidate = candidate.split(" -> ", 1)[1].strip()
                if candidate == AI_DIRNAME or candidate.startswith(f"{AI_DIRNAME}/"):
                    continue
                changed_files.append(candidate)
        dirty = bool(changed_files)
    return {
        "branch": branch if branch_code == 0 else "unknown",
        "commit": commit if commit_code == 0 else "",
        "short_commit": short_commit if short_code == 0 else "",
        "dirty": dirty,
        "changed_files": changed_files,
    }


def ensure_git_ready(repo_root: Path) -> None:
    worktree_code, worktree = run_command(["git", "rev-parse", "--is-inside-work-tree"], repo_root)
    if worktree_code != 0 or worktree != "true":
        raise ValueError(
            "Cannot save handoff state outside a git repository. Initialize git first."
        )
    git = git_snapshot(repo_root)
    if not git["commit"]:
        raise ValueError(
            "Cannot save handoff state before the first commit. Create an initial commit first."
        )


def ensure_ai_layout(repo_root: Path) -> Path:
    ai_dir = repo_root / AI_DIRNAME
    (ai_dir / "handoffs").mkdir(parents=True, exist_ok=True)
    (ai_dir / "checkpoints").mkdir(parents=True, exist_ok=True)
    return ai_dir


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    return json.loads(path.read_text(encoding="utf-8"))


def atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        "w",
        encoding="utf-8",
        delete=False,
        dir=str(path.parent),
    ) as handle:
        handle.write(content)
        tmp_path = Path(handle.name)
    os.replace(tmp_path, path)


def atomic_write_json(path: Path, payload: Any) -> None:
    atomic_write_text(path, json.dumps(payload, indent=2, ensure_ascii=False) + "\n")


def merge_unique(existing: list[str], incoming: list[str]) -> list[str]:
    seen = {item.casefold(): item for item in existing}
    ordered = list(existing)
    for item in incoming:
        key = item.casefold()
        if key not in seen:
            seen[key] = item
            ordered.append(item)
    return ordered


def merge_decisions(
    existing: list[dict[str, str]], incoming: list[dict[str, str]], recorded_at: str
) -> list[dict[str, str]]:
    merged: dict[str, dict[str, str]] = {
        item["decision"].casefold(): dict(item) for item in existing if item.get("decision")
    }
    order = [item["decision"].casefold() for item in existing if item.get("decision")]
    for item in incoming:
        key = item["decision"].casefold()
        updated = dict(item)
        updated["recorded_at"] = recorded_at
        if key not in merged:
            order.append(key)
        merged[key] = updated
    return [merged[key] for key in order]


def bullet_section(title: str, items: list[str]) -> str:
    if not items:
        return ""
    lines = [f"## {title}", ""]
    lines.extend(f"- {item}" for item in items)
    lines.append("")
    return "\n".join(lines)


def key_files_section(key_files: list[dict[str, str]]) -> str:
    if not key_files:
        return ""
    lines = ["## Key Files", ""]
    for entry in key_files:
        line = f"- `{entry['path']}`"
        if entry["note"]:
            line += f" — {entry['note']}"
        lines.append(line)
    lines.append("")
    return "\n".join(lines)


def commands_section(commands: list[str]) -> str:
    if not commands:
        return ""
    lines = ["## Commands", ""]
    lines.extend(f"- `{command}`" for command in commands)
    lines.append("")
    return "\n".join(lines)


def render_state_doc(kind: str, payload: dict[str, Any], git: dict[str, Any], timestamp: str) -> str:
    title = "Project Handoff" if kind == "handoff" else "Project Checkpoint"
    frontmatter = [
        "---",
        f"schema_version: {SCHEMA_VERSION}",
        f"kind: {kind}",
        f"updated_at: {timestamp}",
        f"branch: {git['branch']}",
        f"commit: {git['short_commit'] or git['commit']}",
        f"status: {payload['status']}",
        f"confidence: {payload['confidence']}",
        f"dirty: {'true' if git['dirty'] else 'false'}",
        "---",
        "",
        f"# {title}",
        "",
    ]
    if payload["current_goal"]:
        frontmatter.extend(["## Current Goal", "", payload["current_goal"], ""])
    if payload["summary"]:
        frontmatter.extend(["## Summary", "", payload["summary"], ""])

    body = "".join(
        [
            bullet_section("Completed", payload["completed"]),
            bullet_section("In Progress", payload["in_progress"]),
            bullet_section("Blockers", payload["blockers"]),
            bullet_section("Verified", payload["verified"]),
            bullet_section("Not Verified", payload["not_verified"]),
            bullet_section("Next Steps", payload["next_steps"]),
            bullet_section("Important Context", payload["important_context"]),
            key_files_section(payload["key_files"]),
            commands_section(payload["commands"]),
        ]
    )
    return "\n".join(frontmatter) + body


def render_project_memory(memory: dict[str, list[str]]) -> str:
    parts = ["# Project Memory", ""]
    sections = [
        ("Stable Facts", memory["facts"]),
        ("Constraints", memory["constraints"]),
        ("Preferences", memory["preferences"]),
        ("Reusable Commands", memory["commands"]),
    ]
    for title, items in sections:
        if items:
            parts.append(f"## {title}")
            parts.append("")
            parts.extend(f"- {item}" for item in items)
            parts.append("")
    if len(parts) == 2:
        parts.extend(["No durable project memory recorded yet.", ""])
    return "\n".join(parts)


def render_decisions(decisions: list[dict[str, str]]) -> str:
    parts = ["# Decisions", ""]
    if not decisions:
        parts.extend(["No project decisions recorded yet.", ""])
        return "\n".join(parts)
    for index, item in enumerate(decisions, start=1):
        parts.append(f"## {index}. {item['decision']}")
        parts.append("")
        parts.append(f"- Status: {item.get('status', 'active')}")
        if item.get("recorded_at"):
            parts.append(f"- Recorded: {item['recorded_at']}")
        if item.get("reason"):
            parts.append(f"- Reason: {item['reason']}")
        parts.append("")
    return "\n".join(parts)


def archive_name(prefix: str, timestamp: str) -> str:
    safe = (
        timestamp.replace(":", "")
        .replace("+", "_plus_")
        .replace("-", "_")
        .replace("T", "_")
    )
    return f"{safe}_{prefix}.md"


def load_state(state_path: Path, repo_root: Path) -> dict[str, Any]:
    state = load_json(
        state_path,
        {
            "schema_version": SCHEMA_VERSION,
            "repo_root": str(repo_root),
            "updated_at": "",
            "latest": {},
            "memory": {
                "facts": [],
                "constraints": [],
                "preferences": [],
                "commands": [],
            },
            "decisions": [],
        },
    )
    state.setdefault("schema_version", SCHEMA_VERSION)
    state.setdefault("repo_root", str(repo_root))
    state.setdefault("updated_at", "")
    state.setdefault("latest", {})
    state.setdefault(
        "memory",
        {"facts": [], "constraints": [], "preferences": [], "commands": []},
    )
    state.setdefault("decisions", [])
    return state


def write_state_files(
    repo_root: Path,
    kind: str,
    payload: dict[str, Any],
    timestamp: str,
) -> dict[str, str]:
    ai_dir = ensure_ai_layout(repo_root)
    state_path = ai_dir / "state.json"
    state = load_state(state_path, repo_root)
    git = git_snapshot(repo_root)

    latest_filename = "handoff.md" if kind == "handoff" else "checkpoint.md"
    archive_dirname = "handoffs" if kind == "handoff" else "checkpoints"
    latest_path = ai_dir / latest_filename
    archive_path = ai_dir / archive_dirname / archive_name(kind, timestamp)

    doc = render_state_doc(kind, payload, git, timestamp)
    atomic_write_text(latest_path, doc)
    atomic_write_text(archive_path, doc)

    memory = state["memory"]
    updates = payload["memory_updates"]
    for key in ("facts", "constraints", "preferences", "commands"):
        memory[key] = merge_unique(memory.get(key, []), updates.get(key, []))

    decisions = merge_decisions(state.get("decisions", []), payload["decisions"], timestamp)
    state["decisions"] = decisions
    state["memory"] = memory
    state["updated_at"] = timestamp
    state["latest"][kind] = {
        "path": str(latest_path),
        "archive_path": str(archive_path),
        "updated_at": timestamp,
        "branch": git["branch"],
        "commit": git["commit"],
        "short_commit": git["short_commit"],
        "status": payload["status"],
        "confidence": payload["confidence"],
        "dirty": git["dirty"],
        "current_goal": payload["current_goal"],
        "next_steps": payload["next_steps"],
        "blockers": payload["blockers"],
    }

    atomic_write_text(ai_dir / "project-memory.md", render_project_memory(memory))
    atomic_write_text(ai_dir / "decisions.md", render_decisions(decisions))
    atomic_write_json(state_path, state)

    return {
        "latest_path": str(latest_path),
        "archive_path": str(archive_path),
        "project_memory_path": str(ai_dir / "project-memory.md"),
        "decisions_path": str(ai_dir / "decisions.md"),
        "state_path": str(state_path),
    }


def relative_to_repo(repo_root: Path, path_str: str) -> str:
    try:
        return str(Path(path_str).resolve().relative_to(repo_root))
    except ValueError:
        return path_str


def commit_distance(repo_root: Path, old_commit: str, new_commit: str) -> int | None:
    if not old_commit or not new_commit or old_commit == new_commit:
        return 0 if old_commit and new_commit else None
    code, output = run_command(["git", "rev-list", "--count", f"{old_commit}..{new_commit}"], repo_root)
    if code != 0 or not output:
        return None
    try:
        return int(output)
    except ValueError:
        return None


def freshness_for(repo_root: Path, latest: dict[str, Any], git: dict[str, Any]) -> tuple[str, str]:
    saved_branch = str(latest.get("branch", "")).strip()
    saved_commit = str(latest.get("commit", "")).strip()
    current_branch = git.get("branch", "unknown")
    current_commit = git.get("commit", "")

    if saved_branch and current_branch and saved_branch != current_branch:
        return "diverged", f"Saved branch {saved_branch} differs from current branch {current_branch}."

    distance = commit_distance(repo_root, saved_commit, current_commit)
    if distance is None:
        return "stale", "Could not compare saved commit to current HEAD."
    if distance == 0 and not git["dirty"]:
        return "fresh", "Saved state matches the current branch and commit."
    if distance == 0 and git["dirty"]:
        return "stale", "Repository has uncommitted changes since the last save."
    return "stale", f"Repository has moved forward by {distance} commit(s) since the last save."


def latest_saved_entry(state: dict[str, Any]) -> tuple[str, dict[str, Any]] | tuple[None, None]:
    latest = state.get("latest", {})
    candidates = []
    for kind in ("handoff", "checkpoint"):
        entry = latest.get(kind)
        if entry and entry.get("updated_at"):
            candidates.append((entry["updated_at"], kind, entry))
    if not candidates:
        return None, None
    _, kind, entry = max(candidates, key=lambda item: item[0])
    return kind, entry


def command_save(args: argparse.Namespace, kind: str) -> int:
    repo_root = find_repo_root(Path(args.repo_root or "."))
    ensure_git_ready(repo_root)
    payload = normalize_payload(read_payload(args.input))
    timestamp = iso_now()
    written = write_state_files(repo_root, kind, payload, timestamp)
    print(f"{kind} saved")
    for key, path in written.items():
        print(f"{key}: {relative_to_repo(repo_root, path)}")
    return 0


def command_resume(args: argparse.Namespace) -> int:
    repo_root = find_repo_root(Path(args.repo_root or "."))
    ai_dir = ensure_ai_layout(repo_root)
    state = load_state(ai_dir / "state.json", repo_root)
    kind, latest = latest_saved_entry(state)
    if not latest:
        print("No saved handoff or checkpoint found.")
        return 0

    git = git_snapshot(repo_root)
    freshness, reason = freshness_for(repo_root, latest, git)
    current_goal = latest.get("current_goal") or "Unknown"
    next_steps = latest.get("next_steps") or []
    blockers = latest.get("blockers") or []

    print("# Resume Summary")
    print("")
    print(f"- Source: {kind}")
    print(f"- Freshness: {freshness}")
    print(f"- Reason: {reason}")
    print(f"- Goal: {current_goal}")
    print(f"- Saved branch: {latest.get('branch', 'unknown')}")
    print(f"- Current branch: {git.get('branch', 'unknown')}")
    if next_steps:
        print("- Next steps:")
        for step in next_steps:
            print(f"  - {step}")
    if blockers:
        print("- Blockers:")
        for blocker in blockers:
            print(f"  - {blocker}")
    print(f"- Handoff file: {relative_to_repo(repo_root, latest.get('path', ''))}")
    print(f"- Project memory: {relative_to_repo(repo_root, str(ai_dir / 'project-memory.md'))}")
    return 0


def command_doctor(args: argparse.Namespace) -> int:
    repo_root = find_repo_root(Path(args.repo_root or "."))
    ai_dir = repo_root / AI_DIRNAME
    state_path = ai_dir / "state.json"
    problems: list[str] = []
    checks: list[str] = []

    checks.append(f"repo_root: {repo_root}")

    git = git_snapshot(repo_root)
    if git["branch"] == "unknown":
        problems.append("Git repository not detected; handoff will still work but freshness checks are weaker.")
    else:
        checks.append(f"git_branch: {git['branch']}")

    if not ai_dir.exists():
        problems.append(".ai directory does not exist yet; run save or checkpoint first.")
    else:
        checks.append(".ai directory exists")

    if state_path.exists():
        try:
            state = load_state(state_path, repo_root)
            version = state.get("schema_version")
            if version != SCHEMA_VERSION:
                problems.append(
                    f"Unsupported schema version {version}; expected {SCHEMA_VERSION}."
                )
            else:
                checks.append(f"state schema version {version}")
        except json.JSONDecodeError:
            problems.append("state.json is not valid JSON.")
    else:
        problems.append("state.json has not been created yet.")

    if (ai_dir / "handoff.md").exists():
        checks.append("handoff.md exists")
    if (ai_dir / "checkpoint.md").exists():
        checks.append("checkpoint.md exists")
    if (ai_dir / "project-memory.md").exists():
        checks.append("project-memory.md exists")

    print("# Doctor")
    print("")
    print("## Checks")
    print("")
    for item in checks:
        print(f"- {item}")
    print("")
    print("## Warnings")
    print("")
    if problems:
        for item in problems:
            print(f"- {item}")
        return 1
    print("- none")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Save and restore project handoff state.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    save_parser = subparsers.add_parser("save", help="Write the latest handoff from JSON input.")
    save_parser.add_argument("--repo-root", help="Override the repository root; defaults to the current repo.")
    save_parser.add_argument("--input", help="Path to a JSON payload file. Defaults to stdin when available.")
    save_parser.set_defaults(func=lambda args: command_save(args, "handoff"))

    checkpoint_parser = subparsers.add_parser("checkpoint", help="Write a fuller checkpoint from JSON input.")
    checkpoint_parser.add_argument("--repo-root", help="Override the repository root; defaults to the current repo.")
    checkpoint_parser.add_argument("--input", help="Path to a JSON payload file. Defaults to stdin when available.")
    checkpoint_parser.set_defaults(func=lambda args: command_save(args, "checkpoint"))

    resume_parser = subparsers.add_parser("resume", help="Summarize the latest saved handoff or checkpoint.")
    resume_parser.add_argument("--repo-root", help="Override the repository root; defaults to the current repo.")
    resume_parser.set_defaults(func=command_resume)

    doctor_parser = subparsers.add_parser("doctor", help="Check whether project handoff state looks healthy.")
    doctor_parser.add_argument("--repo-root", help="Override the repository root; defaults to the current repo.")
    doctor_parser.set_defaults(func=command_doctor)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
