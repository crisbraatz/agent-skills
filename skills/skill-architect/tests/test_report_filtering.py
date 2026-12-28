"""Tests for strict Create (kept-only) and Update (diffs-only) report payloads."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from diff_sources import capture_before_state  # noqa: E402
from generate_report_skeleton import build_create_report, build_update_report  # noqa: E402
from scaffold_skill import scaffold_skill  # noqa: E402
from snapshot_source import snapshot_source  # noqa: E402


class TestReportFiltering(unittest.TestCase):
    def _build_sample_skill(self, root: Path) -> Path:
        skill_dir = scaffold_skill(
            root,
            "dotnet-eng",
            "Authoritative .NET engineering guidance.",
            areas=[
                {"id": "runtime-perf", "title": "Runtime Performance"},
                {"id": "testing", "title": "Testing"},
                {"id": "legacy-interop", "title": "Legacy Interop"},
            ],
        )
        for sid, area_id in (("ms-runtime", "runtime-perf"), ("ms-testing", "testing")):
            stage = root / f"stage-{sid}"
            stage.mkdir()
            (stage / "doc.md").write_text(f"# {sid}\nOfficial guidance.\n", encoding="utf-8")
            snapshot_source(
                skill_dir,
                stage,
                {
                    "id": sid,
                    "kind": "official_documentation",
                    "title": f"Microsoft {sid}",
                    "criterion": 1,
                    "authority": {"organization": "Microsoft", "author": None, "role": "Official Maintainer"},
                    "proof": [
                        {
                            "type": "official_maintainer",
                            "url": f"https://learn.microsoft.com/dotnet/{sid}",
                            "summary": f"Official Microsoft maintainer documentation covering .NET {area_id}.",
                        }
                    ],
                    "canonical_urls": [f"https://learn.microsoft.com/dotnet/{sid}"],
                    "covered_areas": [area_id],
                    "active_modules": [f"references/{area_id}.md"],
                },
            )
            (skill_dir / "references" / f"{area_id}.md").write_text(
                f"# {area_id}\nLine A\nLine B\nLine C\nLine D\n", encoding="utf-8"
            )
        return skill_dir

    def test_create_report_emits_only_kept_items_and_coverage_gaps(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = self._build_sample_skill(Path(tmp))
            report = build_create_report(skill_dir)

            self.assertEqual(report["mode"], "create")
            self.assertEqual(report["coverage"]["covered_count"], 2)
            self.assertEqual(report["coverage"]["total_count"], 3)
            self.assertEqual([g["id"] for g in report["coverage"]["uncovered_gaps"]], ["legacy-interop"])
            self.assertEqual([s["id"] for s in report["kept_sources"]], ["ms-runtime", "ms-testing"])
            self.assertNotIn("rejected_sources", report)
            self.assertNotIn("discarded", json.dumps(report).lower())

    def test_update_report_strictly_omits_unchanged_and_auto_diffs_active_modules(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = self._build_sample_skill(Path(tmp))
            before_state = capture_before_state(skill_dir)

            # Edit testing.md partially, add a new module, leave runtime-perf.md & ms-runtime untouched
            (skill_dir / "references" / "testing.md").write_text(
                "# testing\nLine A\nLine B\nLine C\nLine D\nLine E updated\n", encoding="utf-8"
            )
            (skill_dir / "references" / "legacy-interop.md").write_text("# Interop\nNew module.\n", encoding="utf-8")

            diff_data = {
                "skill_name": "dotnet-eng",
                "has_changes": True,
                "coverage_dropped": False,
                "dropped_areas": [],
                "sources": [
                    {"id": "ms-runtime", "status": "unchanged", "scope": None},
                    {
                        "id": "ms-testing",
                        "status": "modified_partial",
                        "scope": "partial",
                        "files_added": [],
                        "files_removed": [],
                        "files_modified": [{"file": "doc.md", "scope": "partial", "lines_added": 4, "lines_removed": 1}],
                    },
                    {
                        "id": "ms-interop-new",
                        "status": "added",
                        "scope": "complete",
                        "files_added": ["interop.md"],
                    },
                ],
            }

            report = build_update_report(skill_dir, diff_data, before_state=before_state)
            self.assertFalse(report["no_changes"])
            serialized = json.dumps(report)
            self.assertNotIn("ms-runtime", serialized)
            self.assertNotIn("runtime-perf", serialized)

            edited_pairs = {(e["category"], e["id"], e["scope"]) for e in report["changes"]["edited"]}
            added_pairs = {(a["category"], a["id"], a["scope"]) for a in report["changes"]["added"]}
            self.assertIn(("source", "ms-testing", "partial"), edited_pairs)
            self.assertIn(("active_module", "references/testing.md", "partial"), edited_pairs)
            self.assertIn(("source", "ms-interop-new", "complete"), added_pairs)
            self.assertIn(("active_module", "references/legacy-interop.md", "complete"), added_pairs)

    def test_update_report_no_changes_case(self):
        with tempfile.TemporaryDirectory() as tmp:
            skill_dir = self._build_sample_skill(Path(tmp))
            before_state = capture_before_state(skill_dir)
            diff_data = {
                "skill_name": "dotnet-eng",
                "has_changes": False,
                "coverage_dropped": False,
                "dropped_areas": [],
                "sources": [
                    {"id": "ms-runtime", "status": "unchanged", "scope": None},
                    {"id": "ms-testing", "status": "unchanged", "scope": None},
                ],
            }
            report = build_update_report(skill_dir, diff_data, before_state=before_state)
            self.assertTrue(report["no_changes"])
            self.assertEqual(report["changes"], {"added": [], "edited": [], "removed": []})


if __name__ == "__main__":
    unittest.main()
