#!/usr/bin/env python3
"""Compare existing Help controls to pinned shipped production constructors.

All evidence is private review output; no production settings, radio services,
station files, released packages or application sources are modified.
"""
import argparse
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile
import traceback

PROVIDER=Path(__file__).resolve().parent
ROOT=PROVIDER.parent
# 6.3 before the Help merge: Split Mode makes three dialogs taller than in 6.2
BASELINE='96ef3b755327f18cc725dd2ea319df89bcdff652'


def run(args):
    root=args.application_root.resolve();out=args.output.resolve()
    if out==root or root in out.parents or out==ROOT or ROOT in out.parents:
        raise ValueError('Evidence must be outside application/provider checkout')
    out.mkdir(parents=True,exist_ok=True)
    for name in ('result.json','failure.json'):(out/name).unlink(missing_ok=True)
    def execute(name,command):
        try:
            proc=subprocess.run(command,cwd=out,env=os.environ.copy(),capture_output=True,text=True,timeout=210)
        except subprocess.TimeoutExpired as error:
            (out/(name+'.log')).write_text(str(error)+'\n'+str(error.stdout)+'\n'+str(error.stderr))
            raise RuntimeError(name+' timed out') from error
        (out/(name+'.log')).write_text(proc.stdout+'\n'+proc.stderr)
        if proc.returncode:raise RuntimeError(f'{name} failed ({proc.returncode}); see {out/(name+".log")}')
    from test_legacy_help_layout import differences, drop_allowed_shrinks
    report={'baseline_commit':BASELINE,'application_root':str(root),'expected_platform':args.expected_platform,
            'modules':{},'main':{},'limitations':['Synthetic services; no operational station or radio startup',
            'Same-host/backend/font geometry comparison; not a cross-host pixel comparison']}
    with tempfile.TemporaryDirectory(prefix='commstat-production-ui-') as folder:
        production=Path(folder)/'production';production.mkdir()
        archive=subprocess.run(['git','archive','--format=tar',BASELINE,'*.py','fonts'],cwd=root,check=True,capture_output=True,timeout=30).stdout
        with tarfile.open(fileobj=io.BytesIO(archive)) as tar:tar.extractall(production,filter='data')
        if not args.main_only:
            for theme in ('classic','dark'):
                baseline=out/f'modules-{theme}-production.json';candidate=out/f'modules-{theme}-candidate.json'
                common=[sys.executable,str(PROVIDER/'legacy_help_layout_validation.py'),'--theme',theme,
                        '--screenshots','--expected-platform',args.expected_platform]
                for label,app_root,path,extra in [('production',production,baseline,[]),('candidate',root,candidate,['--baseline',str(baseline)])]:
                    execute(f'modules-{theme}-{label}',common+['--application-root',str(app_root),'--output',str(path)]+extra)
                old=json.loads(baseline.read_text());new=json.loads(candidate.read_text())
                delta=differences(old,new);drop_allowed_shrinks(delta);(out/f'modules-{theme}-differences.json').write_text(json.dumps(delta,indent=2)+'\n')
                assert len(old['cases'])==len(new['cases'])==14
                assert not delta, f'{theme} legacy module layouts differ; see differences JSON'
                report['modules'][theme]={'cases':14,'sizes_per_case':2,'differences':delta}
        baseline=out/'main-production';candidate=out/'main-candidate'
        common=[sys.executable,str(PROVIDER/'main_help_layout_validation.py'),'--geometry-only','--expected-platform',args.expected_platform]
        execute('main-production',common+['--application-root',str(production),'--output',str(baseline)])
        execute('main-candidate',common+['--application-root',str(root),'--output',str(candidate),'--geometry-reference',str(baseline/'result.json')])
        old=json.loads((baseline/'result.json').read_text());new=json.loads((candidate/'result.json').read_text())
        # Candidate requests baseline ACTUAL sizes, including Qt minimum expansion.
        # Every other geometry/property field is compared, without whitelisting.
        normalize=lambda records:[{k:v for k,v in item.items() if k!='requested_size'} for item in records]
        old_geometry=normalize(old['geometry']);new_geometry=normalize(new['geometry'])
        delta=[] if old_geometry==new_geometry else {'production':old_geometry,'candidate':new_geometry}
        (out/'main-differences.json').write_text(json.dumps(delta,indent=2)+'\n')
        assert old['passed'] and new['passed'] and len(old_geometry)==len(new_geometry)==4
        assert not delta,'Main Custom Filtering Help geometry differs; see main-differences.json'
        report['main']={'themes':2,'sizes_per_theme':2,'differences':delta}
    report['passed']=True;(out/'result.json').write_text(json.dumps(report,indent=2)+'\n')
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--expected-platform',choices=['offscreen','windows','xcb','cocoa'],required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--application-root',type=Path,default=ROOT)
    parser.add_argument('--main-only',action='store_true')
    args=parser.parse_args()
    try:print(json.dumps(run(args),indent=2))
    except Exception:
        # Never create failure evidence inside either selected source checkout.
        out=args.output.resolve();root=args.application_root.resolve()
        if out!=root and root not in out.parents and out!=ROOT and ROOT not in out.parents:
            out.mkdir(parents=True,exist_ok=True)
            (out/'failure.json').write_text(json.dumps({'passed':False,'traceback':traceback.format_exc()},indent=2)+'\n')
        raise

if __name__=='__main__':main()
