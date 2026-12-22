"""Compose four saved local illustrations for an academic report, entirely offline.

Example (does not import the application or read .env)::

    python tools/plot_live_sample.py --book-json outputs/live-acceptance-20261024/book.json \
        --data-dir /absolute/path/to/data --output-dir outputs/live-acceptance-20261024/figures

The input images are displayed in full without cropping, recoloring or annotation
inside the image. Only panel letters and page titles are added in the margins.
"""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
from io import BytesIO
import json
from pathlib import Path
import shutil
import sys
from urllib.parse import urlsplit
import warnings


ROOT = Path(__file__).resolve().parents[1]


def load_plot_dependencies():
    # Reuse the course report's existing isolated plotting dependencies when
    # this script runs in the bundled document Python. No installs or network.
    dependencies = ROOT.parent / "报告材料" / ".build" / "plot_dependencies"
    if dependencies.is_dir():
        sys.path.insert(0, str(dependencies))
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.font_manager import FontProperties
        from matplotlib.offsetbox import AnnotationBbox, HPacker, TextArea
        from PIL import Image
    except ImportError as error:
        raise ValueError("需要本机 matplotlib 与 Pillow；本脚本不会联网安装依赖") from error
    return plt, FontProperties, AnnotationBbox, HPacker, TextArea, Image


def controlled_media_path(value, data_dir: Path) -> Path:
    """Accept only /media/ URLs resolving inside the supplied media directory."""
    if not isinstance(value, str):
        raise ValueError("图片地址必须为当前应用的 /media/ 本地地址")
    parsed = urlsplit(value)
    if (parsed.scheme or parsed.netloc or parsed.query or parsed.fragment
            or not value.startswith("/media/") or "\\" in value):
        raise ValueError("仅允许 /media/ 本地图片，不允许远程地址或查询参数")
    media = (data_dir / "media").resolve()
    path = (media / value[len("/media/"):]).resolve()
    if not path.is_relative_to(media) or not path.is_file():
        raise ValueError("图片文件不存在或超出指定数据目录")
    return path


def read_picture(path, image_class):
    if path.stat().st_size > 20 * 1024 * 1024:
        raise ValueError("图片文件超过20MiB限制")
    raw = path.read_bytes()
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", image_class.DecompressionBombWarning)
            with image_class.open(BytesIO(raw)) as picture:
                if picture.format not in {"PNG", "JPEG", "WEBP"} or picture.width * picture.height > 24_000_000:
                    raise ValueError("仅支持尺寸合理的 PNG、JPEG 或 WebP 插图")
                picture.verify()
            with image_class.open(BytesIO(raw)) as picture:
                picture.load()
                pixels = picture.copy()
                metadata = {"format": picture.format, "width": picture.width, "height": picture.height,
                            "bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}
    except (OSError, SyntaxError, image_class.DecompressionBombWarning, image_class.DecompressionBombError) as error:
        raise ValueError("插图损坏或尺寸异常") from error
    return pixels, metadata


def find_fonts(font_properties):
    # The report workstation has these registered Microsoft fonts. Fail clearly
    # rather than silently replace Chinese glyphs with empty boxes.
    chinese = Path("C:/Windows/Fonts/simsun.ttc")
    latin = Path("C:/Windows/Fonts/times.ttf")
    if not chinese.is_file() or not latin.is_file():
        raise ValueError("缺少报告所需的宋体或 Times New Roman 字体")
    return font_properties(fname=str(chinese), size=11.5), font_properties(fname=str(latin), size=12)


def plot(args):
    plt, font_properties, annotation_box, horizontal_pack, text_area, image_class = load_plot_dependencies()
    chinese, latin = find_fonts(font_properties)
    book_path = args.book_json.resolve()
    book_raw = book_path.read_bytes()
    book = json.loads(book_raw.decode("utf-8-sig"))
    pages = book.get("pages")
    if not isinstance(pages, list) or len(pages) != 4 or any(not isinstance(page, dict) for page in pages):
        raise ValueError("本图要求恰好四页的已保存绘本")
    if any(not isinstance(page.get("id"), int) for page in pages) or len({page["id"] for page in pages}) != 4:
        raise ValueError("四页必须具有互不重复的整数页码")
    pages = sorted(pages, key=lambda page: page["id"])
    data_dir = args.data_dir.resolve()
    sources, pictures = [], []
    for page in pages:
        path = controlled_media_path(page.get("image_url"), data_dir)
        picture, metadata = read_picture(path, image_class)
        pictures.append(picture)
        sources.append({"page_id": page["id"], "title": str(page.get("title", "")), "image_url": page["image_url"],
                        "source_path": str(path), "image_source": page.get("image_source"),
                        "character_reference_used": page.get("character_reference_used", False), **metadata})

    width, outer, gutter = 7.0, 0.10, 0.28
    panel_width = (width - 2 * outer - gutter) / 2
    image_height = max(panel_width * picture.height / picture.width for picture in pictures)
    label_height, row_gap = 0.34, 0.28
    height = 2 * (image_height + label_height) + row_gap + 2 * outer
    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    stem = "live_sample_pages"
    plt.rcParams.update({"figure.facecolor": "white", "savefig.facecolor": "white", "font.family": "Times New Roman",
                         "font.size": 11.5, "pdf.fonttype": 42, "ps.fonttype": 42, "svg.fonttype": "path",
                         "axes.unicode_minus": False})
    figure = plt.figure(figsize=(width, height), facecolor="white")
    for index, (page, picture) in enumerate(zip(pages, pictures)):
        row, column = divmod(index, 2)
        left = outer + column * (panel_width + gutter)
        bottom = outer + label_height + (1 - row) * (image_height + label_height + row_gap)
        axes = figure.add_axes((left / width, bottom / height, panel_width / width, image_height / height))
        axes.imshow(picture, aspect="equal", interpolation="none")
        axes.set_axis_off()
        title = str(page.get("title", "")) or f"第{page['id']}页"
        if len(title) > 15:
            title = title[:14] + "…"
        label = horizontal_pack(children=[
            text_area(f"({chr(97 + index)})", textprops={"fontproperties": latin, "color": "#242424"}),
            text_area(title, textprops={"fontproperties": chinese, "color": "#242424"}),
        ], align="center", pad=0, sep=6)
        box = annotation_box(label, ((left + panel_width / 2) / width, (bottom - 0.18) / height),
                             xycoords=figure.transFigure, frameon=False, box_alignment=(0.5, 0.5), pad=0)
        figure.add_artist(box)
        sources[index]["panel"] = f"({chr(97 + index)})"
        sources[index]["display_title"] = title
    products = {}
    for extension in ("png", "pdf", "svg"):
        target = output / f"{stem}.{extension}"
        figure.savefig(target, dpi=args.dpi, facecolor="white", edgecolor="none")
        products[extension] = str(target)
    plt.close(figure)

    reference = book.get("character_reference", {})
    reference_metadata = None
    if isinstance(reference, dict) and reference.get("status") == "ready" and reference.get("image_url"):
        path = controlled_media_path(reference["image_url"], data_dir)
        _, metadata = read_picture(path, image_class)
        target = output / ("live_character_reference" + path.suffix.lower())
        shutil.copyfile(path, target)
        reference_metadata = {"source_path": str(path), "copied_path": str(target), **metadata}
    facts = {"generated_at_utc": datetime.now(timezone.utc).isoformat(), "book_id": book.get("id"), "title": book.get("title"),
             "revision": book.get("revision"), "book_json": str(book_path), "book_sha256": hashlib.sha256(book_raw).hexdigest(),
             "data_dir": str(data_dir), "figure": {"width_in": width, "height_in": round(height, 4), "dpi": args.dpi,
             "fonts": ["SimSun", "Times New Roman"], "title_font_pt": 11.5, "panel_font_pt": 12, "products": products},
             "panels": sources, "character_reference": reference_metadata,
             "method": "按整数页码排序，在图外标注(a)—(d)和短标题；完整显示四幅已保存的本地插图，不裁切、不改色、不修改原文件。主角参考图逐字节复制。",
             "limitations": "仅展示该书已保存的输出样例；没有计算画质、适龄性或跨页一致性评分，也不能据此推断其他输入的表现。",
             "network_requests": 0, "model_requests": 0}
    (output / "live_sample_facts.json").write_text(json.dumps(facts, ensure_ascii=False, indent=2), encoding="utf-8")
    for target in products.values():
        print(target)
    if reference_metadata:
        print(reference_metadata["copied_path"])
    print(output / "live_sample_facts.json")


def main(argv=None):
    parser = argparse.ArgumentParser(description="离线将已保存绘本的四幅本地插图排成论文样例图。")
    parser.add_argument("--book-json", required=True, type=Path)
    parser.add_argument("--data-dir", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--dpi", type=int, choices=(300, 600), default=600)
    args = parser.parse_args(argv)
    try:
        plot(args)
    except (OSError, ValueError, json.JSONDecodeError) as error:
        parser.exit(2, f"样例图生成失败：{error}\n")


if __name__ == "__main__":
    main()
