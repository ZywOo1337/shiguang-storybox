"""Optional Windows offline narration; never misrepresented as cloud model speech."""
import json
import os
from pathlib import Path
import subprocess
import threading
from uuid import uuid4
import imageio_ffmpeg
from .config import ROOT, _dotenv

_lock=threading.Lock()


def local_audio(text: str, data_dir: Path) -> str | None:
    env={**_dotenv(ROOT/'.env'),**os.environ}
    if os.name != 'nt' or env.get('XINGYA_LOCAL_TTS','1').lower() in {'0','false','off'}:
        return None
    media=Path(data_dir)/'media';media.mkdir(parents=True,exist_ok=True)
    identity=uuid4().hex
    wave=media/f'{identity}.wav'
    mp3=media/f'{identity}.mp3'
    tool=Path(__file__).resolve().parents[2]/'tools'/'narrate.ps1'
    try:
        with _lock:
            script=subprocess.run(['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(tool)],
                input=json.dumps({'text':text,'output':str(wave)},ensure_ascii=True).encode('ascii'),
                capture_output=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
            if script.returncode or not wave.exists():
                return None
            result=subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-hide_banner','-loglevel','error','-y',
                '-i',str(wave),'-c:a','libmp3lame','-b:a','96k',str(mp3)],capture_output=True,timeout=60,
                creationflags=subprocess.CREATE_NO_WINDOW)
            if result.returncode or not mp3.exists():
                return None
        return f'/media/{mp3.name}'
    except (OSError, RuntimeError, subprocess.SubprocessError):
        return None
    finally:
        try:
            if wave.exists():
                wave.unlink()
            # A failed encoder can leave a zero-byte MP3 behind.
            if mp3.exists() and mp3.stat().st_size == 0:
                mp3.unlink()
        except OSError:
            pass
