"""Behavioral regression tests; all filesystem writes stay in temporary fixtures."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from datetime import timedelta
from types import SimpleNamespace
import unittest
from unittest.mock import patch

TOOLS = Path(__file__).resolve().parents[1]


def load(name):
    spec = importlib.util.spec_from_file_location(name, TOOLS / (name + '.py'))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Isolated(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.base = Path(self.temporary.name).resolve()
        self.addCleanup(self.temporary.cleanup)
        # Verify the directory used for recursive fixture cleanup.
        self.assertEqual(self.base.parent, Path(tempfile.gettempdir()).resolve())

    def inventory(self, base):
        return {str(p.relative_to(base)): p.read_bytes() for p in base.rglob('*') if p.is_file()}


class SkillInventoryTests(unittest.TestCase):
    def test_all_maintenance_tools_cover_published_skills(self):
        root = TOOLS.parents[1]
        published = {entry.parent.name for entry in root.glob("zion-*/SKILL.md")}
        self.assertIn("zion-novel", published)
        for tool in ("skill_guard", "skill_lint", "sync_skills"):
            with self.subTest(tool=tool):
                self.assertCountEqual(load(tool).SKILLS, published)


class ModelCatalogTests(unittest.TestCase):
    def test_image_default_is_a_family_and_preserves_video_default(self):
        builder = load("model_catalog")
        catalog = json.loads((TOOLS / "model_catalog.json").read_text(encoding="utf-8"))
        self.assertEqual(catalog["defaults"], {"image": "gpt25", "video": "seedance"})
        ids = catalog["image"]["gpt25"]["ids"]
        self.assertNotIn("gpt-image-2.5", ids)
        for variant in ("sunburst", "flare"):
            self.assertIn("gpt-image-2.5-" + variant, ids)
            self.assertIn("gpt-image-2.5-" + variant + "-2026-09-08", ids)
        for skill in ("zion-assets", "zion-qa"):
            self.assertIn("**图像默认 GPT Image 2.5**", builder.table(catalog, skill))
        self.assertNotIn("图像默认", builder.table(catalog, "zion-storyboard"))

    def test_midjourney_version_is_scoped_to_explicit_choice(self):
        builder = load("model_catalog")
        catalog = json.loads((TOOLS / "model_catalog.json").read_text(encoding="utf-8"))
        self.assertEqual(catalog["image"]["mj"]["preferred_version"], "V9")
        for skill in ("zion-assets", "zion-qa"):
            table = builder.table(catalog, skill)
            self.assertNotIn("图像默认 Midjourney", table)
            self.assertIn("V9", next(row for row in table.splitlines() if "Midjourney" in row))

    def test_image_tables_omit_retired_model_and_dated_snapshots(self):
        builder = load("model_catalog")
        catalog = json.loads((TOOLS / "model_catalog.json").read_text(encoding="utf-8"))
        self.assertNotIn("gpt2", catalog["image"])
        for skill in ("zion-assets", "zion-qa"):
            table = builder.table(catalog, skill)
            self.assertNotIn("`gpt-image-2`", table)
            self.assertNotIn("-2026-09-08", table)
            self.assertIn("`gpt-image-2.5-sunburst`", table)
            self.assertIn("`gpt-image-2.5-flare`", table)

    def test_one_video_row_per_family_keeps_independent_qa_limits(self):
        builder = load("model_catalog")
        catalog = json.loads((TOOLS / "model_catalog.json").read_text(encoding="utf-8"))
        for model in catalog["video"].values():
            if model.get("variant_of"):
                parent = catalog["video"][model["variant_of"]]
                self.assertNotIn("variant_of", parent)
        for skill in ("zion-qa", "zion-storyboard"):
            table = builder.table(catalog, skill)
            magi = [line for line in table.splitlines() if line.startswith("| [MAGI-2")]
            self.assertEqual(len(magi), 1)
            self.assertIn("[MAGI-2]", magi[0])
            if skill == "zion-qa":
                self.assertRegex(table, r"\[MAGI-2 Preview\].*固定 10 秒")
                self.assertRegex(table, r"\[MAGI-2 \(SandBase\)\].*4–30 秒")

    def test_published_tables_match_catalog(self):
        builder = load("model_catalog")
        catalog = json.loads((TOOLS / "model_catalog.json").read_text(encoding="utf-8"))
        for skill in builder.FILES:
            for path, expected in builder.outputs(catalog, skill):
                with self.subTest(path=path):
                    self.assertEqual(path.read_bytes(), expected.encode("utf-8"))


class SyncTests(Isolated):
    def setUp(self):
        super().setUp()
        self.sync = load('sync_skills')
        self.source = self.base / 'source'
        self.targets = {name: self.base / name for name in ('codex', 'antigravity')}
        for skill in self.sync.SKILLS:
            src = self.source / skill
            src.mkdir(parents=True)
            (src / 'SKILL.md').write_text('new entry', encoding='utf-8')
            (src / 'reference.md').write_text('new reference', encoding='utf-8')
            for target in self.targets.values():
                dst = target / skill
                dst.mkdir(parents=True)
                (dst / 'SKILL.md').write_text('installed entry', encoding='utf-8')
                (dst / 'obsolete.md').write_text('obsolete reference', encoding='utf-8')
        self.sync.ROOT = str(self.source)
        self.sync.TARGETS = {k: str(v) for k, v in self.targets.items()}

    def run_sync(self, *args):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return self.sync.main(list(args))

    def test_invalid_arguments_never_modify_installations(self):
        before = self.inventory(self.base)
        for args in (['--drry'], ['--dr'], ['--target'], ['--target', 'unknown'], ['--tar', 'codex']):
            with self.subTest(args=args), self.assertRaises(SystemExit) as result:
                self.run_sync(*args)
            self.assertEqual(result.exception.code, 2)
            self.assertEqual(before, self.inventory(self.base))

    def test_missing_source_never_deletes_installed_files(self):
        before = self.inventory(self.base)
        self.sync.ROOT = str(self.base / 'missing')
        self.assertNotEqual(self.run_sync('--target', 'codex'), 0)
        self.assertEqual(before, self.inventory(self.base))

    def test_missing_later_skill_entry_blocks_entire_sync(self):
        (self.source / self.sync.SKILLS[-1] / 'SKILL.md').unlink()
        before = self.inventory(self.base)
        self.assertNotEqual(self.run_sync(), 0)
        self.assertEqual(before, self.inventory(self.base))

    def test_empty_entry_blocks_entire_sync(self):
        (self.source / self.sync.SKILLS[-1] / 'SKILL.md').write_text('  ', encoding='utf-8')
        before = self.inventory(self.base)
        self.assertNotEqual(self.run_sync(), 0)
        self.assertEqual(before, self.inventory(self.base))

    def test_source_read_error_blocks_entire_sync(self):
        before = self.inventory(self.base)
        walk = self.sync.walk
        def fail_on_last(path):
            if str(path).endswith(self.sync.SKILLS[-1]):
                raise PermissionError('fixture unreadable')
            return walk(path)
        with patch.object(self.sync, 'walk', fail_on_last):
            self.assertNotEqual(self.run_sync(), 0)
        self.assertEqual(before, self.inventory(self.base))

    def test_dry_run_never_adds_overwrites_or_deletes(self):
        before = self.inventory(self.base)
        self.assertEqual(self.run_sync('--dry'), 0)
        self.assertEqual(before, self.inventory(self.base))

    def test_require_all_checks_every_selected_target_before_writes(self):
        missing = self.targets['antigravity'] / self.sync.SKILLS[-1]
        missing.rename(self.base / 'uninstalled')
        before = self.inventory(self.base)
        self.assertNotEqual(self.run_sync('--require-all', '--dry'), 0)
        self.assertNotEqual(self.run_sync('--require-all'), 0)
        self.assertEqual(before, self.inventory(self.base))
        self.assertEqual(self.run_sync('--target', 'codex', '--require-all'), 0)
        self.assertEqual(self.run_sync('--target', 'antigravity'), 0)
        self.assertFalse(missing.exists())

    def test_require_all_rejects_partial_installation(self):
        (self.targets['codex'] / 'zion-novel' / 'SKILL.md').unlink()
        before = self.inventory(self.base)
        self.assertNotEqual(self.run_sync('--target', 'codex', '--require-all'), 0)
        self.assertEqual(before, self.inventory(self.base))

    def test_sync_does_not_publish_or_remove_client_metadata(self):
        for skill in self.sync.SKILLS:
            (self.source / skill / '_user_meta.json').write_bytes(b'source')
        local = self.targets['codex'] / 'zion-qa' / '_user_meta.json'
        local.write_bytes(b'local')
        self.assertEqual(self.run_sync('--target', 'codex'), 0)
        self.assertEqual(local.read_bytes(), b'local')
        self.assertEqual(list(self.targets['codex'].rglob('_user_meta.json')), [local])
        (self.source / 'zion-qa' / '_user_meta.json').unlink()
        self.assertEqual(self.run_sync('--target', 'codex'), 0)
        self.assertEqual(local.read_bytes(), b'local')

    def test_selected_target_mirrors_and_other_target_stays_unchanged(self):
        other = self.inventory(self.targets['antigravity'])
        self.assertEqual(self.run_sync('--target=codex'), 0)
        self.assertEqual(self.inventory(self.source), self.inventory(self.targets['codex']))
        self.assertEqual(other, self.inventory(self.targets['antigravity']))

    def test_missing_referenced_subtree_does_not_delete_installed_rules(self):
        skill = self.sync.SKILLS[-1]
        (self.source/skill/'SKILL.md').write_text('[规则](references/rules.md)', encoding='utf-8')
        for target in self.targets.values():
            rules = target/skill/'references/rules.md'
            rules.parent.mkdir()
            rules.write_text('keep installed rules', encoding='utf-8')
        before = self.inventory(self.base)
        self.assertNotEqual(self.run_sync(), 0)
        self.assertEqual(before, self.inventory(self.base))

    def test_missing_nested_reference_blocks_sync(self):
        (self.source/self.sync.SKILLS[-1]/'reference.md').write_text('[更多](missing.md)', encoding='utf-8')
        before = self.inventory(self.base)
        self.assertNotEqual(self.run_sync(), 0)
        self.assertEqual(before, self.inventory(self.base))

    def test_missing_entry_script_blocks_sync(self):
        (self.source/self.sync.SKILLS[-1]/'SKILL.md').write_text('python scripts/missing.py input.json', encoding='utf-8')
        before = self.inventory(self.base)
        self.assertNotEqual(self.run_sync(), 0)
        self.assertEqual(before, self.inventory(self.base))

    def test_invalid_markdown_encoding_blocks_sync(self):
        (self.source/self.sync.SKILLS[-1]/'reference.md').write_bytes(b'\xff\xfe')
        before = self.inventory(self.base)
        self.assertNotEqual(self.run_sync(), 0)
        self.assertEqual(before, self.inventory(self.base))

    def test_external_and_same_file_links_are_allowed(self):
        (self.source/self.sync.SKILLS[-1]/'SKILL.md').write_text('# Entry\n[本站](#entry) [外部](https://example.org/rules)', encoding='utf-8')
        self.assertEqual(self.run_sync('--target', 'codex'), 0)

    def test_repository_sources_pass_preflight(self):
        self.sync.ROOT = str(TOOLS.parents[1])
        self.assertEqual(self.run_sync('--dry'), 0)


class HostTargetTests(Isolated):
    """Run the installed CLI paths without using the developer's home."""
    def setUp(self):
        super().setUp()
        self.root = TOOLS.parents[1]
        self.install = self.root / 'install.py'
        self.sync = TOOLS / 'sync_skills.py'
        self.codex = self.base / '.agents/skills'
        self.ag = self.base / '.gemini/config/skills'
        self.cli = self.base / '.gemini/antigravity-cli/skills'
        self.old = self.base / '.workbuddy/skills'
        self.names = sorted(p.parent.name for p in self.root.glob('zion-*/SKILL.md'))
        self.env = dict(os.environ, HOME=str(self.base), USERPROFILE=str(self.base),
                        CODEX_HOME=str(self.base / '.codex'), PYTHONUTF8='1')
        self.old.mkdir(parents=True)
        (self.old / 'zion-assets').mkdir()
        (self.old / 'zion-assets/SKILL.md').write_bytes(b'previous host')

    def invoke(self, script, *args, code=0):
        result = subprocess.run([sys.executable, '-B', str(script), *args], cwd=self.base,
                                env=self.env, capture_output=True, encoding='utf-8', timeout=30)
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        return result.stdout

    def test_antigravity_install_and_reinstall_only_touch_its_own_skills(self):
        before = self.inventory(self.old)
        out = self.invoke(self.install, '--target', 'antigravity')
        self.assertEqual(out.count('Installed:'), len(self.names))
        sync = load('sync_skills')
        for name in self.names:
            expected = {rel: Path(file).read_bytes()
                        for rel, file in sync.walk(str(self.root / name)).items()}
            self.assertEqual(self.inventory(self.ag / name), expected)
        self.assertIn('up to date', self.invoke(self.install, '--target', 'antigravity'))
        self.assertIn('added=0 updated=0 removed=0', self.invoke(
            self.sync, '--target', 'antigravity', '--dry', '--require-all'))
        self.assertFalse(self.cli.exists())
        self.assertFalse(self.codex.exists())
        self.assertEqual(before, self.inventory(self.old))

    def test_old_target_is_rejected_without_writes(self):
        before = self.inventory(self.base)
        for script in (self.install, TOOLS / 'install_skills.py', self.sync):
            self.invoke(script, '--target', 'workbuddy', code=2)
        self.assertEqual(before, self.inventory(self.base))

    def test_cli_is_opt_in_and_default_sync_ignores_previous_host(self):
        before = self.inventory(self.old)
        for target in ('codex', 'antigravity', 'antigravity-cli'):
            self.invoke(self.install, '--target', target)
        for folder in (self.cli, self.ag, self.codex):
            (folder / 'zion-qa/SKILL.md').write_bytes(b'changed')
        self.assertIn('updated=2', self.invoke(self.sync, '--require-all'))
        self.assertEqual((self.cli / 'zion-qa/SKILL.md').read_bytes(), b'changed')
        self.assertIn('updated=1', self.invoke(self.sync, '--target', 'antigravity-cli'))
        for folder in (self.cli, self.ag, self.codex):
            self.assertEqual((folder / 'zion-qa/SKILL.md').read_bytes(),
                             (self.root / 'zion-qa/SKILL.md').read_bytes())
        self.assertEqual(before, self.inventory(self.old))

    def test_codex_legacy_migration_does_not_claim_antigravity(self):
        self.invoke(self.install, '--target', 'antigravity')
        before = self.inventory(self.ag)
        self.env['CODEX_HOME'] = str(self.ag.parent)
        old = self.base / '.codex/skills/zion-qa'
        old.mkdir(parents=True)
        (old / 'SKILL.md').write_bytes(b'codex legacy')
        self.invoke(self.install, '--target', 'codex')
        self.assertFalse(old.exists())
        self.assertEqual(self.inventory(self.ag), before)
        self.assertTrue((self.codex / 'zion-qa/SKILL.md').is_file())
        old_inventory = self.inventory(self.old)
        self.env['CODEX_HOME'] = str(self.old.parent)
        self.invoke(self.install, '--target', 'codex')
        self.assertEqual(old_inventory, self.inventory(self.old))

    def test_linked_skill_stops_sync_before_writing_either_host(self):
        self.invoke(self.install, '--target', 'codex')
        self.ag.mkdir(parents=True)
        linked = self.ag / self.names[-1]
        try:
            linked.symlink_to(self.codex / self.names[-1], target_is_directory=True)
        except OSError as error:
            self.skipTest(str(error))
        (self.codex / self.names[0] / 'SKILL.md').write_bytes(b'keep local copy')
        before = self.inventory(self.codex)
        self.invoke(self.sync, code=1)
        self.invoke(self.install, '--target', 'antigravity', code=1)
        self.assertEqual(before, self.inventory(self.codex))
        self.assertTrue(linked.is_symlink())


class InstallTests(Isolated):
    def setUp(self):
        super().setUp()
        with patch.dict(sys.modules, {'sync_skills': load('sync_skills')}):
            self.installer = load('install_skills')
        self.installer.ROOT = self.base / 'source'
        self.primary = self.base / 'current' / 'skills'
        self.legacy = self.base / 'old' / 'skills'
        self.legacy.mkdir(parents=True)
        for name in self.installer.SKILLS:
            source = self.installer.ROOT / name
            source.mkdir(parents=True)
            (source / 'SKILL.md').write_text(f'---\nname: {name}\n---\n', encoding='utf-8')
            (source / '_user_meta.json').write_bytes(b'source')

    def install_fixture(self):
        with patch.object(self.installer, 'target_roots', return_value=(self.primary, [self.legacy])), \
                contextlib.redirect_stdout(io.StringIO()):
            self.installer.install('codex')

    def test_installer_preserves_local_metadata_without_triggering_reinstalls(self):
        self.install_fixture()
        self.assertEqual(list(self.primary.rglob('_user_meta.json')), [])
        skill = self.primary / 'zion-qa'
        local = skill / '_user_meta.json'
        local.write_bytes(b'current')
        (skill / 'SKILL.md').write_text('outdated', encoding='utf-8')
        self.install_fixture()
        self.assertEqual(local.read_bytes(), b'current')
        self.assertEqual((skill / 'SKILL.md').read_bytes(),
                         (self.installer.ROOT / 'zion-qa' / 'SKILL.md').read_bytes())
        with patch.object(self.installer.shutil, 'copy2', side_effect=AssertionError('unexpected copy')):
            self.install_fixture()

    def test_legacy_metadata_migrates_and_current_copy_takes_precedence(self):
        for name in ('zion-qa', 'zion-novel'):
            old = self.legacy / name
            old.mkdir()
            (old / '_user_meta.json').write_bytes(b'legacy')
        current = self.primary / 'zion-qa'
        current.mkdir(parents=True)
        (current / '_user_meta.json').write_bytes(b'current')
        self.install_fixture()
        self.assertEqual((current / '_user_meta.json').read_bytes(), b'current')
        self.assertEqual((self.primary / 'zion-novel' / '_user_meta.json').read_bytes(), b'legacy')


RUNNER = '''
import importlib.util, pathlib, sys, time
spec = importlib.util.spec_from_file_location('guard_child', sys.argv[1])
guard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(guard)
guard.LOCK_DIR = sys.argv[2]
ready, go = sys.argv[3:5]
if ready != '-':
    pathlib.Path(ready).write_text('ready')
if go != '-':
    deadline = time.monotonic() + 10
    while not pathlib.Path(go).exists():
        if time.monotonic() > deadline:
            raise RuntimeError('test rendezvous timed out')
        time.sleep(.01)
sys.argv = [sys.argv[1]] + sys.argv[5:]
raise SystemExit(guard.main())
'''


class GuardTests(Isolated):
    def setUp(self):
        super().setUp()
        self.guard = load('skill_guard')
        self.guard.LOCK_DIR = str(self.base / 'locks')
        self.guard.STATE_DIR = str(self.base / 'state')
        self.guard.ROOT = str(self.base)
        self.skill = 'zion-storyboard'

    def baseline_cli(self, *args):
        output = io.StringIO()
        with patch.object(sys, 'argv', ['guard', *args]), contextlib.redirect_stdout(output), \
                contextlib.redirect_stderr(output):
            return self.guard.main(), output.getvalue()

    def test_session_baselines_are_independent_and_do_not_fall_back(self):
        entry = self.base / self.skill / 'SKILL.md'
        entry.parent.mkdir()
        entry.write_bytes(b'original')
        self.assertEqual(self.baseline_cli('snapshot', '--by', 'A', '--session', 'one')[0], 0)
        entry.write_bytes(b'changed')
        self.assertEqual(self.baseline_cli('snapshot', '--by', 'B', '--session', 'two')[0], 0)
        self.assertEqual(self.baseline_cli('snapshot', '--by', 'legacy')[0], 0)
        self.assertIn('~ zion-storyboard/SKILL.md', self.baseline_cli('check', '--session', 'one')[1])
        self.assertNotIn('SKILL.md', self.baseline_cli('check', '--session', 'two')[1])
        self.assertIn('by legacy', self.baseline_cli('check')[1])
        self.assertNotEqual(self.baseline_cli('check', '--session', 'missing')[0], 0)

    def test_session_id_cannot_escape_state_directory_or_be_blank(self):
        self.assertNotEqual(self.baseline_cli('snapshot', '--session', '  ')[0], 0)
        session = '../../../name:with/separators'
        self.assertEqual(self.baseline_cli('snapshot', '--session', session)[0], 0)
        self.assertEqual(self.baseline_cli('check', '--session', session)[0], 0)
        self.assertEqual(Path(self.guard.baseline_path(session)).parent, self.base / 'state')

    def args(self, session='session-a', **kwargs):
        values = dict(skill=self.skill, owner='codex', session=session, intent='fixture', ttl=180, force=False)
        values.update(kwargs)
        return SimpleNamespace(**values)

    def quiet(self, func, args):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            return func(args)

    def acquire(self, session='session-a', **kwargs):
        return self.quiet(self.guard.cmd_acquire, self.args(session, **kwargs))

    def release(self, session='session-a', **kwargs):
        return self.quiet(self.guard.cmd_release, self.args(session, **kwargs))

    def start_child(self, session, ready='-', go='-', force=False):
        cmd = [sys.executable, '-B', '-X', 'utf8', '-c', RUNNER, str(TOOLS / 'skill_guard.py'), self.guard.LOCK_DIR, str(ready), str(go), 'acquire', self.skill, '--owner', 'codex', '--session', session]
        if force:
            cmd.append('--force')
        child = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding='utf-8')
        def stop():
            if child.poll() is None:
                child.kill()
            child.communicate(timeout=10)
        self.addCleanup(stop)
        return child

    def wait_ready(self, *paths):
        deadline = time.monotonic() + 8
        while not all(p.exists() for p in paths):
            self.assertLess(time.monotonic(), deadline, 'child did not reach rendezvous')
            time.sleep(.01)

    def test_same_tool_different_sessions_cannot_share_lease(self):
        self.assertEqual(self.acquire(), 0)
        self.assertNotEqual(self.acquire('session-b'), 0)
        self.assertEqual(self.guard.read_lease(self.skill)['session_id'], 'session-a')

    def test_same_session_can_renew_and_release(self):
        self.assertEqual(self.acquire(), 0)
        self.assertEqual(self.acquire(ttl=90), 0)
        self.assertEqual(self.guard.read_lease(self.skill)['ttl_minutes'], 90)
        self.assertEqual(self.release(), 0)
        self.assertIsNone(self.guard.read_lease(self.skill))

    def test_wrong_session_or_owner_cannot_release(self):
        self.assertEqual(self.acquire(), 0)
        self.assertNotEqual(self.release('session-b'), 0)
        self.assertNotEqual(self.release(owner='antigravity'), 0)
        self.assertIsNotNone(self.guard.read_lease(self.skill))

    def test_expired_lease_can_be_taken_over_and_records_sessions(self):
        self.acquire()
        lock = self.guard.read_lease(self.skill)
        lock['since'] = (self.guard.now() - timedelta(minutes=200)).isoformat()
        self.guard.write_json(self.guard.lock_path(self.skill), lock)
        self.assertEqual(self.acquire('session-b'), 0)
        event = self.guard.read_lease(self.skill)['history'][-1]
        self.assertEqual((event['event'], event['from_session'], event['by_session']), ('stale-takeover', 'session-a', 'session-b'))

    def test_force_takeover_invalidates_previous_session(self):
        self.acquire()
        self.assertEqual(self.acquire('session-b', force=True), 0)
        self.assertNotEqual(self.release(), 0)
        self.assertEqual(self.release('session-b'), 0)

    def test_corrupt_lease_is_not_treated_as_available(self):
        path = Path(self.guard.lock_path(self.skill))
        path.parent.mkdir()
        for value in ('{broken', '{}', 'null'):
            with self.subTest(value=value):
                path.write_text(value, encoding='utf-8')
                self.assertNotEqual(self.acquire(), 0)
                self.assertNotEqual(self.release(), 0)
                self.assertEqual(path.read_text(encoding='utf-8'), value)

    def test_legacy_lease_is_not_renewed_by_owner_name_only(self):
        self.acquire()
        lock = self.guard.read_lease(self.skill)
        lock.pop('session_id')
        self.guard.write_json(self.guard.lock_path(self.skill), lock)
        self.assertNotEqual(self.acquire(), 0)
        self.assertNotEqual(self.release(), 0)

    def test_nonpositive_ttl_does_not_create_a_lease(self):
        for ttl in (0, -1):
            self.assertNotEqual(self.acquire(ttl=ttl), 0)
        self.assertFalse(Path(self.guard.lock_path(self.skill)).exists())

    def test_two_processes_have_exactly_one_winner(self):
        ready_a, ready_b, go = (self.base / name for name in ('ready-a', 'ready-b', 'go'))
        children = [self.start_child('session-a', ready_a, go), self.start_child('session-b', ready_b, go)]
        self.wait_ready(ready_a, ready_b)
        go.write_text('go')
        outputs = [child.communicate(timeout=12) for child in children]
        self.assertEqual(sorted(child.returncode for child in children), [0, 1], outputs)
        self.assertIn(self.guard.read_lease(self.skill)['session_id'], ('session-a', 'session-b'))

    def test_os_mutex_cannot_be_bypassed_even_with_force(self):
        with self.guard.skill_mutex(self.skill):
            child = self.start_child('session-b', force=True)
            output = child.communicate(timeout=12)
            self.assertNotEqual(child.returncode, 0, output)
            self.assertFalse(Path(self.guard.lock_path(self.skill)).exists())
        self.assertEqual(self.acquire(), 0)

    def test_failed_atomic_replace_preserves_previous_lease(self):
        self.acquire()
        before = Path(self.guard.lock_path(self.skill)).read_bytes()
        with patch.object(self.guard.os, 'replace', side_effect=PermissionError('fixture')):
            self.assertNotEqual(self.acquire(ttl=90), 0)
        self.assertEqual(Path(self.guard.lock_path(self.skill)).read_bytes(), before)
        self.assertFalse(list(Path(self.guard.LOCK_DIR).glob('.guard-*.tmp')))

    def test_process_exit_releases_os_mutex(self):
        ready = self.base / 'holder-ready'
        holder_code = RUNNER.split('ready, go =')[0] + '''
with guard.skill_mutex('zion-storyboard'):
    pathlib.Path(sys.argv[3]).write_text('ready')
    time.sleep(30)
'''
        child = subprocess.Popen([sys.executable, '-B', '-X', 'utf8', '-c', holder_code,
                                  str(TOOLS/'skill_guard.py'), self.guard.LOCK_DIR, str(ready)],
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            self.wait_ready(ready)
            child.kill()
            child.communicate(timeout=10)
            self.assertEqual(self.acquire(), 0)
        finally:
            if child.poll() is None:
                child.kill()
            child.communicate(timeout=10)

    def test_cli_requires_session_before_any_write(self):
        cmd = [sys.executable, '-B', '-X', 'utf8', '-c', RUNNER,
               str(TOOLS/'skill_guard.py'), self.guard.LOCK_DIR, '-', '-',
               'acquire', self.skill, '--owner', 'codex']
        result = subprocess.run(cmd, capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertFalse(Path(self.guard.lock_path(self.skill)).exists())


if __name__ == '__main__':
    unittest.main()
