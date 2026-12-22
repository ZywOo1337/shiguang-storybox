"""Package source, documentation and samples without credentials or runtime data."""
from pathlib import Path
from datetime import date
import hashlib
import json
import zipfile

ROOT=Path(__file__).resolve().parents[1]
EXCLUDED={'.git','.venv','data','tmp','__pycache__','.pytest_cache'}
ENV_EXAMPLES={'.env.example','.env.bailian.example'}


def deliverable(path: Path):
    relative=path.relative_to(ROOT)
    return (not any(part in EXCLUDED or part.startswith('pytest-') for part in relative.parts)
            and (not path.name.startswith('.env') or path.name in ENV_EXAMPLES)
            and path.suffix not in {'.pyc','.log'})


def main():
    paths=sorted(p for p in ROOT.rglob('*') if p.is_file() and deliverable(p)
                 and p.name!='delivery_manifest.json')
    records=[{'path':p.relative_to(ROOT).as_posix(),'bytes':p.stat().st_size,
              'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in paths]
    manifest=ROOT/'docs/delivery_manifest.json'
    manifest.write_text(json.dumps({'date':date.today().isoformat(),'excluded':['credentials','runtime data','virtual environment','test temporary files'],
         'files':records},ensure_ascii=False,indent=2),encoding='utf-8')
    archive=ROOT.parent/'拾光故事匣_课程设计源码与材料.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for p in [*paths,manifest]:z.write(p,Path(ROOT.name)/p.relative_to(ROOT))
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        assert not any(Path(n).name.startswith('.env') and Path(n).name not in ENV_EXAMPLES for n in z.namelist())
    print(json.dumps({'archive':str(archive),'file_count':len(paths)+1,'bytes':archive.stat().st_size},ensure_ascii=False))


if __name__=='__main__':main()
