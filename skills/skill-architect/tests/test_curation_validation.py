"""Tests for strict 4-criterion authority curation and anti-leaderboard rules."""

import json
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS_DIR = Path(__file__).resolve().parent.parent / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from curation_common import validate_source_metadata  # noqa: E402
from scaffold_skill import scaffold_skill  # noqa: E402
from snapshot_source import snapshot_source  # noqa: E402
from validate_skill import validate_generated_skill  # noqa: E402


def _make_source(criterion: int, **overrides):
    proofs = {
        1: [
            {
                "type": "official_maintainer",
                "url": "https://github.com/dotnet/runtime",
                "summary": "Official Microsoft repository maintaining the .NET runtime.",
            }
        ],
        2: [
            {
                "type": "reference_company_evidence",
                "url": "https://spectrum.adobe.com/",
                "summary": "Adobe Spectrum is an industry-reference design and brand system.",
            }
        ],
        3: [
            {
                "type": "affiliation",
                "url": "https://example.org/team/distinguished-author",
                "summary": "Verified engineering leader at an official maintainer organization.",
            },
            {
                "type": "distinction",
                "url": "https://example.org/publications/authoritative-guide",
                "summary": "Published authoritative engineering books and led core specifications.",
            },
        ],
        4: [
            {
                "type": "official_documentation",
                "url": "https://angular.dev/api",
                "summary": "Canonical official Angular API reference documentation.",
            }
        ],
    }
    base = {
        "id": f"valid-criterion-{criterion}",
        "kind": "official_documentation" if criterion == 4 else "skill",
        "title": f"Authoritative Source Criterion {criterion}",
        "criterion": criterion,
        "authority": {
            "organization": "Official Authority Org",
            "author": "Distinguished Author" if criterion == 3 else None,
            "role": "Maintainer",
        },
        "proof": proofs[criterion],
        "canonical_urls": ["https://docs.example.org/canonical-guide"],
        "covered_areas": ["core-foundations"],
        "active_modules": ["references/core-foundations.md"],
    }
    base.update(overrides)
    return base


class TestCurationValidation(unittest.TestCase):
    def test_all_four_valid_criteria_pass(self):
        for criterion in (1, 2, 3, 4):
            errors = validate_source_metadata(_make_source(criterion))
            self.assertEqual(errors, [], f"Criterion {criterion} should pass: {errors}")

    def test_invalid_criterion_rejected(self):
        src = _make_source(1)
        src["criterion"] = 5
        errors = validate_source_metadata(src)
        self.assertTrue(any("criterion must be integer 1, 2, 3, or 4" in e for e in errors))

    def test_criterion_2_missing_reference_company_evidence_rejected(self):
        src = _make_source(
            2,
            proof=[
                {
                    "type": "blog_post",
                    "url": "https://company.example.com/about",
                    "summary": "Self-claimed good practice article without evidence.",
                }
            ],
        )
        errors = validate_source_metadata(src)
        self.assertTrue(any("reference_company_evidence" in e for e in errors))

    def test_criterion_3_requires_both_affiliation_and_distinction_and_author(self):
        missing_distinction = _make_source(
            3,
            proof=[
                {
                    "type": "affiliation",
                    "url": "https://example.org/team",
                    "summary": "Employed at an official maintainer organization.",
                }
            ],
        )
        errors = validate_source_metadata(missing_distinction)
        self.assertTrue(any("distinction" in e for e in errors))

        missing_author = _make_source(
            3,
            authority={"organization": "Official Org", "author": "", "role": "Engineer"},
        )
        errors_author = validate_source_metadata(missing_author)
        self.assertTrue(any("authority.author" in e for e in errors_author))

    def test_leaderboard_urls_and_popularity_claims_rejected(self):
        leaderboard_src = _make_source(
            1,
            canonical_urls=["https://skills.sh/top/dotnet-skill"],
        )
        errors = validate_source_metadata(leaderboard_src)
        self.assertTrue(any("prohibited leaderboard" in e for e in errors))

        starred_proof = _make_source(
            2,
            proof=[
                {
                    "type": "reference_company_evidence",
                    "url": "https://example.org/design-system",
                    "summary": "Most starred skill with 15k GitHub stars on leaderboard.",
                }
            ],
        )
        errors_stars = validate_source_metadata(starred_proof)
        self.assertTrue(any("prohibited popularity/leaderboard" in e for e in errors_stars))

    def test_generic_boilerplate_proof_summary_rejected(self):
        boilerplate_src = _make_source(
            4,
            proof=[
                {
                    "type": "official_documentation",
                    "url": "https://docs.example.org/spec",
                    "summary": "ExampleCorp publishes this primary guide on its official site.",
                }
            ],
        )
        errors = validate_source_metadata(boilerplate_src)
        self.assertTrue(any("generic boilerplate" in e for e in errors))

    def test_repeated_identical_proof_summary_across_sources_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_dir = scaffold_skill(
                root,
                "multi-source-skill",
                "Test repeated boilerplate proof detection across sources.",
                areas=[{"id": "core-foundations", "title": "Core Foundations"}],
            )
            repeated_text = "Canonical official technical documentation specifying the normative standard."
            for idx in (1, 2, 3):
                staged = root / f"stage-{idx}"
                staged.mkdir()
                (staged / "doc.md").write_text(f"# Spec {idx}\nNormative rules.\n", encoding="utf-8")
                src = _make_source(
                    4,
                    id=f"official-spec-{idx}",
                    proof=[
                        {
                            "type": "official_documentation",
                            "url": f"https://specs.example.org/part-{idx}",
                            "summary": repeated_text,
                        }
                    ],
                )
                snapshot_source(skill_dir, staged, src)

            (skill_dir / "references" / "core-foundations.md").write_text(
                "# Core Foundations\nFollow normative rules.\n", encoding="utf-8"
            )
            (skill_dir / "SKILL.md").write_text(
                "---\nname: multi-source-skill\ndescription: Test repeated boilerplate proof detection across sources.\n---\n\n"
                "# Multi Source Skill\n"
                "- [Core Foundations](references/core-foundations.md)\n\n"
                "Never read files under `upstream/` during normal execution.\n",
                encoding="utf-8",
            )
            res = validate_generated_skill(skill_dir)
            self.assertFalse(res["valid"])
            self.assertTrue(any("Boilerplate proof violation" in e for e in res["errors"]))

    def test_circular_criterion2_proof_emits_warning_while_independent_proof_is_clean(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_dir = scaffold_skill(
                root,
                "design-ops",
                "Guide design system operations using verified references.",
                areas=[{"id": "core-foundations", "title": "Core Foundations"}],
            )
            staged = root / "stage-c2"
            staged.mkdir()
            (staged / "content.txt").write_text("# Design System\nConsistent tokens.\n", encoding="utf-8")

            circular = _make_source(
                2,
                id="same-host-c2",
                canonical_urls=["https://vendor.example.com/guide"],
                proof=[
                    {
                        "type": "reference_company_evidence",
                        "url": "https://vendor.example.com/about-us",
                        "summary": "Vendor publishes widely adopted open standards tools for this discipline.",
                    }
                ],
                source_ref="sha256:abcdef1234567890",
                license="MIT",
                runtime_requirements={"runtimes": ["ruby"], "system_clis": [], "packages": []},
            )
            snapshot_source(skill_dir, staged, circular)
            (skill_dir / "references" / "core-foundations.md").write_text(
                "# Core Foundations\nMaintain consistent design tokens.\n", encoding="utf-8"
            )
            (skill_dir / "SKILL.md").write_text(
                "---\nname: design-ops\ndescription: Guide design system operations using verified references.\n---\n\n"
                "# Design Ops\n- [Core Foundations](references/core-foundations.md)\n\n"
                "Never read files under `upstream/` during normal execution.\n",
                encoding="utf-8",
            )
            res = validate_generated_skill(skill_dir)
            self.assertTrue(res["valid"], res["errors"])
            self.assertTrue(any("same domain" in w for w in res["warnings"]))
            self.assertTrue(any("non-Tier-1 runtime 'ruby'" in w for w in res["warnings"]))

    def test_partial_coverage_allowed_without_violating_policy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            skill_dir = scaffold_skill(
                root,
                "brand-system",
                "Guide brand architecture and visual identity decisions.",
                areas=[
                    {"id": "core-foundations", "title": "Core Foundations"},
                    {"id": "motion-design", "title": "Motion Design"},
                ],
            )
            staged = root / "staged-source"
            staged.mkdir()
            (staged / "guide.md").write_text("# Official Brand Foundations\nUse consistent typography.\n", encoding="utf-8")

            snapshot_source(skill_dir, staged, _make_source(2))
            (skill_dir / "references" / "core-foundations.md").write_text(
                "# Core Foundations\nApply consistent brand color tokens.\n", encoding="utf-8"
            )
            (skill_dir / "SKILL.md").write_text(
                "---\n"
                "name: brand-system\n"
                "description: Guide brand architecture and visual identity decisions.\n"
                "---\n\n"
                "# Brand System\n\n"
                "- [Core Foundations](references/core-foundations.md)\n\n"
                "Never read files under `upstream/` during normal execution.\n",
                encoding="utf-8",
            )

            validation = validate_generated_skill(skill_dir)
            self.assertTrue(validation["valid"], validation["errors"])

            # Adding rejected_sources to manifest must fail validation
            manifest_path = skill_dir / "manifest.json"
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["rejected_sources"] = [{"id": "random-blog"}]
            manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

            failed = validate_generated_skill(skill_dir)
            self.assertFalse(failed["valid"])
            self.assertTrue(any("discarded candidates" in e for e in failed["errors"]))


if __name__ == "__main__":
    unittest.main()
