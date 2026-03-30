from __future__ import annotations

import json
from pathlib import Path
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "project_handoff.py"


def run(cmd: list[str], cwd: Path, stdin: str | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        cmd,
        cwd=str(cwd),
        input=stdin,
        text=True,
        capture_output=True,
        check=False,
    )


class ProjectHandoffTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.repo = Path(self.temp_dir.name)
        run(["git", "init", "-b", "main"], self.repo)
        run(["git", "config", "user.email", "tests@example.com"], self.repo)
        run(["git", "config", "user.name", "Project Handoff Tests"], self.repo)
        (self.repo / "README.md").write_text("hello\n", encoding="utf-8")
        run(["git", "add", "README.md"], self.repo)
        run(["git", "commit", "-m", "init"], self.repo)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_save_writes_expected_files(self) -> None:
        payload = {
            "current_goal": "Fix profile refresh after login",
            "summary": "Profile data updates are partly working.",
            "completed": ["Updated session bootstrap"],
            "next_steps": ["Compare query keys"],
            "memory_updates": {
                "facts": ["Profile fetch happens after login"],
                "preferences": ["Prefer explicit state handling"],
            },
            "decisions": [
                {
                    "decision": "Keep the fix inside the existing session flow",
                    "reason": "Smallest safe diff",
                    "status": "active",
                }
            ],
        }
        result = run(["python3", str(SCRIPT), "save"], self.repo, stdin=json.dumps(payload))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.repo / ".ai" / "handoff.md").exists())
        self.assertTrue((self.repo / ".ai" / "project-memory.md").exists())
        self.assertTrue((self.repo / ".ai" / "decisions.md").exists())
        state = json.loads((self.repo / ".ai" / "state.json").read_text(encoding="utf-8"))
        self.assertEqual(state["schema_version"], 1)
        self.assertEqual(state["latest"]["handoff"]["current_goal"], payload["current_goal"])

    def test_resume_reports_fresh_after_save(self) -> None:
        payload = {
            "current_goal": "Continue login bug fix",
            "next_steps": ["Add regression test"],
        }
        save_result = run(["python3", str(SCRIPT), "save"], self.repo, stdin=json.dumps(payload))
        self.assertEqual(save_result.returncode, 0, save_result.stderr)

        resume_result = run(["python3", str(SCRIPT), "resume"], self.repo)
        self.assertEqual(resume_result.returncode, 0, resume_result.stderr)
        self.assertIn("Freshness: fresh", resume_result.stdout)
        self.assertIn("Goal: Continue login bug fix", resume_result.stdout)

    def test_doctor_warns_before_any_save(self) -> None:
        result = run(["python3", str(SCRIPT), "doctor"], self.repo)
        self.assertEqual(result.returncode, 1)
        self.assertIn(".ai directory does not exist yet", result.stdout)

    def test_doctor_accepts_repo_root_after_subcommand(self) -> None:
        with tempfile.TemporaryDirectory() as outside_tmp:
            outside = Path(outside_tmp)
            result = run(
                ["python3", str(SCRIPT), "doctor", "--repo-root", str(outside)],
                self.repo,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn(str(outside.resolve()), result.stdout)

    def test_save_fails_outside_git_repo(self) -> None:
        with tempfile.TemporaryDirectory() as outside_tmp:
            outside = Path(outside_tmp)
            result = run(
                ["python3", str(SCRIPT), "save"],
                outside,
                stdin=json.dumps({"current_goal": "Record progress"}),
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("outside a git repository", result.stderr)

    def test_save_fails_before_first_commit(self) -> None:
        with tempfile.TemporaryDirectory() as repo_tmp:
            repo = Path(repo_tmp)
            run(["git", "init", "-b", "main"], repo)
            run(["git", "config", "user.email", "tests@example.com"], repo)
            run(["git", "config", "user.name", "Project Handoff Tests"], repo)
            (repo / "README.md").write_text("hello\n", encoding="utf-8")

            result = run(
                ["python3", str(SCRIPT), "save"],
                repo,
                stdin=json.dumps({"current_goal": "Record progress"}),
            )
            self.assertEqual(result.returncode, 2)
            self.assertIn("before the first commit", result.stderr)


if __name__ == "__main__":
    unittest.main()
