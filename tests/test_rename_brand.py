"""A product rename must invalidate old PDF branding without deleting old files."""
import hashlib
import json

from PIL import Image
from pypdf import PdfReader

from xingya.exports import export_book


def test_pdf_rename_bypasses_legacy_cache_and_keeps_old_file(tmp_path):
    media = tmp_path / 'media'
    media.mkdir()
    Image.new('RGB', (32, 32), 'white').save(media / 'scene.png')
    book = {'id': 'renamed-book', 'revision': 1, 'title': '本地缓存验证', 'mode': 'demo',
            'pages': [{'title': '开始阅读', 'text': '这一页用于核对更名后的文件页脚。',
                       'image_url': '/media/scene.png'}]}
    directory = tmp_path / 'exports'
    directory.mkdir()
    old_digest = hashlib.sha256(json.dumps(book, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
    legacy = directory / f'renamed-book-r1-e4-{old_digest}.pdf'
    legacy.write_bytes(b'unchanged legacy PDF cache')

    fresh = export_book(book, 'pdf', tmp_path)
    assert fresh != legacy
    assert legacy.read_bytes() == b'unchanged legacy PDF cache'
    assert '拾光故事匣' in PdfReader(fresh).pages[0].extract_text()
    assert export_book(book, 'pdf', tmp_path) == fresh
