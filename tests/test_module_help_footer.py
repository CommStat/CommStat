"""Footer placement at three independent Qt scale factors."""
import ast
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
ROOT=Path(__file__).resolve().parents[1]

class ModuleHelpFooterTests(unittest.TestCase):
    def test_application_windows_do_not_use_header_help_helper(self):
        violations=[]
        for path in ROOT.glob('*.py'):
            tree=ast.parse(path.read_text(encoding='utf-8'))
            for node in ast.walk(tree):
                if isinstance(node,ast.Call) and isinstance(node.func,ast.Name) and node.func.id=='with_context_help':
                    violations.append(f'{path.name}:{node.lineno}')
        self.assertEqual(violations,[], 'New Help launchers belong in lower-left footers')

    def test_new_help_controls_are_single_left_footer_controls(self):
        for scale in ('1','1.5','2'):
            with self.subTest(scale=scale),tempfile.TemporaryDirectory() as folder:
                result=subprocess.run([sys.executable,str(ROOT/'tests/module_help_footer_validation.py'),
                    '--expected-platform','offscreen','--scale',scale,'--output',folder],cwd=ROOT,
                    env=dict(os.environ,QT_QPA_PLATFORM='offscreen'),capture_output=True,text=True,timeout=200)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                report=json.loads((Path(folder)/'result.json').read_text())
                self.assertTrue(report['passed'])
                self.assertEqual(report['cases'],33)

if __name__=='__main__':unittest.main()
