"""Task 4: model and effort routing without a live provider call."""

import importlib.util
import os
import pathlib
import shutil
import subprocess
import tempfile
import tomllib
import unittest


ROOT = pathlib.Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "skills/mew-kickoff-pro/scripts/model_route.py"
ROLES = (
    "mew-pro-worker", "mew-pro-worker-heavy", "mew-pro-worker-mech",
    "mew-pro-reviewer", "mew-pro-reviewer-heavy", "mew-pro-critic",
)


def load_route():
    spec = importlib.util.spec_from_file_location("model_route", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class ModelRouteTests(unittest.TestCase):
    def test_future_model_overrides_conflicting_default_for_every_role(self):
        route = load_route()
        for role in ROLES + ("researcher", "explorer"):
            with self.subTest(role=role):
                result = route.choose("codex", "openai", "future-model-99", role,
                                      ("low", "medium", "high"), "gpt-default")
                self.assertEqual(result["model"], "future-model-99")
                self.assertEqual(result["provider"], "openai")
                self.assertNotEqual(result["model"], "gpt-default")

    def test_unsupported_xhigh_falls_to_high_without_model_move(self):
        route = load_route()
        result = route.choose("antigravity", "google", "future-neon",
                              "mew-pro-reviewer-heavy", ("low", "medium", "high"))
        self.assertEqual((result["model"], result["effort"]), ("future-neon", "high"))

    def test_extra_levels_do_not_break_supported_selection(self):
        route = load_route()
        levels = ('low', 'medium', 'high', 'xhigh', 'max', 'ultra', 'persistent')
        for role, expected in [('explorer', 'low'), ('mew-pro-worker', 'medium'),
                               ('mew-pro-reviewer', 'high'), ('mew-pro-reviewer-heavy', 'xhigh')]:
            result = route.choose('codex', 'openai', 'current', role, levels, session_effort='max')
            self.assertEqual(result['child_effort'], expected)
            self.assertEqual(result['model'], 'current')

    def test_no_effort_below_ceiling_is_explicitly_unsupported(self):
        with self.assertRaisesRegex(ValueError, 'no supported effort'):
            load_route().choose('codex', 'openai', 'current', 'explorer', ('high',))

    def test_session_only_effort_is_recorded_not_invented(self):
        route = load_route()
        result = route.choose("grok", "xai", "future-grok", "mew-pro-worker-mech",
                              (), session_effort="high")
        self.assertIsNone(result["child_effort"])
        self.assertEqual(result["effort"], "high")

    def test_mismatch_stops_and_hidden_identity_remains_unverified(self):
        route = load_route()
        requested = route.choose("codex", "openai", "future-model-99",
                                 "mew-pro-worker", ("low", "medium", "high"))
        self.assertEqual(route.verify(requested, None, None), "unverified")
        self.assertEqual(route.verify(requested, "openai", "old-model"), "mismatch")
        self.assertEqual(route.verify(requested, "other-provider", "future-model-99"), "mismatch")
        self.assertEqual(route.verify(requested, "openai", "future-model-99"), "verified")

    def test_cross_client_handoff_uses_new_session_selection(self):
        route = load_route()
        result = route.choose("antigravity", "google", "neon-next", "mew-pro-worker",
                              ("low", "medium", "high"), "carbon-old")
        self.assertEqual(result["model"], "neon-next")

    def test_claude_medium_is_an_explicit_low_risk_override_only(self):
        adapter = (SCRIPT.parents[1] / 'adapters/claude.md').read_text()
        self.assertIn('effort: "medium"', adapter)
        self.assertIn('low-risk', adapter)
        self.assertIn('runnable acceptance check', adapter)
        for role, model, effort in [('worker', 'sonnet', 'high'), ('reviewer', 'sonnet', 'high'),
                                    ('worker-heavy', 'opus', 'xhigh'), ('worker-mech', 'haiku', 'low')]:
            content = (ROOT / 'agents/pro/claude' / ('mew-pro-' + role + '.md')).read_text()
            self.assertIn(f'model: {model}\neffort: {effort}\n', content)

    def test_only_claude_uses_family_path(self):
        route = load_route()
        with self.assertRaisesRegex(ValueError, "Claude adapter"):
            route.choose("claude", "anthropic", "future-claude", "mew-pro-worker", ("high",))

    def test_native_names_and_no_non_claude_model_pin(self):
        for client in ("codex", "antigravity", "grok", "cursor", "claude"):
            for role in ROLES:
                with self.subTest(client=client, role=role):
                    suffix = ".toml" if client == "codex" else ".md"
                    path = ROOT / "agents/pro" / client / f"{role}{suffix}"
                    content = path.read_text()
                    if client == "codex":
                        data = tomllib.loads(content)
                        self.assertEqual(data["name"], role)
                        self.assertNotIn("model", data)
                        self.assertNotIn("model_reasoning_effort", data)
                    else:
                        self.assertIn(f"name: {role}", content)
                        if client != "claude":
                            self.assertNotRegex(content, r"(?m)^model: (?!inherit$).+")
                    self.assertIn(f"roles/{role}.md", content)

    def test_all_five_adapter_paths_exist(self):
        for client in ("codex", "antigravity", "grok", "cursor", "claude"):
            self.assertTrue((ROOT / "skills/mew-kickoff-pro/adapters" / f"{client}.md").is_file())

    @unittest.skipUnless(shutil.which("codex"), "Codex CLI is not installed")
    def test_codex_discovers_native_pro_roles_with_conflicting_default(self):
        # Offline CLI prompt inspection; no account, provider, or inference call.
        with tempfile.TemporaryDirectory() as temporary:
            home = pathlib.Path(temporary)
            (home / "agents").mkdir()
            (home / "config.toml").write_text('model = "gpt-6.3-astra"\n')
            for role in ROLES:
                shutil.copy2(ROOT / "agents/pro/codex" / f"{role}.toml", home / "agents")
            result = subprocess.run(
                ("codex", "debug", "prompt-input", "read only"),
                env={**os.environ, "CODEX_HOME": str(home)},
                text=True, capture_output=True, check=False, timeout=20,
            )
            self.assertEqual(result.returncode, 0, result.stderr[-500:])
            for role in ROLES:
                self.assertIn(f"{role}:", result.stdout)


if __name__ == "__main__":
    unittest.main()
