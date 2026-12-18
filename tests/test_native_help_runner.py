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

    def _async_callback(self, should_fail):
        code = r'''
import importlib.util, json, sys
from PyQt5.QtCore import QTimer
spec = importlib.util.spec_from_file_location('runner', sys.argv[1])
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
from qt_native_runner import QtDelay
fail = sys.argv[3] == 'fail'
async def callback(output, platform):
    delivered = []
    QTimer.singleShot(0, lambda: delivered.append(True))
    assert not delivered
    await QtDelay(10)
    assert delivered == [True], 'Qt dispatcher did not run while validation yielded'
    if fail:
        raise AssertionError('Deferred native validation failure')
    (output / 'native-validation.json').write_text(json.dumps({'result':'PASS'}), encoding='utf-8')
module.run = callback
sys.argv = [sys.argv[1], '--expected-platform', 'windows', '--output', sys.argv[2]]
module.main()
'''
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run([sys.executable, '-c', code, str(ROOT/'tests/native_help_validation.py'), folder,
                                     'fail' if should_fail else 'success'],
                                    env=dict(os.environ, QT_QPA_PLATFORM='offscreen'), capture_output=True, text=True, timeout=15)
            if should_fail:
                self.assertNotEqual(result.returncode, 0)
                failure = json.loads((Path(folder)/'native-failure.json').read_text(encoding='utf-8'))
                self.assertIn('Deferred native validation failure', failure['error'])
                self.assertFalse((Path(folder)/'native-validation.json').exists())
            else:
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual(json.loads((Path(folder)/'native-validation.json').read_text())['result'], 'PASS')

    def test_async_steps_return_to_native_dispatcher(self):
        self._async_callback(False)

    def test_async_failure_after_yield_returns_nonzero(self):
        self._async_callback(True)

    def _canceled_callback(self, invalid_yield):
        code = r'''
import importlib.util, sys
from pathlib import Path
from PyQt5.QtCore import QTimer
from PyQt5.QtWidgets import QApplication
spec = importlib.util.spec_from_file_location('runner', sys.argv[1])
module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
from qt_native_runner import QtDelay
invalid = sys.argv[3] == 'invalid'
class InvalidDelay:
    def __await__(self):
        yield 'invalid timer token'
async def callback(output, platform):
    try:
        if invalid:
            await InvalidDelay()
        else:
            QTimer.singleShot(0, QApplication.instance().quit)
            await QtDelay(100)
        raise AssertionError('Unexpected callback completion')
    finally:
        (output / 'cleanup.txt').write_text('guards released', encoding='utf-8')
module.run = callback
sys.argv = [sys.argv[1], '--expected-platform', 'windows', '--output', sys.argv[2]]
module.main()
'''
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run([sys.executable, '-c', code, str(ROOT/'tests/native_help_validation.py'), folder,
                                     'invalid' if invalid_yield else 'quit'],
                                    env=dict(os.environ, QT_QPA_PLATFORM='offscreen'), capture_output=True, text=True, timeout=15)
            self.assertNotEqual(result.returncode, 0)
            self.assertEqual((Path(folder)/'cleanup.txt').read_text(encoding='utf-8'), 'guards released')
            failure = json.loads((Path(folder)/'native-failure.json').read_text(encoding='utf-8'))
            self.assertIn('nonnegative Qt timer delay' if invalid_yield else 'ended before validation completed', failure['error'])
            self.assertFalse((Path(folder)/'native-validation.json').exists())

    def test_invalid_yield_closes_coroutine_and_releases_guards(self):
        self._canceled_callback(True)

    def test_early_event_loop_exit_closes_coroutine_and_releases_guards(self):
        self._canceled_callback(False)


if __name__ == '__main__':
    unittest.main()
