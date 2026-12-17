"""Candidate distribution checks using committed payloads and hostile fixtures."""
import importlib.util
from pathlib import Path
import tempfile
import subprocess
import os
from unittest.mock import patch
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('candidate_builder', ROOT / 'tools/build_help_candidate.py')
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)


class CandidateTests(unittest.TestCase):
    def test_snapshot_ignores_host_git_line_endings_and_matches_committed_text(self):
        snapshots = []
        for setting in ('true', 'false'):
            config = {'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'core.autocrlf',
                      'GIT_CONFIG_VALUE_0': setting}
            with patch.dict(os.environ, config):
                commit, files = builder.snapshot('HEAD')
                snapshots.append(files)
        self.assertEqual(snapshots[0], snapshots[1])
        for name in ('docs/help/topics.json', 'docs/user-manual/manual.html', 'README.md', 'LICENSE'):
            self.assertEqual(snapshots[0][name], builder.git('show', commit + ':' + name))

    def test_archive_is_deterministic_and_tracks_exact_members(self):
        with tempfile.TemporaryDirectory() as folder:
            a, b = Path(folder)/'a.zip', Path(folder)/'b.zip'
            members = {'help_content.py': b'local help', 'docs/help/topics.json': b'{"local":true}'}
            first = builder.write_zip(a, members)
            second = builder.write_zip(b, dict(reversed(list(members.items()))))
            self.assertEqual(a.read_bytes(), b.read_bytes())
            self.assertEqual(first, second)
            with zipfile.ZipFile(a) as archive:
                self.assertTrue(all(member.create_system == 3 for member in archive.infolist()))
            self.assertEqual(builder.checked_members(a, first['members']), members)

    def test_tampered_missing_and_duplicate_members_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'bad.zip'
            expected = {'help_content.py': builder.sha(b'expected')}
            for names in [[('help_content.py', b'tampered')], [], [('help_content.py', b'expected'), ('help_content.py', b'expected')]]:
                with zipfile.ZipFile(path,'w') as archive:
                    for name,data in names: archive.writestr(name,data)
                with self.assertRaises(ValueError): builder.checked_members(path, expected)

    def test_unsafe_and_station_members_rejected_before_extraction(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'bad.zip'
            for name in ['../escape', '/absolute', 'C:/escape', 'docs\\escape', 'config.ini', 'traffic.db3', 'Config.ini', 'TRAFFIC.DB3', 'access.local.md', 'Access.Local.md']:
                with zipfile.ZipFile(path,'w') as archive: archive.writestr(name,b'data')
                with self.assertRaises(ValueError): builder.checked_members(path,{name:builder.sha(b'data')})
            self.assertFalse((Path(folder).parent/'escape').exists())

    def test_native_validator_failure_blocks_acceptance_report(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder)
            builder.build('HEAD', '6d6c2139a09ff85f221cc6d81d625d4fecc37609', output)
            def child(command, **kwargs):
                if '-c' in command:
                    (Path(kwargs['cwd']) / 'candidate-help.pdf').write_bytes(b'%PDF-test')
                    return subprocess.CompletedProcess(command, 0, 'platform=windows', '')
                self.assertIn('--application-root', command)
                return subprocess.CompletedProcess(command, 1, '', 'native exposure failed')
            with patch.object(builder.subprocess, 'run', side_effect=child):
                with self.assertRaisesRegex(RuntimeError, 'native validation failed'):
                    builder.validate(output, native_validator=ROOT/'tests/native_help_validation.py', expected_platform='windows')
            self.assertFalse((output/'validation.json').exists())

    def test_committed_candidate_has_complete_help_and_no_station_files(self):
        with tempfile.TemporaryDirectory() as folder:
            manifest = builder.build('HEAD', '6d6c2139a09ff85f221cc6d81d625d4fecc37609', Path(folder))
            for name in ['full.zip','incremental.zip']:
                members = manifest['archives'][name]['members']
                self.assertTrue(builder.REQUIRED <= members.keys())
                self.assertNotIn('config.ini', members)
                self.assertNotIn('traffic.db3', members)
                self.assertNotIn('AGENTS.md', members)
            self.assertIn('traffic.db3.template', manifest['archives']['full.zip']['members'])


if __name__ == '__main__': unittest.main()
