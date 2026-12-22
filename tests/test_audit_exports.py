"""Audit regressions: readable boundary cases and honest recoverable failures."""
from dataclasses import replace
from pathlib import Path
import subprocess
import pytest
from fastapi.testclient import TestClient
from pypdf import PdfReader
from xingya.app import create_app
from xingya.config import Settings
from xingya import exports
from xingya.models import BookSettings
from xingya.service import make_demo_book


def sample():
    return make_demo_book(BookSettings(name='芽芽',age=6,page_count=4),book_id='audit-export')


def test_long_chinese_content_survives_pdf_pagination(tmp_path):
    book=sample()
    book['title']='一本标题很长的绘本'*8
    book['pages'][0]['title']='我们与朋友共同经历的奇妙探险'*5
    book['pages'][0]['text']='榕'*1900+'这是正文最后一句。'
    document=PdfReader(exports.export_book(book,'pdf',tmp_path))
    text=''.join(p.extract_text() for p in document.pages)
    assert len(document.pages)>4
    assert text.count('榕')==1900
    assert '这是正文最后一句。' in text
    assert all(float(p.mediabox.width)==792 and float(p.mediabox.height)==612 for p in document.pages)


def test_missing_picture_does_not_silently_export_blank_page(tmp_path):
    b=sample();b['pages'][0]['image_url']='/media/missing.png'
    with pytest.raises(ValueError,match='插画文件缺失'):
        exports.export_book(b,'pdf',tmp_path)


def test_corrupt_picture_is_recoverable_and_not_cached(tmp_path):
    media=tmp_path/'media';media.mkdir()
    (media/'broken.png').write_bytes(b'\x89PNG\r\n\x1a\nnot-an-image')
    b=sample();b['pages'][0]['image_url']='/media/broken.png'
    with pytest.raises(ValueError,match='插画无法读取'):
        exports.export_book(b,'pdf',tmp_path)
    assert not list((tmp_path/'exports').glob('*.pdf'))


def test_failed_export_never_publishes_partial_cache(tmp_path,monkeypatch):
    original=exports._pdf
    def fail(book,path,data):
        path.write_bytes(b'%PDF-partial')
        raise ValueError('injected interruption')
    monkeypatch.setattr(exports,'_pdf',fail)
    with pytest.raises(ValueError):exports.export_book(sample(),'pdf',tmp_path)
    assert not list((tmp_path/'exports').glob('*.pdf'))
    monkeypatch.setattr(exports,'_pdf',original)
    assert len(PdfReader(exports.export_book(sample(),'pdf',tmp_path)).pages)==4


def test_same_revision_with_changed_content_does_not_reuse_stale_json(tmp_path):
    b=sample();one=exports.export_book(b,'json',tmp_path)
    b['pages'][0]['text']='新内容（模拟旧版本迁移未递增修订号）。'
    two=exports.export_book(b,'json',tmp_path)
    assert one!=two
    assert '新内容' in two.read_text('utf-8')


def test_ffmpeg_timeout_is_actionable(monkeypatch):
    def timeout(*args,**kwargs):raise subprocess.TimeoutExpired('ffmpeg',240)
    monkeypatch.setattr(exports.subprocess,'run',timeout)
    with pytest.raises(ValueError,match='时间限制'):exports._ffmpeg([])


def test_export_os_error_does_not_leak_internal_path(tmp_path,monkeypatch):
    config=replace(Settings.from_env(),data_dir=tmp_path,mode='demo')
    with TestClient(create_app(config)) as client:
        client.app.state.service.store.put('books','audit-export',sample())
        def denied(*args):raise PermissionError('private/internal/path')
        monkeypatch.setattr(exports,'export_book',denied)
        result=client.get('/api/books/audit-export/export?format=pdf')
        assert result.status_code==409
        assert 'private/internal' not in result.text
        assert '权限' in result.json()['detail']


def test_manual_edit_provenance_and_review_warning(tmp_path):
    config=replace(Settings.from_env(),data_dir=tmp_path,mode='demo')
    with TestClient(create_app(config)) as client:
        b=sample();b['pages'][0].update(audio_url='/media/old.mp3',audio_source='local-windows')
        client.app.state.service.store.put('books',b['id'],b)
        response=client.patch('/api/books/audit-export/pages/1',json={'title':'新的标题','text':'更新后的文字。'})
        current=response.json();page=current['pages'][0]
        assert page['audio_url'] is None and page['audio_source']=='browser'
        assert page['text_source']=='manual' and page['image_needs_review']
        assert '更新后的文字。' in page['visual_prompt']
        assert any('图文' in warning for warning in current['warnings'])
