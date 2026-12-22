"""Build narration inputs and convert locally synthesized samples. Windows optional."""
import json
import subprocess
from pathlib import Path
import imageio_ffmpeg
from xingya.models import BookSettings
from xingya.demo import THEMES, demo_story

ROOT=Path(__file__).resolve().parents[1]


def main():
    tmp=ROOT/'tmp'; tmp.mkdir(exist_ok=True)
    rows=[]
    for theme,item in THEMES.items():
        story=demo_story(BookSettings(name='芽芽',age=6,interest='画画',theme=theme,
             moral='勇敢尝试，也记得关心和帮助伙伴',style='水彩童话',page_count=4))
        for p in story['pages']:
            rows.append({'slug':item['asset'],'page_id':p['id'],'title':p['title'],'text':p['text']})
    (tmp/'narration.json').write_text(json.dumps(rows,ensure_ascii=False),encoding='utf-8')
    subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(ROOT/'tools/build_sample_audio.ps1')],check=True)
    out=ROOT/'web/assets/audio';out.mkdir(exist_ok=True)
    for row in rows:
        basename=f'{row["slug"]}-{row["page_id"]}'
        subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-y','-hide_banner','-loglevel','error',
            '-i',str(tmp/f'{basename}.wav'),'-c:a','libmp3lame','-b:a','96k',str(out/f'{basename}.mp3')],check=True)
    print(f'Prepared {len(rows)} sample audio files (Windows offline synthesis).')


if __name__=='__main__':main()
