"""Reproducible offline end-to-end technical prototype."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from xingya.service import make_demo_book
from xingya.models import BookSettings
from xingya.store import Store
from xingya.exports import export_book

data=Path(__file__).resolve().parents[2]/'tmp/prototype'
store=Store(data)
book=make_demo_book(BookSettings(name='芽芽',age=6,interest='画画',theme='森林冒险',page_count=4))
store.put('books',book['id'],book)
for fmt in ('json','pdf'):
    print(export_book(book,fmt,data))
