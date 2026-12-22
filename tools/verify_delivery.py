"""Extract the delivery archive into a fresh directory and smoke-test its contents."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]
archive=ROOT.parent/'拾光故事匣_课程设计源码与材料.zip'
(ROOT/'tmp').mkdir(exist_ok=True)
with tempfile.TemporaryDirectory(prefix='delivery-check-',dir=ROOT/'tmp') as folder:
    target=Path(folder)
    with zipfile.ZipFile(archive) as z:
        for name in z.namelist():
            if not (target/name).resolve().is_relative_to(target.resolve()):
                raise ValueError('Archive contains an unsafe path')
        z.extractall(target)
    extracted=target/ROOT.name
    env={**os.environ,'PYTHONPATH':str(extracted/'src'),'XINGYA_MODE':'demo',
         'XINGYA_DATA_DIR':str(extracted/'data')}
    # The clean extraction must not inherit the developer's provider credentials
    # or settings. Only the keyless profile created below is under examination.
    for name in ('OPENAI_API_KEY','OPENAI_BASE_URL','DASHSCOPE_API_KEY',
                 'BAILIAN_WORKSPACE_ID','BAILIAN_REGION','IMAGE_SIZE',
                 'IMAGE_CHARACTER_REFERENCE','CHARACTER_REFERENCE_ENABLED',
                 'TTS_VOICE','TTS_RATE','TTS_INSTRUCTION','API_TIMEOUT_SECONDS','API_CACHE_TTL_SECONDS'):
        env.pop(name,None)
    for prefix in ('TEXT','IMAGE','TTS'):
        for suffix in ('PROVIDER','MODEL','BASE_URL','API_KEY'):
            env.pop(prefix+'_'+suffix,None)
    code='''
from pathlib import Path
from tools.configure_bailian import initialize, inspect_configuration
from fastapi.testclient import TestClient
from xingya.bootstrap import seed_examples
from xingya.app import create_app
assert initialize(Path.cwd()) is True
assert initialize(Path.cwd()) is False
prepared = inspect_configuration(Path.cwd(), environment={})
assert prepared['mode'] == 'demo' and prepared['network_requests'] == 0
assert not prepared['configuration_errors']
assert all(prepared[k]['provider'] == 'bailian' and not prepared[k]['configured'] for k in ('text','image','audio'))
seed_examples()
with TestClient(create_app()) as client:
    assert client.get('/api/health').json()['mode']=='demo'
    assert client.get('/api/books').json()['total']==3
    book=client.get('/api/books/example-forest').json()
    assert all(p['audio_url'] for p in book['pages'])
    assert book['pages'][2]['audio_url'].endswith('forest-3-v2.mp3')
    assert '新朋友小刺猬' in book['pages'][2]['text']
    for p in book['pages']:
        assert client.get(p['image_url']).status_code==200
        assert client.get(p['audio_url']).status_code==200
    assert client.get('/').status_code==200
    assert client.get('/api/books/example-forest/export?format=pdf').content.startswith(b'%PDF-')
print('PASS: extracted Bailian profile initializes safely; offline check stays demo; source starts, seeds 3 books, serves illustrations/audio, exports PDF.')
'''
    result=subprocess.run([sys.executable,'-c',code],cwd=extracted,env=env,capture_output=True,text=True)
    print(result.stdout)
    if result.returncode:
        print(result.stderr)
        raise SystemExit(result.returncode)
