"""Real local FFmpeg timing regressions with synthetic audio; no cloud or .env."""
from array import array
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess
import wave

import imageio_ffmpeg
from PIL import Image
import pytest

from xingya import exports


@pytest.fixture(autouse=True)
def no_configuration_reads(monkeypatch):
    def fail(*args):
        pytest.fail("Timing tests must never read .env")
    monkeypatch.setattr(exports, '_dotenv', fail)
    # Typography is independent of media timing. Solid, distinct pages let the
    # decoded video identify real scene boundaries without application fonts.
    colors = ['#b7773e', '#2c7a78', '#254e70', '#a06b92']
    monkeypatch.setattr(exports, '_video_frame', lambda book, page, index, data_dir:
                        Image.new('RGB', (960, 720), colors[index]))


def ffmpeg(args):
    result = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), '-hide_banner', '-nostats', *args],
                            capture_output=True, timeout=90,
                            creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    assert result.returncode == 0, 'Local FFmpeg validation failed; upstream bodies and paths are not printed'
    return result


def decoded_audio_seconds(path):
    # Independent measurement at 48 kHz, rather than mirroring the exporter's
    # 44.1 kHz duration helper or trusting a rounded container header.
    result = ffmpeg(['-v', 'error', '-i', str(path), '-map', '0:a:0', '-ac', '1', '-ar', '48000',
                     '-c:a', 'pcm_s16le', '-f', 's16le', 'pipe:1'])
    return len(result.stdout) / 96000


def audio_timeline(path):
    result = ffmpeg(['-v', 'info', '-i', str(path), '-map', '0:a:0', '-af', 'ashowinfo', '-f', 'null', 'NUL'])
    frames = []
    for line in result.stderr.decode(errors='replace').splitlines():
        if 'Parsed_ashowinfo' not in line or 'pts_time:' not in line:
            continue
        pts, count, rate = (re.search(pattern, line) for pattern in (r'pts_time:([\d.e+\-]+)', r'nb_samples:(\d+)', r'rate:(\d+)'))
        if pts and count and rate:
            frames.append((float(pts[1]), int(count[1]), int(rate[1])))
    assert frames
    gaps = [current[0] - (previous[0] + previous[1] / previous[2]) for previous, current in zip(frames, frames[1:])]
    return frames, gaps


def video_timeline(path):
    result = ffmpeg(['-v', 'info', '-i', str(path), '-map', '0:v:0', '-an', '-vf', 'showinfo', '-f', 'null', 'NUL'])
    frames = []
    for line in result.stderr.decode(errors='replace').splitlines():
        if 'Parsed_showinfo' not in line or 'pts_time:' not in line:
            continue
        pts, checksum = re.search(r'pts_time:([\d.e+\-]+)', line), re.search(r'checksum:([A-F0-9]+)', line)
        if pts and checksum:
            frames.append((float(pts[1]), checksum[1]))
    assert frames
    # A static H.264 frame may have tiny reconstruction differences. Use a
    # scene detector for boundaries, rather than treating every checksum as a cut.
    result = ffmpeg(['-v', 'info', '-i', str(path), '-map', '0:v:0', '-an',
                     '-vf', 'select=eq(n\\,0)+gt(scene\\,0.03),showinfo', '-f', 'null', 'NUL'])
    cuts = [float(match[1]) for line in result.stderr.decode(errors='replace').splitlines()
            if 'Parsed_showinfo' in line and (match := re.search(r'pts_time:([\d.e+\-]+)', line))]
    return frames, cuts


def fixture_book(tmp_path, durations):
    media = tmp_path / 'media'
    media.mkdir()
    pages = []
    for index, duration in enumerate(durations):
        wav = media / f'source-{index}.wav'
        mp3 = media / f'page-{index}.mp3'
        rate = 44100
        samples = array('h', (int(7500 * math.sin(2 * math.pi * (330 + index * 110) * n / rate))
                              for n in range(round(duration * rate))))
        with wave.open(str(wav), 'wb') as output:
            output.setnchannels(1)
            output.setsampwidth(2)
            output.setframerate(rate)
            output.writeframes(samples.tobytes())
        ffmpeg(['-v', 'error', '-y', '-i', str(wav), '-c:a', 'libmp3lame', '-b:a', '96k', str(mp3)])
        pages.append({'id': index + 1, 'title': f'Page {index + 1}', 'text': 'Synthetic local narration.',
                      'audio_url': '/media/' + mp3.name, 'image_url': '/media/not-used-by-timing-fixture.png'})
    return {'id': 'video-timing-fixture', 'revision': 1, 'mode': 'demo', 'title': 'Offline timing regression', 'pages': pages}


@pytest.mark.parametrize('durations', [(0.457, 0.673), (0.457, 0.673, 0.523, 0.741)])
def test_real_video_tracks_follow_audio_without_per_page_padding(tmp_path, durations):
    book = fixture_book(tmp_path, durations)
    sources = [tmp_path / page['audio_url'].lstrip('/') for page in book['pages']]
    actual = [decoded_audio_seconds(source) for source in sources]
    expected = sum(actual)
    exported = exports.export_book(book, 'video', tmp_path)
    assert '-e4-' in exported.name
    audio_seconds = decoded_audio_seconds(exported)
    audio, gaps = audio_timeline(exported)
    video, cuts = video_timeline(exported)
    video_end = video[-1][0] + 1 / 15
    audio_end = audio[-1][0] + audio[-1][1] / audio[-1][2]
    # One CFR frame and AAC rounding are expected; multi-second per-page
    # silence/held frames from the former clip pipeline fail these assertions.
    aac_rounding = 2 * 1024 / 44100
    av_rounding = 1 / 15 + aac_rounding
    assert abs(audio_seconds - expected) < aac_rounding
    assert abs(audio_end - expected) < aac_rounding
    assert abs(video_end - expected) < av_rounding
    assert abs(video_end - audio_end) < av_rounding
    assert abs(len(video) - expected * 15) <= 1
    assert max(abs(gap) for gap in gaps) < 0.0001
    assert len(cuts) == len(durations)
    boundaries = [sum(actual[:index]) for index in range(len(actual))]
    assert all(abs(cut - boundary) < 0.11 for cut, boundary in zip(cuts, boundaries))
    assert exported == exports.export_book(book, 'video', tmp_path)


def test_e4_ignores_existing_e3_export_without_overwriting_it(tmp_path):
    book = {'id': 'cache-version', 'revision': 1, 'title': 'Offline fixture', 'pages': []}
    digest = hashlib.sha256(json.dumps(book, ensure_ascii=False, sort_keys=True).encode()).hexdigest()[:12]
    directory = tmp_path / 'exports'
    directory.mkdir()
    old = directory / f'cache-version-r1-e3-{digest}.json'
    old.write_bytes(b'legacy cache must remain untouched')
    fresh = exports.export_book(book, 'json', tmp_path)
    assert '-e4-' in fresh.name and fresh != old
    assert json.loads(fresh.read_text(encoding='utf-8')) == book
    assert old.read_bytes() == b'legacy cache must remain untouched'


def test_corrupt_audio_fails_before_video_can_be_published(tmp_path):
    media = tmp_path / 'media'
    media.mkdir()
    (media / 'broken.mp3').write_bytes(b'not an mp3 stream')
    book = {'id': 'bad-audio', 'revision': 1, 'pages': [{'audio_url': '/media/broken.mp3'}]}
    with pytest.raises(ValueError, match='完整解码'):
        exports.export_book(book, 'video', tmp_path)
    assert not list((tmp_path / 'exports').glob('*.mp4'))
