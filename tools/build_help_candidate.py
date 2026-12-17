#!/usr/bin/env python3
"""Build and validate unpublished full/update ZIP candidates from committed Git refs."""
import argparse
import ast
import io
import tarfile
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = {'help_center.py', 'help_content.py', 'help_export.py', 'docs/help/topics.json',
            'docs/user-manual/CommStat-User-Manual.pdf', 'LICENSE', 'commstat.py'}


def git(*args):
    return subprocess.check_output(['git', '-C', str(ROOT), *args])


def distributable(name):
    parts = tuple(part.casefold() for part in PurePosixPath(name).parts)
    return not (parts[0] in {'.github', 'tests', 'tools', '.git'} or
                parts[-1] in {'agents.md', 'claude.md', '.ds_store', 'config.ini', 'traffic.db3', 'access.local.md', 'work_log.md', 'delivery_rules.md'} or
                parts[-1].startswith('traffic.db3-') or '__pycache__' in parts or
                name.casefold().endswith(('.pyc', '.log')))


class SnapshotFiles(dict):
    def __init__(self):
        super().__init__()
        self.modes = {}


def snapshot(ref):
    ref = git('rev-parse', ref + '^{commit}').decode().strip()
    files = SnapshotFiles()
    # git archive applies checkout EOL conversion unless it is constrained.
    # Candidate bytes must not depend on the builder's Windows Git settings.
    with tarfile.open(fileobj=io.BytesIO(git('-c', 'core.autocrlf=false', '-c', 'core.eol=lf',
                                           'archive', '--format=tar', ref))) as archive:
        for member in archive.getmembers():
            if member.isdir() or not distributable(member.name):
                continue
            if not member.isfile():
                raise ValueError('Unsupported distribution member: ' + member.name)
            files[member.name] = archive.extractfile(member).read()
            files.modes[member.name] = 0o100000 | member.mode
    return ref, files


def sha(data):
    return hashlib.sha256(data).hexdigest()


def write_zip(path, files, modes=None):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(files.items()):
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            # Preserve Unix executable bits even when built on Windows, and
            # keep archive metadata independent of the build host.
            info.create_system = 3
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = (modes or {}).get(name, 0o100644) << 16
            archive.writestr(info, data)
    return {'sha256': sha(path.read_bytes()), 'members': {name: sha(data) for name, data in sorted(files.items())}}


def checked_members(path, expected):
    with zipfile.ZipFile(path) as archive:
        names = archive.namelist()
        if len(names) != len(set(names)) or set(names) != set(expected):
            raise ValueError('Archive member mismatch')
        contents = {}
        for info in archive.infolist():
            name = info.filename
            parts = PurePosixPath(name).parts
            if (not parts or name.startswith('/') or '\\' in name or ':' in name or
                    '..' in parts or not distributable(name) or
                    ((info.external_attr >> 16) & 0o170000) == 0o120000):
                raise ValueError('Unsafe archive member: ' + name)
            data = archive.read(info)
            if sha(data) != expected[name]:
                raise ValueError('Archive hash mismatch: ' + name)
            contents[name] = data
        return contents


def extract(path, destination, expected):
    contents = checked_members(path, expected)
    with zipfile.ZipFile(path) as archive:
        for name, data in contents.items():
            target = destination / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
            mode = (archive.getinfo(name).external_attr >> 16) & 0o777
            if mode:
                target.chmod(mode)


def build(ref, base, output):
    source, files = snapshot(ref)
    baseline, old = snapshot(base)
    missing = REQUIRED - files.keys()
    if missing:
        raise ValueError('Candidate lacks required assets: ' + ', '.join(sorted(missing)))
    removed = old.keys() - files.keys()
    if removed:
        raise ValueError('Incremental ZIP cannot express removals: ' + ', '.join(sorted(removed)))
    changed = {name: data for name, data in files.items() if old.get(name) != data or name in REQUIRED}
    output.mkdir(parents=True, exist_ok=True)
    manifest = {'source_commit': source, 'base_commit': baseline, 'status': 'unpublished review candidate', 'archives': {}}
    for name, members in [('full.zip', files), ('baseline.zip', old), ('incremental.zip', changed)]:
        manifest['archives'][name] = write_zip(output / name, members, old.modes if name == 'baseline.zip' else files.modes)
    (output / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    return manifest


SMOKE = r'''
from unittest.mock import patch
import socket, sqlite3, configparser, sys
from PyQt5.QtWidgets import QApplication
app=QApplication([])
def forbidden(*a, **kw): raise AssertionError('Help attempted station/network/config access')
with patch.object(sqlite3,'connect',side_effect=forbidden), patch.object(socket.socket,'connect',side_effect=forbidden), patch.object(configparser.ConfigParser,'write',side_effect=forbidden):
 from help_center import HelpWindow
 window=HelpWindow()
 assert window.catalog is not None
 for topic in ['setup.js8-connectors','setup.js8-connectors.rf-ack','transmit.status-report','settings.themes']:
  window.navigate(topic)
 window.export_to('candidate-help.pdf',all_topics=True)
 assert 'constants' not in sys.modules
 assert 'PyQt5.QtPrintSupport' not in sys.modules
print('Packaged Help opened all pilot contexts and exported offline; platform=' + app.platformName())
'''


def validate(output, python=sys.executable, native_validator=None, expected_platform=None):
    manifest = json.loads((output / 'manifest.json').read_text(encoding='utf-8'))
    for name, record in manifest['archives'].items():
        if sha((output / name).read_bytes()) != record['sha256']:
            raise ValueError('Archive checksum mismatch: ' + name)
        checked_members(output / name, record['members'])
    results = []
    with tempfile.TemporaryDirectory() as folder:
        for kind in ['full', 'incremental']:
            install = Path(folder) / kind
            install.mkdir()
            archive = 'full.zip' if kind == 'full' else 'baseline.zip'
            extract(output / archive, install, manifest['archives'][archive]['members'])
            for name in ['config.ini', 'traffic.db3']:
                (install / name).write_bytes(b'synthetic station sentinel')
            if kind == 'incremental':
                updates = install / 'updates'
                updates.mkdir()
                shutil.copyfile(output / 'incremental.zip', updates / 'update.zip')
                tree = ast.parse((install / 'commstat.py').read_text(encoding='utf-8'))
                functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name in {'is_protected', 'apply_update'}]
                assert len(functions) == 2
                namespace = dict(zipfile=zipfile, PROTECTED_FILES={'config.ini', 'traffic.db3'}, SCRIPT_DIR=install,
                                 UPDATE_FOLDER=updates, UPDATE_ZIP=updates / 'update.zip', print=lambda *a: None)
                exec(compile(ast.Module(body=functions, type_ignores=[]), 'commstat.py', 'exec'), namespace)
                if not namespace['apply_update']():
                    raise ValueError('Existing updater rejected candidate')
            for name, checksum in manifest['archives']['full.zip']['members'].items():
                if sha((install / name).read_bytes()) != checksum:
                    raise ValueError('Installed payload mismatch: ' + name)
            for name in ['config.ini', 'traffic.db3']:
                if (install / name).read_bytes() != b'synthetic station sentinel':
                    raise ValueError('Station sentinel changed')
            run = subprocess.run([python, '-c', SMOKE], cwd=install,
                                 env=dict(os.environ, QT_QPA_PLATFORM=os.environ.get('QT_QPA_PLATFORM', 'offscreen'), PYTHONDONTWRITEBYTECODE='1'),
                                 text=True, capture_output=True, timeout=60)
            if run.returncode:
                raise RuntimeError(run.stdout + run.stderr)
            if not (install / 'candidate-help.pdf').read_bytes().startswith(b'%PDF-'):
                raise ValueError('Packaged PDF missing')
            shutil.copyfile(install / 'candidate-help.pdf', output / (kind + '-help.pdf'))
            native_result = 'not requested'
            if native_validator is not None:
                if expected_platform not in {'windows', 'xcb', 'cocoa'}:
                    raise ValueError('Native validation requires an explicit expected platform')
                command = [python, str(Path(native_validator).resolve()), '--application-root', str(install),
                           '--output', str(output / (kind + '-native')), '--expected-platform', expected_platform]
                native = subprocess.run(command, cwd=install,
                                        env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1'),
                                        text=True, capture_output=True, timeout=180)
                if native.returncode:
                    raise RuntimeError('Packaged native validation failed: ' + native.stdout + native.stderr)
                native_result = 'pass: actual packaged pilot dialogs on ' + expected_platform
                for name in ['config.ini', 'traffic.db3']:
                    if (install / name).read_bytes() != b'synthetic station sentinel':
                        raise ValueError('Native validation changed station sentinel')
            results.append({'package': kind, 'installed_hashes': 'all match full candidate', 'station_sentinels': 'preserved', 'offline_help_export': 'pass', 'qt_platform': run.stdout.strip().split('platform=')[-1], 'packaged_native_dialogs': native_result})
    report = {'source_commit': manifest['source_commit'], 'base_commit': manifest['base_commit'], 'results': results,
              'limitation': 'Candidate source ZIPs and isolated Help launch; not a released installer or live station application startup.'}
    (output / 'validation.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ref', default='HEAD')
    parser.add_argument('--base', default='6d6c2139a09ff85f221cc6d81d625d4fecc37609')
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--validate', action='store_true')
    parser.add_argument('--native-validator', type=Path)
    parser.add_argument('--expected-platform', choices=['windows', 'xcb', 'cocoa'])
    args = parser.parse_args()
    output = args.output.resolve()
    manifest = build(args.ref, args.base, output)
    if args.validate:
        validate(output, native_validator=args.native_validator, expected_platform=args.expected_platform)
    print(json.dumps({'source_commit': manifest['source_commit'], 'output': str(output), 'validated': args.validate}))


if __name__ == '__main__':
    main()
