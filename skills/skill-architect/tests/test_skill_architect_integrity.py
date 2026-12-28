"""Self-integrity and statelessness tests for skill-architect itself."""

from pathlib import Path
import sys
import unittest

SKILL_ARCHITECT_DIR = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = SKILL_ARCHITECT_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from validate_skill import validate_self  # noqa: E402


class TestSkillArchitectIntegrity(unittest.TestCase):
    def test_skill_architect_passes_self_validation_and_is_stateless(self):
        result = validate_self(SKILL_ARCHITECT_DIR)
        self.assertTrue(result["valid"], f"Self-validation failed: {result['errors']}")

    def test_no_backups_or_curated_sources_persisted_inside_skill_architect(self):
        forbidden_dirs = ("upstream", "backups", "cache", "curated", "output", "generated")
        for name in forbidden_dirs:
            self.assertFalse(
                (SKILL_ARCHITECT_DIR / name).exists(),
                f"Forbidden persisted directory '{name}' found inside skill-architect.",
            )
        self.assertFalse(
            (SKILL_ARCHITECT_DIR / "manifest.json").exists(),
            "skill-architect must not persist a manifest.json of curated sources.",
        )


if __name__ == "__main__":
    unittest.main()
