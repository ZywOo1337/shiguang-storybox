import json
from pathlib import Path
import pytest
from xingya.exports import export_book, asset_path
from xingya.demo import demo_story
from xingya.models import BookSettings


def book():
    settings=BookSettings(name='芽芽',age=6,interest='画画',theme='森林冒险',
        moral='关心伙伴',style='水彩童话',page_count=4)
    return {**demo_story(settings),'id':'test-export','mode':'demo','revision':1,
            'settings':settings.model_dump(),'moral':settings.moral}


def test_json_roundtrip_and_revision_cache(tmp_path):
    b=book(); first=export_book(b,'json',tmp_path)
    assert json.loads(first.read_text('utf-8'))['title']==b['title']
    assert first==export_book(b,'json',tmp_path)
    b['revision']=2;b['pages'][0]['text']='新故事'
    second=export_book(b,'json',tmp_path)
    assert first!=second
    assert json.loads(second.read_text('utf-8'))['pages'][0]['text']=='新故事'


def test_export_pdf_has_real_document(tmp_path):
    path=export_book(book(),'pdf',tmp_path)
    assert path.read_bytes().startswith(b'%PDF-')
    assert path.stat().st_size>5000


def test_no_audio_export_fails_honestly(tmp_path):
    with pytest.raises(ValueError,match='音频'):
        export_book(book(),'audio',tmp_path)
    with pytest.raises(ValueError,match='音频'):
        export_book(book(),'video',tmp_path)


@pytest.mark.parametrize('url',['/media/../../.env','https://example.com/a.png',
    '/static/%2e%2e/%2e%2e/.env','//example.com/a.png','/etc/passwd'])
def test_export_asset_paths_are_local_and_contained(tmp_path,url):
    assert asset_path(url,tmp_path) is None


def test_reject_invalid_export_format_and_identity(tmp_path):
    with pytest.raises(ValueError):export_book(book(),'exe',tmp_path)
    b=book();b['id']='../../escape'
    with pytest.raises(ValueError):export_book(b,'json',tmp_path)
