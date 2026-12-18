"""CLI event-loop failures must fail CI and invalidate old native evidence."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class NativeHelpRunnerTests(unittest.TestCase):
    def test_platform_failure_returns_nonzero_and_removes_stale_success(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)
            (target / 'native-validation.json').write_text('{"result":"PASS"}', encoding='utf-8')
            result = subprocess.run([sys.executable, str(ROOT/'tests/native_help_validation.py'),
                                     '--expected-platform', 'windows', '--output', str(target)],
                                    env=dict(os.environ, QT_QPA_PLATFORM='offscreen'),
                                    capture_output=True, text=True, timeout=15)
            self.assertNotEqual(result.returncode, 0)
            self.assertFalse((target/'native-validation.json').exists())
            failure = json.loads((target/'native-failure.json').read_text(encoding='utf-8'))
            self.assertEqual(failure['result'], 'FAIL')
            self.assertIn('Expected native windows, got offscreen', failure['error'])

    def test_timer_callback_runs_in_application_loop_and_returns_success(self):
        code = r'''
import importlib.util, json, sys
from PyQt5.QtCore import QThread
from PyQt5.QtWidgets import QApplication
from pathlib import Path
spec = importlib.util.spec_from_file_location('runner', sys.argv[1])
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
def callback(output, platform):
    app = QApplication.instance()
    assert app is not None and app.thread() == QThread.currentThread()
    assert app.thread().loopLevel() > 0, 'Native validation ran before Qt dispatcher started'
    (output / 'native-validation.json').write_text(json.dumps({'result':'PASS'}), encoding='utf-8')
module.run = callback
sys.argv = [sys.argv[1], '--expected-platform', 'windows', '--output', sys.argv[2]]
module.main()
'''
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run([sys.executable, '-c', code, str(ROOT/'tests/native_help_validation.py'), folder],
                                    env=dict(os.environ, QT_QPA_PLATFORM='offscreen'),
                                    capture_output=True, text=True, timeout=15)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertEqual(json.loads((Path(folder)/'native-validation.json').read_text())['result'], 'PASS')


if __name__ == '__main__':
    unittest.main()
