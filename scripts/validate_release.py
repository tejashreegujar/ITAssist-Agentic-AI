"""Run targeted checks and full regression; no live API mutations."""
import argparse
import subprocess
import sys

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--batch',choices=["1","2","2.1","2.2","2.3","3.2B","3.3A"],required=True)
    args=parser.parse_args()
    from pathlib import Path
    root=Path(__file__).resolve().parents[1]
    targeted=['tests/test_release3c_batch1.py','tests/test_release3c3.py','tests/test_release3c2.py']
    if args.batch in ('2','2.1','2.2','2.3'): targeted.append('tests/test_release3c_batch2.py')
    if args.batch in ('2.1','2.2','2.3'): targeted.append('tests/test_release3c_batch21.py')
    if args.batch in ('2.2','2.3'): targeted.append('tests/test_release3c_batch22.py')
    if args.batch=='2.3': targeted.append('tests/test_release3c_batch23.py')
    if args.batch=='3.2B': targeted.append('tests/test_release3d_batch32b.py')
    if args.batch=="3.3A": targeted.extend(["tests/test_release3d_batch31.py","tests/test_release3d_batch32a.py","tests/test_release3d_batch32b.py","tests/test_release3d_batch32c.py","tests/test_release3a.py","tests/test_release3d_batch33a.py"])
    for command in ([sys.executable,'-m','compileall','-q','app'],[sys.executable,'-m','pytest','-q',*targeted],[sys.executable,'-m','pytest','-q','tests','--import-mode=importlib']):
        result=subprocess.run(command,cwd=root)
        if result.returncode:
            return result.returncode
    return 0

if __name__=='__main__':
    raise SystemExit(main())
