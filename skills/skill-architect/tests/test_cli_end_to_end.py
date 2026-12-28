"""End-to-end CLI integration tests exercising every skill-architect script via subprocess."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL_ARCHITECT_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ARCHITECT_DIR / "scripts"


def _run_cli(script_name: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPTS_DIR / script_name), *args],
        capture_output=True,
        text=True,
        check=False,
    )


class TestCliEndToEnd(unittest.TestCase):
    def test_full_create_and_update_cli_lifecycle(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)

            # 1. Scaffold target skill via CLI
            areas_json = root / "areas.json"
            areas_json.write_text(
                json.dumps(
                    [
                        {"id": "api-design", "title": "API Design"},
                        {"id": "auth-security", "title": "Auth Security"},
                    ]
                ),
                encoding="utf-8",
            )
            r_scaffold = _run_cli(
                "scaffold_skill.py",
                str(root),
                "web-api-guide",
                "--description",
                "Design and secure HTTP APIs using authoritative specifications.",
                "--areas-json",
                str(areas_json),
            )
            self.assertEqual(r_scaffold.returncode, 0, r_scaffold.stderr)
            skill_dir = Path(json.loads(r_scaffold.stdout)["skill_dir"])

            # 2. Fetch official documentation deterministically offline via fetch_source.py
            html_file = root / "rfc_doc.html"
            html_file.write_text(
                "<html><body><nav>Skip nav</nav><main><h1>HTTP Semantics</h1>"
                "<p>Use standard HTTP status codes consistently across API responses and error payloads.</p></main></body></html>",
                encoding="utf-8",
            )
            staged_doc = root / "staged-rfc"
            r_fetch = _run_cli(
                "fetch_source.py",
                "--kind",
                "official_documentation",
                "--local-html",
                str(html_file),
                "--out-dir",
                str(staged_doc),
            )
            self.assertEqual(r_fetch.returncode, 0, r_fetch.stderr)
            fetch_info = json.loads(r_fetch.stdout)
            self.assertEqual(fetch_info["snapshot_format"], "extracted_text")

            # 3. Run static security scan CLI
            r_scan = _run_cli("security_scan.py", str(staged_doc))
            self.assertEqual(r_scan.returncode, 0, r_scan.stdout)
            self.assertTrue(json.loads(r_scan.stdout)["passed"])

            # 4. Snapshot approved source via CLI
            meta_file = root / "rfc_meta.json"
            meta_file.write_text(
                json.dumps(
                    {
                        "id": "ietf-http-semantics",
                        "kind": "official_documentation",
                        "title": "RFC 9110 HTTP Semantics",
                        "criterion": 4,
                        "authority": {"organization": "IETF", "author": None, "role": "Standards Body"},
                        "proof": [
                            {
                                "type": "official_documentation",
                                "url": "https://www.rfc-editor.org/rfc/rfc9110.html",
                                "summary": "IETF RFC 9110 formally defines HTTP status codes, methods, and caching semantics.",
                            }
                        ],
                        "canonical_urls": ["https://www.rfc-editor.org/rfc/rfc9110.html"],
                        "source_ref": fetch_info["source_ref"],
                        "snapshot_format": fetch_info["snapshot_format"],
                        "license": "IETF Trust",
                        "covered_areas": ["api-design"],
                        "active_modules": ["references/api-design.md"],
                    }
                ),
                encoding="utf-8",
            )
            r_snap = _run_cli(
                "snapshot_source.py",
                str(skill_dir),
                "--source-dir",
                str(staged_doc),
                "--metadata",
                str(meta_file),
            )
            self.assertEqual(r_snap.returncode, 0, r_snap.stderr)

            # 5. Write active module and SKILL.md router
            (skill_dir / "references" / "api-design.md").write_text(
                "# API Design\nUse standard HTTP status codes and clear resource naming.\n",
                encoding="utf-8",
            )
            (skill_dir / "SKILL.md").write_text(
                "---\n"
                "name: web-api-guide\n"
                "description: Design and secure HTTP APIs using authoritative specifications.\n"
                "---\n\n"
                "# Web API Guide\n\n"
                "- [API Design](references/api-design.md)\n\n"
                "Never read files under `upstream/` during normal execution.\n",
                encoding="utf-8",
            )

            # 6. Run the generated skill's own scaffolded unittest suite AND validate via CLI
            r_gen_tests = subprocess.run(
                [sys.executable, "-B", "-m", "unittest", "discover", "-s", str(skill_dir / "tests"), "-v"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(r_gen_tests.returncode, 0, r_gen_tests.stdout + r_gen_tests.stderr)

            r_val = _run_cli("validate_skill.py", str(skill_dir))
            self.assertEqual(r_val.returncode, 0, r_val.stdout)
            self.assertTrue(json.loads(r_val.stdout)["valid"])

            # 7. Generate Create report payload via CLI
            r_create_rep = _run_cli("generate_report_skeleton.py", "create", str(skill_dir))
            self.assertEqual(r_create_rep.returncode, 0, r_create_rep.stderr)
            create_payload = json.loads(r_create_rep.stdout)
            self.assertEqual(create_payload["coverage"]["covered_count"], 1)
            self.assertEqual([g["id"] for g in create_payload["coverage"]["uncovered_gaps"]], ["auth-security"])
            self.assertEqual(create_payload["kept_sources"][0]["license"], "IETF Trust")

            # 8. Update Mode: capture before-state, simulate source removal, remove atomically, diff & report
            before_state_path = root / "before_state.json"
            r_cap = _run_cli("diff_sources.py", str(skill_dir), "--capture-before", str(before_state_path))
            self.assertEqual(r_cap.returncode, 0, r_cap.stderr)

            diff_path = root / "diff.json"
            r_diff = _run_cli(
                "diff_sources.py",
                str(skill_dir),
                "--removed-sources",
                "ietf-http-semantics",
                "--output",
                str(diff_path),
            )
            self.assertEqual(r_diff.returncode, 0, r_diff.stderr)
            self.assertTrue(json.loads(r_diff.stdout)["coverage_dropped"])

            r_rem = _run_cli("remove_source.py", str(skill_dir), "ietf-http-semantics")
            self.assertEqual(r_rem.returncode, 0, r_rem.stderr)
            self.assertEqual(json.loads(r_rem.stdout)["newly_uncovered_areas"], ["api-design"])

            # Remove the now-uncovered module and update SKILL.md
            (skill_dir / "references" / "api-design.md").unlink()
            (skill_dir / "SKILL.md").write_text(
                "---\n"
                "name: web-api-guide\n"
                "description: Design and secure HTTP APIs using authoritative specifications.\n"
                "---\n\n"
                "# Web API Guide\n\n"
                "Never read files under `upstream/` during normal execution.\n",
                encoding="utf-8",
            )

            r_gen_tests_after = subprocess.run(
                [sys.executable, "-B", "-m", "unittest", "discover", "-s", str(skill_dir / "tests"), "-v"],
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(r_gen_tests_after.returncode, 0, r_gen_tests_after.stdout + r_gen_tests_after.stderr)

            r_val_after = _run_cli("validate_skill.py", str(skill_dir))
            self.assertEqual(r_val_after.returncode, 0, r_val_after.stdout)

            r_upd_rep = _run_cli(
                "generate_report_skeleton.py",
                "update",
                str(skill_dir),
                "--diff",
                str(diff_path),
                "--before-state",
                str(before_state_path),
            )
            self.assertEqual(r_upd_rep.returncode, 0, r_upd_rep.stderr)
            upd_payload = json.loads(r_upd_rep.stdout)
            self.assertFalse(upd_payload["no_changes"])
            removed_pairs = {(x["category"], x["id"]) for x in upd_payload["changes"]["removed"]}
            self.assertIn(("source", "ietf-http-semantics"), removed_pairs)
            self.assertIn(("active_module", "references/api-design.md"), removed_pairs)
            self.assertIn(("coverage_area_coverage", "api-design"), removed_pairs)

            # 9. Verify skill-architect self-validation CLI (using NVIDIA SkillSpector!)
            r_self = _run_cli("validate_skill.py", "--self", str(SKILL_ARCHITECT_DIR))
            self.assertEqual(r_self.returncode, 0, r_self.stdout)
            self.assertTrue(json.loads(r_self.stdout)["valid"])

            # 10. Verify security_scan.py --ensure-deps CLI returns exact pinned version
            r_deps = _run_cli("security_scan.py", "--ensure-deps")
            self.assertEqual(r_deps.returncode, 0, r_deps.stderr)
            deps_payload = json.loads(r_deps.stdout)
            self.assertTrue(deps_payload["skillspector_installed"])
            self.assertEqual(deps_payload["installed_version"], deps_payload["pinned_version"])


if __name__ == "__main__":
    unittest.main()
