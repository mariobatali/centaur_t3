import contextlib
import io
import json
import os
import re
import stat
import subprocess
import sys
import tempfile
import tomllib
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import MagicMock, patch

from centaur_t3 import bootstrap, hindsight, mcp, paths, rules, skills


REPO_ROOT = Path(__file__).resolve().parent.parent


class PortabilityTests(unittest.TestCase):
    def test_release_diagram_and_repair_routing_are_current(self):
        diagram = ET.parse(REPO_ROOT / "docs" / "architecture.svg")
        labels = set(diagram.getroot().itertext())
        self.assertIn("uv run centaur", labels)
        self.assertNotIn("bootstrap.ps1", labels)
        self.assertTrue(labels & {"sol / opus", "sol · astra / opus"})
        self.assertIn("hydrogen · sol · opus · neon", labels)

        judge = (REPO_ROOT / "skills" / "ams-judge" / "SKILL.md").read_text(encoding="utf-8")
        revise = judge.split("**`REVISE`**:", 1)[1].split("**`BACKTRACK`**:", 1)[0]
        self.assertEqual(re.search(r"`(gpt-[^`]+)`", revise).group(1), "gpt-6.2-sol")

    def test_project_and_lockfile_require_python_312(self):
        project = tomllib.loads((REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        lock = tomllib.loads((REPO_ROOT / "uv.lock").read_text(encoding="utf-8"))
        self.assertEqual(project["project"]["requires-python"], ">=3.12")
        self.assertEqual(lock["requires-python"], ">=3.12")

    def test_core_flow_and_overlays_have_no_windows_user_path_leaks(self):
        flow = (REPO_ROOT / "core" / "FLOW.md").read_text(encoding="utf-8")
        linux_overlay = (REPO_ROOT / "profiles" / "linux-server" / "overlay.md").read_text(encoding="utf-8")
        win_overlay = (REPO_ROOT / "profiles" / "example-windows" / "overlay.md").read_text(encoding="utf-8")
        for label, text in [
            ("core/FLOW.md", flow),
            ("profiles/linux-server/overlay.md", linux_overlay),
            ("profiles/example-windows/overlay.md", win_overlay),
        ]:
            for token in ["C:\\Users", "F:\\", "Z:\\"]:
                self.assertNotIn(token.lower(), text.lower(), f"{label} leaked {token!r}")
        for token in ["SuperCollider", "PowerShell", "pwsh"]:
            self.assertNotIn(token.lower(), flow.lower(), f"core/FLOW.md leaked {token!r}")
            self.assertNotIn(token.lower(), linux_overlay.lower(), f"profiles/linux-server/overlay.md leaked {token!r}")
        self.assertLessEqual(len(flow.encode("utf-8")), 10 * 1024)

    def test_profile_lookup_precedence_and_default_bank(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fake_repo = tmp_path / "repo"
            ext_profiles = tmp_path / "ext_profiles"
            (fake_repo / "core").mkdir(parents=True)
            (fake_repo / "core" / "FLOW.md").write_text("# Core\n", encoding="utf-8")
            (fake_repo / "profiles" / "demo").mkdir(parents=True)
            (fake_repo / "profiles.local" / "demo").mkdir(parents=True)
            (ext_profiles / "demo").mkdir(parents=True)
            (ext_profiles / "demo" / "overlay.md").write_text("Profile dir: {{PROFILE_DIR}}\n", encoding="utf-8")

            with patch.dict(os.environ, {"CENTAUR_PROFILES_DIR": str(ext_profiles)}, clear=False):
                self.assertEqual(paths.get_profile_dir("demo", repo_root=fake_repo), (ext_profiles / "demo").resolve())
                prof, block = rules.compose_rules(profile="demo", repo_root=fake_repo, home=tmp_path)
                self.assertEqual(prof, "demo")
                self.assertIn(str((ext_profiles / "demo").resolve()), block)

            with patch.dict(os.environ, {"CENTAUR_PROFILES_DIR": ""}, clear=False):
                self.assertEqual(paths.get_profile_dir("demo", repo_root=fake_repo), fake_repo / "profiles.local" / "demo")

            with patch.dict(os.environ, {"CENTAUR_HINDSIGHT_BANK": ""}, clear=False):
                self.assertEqual(paths.get_default_bank(), "centaur")
            with patch.dict(os.environ, {"CENTAUR_HINDSIGHT_BANK": "my-custom-bank"}, clear=False):
                self.assertEqual(paths.get_default_bank(), "my-custom-bank")


class RulesTests(unittest.TestCase):
    def test_rules_sync_and_check_omp_only_when_installed(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(paths.shutil, "which", return_value=None):
            home = Path(tmp)
            omp_rules = home / ".omp" / "agent" / "AGENTS.md"
            kwargs = {"profile": "linux-server", "repo_root": REPO_ROOT, "home": home}

            self.assertEqual(rules.sync_rules(**kwargs), 0)
            self.assertEqual(rules.sync_rules(check=True, **kwargs), 0)
            self.assertFalse((home / ".omp").exists())

            (home / ".omp").mkdir()
            self.assertEqual(rules.sync_rules(check=True, **kwargs), 1)
            self.assertFalse(omp_rules.exists())
            self.assertEqual(rules.sync_rules(**kwargs), 0)
            _, expected_block = rules.compose_rules(**kwargs)
            self.assertEqual(omp_rules.read_text(encoding="utf-8"), expected_block + "\n")
            self.assertEqual(rules.sync_rules(check=True, **kwargs), 0)

    def test_rules_replaces_legacy_t3_flow_markers_and_preserves_outside_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            claude_md = home / ".claude" / "CLAUDE.md"
            claude_md.parent.mkdir(parents=True, exist_ok=True)
            claude_md.write_text(
                "# Personal Header\n\n"
                "<!-- T3_FLOW:BEGIN old -->\nOLD BODY\n<!-- T3_FLOW:END -->\n\n"
                "# Personal Footer\n",
                encoding="utf-8",
            )

            rc = rules.sync_rules(check=False, profile="linux-server", repo_root=REPO_ROOT, home=home)
            self.assertEqual(rc, 0)

            updated = claude_md.read_text(encoding="utf-8")
            self.assertIn("# Personal Header", updated)
            self.assertIn("# Personal Footer", updated)
            self.assertNotIn("OLD BODY", updated)
            self.assertNotIn("T3_FLOW:BEGIN", updated)
            self.assertIn("<!-- CENTAUR_T3:BEGIN", updated)
            self.assertIn("<!-- CENTAUR_T3:END -->", updated)
            self.assertIn("Linux Compute Server + OMP", updated)

            self.assertEqual(rules.sync_rules(check=True, profile="linux-server", repo_root=REPO_ROOT, home=home), 0)


class SkillsTests(unittest.TestCase):
    def test_windows_reparse_point_fallback_detects_and_unlinks_junctions(self):
        junction = Path("skill-junction")
        with (
            patch.object(skills.os, "name", "nt"),
            patch.object(skills.os.path, "islink", return_value=False),
            patch.object(skills.os.path, "isjunction", None, create=True),
            patch.object(skills.os, "lstat") as lstat,
            patch.object(skills.os, "rmdir") as rmdir,
        ):
            lstat.return_value.st_file_attributes = stat.FILE_ATTRIBUTE_REPARSE_POINT
            self.assertTrue(skills._is_link_or_junction(junction))
            skills.unlink_non_recursive(junction)
            rmdir.assert_called_once_with(junction)

            lstat.return_value.st_file_attributes = stat.FILE_ATTRIBUTE_DIRECTORY
            self.assertFalse(skills._is_link_or_junction(junction))
            with self.assertRaises(RuntimeError):
                skills.unlink_non_recursive(junction)
            rmdir.assert_called_once()

    def test_skills_sync_check_non_recursive_unlink_and_omp_wiring(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            fake_repo = tmp_path / "repo"
            fake_home = tmp_path / "home"
            (fake_repo / "core").mkdir(parents=True)
            (fake_repo / "skills" / "demo-skill").mkdir(parents=True)
            (fake_repo / "skills" / "demo-skill" / "SKILL.md").write_text(
                "---\nname: demo-skill\n---\n# Demo\n", encoding="utf-8"
            )
            (fake_repo / "skills" / "old-target").mkdir(parents=True)
            sentinel = fake_repo / "skills" / "old-target" / "keep.txt"
            sentinel.write_text("do not delete", encoding="utf-8")

            manifest = {
                "schemaVersion": 4,
                "reposRoot": "../_toolchains/skills/_repos",
                "targets": ["~/.gemini/config/skills"],
                "ompTarget": "~/.omp/agent/skills",
                "skills": [
                    {"name": "demo-skill", "type": "local", "localPath": "skills/demo-skill"},
                ],
            }
            (fake_repo / "core" / "skills.json").write_text(json.dumps(manifest), encoding="utf-8")

            # Create ~/.omp so OMP target is active
            (fake_home / ".omp").mkdir(parents=True)

            # Pre-create a stale link pointing to old-target to verify non-recursive unlink
            gem_skills = fake_home / ".gemini" / "config" / "skills"
            gem_skills.mkdir(parents=True)
            stale_link = gem_skills / "demo-skill"
            skills._create_link(stale_link, (fake_repo / "skills" / "old-target").resolve())

            # Check should detect drift
            self.assertEqual(
                skills.sync_skills(check=True, repo_root=fake_repo, home=fake_home, guard_worktree=False),
                1,
            )

            # Sync should relink without deleting old-target contents and wire OMP
            self.assertEqual(
                skills.sync_skills(check=False, repo_root=fake_repo, home=fake_home, guard_worktree=False),
                0,
            )
            self.assertTrue(sentinel.is_file(), "non-recursive unlink must preserve old target contents")
            self.assertTrue((fake_home / ".omp" / "agent" / "skills" / "demo-skill").exists())
            self.assertEqual(
                skills.sync_skills(check=True, repo_root=fake_repo, home=fake_home, guard_worktree=False),
                0,
            )


class McpTests(unittest.TestCase):
    def test_mcp_wires_present_clients_and_skips_absent(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            url = "http://127.0.0.1:8888/mcp/centaur/"

            # Only Antigravity is always written; Claude/Codex/OMP absent -> skipped
            with patch("centaur_t3.mcp.shutil.which", return_value=None):
                self.assertEqual(mcp.sync_mcp(check=False, url=url, home=home, use_cli=False), 0)
                self.assertTrue((home / ".gemini" / "config" / "mcp_config.json").is_file())
                self.assertFalse((home / ".claude.json").exists())
                self.assertFalse((home / ".codex" / "config.toml").exists())
                self.assertFalse((home / ".omp" / "agent" / "mcp.json").exists())

                # Now create Claude, Codex, and OMP markers
                (home / ".claude.json").write_text("{}\n", encoding="utf-8")
                (home / ".codex").mkdir(parents=True)
                (home / ".codex" / "config.toml").write_text('model = "gpt-6.2-sol"\n', encoding="utf-8")
                (home / ".omp").mkdir(parents=True)

                self.assertEqual(mcp.sync_mcp(check=True, url=url, home=home, use_cli=False), 1)
                self.assertEqual(mcp.sync_mcp(check=False, url=url, home=home, use_cli=False), 0)
                self.assertEqual(mcp.sync_mcp(check=True, url=url, home=home, use_cli=False), 0)

                omp_data = json.loads((home / ".omp" / "agent" / "mcp.json").read_text(encoding="utf-8"))
                self.assertEqual(omp_data["mcpServers"]["hindsight"]["url"], url)
                codex_text = (home / ".codex" / "config.toml").read_text(encoding="utf-8")
                self.assertIn("[mcp_servers.hindsight]", codex_text)


class HindsightTests(unittest.TestCase):
    def test_node_count_cache_is_port_and_bank_specific_and_migrates_legacy_scalar(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(hindsight.urllib.request, "urlopen") as urlopen:
            h_root = Path(tmp)
            cache_file = h_root / "hindsight.nodecount.json"
            legacy_file = h_root / "hindsight.nodecount.txt"
            legacy_file.write_text("300", encoding="utf-8")
            urlopen.return_value.__enter__.return_value.read.return_value = b'{"total_nodes":250}'
            self.assertEqual(hindsight.get_bank_node_count(8888, "bank-a", h_root, persist=True), 250)
            self.assertEqual(json.loads(cache_file.read_text(encoding="utf-8")), {"8888:bank-a": 250})
            self.assertFalse(legacy_file.exists())

            urlopen.side_effect = OSError("offline")
            self.assertEqual(hindsight.get_bank_node_count(8888, "bank-a", h_root), 250)
            self.assertEqual(hindsight.get_bank_node_count(8888, "bank-b", h_root), 0)
            self.assertEqual(hindsight.get_bank_node_count(9999, "bank-a", h_root), 0)

    def test_status_reads_live_count_without_writing_cache(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(hindsight.urllib.request, "urlopen") as urlopen:
            home = Path(tmp)
            h_root = home / "hindsight"
            h_root.mkdir()
            urlopen.return_value.__enter__.return_value.read.return_value = b'{"total_nodes":250}'
            with contextlib.redirect_stdout(io.StringIO()) as output:
                self.assertEqual(hindsight.run_hindsight("status", toolchains_root=home, home=home, bank="bank-a"), 0)
            self.assertIn("auto-ON (250/200 facts)", output.getvalue())
            self.assertEqual(list(h_root.iterdir()), [])

    def test_posix_stop_verifies_console_script_and_keeps_state_if_termination_fails(self):
        for recorded, kill_fails in [(False, False), (True, False), (True, True)]:
            with self.subTest(recorded=recorded, kill_fails=kill_fails), tempfile.TemporaryDirectory() as tmp:
                base = Path(tmp).resolve()
                root = base / "hindsight"
                script = root / ".venv" / "bin" / "hindsight-api"
                script.parent.mkdir(parents=True)
                script.touch()
                pid_file = root / "hindsight.pid"
                if recorded:
                    pid_file.write_text("42", encoding="utf-8")
                config_file = root / "hindsight.config.json"
                config_file.write_text("{}", encoding="utf-8")
                proc = base / "proc"
                executables = {42: "/usr/bin/python3", 43: "/bin/sh", 44: "/usr/bin/python3", 45: "/usr/bin/python3"}
                commands = {
                    42: ["/usr/bin/python3", str(script)],
                    43: ["/bin/sh", "-c", "# hindsight-api"],
                    44: ["/usr/bin/python3", "another-script.py", str(script)],
                    45: ["/usr/bin/python3", "-c", str(script)],
                }
                for pid, argv in commands.items():
                    process_dir = proc / str(pid)
                    process_dir.mkdir(parents=True)
                    (process_dir / "cmdline").write_bytes(os.fsencode("\0".join([*argv, ""])))

                def readlink(path):
                    try:
                        return executables[int(path.parent.name)]
                    except KeyError as exc:
                        raise FileNotFoundError(path) from exc

                def terminate(pid):
                    if not kill_fails:
                        del executables[pid]

                with (
                    patch.object(hindsight.os, "name", "posix"),
                    patch.object(hindsight.os, "readlink", side_effect=readlink),
                    patch.object(hindsight, "_PROC_ROOT", proc),
                    patch.object(hindsight, "get_hindsight_root", return_value=root),
                    patch.object(hindsight, "_controller_lock", return_value=contextlib.nullcontext()),
                    patch.object(hindsight, "get_bank_node_count", return_value=0),
                    patch.object(hindsight, "_terminate_pid_tree", side_effect=terminate) as kill,
                ):
                    self.assertEqual(hindsight._find_owned_pids(root), [42])
                    self.assertEqual(hindsight.run_hindsight("stop", repo_root=base, home=base), int(kill_fails))
                    kill.assert_called_once_with(42)
                self.assertEqual(pid_file.exists(), kill_fails)
                self.assertEqual(config_file.exists(), kill_fails)

    def test_windows_ollama_launch_uses_user_flash_attention_setting_and_detaches(self):
        registry = MagicMock(REG_SZ=1, REG_EXPAND_SZ=2)
        name = "OLLAMA_FLASH_ATTENTION"
        cases = [
            ({}, [("1", registry.REG_SZ)], {name: "1"}),
            ({name: ""}, [("1", registry.REG_SZ)], {name: "1"}),
            ({name: "0"}, [], {name: "0"}),
            ({}, [FileNotFoundError()], {}),
        ]

        for process_env, registry_values, expected in cases:
            registry.QueryValueEx.side_effect = registry_values
            with self.subTest(process_env=process_env), patch.dict(os.environ, process_env, clear=True), patch.dict(
                "sys.modules", {"winreg": registry}
            ), patch.object(hindsight.os, "name", "nt"), patch.object(
                subprocess, "DETACHED_PROCESS", 0x0008, create=True
            ), patch.object(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x0200, create=True), patch.object(
                hindsight, "test_http_ok", side_effect=[False, True]
            ), patch.object(hindsight, "find_ollama_exe", return_value="ollama.exe"), patch.object(
                hindsight.time, "sleep"
            ), patch.object(subprocess, "Popen") as popen:
                hindsight.ensure_ollama_running("8192")
                popen.assert_called_once_with(
                    ["ollama.exe", "serve"],
                    env={"OLLAMA_CONTEXT_LENGTH": "8192", **expected},
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=0x0208,
                )

    def test_posix_ollama_launch_keeps_backend_and_starts_new_session(self):
        with patch.dict(os.environ, {"OLLAMA_FLASH_ATTENTION": "1"}, clear=True), patch.object(
            hindsight.os, "name", "posix"
        ), patch.object(hindsight, "_apply_windows_ollama_user_env") as user_env, patch.object(
            hindsight, "test_http_ok", side_effect=[False, True]
        ), patch.object(hindsight, "find_ollama_exe", return_value="ollama"), patch.object(
            hindsight.time, "sleep"
        ), patch.object(subprocess, "Popen") as popen:
            hindsight.ensure_ollama_running()
            user_env.assert_not_called()
            popen.assert_called_once_with(
                ["ollama", "serve"],
                env={"OLLAMA_CONTEXT_LENGTH": "16384", "OLLAMA_FLASH_ATTENTION": "1"},
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )

    def test_reflect_timeout_records_windows_default_and_operator_overrides(self):
        reflect = "HINDSIGHT_API_REFLECT_LLM_TIMEOUT"
        global_timeout = "HINDSIGHT_API_LLM_TIMEOUT"
        cases = [
            ("nt", {}, "60"),
            ("nt", {global_timeout: "90"}, "90"),
            ("nt", {reflect: "45", global_timeout: "90"}, "45"),
            ("posix", {}, None),
        ]
        for platform, settings, expected in cases:
            with self.subTest(platform=platform, settings=settings), patch.object(
                hindsight.os, "name", platform
            ), patch.dict(os.environ, settings, clear=True):
                config = hindsight.build_launch_config("gemma4:12b", 8888, "centaur", False)
                self.assertEqual(config.get("reflect_llm_timeout"), expected)

    def test_observations_threshold_flip_and_fingerprint_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            h_root = Path(tmp)
            cfg_file = h_root / "hindsight.config.json"

            cfg_off = hindsight.build_launch_config("gemma4:12b", 8888, "centaur", 199 >= 200)
            cfg_on = hindsight.build_launch_config("gemma4:12b", 8888, "centaur", 200 >= 200)
            self.assertEqual(cfg_off["enable_observations"], "false")
            self.assertEqual(cfg_on["enable_observations"], "true")

            cfg_file.write_text(hindsight.serialize_config(cfg_off), encoding="utf-8")
            self.assertTrue(hindsight.check_config_fingerprint(cfg_file, cfg_off)[0])
            self.assertFalse(hindsight.check_config_fingerprint(cfg_file, cfg_on)[0])

    def test_pid_verification_skips_non_hindsight_pids(self):
        with tempfile.TemporaryDirectory() as tmp:
            h_root = Path(tmp) / "hindsight"
            other_exe = str(Path(tmp) / "other" / "python.exe")
            with patch("centaur_t3.hindsight._get_process_executable", return_value=other_exe), patch(
                "centaur_t3.hindsight._terminate_pid_tree"
            ) as kill_mock:
                stopped = hindsight.stop_verified_pid(12345, h_root)
                self.assertFalse(stopped)
                kill_mock.assert_not_called()


class BootstrapTests(unittest.TestCase):
    def test_cli_check_prints_success_to_cp1252_stdout(self):
        script = """
import sys
from unittest.mock import patch
from centaur_t3 import bootstrap, cli

assert sys.stdout.encoding == 'cp1252'
assert sys.flags.utf8_mode == 0
with (
    patch.object(bootstrap.shutil, 'which', return_value='available'),
    patch.object(bootstrap.rules, 'sync_rules', return_value=0),
    patch.object(bootstrap.skills, 'sync_skills', return_value=0),
    patch.object(bootstrap.hindsight, 'find_ollama_exe', return_value=None),
):
    raise SystemExit(cli.main(['check', '--profile', 'core', '--skip-hindsight']))
"""
        env = {**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
        result = subprocess.run(
            [sys.executable, "-"], input=script, capture_output=True, encoding="cp1252", env=env, cwd=REPO_ROOT,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stderr, "")
        self.assertIn("All checks passed", result.stdout)

    def test_bootstrap_check_reports_missing_git_and_continues_the_audit(self):
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()) as output:
            home = Path(tmp)
            with (
                patch.object(bootstrap.shutil, "which", return_value=None),
                patch.object(bootstrap.hindsight, "find_ollama_exe", return_value=None),
                patch.object(bootstrap.hindsight, "test_http_ok", return_value=False),
                patch.object(skills.subprocess, "run", side_effect=FileNotFoundError("git")) as run,
            ):
                rc = bootstrap.run_bootstrap(check=True, profile="core", repo_root=REPO_ROOT,
                                             home=home, toolchains_root=home)
                run.assert_called_once()
            self.assertEqual(rc, 1)
            report = output.getvalue()
            self.assertIn("MISSING   git not found on PATH", report)
            self.assertIn("Bootstrap check found issues: git missing, global rules drift, skills drift", report)
            self.assertIn("hindsight server down", report)
            self.assertNotIn("Traceback", report)

    def test_bootstrap_check_aggregates_failures_and_exits_nonzero(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            t_root = Path(tmp) / "_toolchains"
            with patch("centaur_t3.bootstrap.rules.sync_rules", return_value=1), patch(
                "centaur_t3.bootstrap.skills.sync_skills", return_value=1
            ), patch("centaur_t3.bootstrap.mcp.sync_mcp", return_value=1), patch(
                "centaur_t3.bootstrap.hindsight.test_http_ok", return_value=False
            ), patch("centaur_t3.bootstrap.hindsight.find_ollama_exe", return_value=None), patch(
                "centaur_t3.bootstrap.hindsight.run_hindsight", return_value=0
            ):
                rc = bootstrap.run_bootstrap(
                    check=True,
                    profile="linux-server",
                    repo_root=REPO_ROOT,
                    home=home,
                    toolchains_root=t_root,
                )
                self.assertEqual(rc, 1)


if __name__ == "__main__":
    unittest.main()
