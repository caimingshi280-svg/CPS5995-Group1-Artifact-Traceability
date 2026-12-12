# -*- coding: utf-8 -*-
"""Independent ERD tool adapter (not PlantUML).

Generates DBML for dbdiagram.io and a self-contained SVG entity-relationship
diagram via Pillow/PNG so the pipeline does not depend on Graphviz.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def build_dbml(payload: dict) -> str:
    lines = [f'// ERD for {payload.get("project", "System")}', ""]
    for table in payload.get("tables", []):
        lines.append(f'Table {table["name"]} {{')
        for col in table.get("columns", []):
            flags = []
            if col.get("pk"):
                flags.append("pk")
            if col.get("unique"):
                flags.append("unique")
            if not col.get("nullable", True) and not col.get("pk"):
                flags.append("not null")
            flag_s = f' [{" , ".join(flags)}]' if flags else ""
            lines.append(f'  {col["name"]} {col["type"]}{flag_s}')
        lines.append("}")
        lines.append("")
    for table in payload.get("tables", []):
        for fk in table.get("foreign_keys", []):
            lines.append(
                f'Ref: {table["name"]}.{fk["column"]} > '
                f'{fk["ref_table"]}.{fk["ref_column"]}'
            )
    return "\n".join(lines) + "\n"


def _font(size: int = 14):
    for name in (
        "C:/Windows/Fonts/arial.ttf",
        "C:/Windows/Fonts/calibri.ttf",
        "arial.ttf",
    ):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def render_erd_png(payload: dict, out_path: Path) -> Path:
    tables = payload.get("tables", [])
    font = _font(13)
    font_b = _font(14)

    # Measure boxes
    box_w = 260
    row_h = 18
    header_h = 26
    pad = 8
    gap_x, gap_y = 40, 50
    cols = 4

    layouts = []
    for i, table in enumerate(tables):
        h = header_h + pad + row_h * max(len(table.get("columns", [])), 1) + pad
        col = i % cols
        row = i // cols
        x = 30 + col * (box_w + gap_x)
        y = 40 + row * 220
        # dynamic row height: place sequentially with measured heights
        layouts.append({"table": table, "x": x, "y": y, "w": box_w, "h": h})

    # Recompute y with actual heights per column
    col_y = [40] * cols
    for i, layout in enumerate(layouts):
        c = i % cols
        layout["y"] = col_y[c]
        col_y[c] += layout["h"] + gap_y

    width = 30 + cols * (box_w + gap_x)
    height = max(col_y) + 40
    img = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(img)

    title = f'{payload.get("project", "System")} — Entity Relationship Diagram'
    draw.text((30, 10), title, fill=(20, 40, 80), font=font_b)

    centers = {}
    for layout in layouts:
        t = layout["table"]
        x, y, w, h = layout["x"], layout["y"], layout["w"], layout["h"]
        draw.rounded_rectangle([x, y, x + w, y + h], radius=6, outline=(31, 58, 95), width=2)
        draw.rectangle([x, y, x + w, y + header_h], fill=(31, 58, 95))
        draw.text((x + 8, y + 5), t["name"], fill="white", font=font_b)
        yy = y + header_h + 4
        for col in t.get("columns", []):
            mark = "PK " if col.get("pk") else ("FK " if any(fk["column"] == col["name"] for fk in t.get("foreign_keys", [])) else "   ")
            null = "" if col.get("nullable", True) or col.get("pk") else " NOT NULL"
            text = f'{mark}{col["name"]} : {col["type"]}{null}'
            draw.text((x + 8, yy), text, fill=(20, 20, 20), font=font)
            yy += row_h
        centers[t["name"]] = (x + w / 2, y + h / 2, x, y, w, h)

    # Draw FK relationships
    for layout in layouts:
        t = layout["table"]
        if t["name"] not in centers:
            continue
        x1, y1, *_ = centers[t["name"]]
        for fk in t.get("foreign_keys", []):
            ref = fk["ref_table"]
            if ref not in centers:
                continue
            x2, y2, *_ = centers[ref]
            draw.line([(x1, y1), (x2, y2)], fill=(80, 120, 160), width=1)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)
    return out_path
