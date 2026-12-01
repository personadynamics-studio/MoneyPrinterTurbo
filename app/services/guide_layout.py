"""Fixed 1080p guide pages, using the same Pillow/fonts already in the project."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageOps

from app.models.guide import GuideEpisode, GuideScene
from app.utils.file_security import resolve_path_within_directory
from app.utils import utils

WIDTH, HEIGHT = 1920, 1080
INK = "#EAF1F8"
MUTED = "#A8B6C8"
PANEL = "#162437"


def _font(name: str, size: int):
    path = resolve_path_within_directory(utils.font_dir(), name)
    return ImageFont.truetype(path, size)


def _wrap(draw, text: str, font, width: int) -> list[str]:
    lines = []
    for paragraph in text.split("\n"):
        line = ""
        for character in paragraph:
            if line and draw.textlength(line + character, font=font) > width:
                lines.append(line)
                line = ""
            line += character
        lines.append(line)
    return lines


def _text(draw, text, box, font_name, size=42, color=INK, minimum=24):
    x, y, width, height = box
    while True:
        font = _font(font_name, size)
        lines = _wrap(draw, text, font, width)
        line_height = round(size * 1.45)
        if len(lines) * line_height <= height:
            break
        if size <= minimum:
            raise ValueError("page text exceeds its layout; split this scene into another page")
        size -= 2
    for line in lines:
        draw.text((x, y), line, font=font, fill=color)
        y += line_height
    return y


def render_page(episode: GuideEpisode, scene: GuideScene, assets: dict[str, Path], output: Path, index: int):
    image = Image.new("RGB", (WIDTH, HEIGHT), "#0B1421")
    draw = ImageDraw.Draw(image)
    regular = episode.settings.font_name
    heading = episode.settings.heading_font_name
    draw.rectangle((0, 0, 18, HEIGHT), fill=scene.accent)
    _text(draw, f"{episode.title}  /  {episode.date}", (80, 40, 1760, 48), regular, 26, scene.accent, minimum=22)
    _text(draw, scene.title, (80, 100, 1760, 145), heading, 62, minimum=42)
    if scene.subtitle:
        _text(draw, scene.subtitle, (80, 245, 1760, 75), regular, 31, MUTED)
    body_top, body_bottom = 340, 880
    if scene.layout in {"cover", "cards"} and scene.asset_ids:
        count = len(scene.asset_ids)
        card_width = min(310, (880 - (count - 1) * 32) // count)
        if card_width <= 0:
            raise ValueError("too many card images for this page; split the scene")
        card_area_width = count * card_width + (count - 1) * 32
        for position, asset_id in enumerate(scene.asset_ids):
            x = 80 + position * (card_width + 32)
            with Image.open(assets[asset_id]) as source:
                card = ImageOps.contain(source.convert("RGBA"), (card_width, 440), Image.Resampling.LANCZOS)
            image.paste(card, (x + (card_width - card.width) // 2, body_top), card)
            asset = next(item for item in episode.assets if item.asset_id == asset_id)
            _text(draw, asset.name, (x, body_top + 455, card_width, 58), regular, 25, minimum=20)
            draw.text((x, body_top + 520), asset.card_number, font=_font(regular, 21), fill=MUTED)
        text_x = 110 + card_area_width
        _text(draw, "\n\n".join(scene.bullets), (text_x, body_top, WIDTH - text_x - 80, 535), regular, 39)
    elif scene.layout == "table":
        columns = len(scene.headers)
        cell_width = 1760 // columns
        row_height = min(94, (body_bottom - body_top) // (len(scene.rows) + 1))
        for row_index, row in enumerate([scene.headers, *scene.rows]):
            y = body_top + row_index * row_height
            draw.rounded_rectangle((80, y, 1840, y + row_height - 5), 8, fill=scene.accent if row_index == 0 else PANEL)
            for column, value in enumerate(row):
                _text(draw, value, (96 + column * cell_width, y + 8, cell_width - 30, row_height - 13),
                      heading if row_index == 0 else regular, 33, "#0B1421" if row_index == 0 else INK, minimum=22)
    elif scene.layout == "bars":
        maximum = max(bar.value for bar in scene.bars) or 1
        row_height = min(74, (body_bottom - body_top) // len(scene.bars))
        for position, bar in enumerate(scene.bars):
            y = body_top + position * row_height
            _text(draw, bar.label, (80, y, 530, row_height - 4), regular, 29, minimum=20)
            length = int(990 * bar.value / maximum)
            draw.rounded_rectangle((640, y + 8, 640 + max(length, 1), y + row_height - 12), 5, fill=bar.color)
            draw.text((1660, y + 3), f"{bar.value:g} {scene.unit}", font=_font(regular, 28), fill=INK)
    else:
        text = "\n\n".join(scene.bullets)
        _text(draw, text, (90, body_top, 1720, body_bottom - body_top), regular, 44 if scene.layout != "sources" else 32)
    draw.line((80, 914, 1840, 914), fill="#344256", width=2)
    if scene.note:
        _text(draw, scene.note, (80, 930, 1620, 52), regular, 25, MUTED, minimum=20)
    draw.text((1730, 940), f"{index + 1:02d} / {len(episode.scenes):02d}", font=_font(regular, 24), fill=MUTED)
    output.parent.mkdir(parents=True, exist_ok=True)
    image.save(output, "PNG")
