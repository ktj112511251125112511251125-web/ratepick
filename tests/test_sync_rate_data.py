import copy
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sync_rate_data as sync


def source(rate):
    return {'rows': [{'rate': rate}], 'status': 'ok'}


def state(**sources):
    return {'schema_version': 1, 'updated_at': '2026-12-02T08:00:00+09:00', 'sources': sources}


class MergeTest(unittest.TestCase):
    def test_independent_sources(self):
        base = state(mg=source(1), mirae=source(2))
        local = state(mg=source(3), mirae=source(2))
        remote = state(mg=source(1), mirae=source(4), post=source(5))
        actual, conflicts = sync.merge_states(base, local, remote)
        self.assertEqual(actual['sources'], {'mg': source(3), 'mirae': source(4), 'post': source(5)})
        self.assertEqual(conflicts, [])

    def test_same_source_conflict_preserves_main(self):
        base = state(mg=source(1))
        local = state(mg=source(2), nh=source(3))
        remote = state(mg=source(4))
        actual, conflicts = sync.merge_states(base, local, remote)
        self.assertEqual(actual['sources'], {'mg': source(4), 'nh': source(3)})
        self.assertEqual(conflicts, ['mg'])

    def test_failed_old_run_cannot_overwrite_new_success(self):
        base = state(mirae=source(1))
        local = copy.deepcopy(base)
        local['sources']['mirae']['status'] = 'error'
        remote = state(mirae=source(2))
        actual, conflicts = sync.merge_states(base, local, remote)
        self.assertEqual(actual, remote)
        self.assertEqual(conflicts, ['mirae'])

    def test_schema_change_aborts(self):
        base = state(mg=source(1))
        remote = dict(base, schema_version=2)
        with self.assertRaises(ValueError):
            sync.merge_states(base, base, remote)

    def test_no_changes(self):
        base = state(mg=source(1))
        remote = state(mg=source(2))
        self.assertEqual(sync.merge_states(base, base, remote), (remote, []))

    def test_newer_timestamp_preserved(self):
        base = state(mg=source(1))
        local = state(mg=source(2))
        remote = dict(base, updated_at='2026-12-02T10:00:00+09:00')
        actual, _ = sync.merge_states(base, local, remote)
        self.assertEqual(actual['updated_at'], remote['updated_at'])


class RealGitTest(unittest.TestCase):
    def git(self, repo, *args):
        return subprocess.run(['git', *args], cwd=repo, check=True, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout.strip()

    def write(self, repo, payload):
        p = repo / sync.DATA
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(payload), encoding='utf-8')

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.remote = self.root / 'remote.git'
        self.editor = self.root / 'editor'
        self.runner = self.root / 'runner'
        self.git(self.root, 'init', '--bare', '-b', 'main', str(self.remote))
        self.git(self.root, 'clone', str(self.remote), str(self.editor))
        self.identity(self.editor)
        self.base = state(mg=source(1), mirae=source(2))
        self.write(self.editor, self.base)
        (self.editor / 'index.html').write_text('old', encoding='utf-8')
        self.git(self.editor, 'add', '.')
        self.git(self.editor, 'commit', '-m', 'base')
        self.git(self.editor, 'push', 'origin', 'main')
        self.git(self.root, 'clone', '--depth=1', self.remote.as_uri(), str(self.runner))
        self.identity(self.runner)

    def identity(self, repo):
        self.git(repo, 'config', 'user.name', 'Test')
        self.git(repo, 'config', 'user.email', 'test@example.invalid')

    def edit_remote(self, payload=None):
        self.git(self.editor, 'pull', '--ff-only', 'origin', 'main')
        (self.editor / 'index.html').write_text('new', encoding='utf-8')
        if payload is not None:
            self.write(self.editor, payload)
        self.git(self.editor, 'add', '.')
        self.git(self.editor, 'commit', '-m', 'concurrent edit')
        self.git(self.editor, 'push', 'origin', 'main')

    def test_code_and_other_source_updated_during_collection(self):
        self.write(self.runner, state(mg=source(3), mirae=source(2)))
        self.edit_remote(state(mg=source(1), mirae=source(4)))
        sync.sync(self.runner)
        self.assertEqual((self.runner / 'index.html').read_text(), 'new')
        self.assertEqual(json.loads((self.runner / sync.DATA).read_text())['sources'],
                         {'mg': source(3), 'mirae': source(4)})
        self.assertEqual(self.git(self.runner, 'rev-parse', 'HEAD'), self.git(self.remote, 'rev-parse', 'main'))

    def test_main_advances_between_fetch_and_push(self):
        self.write(self.runner, state(mg=source(3), mirae=source(2)))
        real_git = sync.git
        raced = False

        def race(root, *args, **kwargs):
            nonlocal raced
            if args[0] == 'push' and not raced:
                raced = True
                self.edit_remote(state(mg=source(1), mirae=source(4)))
            return real_git(root, *args, **kwargs)

        with patch.object(sync, 'git', side_effect=race), patch.object(sync.time, 'sleep'):
            sync.sync(self.runner)
        self.assertTrue(raced)
        self.assertEqual(json.loads((self.runner / sync.DATA).read_text())['sources'],
                         {'mg': source(3), 'mirae': source(4)})
        self.assertEqual(self.git(self.runner, 'rev-parse', 'HEAD'), self.git(self.remote, 'rev-parse', 'main'))

    def test_refuse_to_reset_user_changes(self):
        (self.runner / 'index.html').write_text('uncommitted edit', encoding='utf-8')
        with self.assertRaises(RuntimeError):
            sync.sync(self.runner)
        self.assertEqual((self.runner / 'index.html').read_text(), 'uncommitted edit')
