"""Rebind local MLflow file-store locations after moving an extracted study."""
from pathlib import Path
import re


def relocate():
    base=Path("results/mlruns").resolve()
    for p in base.rglob("meta.yaml"):
        folder=p.parent
        if folder.parent==base:
            target=folder
            field="artifact_location"
        elif folder.parent.parent==base:
            target=folder/"artifacts"
            field="artifact_uri"
        else:
            continue
        text=p.read_text(encoding="utf-8")
        text,count=re.subn("(?m)^"+field+r": .*",field+": "+target.as_uri(),text)
        if count!=1:
            raise ValueError(p)
        p.write_text(text,encoding="utf-8")


if __name__=="__main__":
    relocate()
