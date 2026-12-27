"""Pin existing Help chrome/layout to the 6.3 (pre-Help) constructor contract."""
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
# 6.3 before the Help merge: Split Mode makes three dialogs taller than in 6.2
BASELINE='96ef3b755327f18cc725dd2ea319df89bcdff652'
HELPER=ROOT/'tests/legacy_help_layout_validation.py'
# Their contact details were rearranged into fewer rows: the size they need may
# only shrink.
MAY_SHRINK=('qrz.minimum_hint','qrz-compose.minimum_hint','message-detail.minimum_hint')


def differences(baseline,current):
    result={}
    if set(baseline['cases']) != set(current['cases']):
        result['cases']=[sorted(baseline['cases']),sorted(current['cases'])]
    for case, original in baseline['cases'].items():
        candidate=current['cases'].get(case,{})
        for key in ('requested_sizes','natural_size','minimum_hint','frames'):
            if original.get(key)!=candidate.get(key):
                result[f'{case}.{key}']={'production':original.get(key),'candidate':candidate.get(key)}
    return result


def drop_allowed_shrinks(delta):
    """Remove the MAY_SHRINK entries that only got smaller; growth still counts."""
    for key in MAY_SHRINK:
        if key in delta and all(n<=o for n,o in zip(delta[key]['candidate'],delta[key]['production'])):
            del delta[key]


class LegacyHelpLayoutTests(unittest.TestCase):
    def test_real_controls_match_production_at_normal_and_minimum_sizes(self):
        with tempfile.TemporaryDirectory(prefix='commstat-legacy-help-') as folder:
            out=Path(folder);production=out/'production';production.mkdir()
            archive=subprocess.run(['git','archive','--format=tar',BASELINE,'*.py','fonts'],cwd=ROOT,
                                   check=True,capture_output=True).stdout
            with tarfile.open(fileobj=io.BytesIO(archive)) as tar:
                tar.extractall(production,filter='data')
            for theme in ('classic','dark'):
                baseline=out/f'{theme}-production.json';candidate=out/f'{theme}-candidate.json'
                common=[sys.executable,str(HELPER),'--theme',theme,'--expected-platform','offscreen']
                for app_root, path, extra in [(production,baseline,[]),(ROOT,candidate,['--baseline',str(baseline)])]:
                    run=subprocess.run(common+['--application-root',str(app_root),'--output',str(path)]+extra,
                        env=dict(os.environ,QT_QPA_PLATFORM='offscreen'),capture_output=True,text=True,timeout=45)
                    self.assertEqual(run.returncode,0,run.stdout+run.stderr)
                old=json.loads(baseline.read_text());new=json.loads(candidate.read_text())
                self.assertEqual(len(old['cases']),14)
                delta=differences(old,new)
                drop_allowed_shrinks(delta)
                (out/f'{theme}-differences.json').write_text(json.dumps(delta,indent=2))
                self.assertEqual(delta,{},json.dumps(delta,indent=2))
                self.assertEqual(new['guards'],[])
                # Negative control: a one-pixel move must fail the same gate.
                new['cases']['alert']['frames'][0]['button_rect'][0]+=1
                self.assertIn('alert.frames',differences(old,new))

    def test_wrong_root_cannot_fall_back_to_provider_checkout(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)/'empty';root.mkdir();output=Path(folder)/'result.json'
            run=subprocess.run([sys.executable,str(HELPER),'--application-root',str(root),'--output',str(output)],
                env=dict(os.environ,QT_QPA_PLATFORM='offscreen'),capture_output=True,text=True,timeout=15)
            self.assertNotEqual(run.returncode,0)
            self.assertFalse(output.exists())

if __name__=='__main__':unittest.main()
