"""Run with python3 -m unittest discover -s scripts -p test_check_layout.py."""
import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("check_layout", Path(__file__).with_name("check_layout.py"))
checker = importlib.util.module_from_spec(spec)
spec.loader.exec_module(checker)


class LayoutTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        checker.findings.clear()

    def write(self, name, text=""):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path

    def errors(self):
        return [f for f in checker.findings if f[0] == "ERROR"]

    def test_single_repo_needs_no_workspace_documents(self):
        self.write("src/main.py")
        self.write("tests/test_main.py")
        checker.check_plans(self.root)
        checker.check_memory(self.root)
        self.assertEqual(checker.findings, [])

    def test_existing_roadmap_needs_no_skill_status(self):
        self.write("docs/plans/roadmap.md", "# Roadmap\nMilestones")
        checker.check_plans(self.root)
        self.assertEqual(checker.findings, [])
        checker.check_plans(self.root, True)
        self.assertEqual(len(self.errors()), 3)

    def test_workspace_requires_index_and_status(self):
        checker.check_plans(self.root, True)
        self.assertEqual({f[1] for f in self.errors()}, {"docs/plans/INDEX.md", "docs/plans/STATUS.md"})

    def test_valid_workspace(self):
        self.write("docs/plans/INDEX.md", "[plan](plan.md)")
        self.write("docs/plans/STATUS.md")
        self.write("docs/plans/plan.md", "状态：有效\n更新：2000-01-01")
        checker.check_root(self.root, {})
        checker.check_plans(self.root, True)
        checker.check_links_and_paths(self.root)
        self.assertEqual(checker.findings, [])

    def test_workspace_cli_rejects_nonworkspace_layout(self):
        self.write("src/main.py")
        result = subprocess.run(["python3", str(Path(checker.__file__)), "--root", str(self.root), "--workspace-layout"], capture_output=True, text=True)
        self.assertEqual(result.returncode, 1)
        errors = [line.split("  ")[1] for line in result.stdout.splitlines() if line.startswith("ERROR  ")]
        self.assertEqual(set(errors), {"src", "docs/plans/INDEX.md", "docs/plans/STATUS.md"})

    def test_existing_plan_still_checked_without_index(self):
        self.write("docs/plans/plan.md", "状态：已完成")
        checker.check_plans(self.root)
        self.assertEqual(len(self.errors()), 1)

    def test_existing_broken_link(self):
        self.write("docs/guide.md", "[missing](missing.md)")
        checker.check_links_and_paths(self.root)
        self.assertEqual(len(self.errors()), 1)

    def test_memory_duplicate_id_and_missing_anchor(self):
        self.write("docs/memory/app/MEMORY.md", "| id | when | summary | pointer | evidence |\n| m1 | edit | brief | notes.md#absent | source |\n| m1 | edit | brief | notes.md#present | source |")
        self.write("docs/memory/app/notes.md", "present")
        checker.check_memory(self.root)
        self.assertEqual(len(self.errors()), 2)

    def test_no_usage_schema_or_stage_counters(self):
        self.write("docs/memory/app/MEMORY.md")
        self.write("docs/memory/app/usage-old.jsonl", "legacy free-form text")
        self.write("docs/workflow-log.jsonl", '{"kind":"stage_summary","note":"done"}\n')
        checker.check_memory(self.root)
        checker.check_workflow_log(self.root)
        self.assertEqual(checker.findings, [])

    def test_workflow_external_format_errors(self):
        for value in ('not json', '[]', '{"kind":"unknown"}'):
            with self.subTest(value=value):
                checker.findings.clear()
                self.write("docs/workflow-log.jsonl", value)
                checker.check_workflow_log(self.root)
                self.assertEqual(len(self.errors()), 1)

    def test_secret_permissions(self):
        secret = self.write(".env")
        secret.chmod(0o644)
        template = self.write("API_KEYS.template.env")
        template.chmod(0o644)
        example = self.write("demo.example.env")
        example.chmod(0o644)
        checker.check_secrets(self.root)
        self.assertEqual([(f[0], f[1]) for f in checker.findings], [("ERROR", ".env")])

    def test_skill_byte_cap_catches_dense_lines(self):
        self.write(".dsh/skills/demo/SKILL.md", "a" * (checker.SKILL_BYTES_CAP + 10) + "\n")
        checker.check_skill_size(self.root)
        self.assertTrue(any("字节超过" in f[2] for f in checker.findings))

    def test_cli_leaves_historical_runs_alone(self):
        self.write("src/main.py")
        self.write("repos/app/archive/notes.txt")
        for i in range(201):
            self.write(f"runs/old/{i}.txt")
        result = subprocess.run(["python3", str(Path(checker.__file__)), "--root", str(self.root)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertNotIn("WARN  runs", result.stdout)
        self.assertNotIn("WARN  repos", result.stdout)


if __name__ == "__main__":
    unittest.main()
