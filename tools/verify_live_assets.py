"""Verify an existing live sample locally; never load app config or call models.

The report proves structure and file integrity, not illustration quality or
listening quality. Only fixed labels/messages and technical metadata are emitted.
"""
from __future__ import annotations

import argparse
import hashlib
from io import BytesIO
import json
import logging
import os
from pathlib import Path
import re
import subprocess
import warnings
from urllib.parse import unquote, urlsplit

import imageio_ffmpeg
from PIL import Image
from pypdf import PdfReader


class VerificationError(Exception):
    pass


def _checked_file(path, maximum):
    path = Path(path).resolve()
    if path.name == ".env" or path.name.startswith(".env."):
        raise VerificationError("configuration_files_are_not_allowed")
    if not path.is_file():
        raise VerificationError("file_missing")
    if not 0 < path.stat().st_size <= maximum:
        raise VerificationError("file_size_invalid")
    return path


def _read_json(path):
    path = _checked_file(path, 4 * 1024 * 1024)
    try:
        result = json.loads(path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, ValueError):
        raise VerificationError("json_unreadable") from None
    if not isinstance(result, dict):
        raise VerificationError("json_object_required")
    return result


def _media_file(url, data_dir):
    if not isinstance(url, str):
        raise VerificationError("local_media_path_required")
    try:
        parsed = urlsplit(url)
        path = unquote(parsed.path)
        if (parsed.scheme or parsed.netloc or parsed.query or parsed.fragment
                or not path.startswith("/media/")):
            raise ValueError
        base = (Path(data_dir) / "media").resolve()
        candidate = (base / path[len("/media/"):]).resolve()
        if not candidate.is_relative_to(base):
            raise ValueError
    except (ValueError, OSError):
        raise VerificationError("local_media_path_required") from None
    return candidate


def _digest(path):
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for chunk in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _image(path):
    path = _checked_file(path, 16 * 1024 * 1024)
    raw = path.read_bytes()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(BytesIO(raw)) as picture:
                if (picture.format not in {"PNG", "JPEG", "WEBP"}
                        or max(picture.size) > 8192 or picture.width * picture.height > 24_000_000):
                    raise VerificationError("image_dimensions_or_format_invalid")
                picture.verify()
            with Image.open(BytesIO(raw)) as picture:
                picture.load()
                return {"format": picture.format, "width": picture.width,
                        "height": picture.height, "bytes": len(raw),
                        "sha256": hashlib.sha256(raw).hexdigest(), "pixels_decoded": True}
    except VerificationError:
        raise
    except Exception:
        raise VerificationError("image_decode_failed") from None


def _progress_timeline_end(progress):
    values = []
    for line in progress.splitlines():
        name, _, value = line.partition("=")
        if name == "out_time_us":
            try:
                values.append(int(value) / 1_000_000)
            except ValueError:
                pass
        elif name == "out_time":
            try:
                hours, minutes, seconds = value.split(":")
                values.append(int(hours) * 3600 + int(minutes) * 60 + float(seconds))
            except ValueError:
                pass
    return round(max(values), 6) if values else None


def _stream_timing(frames, *, fps=None):
    """Use decoded sample/frame counts separately from presentation timestamps."""
    if not frames:
        return None
    gaps, overlaps = [], []
    for previous, current in zip(frames, frames[1:]):
        distance = current["pts"] - previous["pts"] - previous["seconds"]
        # FFmpeg prints timestamps with limited decimal precision. One ms is
        # above that rounding noise and well below an AAC frame.
        if distance > .001:
            gaps.append(distance)
        elif distance < -.001:
            overlaps.append(-distance)
    result = {
        "timeline_start_seconds": round(frames[0]["pts"], 6),
        "timeline_end_seconds": round(max(f["pts"] + f["seconds"] for f in frames), 6),
        "positive_gap_count": len(gaps), "positive_gap_seconds": round(sum(gaps), 6),
        "largest_gap_seconds": round(max(gaps, default=0), 6),
        "overlap_count": len(overlaps), "overlap_seconds": round(sum(overlaps), 6),
    }
    if fps is not None:
        result.update(decoded_video_frames=len(frames), fps=round(fps, 6),
                      frame_count_seconds=round(len(frames) / fps, 6))
    else:
        rates = {f["rate"] for f in frames}
        result.update(decoded_audio_samples=sum(f["samples"] for f in frames),
                      sample_rate=next(iter(rates)) if len(rates) == 1 else None,
                      decoded_sample_seconds=round(sum(f["seconds"] for f in frames), 6))
    return result


def _decode_timing(stderr, *, video):
    audio_frames, video_timestamps = [], []
    fps = None
    for line in stderr.splitlines():
        if "ashowinfo" in line:
            match = re.search(r"\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:\s*([-+\d.eE]+).*?\brate:\s*(\d+)\s+nb_samples:\s*(\d+)", line)
            if match:
                pts, rate, samples = float(match[1]), int(match[2]), int(match[3])
                if rate > 0:
                    audio_frames.append({"pts": pts, "rate": rate, "samples": samples,
                                         "seconds": samples / rate})
        elif "showinfo" in line:
            rate = re.search(r"\bframe_rate:\s*(\d+)\s*/\s*(\d+)", line)
            if rate and int(rate[1]) > 0 and int(rate[2]) > 0:
                fps = int(rate[1]) / int(rate[2])
            match = re.search(r"\bn:\s*\d+\s+pts:\s*-?\d+\s+pts_time:\s*([-+\d.eE]+)", line)
            if match:
                video_timestamps.append(float(match[1]))
    audio = _stream_timing(audio_frames)
    picture = (_stream_timing([{"pts": pts, "seconds": 1 / fps} for pts in video_timestamps], fps=fps)
               if video and fps and video_timestamps else None)
    return audio, picture


def _decode(path, *, video=False):
    path = _checked_file(path, (256 if video else 64) * 1024 * 1024)
    maps = ["-map", "0:v:0", "-map", "0:a:0"] if video else ["-map", "0:a:0"]
    try:
        run = subprocess.run(
            [imageio_ffmpeg.get_ffmpeg_exe(), "-hide_banner", "-nostdin", "-nostats",
             "-v", "info", "-xerror", "-err_detect", "explode", "-progress", "pipe:1",
             "-i", str(path), *maps, *(["-vf", "showinfo"] if video else []),
             "-af", "ashowinfo", "-fps_mode", "passthrough", "-f", "null", "-"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180,
            creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0)
    except subprocess.TimeoutExpired:
        raise VerificationError("media_decode_timeout") from None
    except Exception:
        raise VerificationError("media_decoder_unavailable") from None
    audio, picture = _decode_timing(run.stderr, video=video)
    complete = (run.returncode == 0 and audio is not None and audio["decoded_sample_seconds"] > 0
                and (not video or picture is not None and picture["frame_count_seconds"] > 0))
    result = {"return_code": run.returncode,
              "progress_timeline_end_seconds": _progress_timeline_end(run.stdout),
              "required_streams": ["video", "audio"] if video else ["audio"],
              "bytes": path.stat().st_size, "sha256": _digest(path),
              "complete_decode": complete, "audio": audio}
    if video:
        result["video"] = picture
    if complete:
        consistent = audio["positive_gap_count"] == audio["overlap_count"] == 0
        if video:
            tolerance = 1 / picture["fps"] + 2048 / audio["sample_rate"] if audio["sample_rate"] else .12
            difference = abs(picture["frame_count_seconds"] - audio["decoded_sample_seconds"])
            result.update(audio_video_duration_difference_seconds=round(difference, 6),
                          alignment_tolerance_seconds=round(tolerance, 6),
                          alignment_tolerance_basis="one_video_frame_plus_two_AAC_frames")
            consistent = (consistent and picture["positive_gap_count"] == picture["overlap_count"] == 0
                          and difference <= tolerance
                          and abs(audio["timeline_start_seconds"] - picture["timeline_start_seconds"]) <= tolerance)
        result["timing_consistent"] = consistent
        if not consistent:
            result["error"] = "media_timing_gap_or_duration_mismatch"
    if not result["complete_decode"]:
        result["error"] = "media_decode_failed"
    return result


def _pdf(path, pages):
    path = _checked_file(path, 128 * 1024 * 1024)
    logger = logging.getLogger("pypdf")
    previous_level = logger.level
    try:
        logger.setLevel(logging.CRITICAL)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            reader = PdfReader(str(path))
            extracted = "".join("".join((page.extract_text() or "").split()) for page in reader.pages)
            matched = ["".join(page["text"].split()) in extracted for page in pages]
            if len(reader.pages) < len(pages) or not all(matched):
                raise VerificationError("pdf_body_text_incomplete")
            return {"pages": len(reader.pages), "body_pages_matched": sum(matched),
                    "bytes": path.stat().st_size, "sha256": _digest(path)}
    except VerificationError:
        raise
    except Exception:
        raise VerificationError("pdf_unreadable") from None
    finally:
        logger.setLevel(previous_level)


def verify(book_json, data_dir, exports_dir=None):
    report = {"verification": "local_live_asset_integrity", "passed": False,
              "network_requests": 0, "model_requests": 0, "checks": [],
              "visual_review": "not_performed", "listening_review": "not_performed"}

    def check(label, operation):
        try:
            details = operation()
            passed = details.get("complete_decode", True) and details.get("timing_consistent", True)
            report["checks"].append({"label": label, "passed": passed, **details})
            return details
        except Exception as error:
            message = str(error) if isinstance(error, VerificationError) else "local_file_check_failed"
            report["checks"].append({"label": label, "passed": False, "error": message})
            return None

    book = None
    try:
        book = _read_json(book_json)
        pages = book.get("pages")
        reference = book.get("character_reference", {})
        if (not isinstance(pages, list) or len(pages) != 4 or not isinstance(reference, dict)
                or reference.get("status") != "ready" or book.get("generation_issues") != []
                or any(not isinstance(page, dict) or not isinstance(page.get("text"), str)
                       or not page["text"].strip() or page.get("character_reference_used") is not True
                       or any(page.get(kind + "_source") != "live" for kind in ("text", "image", "audio"))
                       for page in pages)):
            raise VerificationError("four_complete_live_pages_and_reference_required")
        report["checks"].append({"label": "book_metadata", "passed": True, "page_count": 4})
    except Exception as error:
        message = str(error) if isinstance(error, VerificationError) else "book_metadata_invalid"
        report["checks"].append({"label": "book_metadata", "passed": False, "error": message})
        return report

    check("character_reference_image", lambda: _image(_media_file(reference.get("image_url"), data_dir)))
    for index, page in enumerate(pages, 1):
        check(f"page_{index}_image", lambda page=page: _image(_media_file(page.get("image_url"), data_dir)))
        check(f"page_{index}_audio", lambda page=page: _decode(_media_file(page.get("audio_url"), data_dir)))

    def distinct_images():
        hashes = [item.get("sha256") for item in report["checks"]
                  if item["label"].startswith("page_") and item["label"].endswith("_image") and item["passed"]]
        if len(hashes) != 4 or len(set(hashes)) != 4:
            raise VerificationError("four_distinct_page_images_required")
        return {"unique_page_images": 4}

    check("page_images_distinct", distinct_images)
    if exports_dir is not None:
        directory = Path(exports_dir)

        def exported_json():
            if _read_json(directory / "book.json") != book:
                raise VerificationError("exported_json_differs_from_book")
            return {"matches_source": True, "sha256": _digest(directory / "book.json")}

        check("export_json", exported_json)
        check("export_pdf", lambda: _pdf(directory / "book.pdf", pages))
        exported_audio = check("export_audio", lambda: _decode(directory / "book.mp3"))
        exported_video = check("export_video", lambda: _decode(directory / "book.mp4", video=True))
        if exported_audio and exported_video and exported_audio.get("audio") and exported_video.get("video") and exported_video.get("audio"):
            def alignment():
                tolerance = exported_video.get("alignment_tolerance_seconds", .12)
                source_seconds = exported_audio["audio"]["decoded_sample_seconds"]
                video_seconds = exported_video["video"]["frame_count_seconds"]
                muxed_audio_seconds = exported_video["audio"]["decoded_sample_seconds"]
                return {"timing_consistent": max(abs(source_seconds - video_seconds),
                                                  abs(source_seconds - muxed_audio_seconds)) <= tolerance,
                        "source_audio_sample_seconds": source_seconds,
                        "video_frame_count_seconds": video_seconds,
                        "muxed_audio_sample_seconds": muxed_audio_seconds,
                        "tolerance_seconds": tolerance}
            check("export_audio_video_alignment", alignment)
    report["passed"] = all(item["passed"] for item in report["checks"])
    return report


class _Parser(argparse.ArgumentParser):
    def error(self, _message):
        print(json.dumps({"passed": False, "error": "invalid_command_arguments"}))
        raise SystemExit(2)


def main():
    parser = _Parser(description="Pure local validation of an existing four-page live sample.")
    parser.add_argument("--book-json", required=True, type=Path)
    parser.add_argument("--data-dir", required=True, type=Path)
    parser.add_argument("--exports-dir", type=Path)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    result = verify(args.book_json, args.data_dir, args.exports_dir)
    encoded = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output is not None:
        try:
            if args.output.name == ".env" or args.output.name.startswith(".env."):
                raise ValueError
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(encoded + "\n", encoding="utf-8")
        except (OSError, ValueError):
            print(json.dumps({"passed": False, "error": "report_write_failed"}))
            return 2
    print(encoded)
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
