"""Reproduce in a clean directory, or resume a run with matching source and data."""
import subprocess
import sys
from pathlib import Path

if __name__=="__main__":
    for task in (["relocate.py"],["train.py"],["-m","unittest","-v","test_spring"],
                 ["evaluate.py","select"],["evaluate.py","test"],["benchmark.py"],
                 ["verify.py"],["report.py"]):
        subprocess.run([sys.executable,"-B",*task],cwd=Path(__file__).resolve().parent,check=True)
