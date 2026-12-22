"""Produce reviewable course-design samples from an existing book."""
import json
import shutil
from pathlib import Path
from xingya.bootstrap import seed_examples
from xingya.config import Settings
from xingya.exports import asset_path, export_book
from xingya.service import refresh_provenance


def main():
    settings=Settings.from_env()
    store=seed_examples()
    book=refresh_provenance(store.get('books','example-forest'))
    out=settings.root/'outputs';out.mkdir(exist_ok=True)
    for fmt in ('json','pdf','audio','video'):
        result=export_book(book,fmt,settings.data_dir)
        suffix={'audio':'mp3','video':'mp4'}.get(fmt,fmt)
        dest=out/f'forest-story.{suffix}'
        shutil.copyfile(result,dest)
        print(f'{dest.name}: {dest.stat().st_size} bytes')
    image=asset_path(book['pages'][0]['image_url'],settings.data_dir)
    if image:shutil.copyfile(image,out/'forest-cover.png')


if __name__=='__main__':main()
