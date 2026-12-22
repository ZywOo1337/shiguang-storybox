"""Portable, revision-keyed book exports. Exporters only read local project assets."""
from __future__ import annotations

import json
import hashlib
from io import BytesIO
import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from urllib.parse import unquote, urlsplit

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont, ImageOps, UnidentifiedImageError
from reportlab.lib import colors
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas
from reportlab.lib.utils import ImageReader
from .config import _dotenv

ROOT = Path(__file__).resolve().parents[2]
_lock = threading.Lock()


def asset_path(url: str | None, data_dir: Path) -> Path | None:
    """No network fetches or absolute user paths in export processing."""
    if not url:
        return None
    path = unquote(urlsplit(url).path)
    if urlsplit(url).scheme or urlsplit(url).netloc:
        return None
    if path.startswith('/static/'):
        base, tail = ROOT / 'web', path[len('/static/'):]
    elif path.startswith('/media/'):
        base, tail = data_dir / 'media', path[len('/media/'):]
    else:
        return None
    candidate = (base / tail).resolve()
    if not candidate.is_relative_to(base.resolve()):
        return None
    return candidate if candidate.is_file() else None


def _wrap(text: str, measure, width: float) -> list[str]:
    result = []
    for paragraph in text.split('\n'):
        line = ''
        for char in paragraph:
            if line and measure(line + char) > width:
                result.append(line)
                line = char
            else:
                line += char
        result.append(line)
    return result


def _pdf(book: dict, destination: Path, data_dir: Path):
    pdfmetrics.registerFont(UnicodeCIDFont('STSong-Light'))
    w, h = 792, 612
    c = canvas.Canvas(str(destination), pagesize=(w, h))
    c.setTitle(book['title'])
    c.setAuthor('拾光故事匣 · Shiguang Storybox')
    def furniture(index, continuation=0):
        c.setFillColor(colors.HexColor('#FBF7EE'))
        c.rect(0, 0, w, h, fill=1, stroke=0)
        c.setFillColor(colors.HexColor('#24483E'))
        header_size=10
        while pdfmetrics.stringWidth(book['title'],'STSong-Light',header_size)>w-70:
            header_size-=.5
        c.setFont('STSong-Light',header_size)
        c.drawString(34,578,book['title'])
        c.setFont('STSong-Light',9)
        label=f'{index+1} / {len(book["pages"])}'+(f' · 续{continuation}' if continuation else '')
        c.drawRightString(w-35,23,label)
        c.drawString(35,23,'拾光故事匣 · 示例作品' if book['mode']=='demo' else '拾光故事匣')

    def title(text, y):
        size=20
        while True:
            lines=_wrap(text,lambda s:pdfmetrics.stringWidth(s,'STSong-Light',size),w-80)
            if len(lines)<=2 or size<=12:break
            size-=1
        c.setFont('STSong-Light',size)
        for n,line in enumerate(lines):c.drawString(38,y-n*(size+5),line)
        return y-len(lines)*(size+5)-7

    for index, page in enumerate(book['pages']):
        furniture(index)
        image = asset_path(page.get('image_url'), data_dir)
        if not image:
            raise ValueError(f'第 {index+1} 页插画文件缺失，请重新生成插画后导出。')
        try:
            with Image.open(image) as source:
                reduced=source.convert('RGB')
                reduced.thumbnail((1600,1200))
                jpeg=BytesIO();reduced.save(jpeg,format='JPEG',quality=90)
                jpeg.seek(0)
            c.drawImage(ImageReader(jpeg), 32, 185, width=w-64, height=365,
                        preserveAspectRatio=True, anchor='c', mask='auto')
        except (OSError, ValueError, Image.DecompressionBombError):
            raise ValueError(f'第 {index+1} 页插画无法读取，请重新生成插画后导出。') from None
        c.setFillColor(colors.HexColor('#24483E'))
        y=title(page['title'],159)
        size,leading=13,21
        lines=_wrap(page['text'],lambda s:pdfmetrics.stringWidth(s,'STSong-Light',size),w-80)
        continuation=0
        for line in lines:
            if y<48:
                c.showPage()
                continuation+=1
                furniture(index,continuation)
                y=title(page['title']+'（续）',530)
            c.setFont('STSong-Light',size)
            c.drawString(40,y,line)
            y-=leading
        c.showPage()
    c.save()


def _ffmpeg(args: list[str]):
    try:
        run = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-loglevel', 'error', '-y', *args],
                             capture_output=True, timeout=240,
                             creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
    except subprocess.TimeoutExpired:
        raise ValueError('媒体合成超过时间限制，请缩短单页文字后重试。') from None
    except OSError:
        raise ValueError('媒体处理工具无法启动，请检查 FFmpeg 安装和运行权限。') from None
    if run.returncode:
        raise ValueError('媒体合成失败，请检查音频文件和本地 FFmpeg 运行环境。')


def _audio_files(book, data_dir):
    files = [asset_path(p.get('audio_url'), data_dir) for p in book['pages']]
    if not all(files):
        raise ValueError('这本绘本尚未生成全部页面的音频。设备朗读不能直接导出，请先生成配音或体验带配音的示例绘本。')
    return files


def _concat(files: list[Path], destination: Path, temp: Path, *, video=False):
    # Controlled filenames avoid shell and ffconcat filename interpolation.
    safe = []
    for n, path in enumerate(files):
        target = temp / f'part-{n}{path.suffix}'
        if path != target:
            shutil.copyfile(path, target)
        safe.append(target)
    listing = temp / 'concat.txt'
    listing.write_text(''.join(f"file '{p.name}'\n" for p in safe), encoding='utf-8')
    args = ['-f', 'concat', '-safe', '0', '-i', str(listing)]
    args += ['-c', 'copy', '-movflags', '+faststart'] if video else ['-vn', '-c:a', 'libmp3lame', '-b:a', '128k']
    _ffmpeg([*args, str(destination)])


def _font(size):
    env={**_dotenv(ROOT/'.env'),**os.environ}
    for path in [env.get('XINGYA_FONT',''), 'C:/Windows/Fonts/simhei.ttf',
                 '/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc',
                 '/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc']:
        if path and Path(path).exists():
            return ImageFont.truetype(path, size)
    raise ValueError('视频导出需要中文字体，请设置 XINGYA_FONT 为本机中文字体文件路径。PDF 导出不受影响。')


def _video_frame(book, page, index, data_dir):
    img = Image.new('RGB', (960, 720), '#FBF7EE')
    pic = asset_path(page.get('image_url'), data_dir)
    if not pic:
        raise ValueError(f'第 {index+1} 页插画文件缺失，请重新生成后导出。')
    try:
        with Image.open(pic) as original:
            img.paste(ImageOps.fit(original.convert('RGB'), (896, 424)), (32, 50))
    except (OSError, ValueError, Image.DecompressionBombError):
        raise ValueError(f'第 {index+1} 页插画无法读取，请重新生成后导出。') from None
    draw = ImageDraw.Draw(img)
    for text,position,initial in ((book['title'],(32,16),18),(page['title'],(38,493),29)):
        size=initial
        while size>10 and draw.textlength(text,font=_font(size))>884:size-=1
        if draw.textlength(text,font=_font(size))>884:
            raise ValueError('视频标题过长，请缩短标题后导出。')
        draw.text(position,text,font=_font(size),fill='#24483e')
    size=24
    while size >= 13:
        font=_font(size)
        lines=_wrap(page['text'], lambda s: draw.textlength(s, font=font), 884)
        if len(lines)*(size+8) <= 144:
            break
        size-=1
    if len(lines)*(size+8)>144:
        raise ValueError('该页文字过长，无法清晰排入视频字幕。请缩短文字，或使用 PDF/JSON 导出完整内容。')
    for j,line in enumerate(lines):
        draw.text((38,542+j*(size+8)), line, font=font, fill='#374a42')
    draw.text((38,692), f'拾光故事匣  ·  {index+1}/{len(book["pages"])}', font=_font(16), fill='#777b6c')
    return img

def _video(book, destination: Path, data_dir: Path, temp: Path):
    audios = _audio_files(book, data_dir)
    # Count fully decoded PCM samples, including the decoder's MP3 delay/padding
    # handling. Container headers round durations and are not a precise clock.
    durations = [_decoded_audio_duration(audio) for audio in audios]
    listing = temp / 'frames.txt'
    frame_entries = []
    for n, (page, audio) in enumerate(zip(book['pages'], audios)):
        img=_video_frame(book,page,n,data_dir)
        frame=temp/f'frame-{n}.png'; img.save(frame)
        frame_entries.append(f"file '{frame.name}'\nduration {durations[n]:.9f}\n")
    # Repeat the final still so the concat demuxer can honor its duration. The
    # explicit total output limit below discards the extra terminating frame.
    frame_entries.append(f"file 'frame-{len(audios)-1}.png'\n")
    listing.write_text(''.join(frame_entries), encoding='utf-8')
    args = ['-f', 'concat', '-safe', '0', '-i', str(listing)]
    for audio in audios:
        args += ['-i', str(audio)]
    filters = [f'[{n+1}:a:0]aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo,asetpts=PTS-STARTPTS[a{n}]'
               for n in range(len(audios))]
    filters.append(''.join(f'[a{n}]' for n in range(len(audios)))
                   + f'concat=n={len(audios)}:v=0:a=1,asetpts=N/SR/TB[audio]')
    # Encode one continuous audio stream and one video, rather than independently
    # buffering/encoding each looping still and copying their unequal timelines.
    _ffmpeg([*args, '-filter_complex', ';'.join(filters), '-map', '0:v:0', '-map', '[audio]',
             '-vf', 'fps=15', '-t', f'{sum(durations):.9f}',
             '-c:v', 'libx264', '-tune', 'stillimage', '-preset', 'veryfast', '-crf', '25',
             '-c:a', 'aac', '-b:a', '128k', '-ac', '2', '-ar', '44100', '-pix_fmt', 'yuv420p',
             '-movflags', '+faststart', str(destination)])


def _decoded_audio_duration(path: Path) -> float:
    """Measure a local audio file by complete decoding to 44.1 kHz mono PCM."""
    try:
        run = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-loglevel', 'error',
                              '-i', str(path), '-map', '0:a:0', '-vn', '-ac', '1', '-ar', '44100',
                              '-c:a', 'pcm_s16le', '-f', 's16le', 'pipe:1'], capture_output=True, timeout=240,
                             creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    except subprocess.TimeoutExpired:
        raise ValueError('音频完整解码超过时间限制，请缩短单页文字后重试。') from None
    except OSError:
        raise ValueError('音频测量工具无法启动，请检查本地 FFmpeg。') from None
    if run.returncode or not run.stdout or len(run.stdout) % 2:
        raise ValueError('页面音频无法完整解码，请重新生成该页配音后导出。')
    return len(run.stdout) / (44100 * 2)


def export_book(book: dict, format: str, data_dir: Path) -> Path:
    if format not in {'json','pdf','audio','video'}:
        raise ValueError('不支持的导出格式。')
    # Book IDs come from database, still enforce file component safety.
    ident = book['id']
    if not ident.replace('-','').replace('_','').isalnum():
        raise ValueError('绘本标识无效。')
    data_dir=Path(data_dir)
    directory=data_dir/'exports'; directory.mkdir(parents=True,exist_ok=True)
    suffix={'audio':'mp3','video':'mp4'}.get(format,format)
    # Content digest also invalidates legacy caches after source metadata changes.
    digest_input=json.dumps(book,ensure_ascii=False,sort_keys=True)
    # A renamed PDF footer must not reuse a file cached with the former brand.
    # Story/media exports retain their existing cache identity.
    if format=='pdf':
        digest_input+='|pdf-brand:shiguang-storybox-v1'
    digest=hashlib.sha256(digest_input.encode()).hexdigest()[:12]
    destination=directory/f'{ident}-r{book.get("revision",1)}-e4-{digest}.{suffix}'
    with _lock:
        if destination.exists():
            return destination
        with tempfile.TemporaryDirectory(prefix='xingya-export-',dir=directory) as folder:
            temp=Path(folder)
            staging=temp/f'export.{suffix}'
            if format=='json':
                staging.write_text(json.dumps(book,ensure_ascii=False,indent=2),encoding='utf-8')
            elif format=='pdf':
                _pdf(book,staging,data_dir)
            elif format=='audio':
                _concat(_audio_files(book,data_dir),staging,temp)
            else:
                _video(book,staging,data_dir,temp)
            # Same-filesystem atomic replacement prevents interrupted partial caches.
            os.replace(staging,destination)
    return destination
