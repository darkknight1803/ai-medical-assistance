"""Diagram intelligence validator with XSS-safe SVG sanitization and schematic generator."""

from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET

from app.schemas.analysis import (
    DiagramEdge,
    DiagramNode,
    RawExtractedDiagram,
    ValidatedDiagramItem,
)
from app.services.safety_service import enforce_safe_output_text

_ALLOWED_SVG_TAGS = {
    "svg",
    "g",
    "rect",
    "circle",
    "ellipse",
    "line",
    "polyline",
    "polygon",
    "path",
    "text",
    "tspan",
    "defs",
    "marker",
    "title",
}

_ALLOWED_SVG_ATTRS = {
    "viewbox",
    "width",
    "height",
    "x",
    "y",
    "x1",
    "y1",
    "x2",
    "y2",
    "dx",
    "dy",
    "cx",
    "cy",
    "r",
    "rx",
    "ry",
    "d",
    "points",
    "fill",
    "fill-opacity",
    "stroke",
    "stroke-width",
    "stroke-dasharray",
    "stroke-linecap",
    "stroke-linejoin",
    "stroke-opacity",
    "opacity",
    "font-size",
    "font-weight",
    "font-family",
    "text-anchor",
    "dominant-baseline",
    "marker-end",
    "marker-start",
    "id",
    "refx",
    "refy",
    "markerwidth",
    "markerheight",
    "orient",
    "transform",
}


def _clamp_bbox(bbox: list[int] | None) -> list[int] | None:
    if not bbox or len(bbox) != 4:
        return None
    clamped = [max(0, min(1000, int(coord))) for coord in bbox]
    if clamped[0] >= clamped[2] or clamped[1] >= clamped[3]:
        return None
    return clamped


def _strip_ns(tag: str) -> str:
    return tag.split("}", 1)[-1].lower() if "}" in tag else tag.lower()


def _is_safe_attr_value(attr: str, value: str) -> bool:
    low = value.strip().lower()
    if any(bad in low for bad in ("javascript:", "data:", "vbscript:", "expression(")):
        return False
    if attr in ("marker-end", "marker-start") and "url(" in low:
        return bool(re.match(r"^url\(#[\w\-]+\)$", low))
    if "url(" in low:
        return False
    return True


def _serialize_safe_element(elem: ET.Element, is_root: bool = False) -> str | None:
    tag = _strip_ns(elem.tag)
    if tag not in _ALLOWED_SVG_TAGS:
        return None

    attrs_out: list[str] = []
    has_viewbox = False
    for raw_k, raw_v in elem.attrib.items():
        k_name = _strip_ns(raw_k)
        if k_name.startswith("on") or k_name not in _ALLOWED_SVG_ATTRS:
            continue
        if not _is_safe_attr_value(k_name, raw_v):
            continue
        clean_k = "viewBox" if k_name == "viewbox" else (
            "refX" if k_name == "refx" else (
                "refY" if k_name == "refy" else (
                    "markerWidth" if k_name == "markerwidth" else (
                        "markerHeight" if k_name == "markerheight" else k_name
                    )
                )
            )
        )
        if clean_k == "viewBox":
            has_viewbox = True
        if is_root and clean_k in ("width", "height"):
            continue
        attrs_out.append(f'{clean_k}="{html.escape(raw_v, quote=True)}"')

    if is_root:
        if not has_viewbox:
            attrs_out.append('viewBox="0 0 420 260"')
        attrs_out.append('xmlns="http://www.w3.org/2000/svg"')
        attrs_out.append('width="100%"')
        attrs_out.append('role="img"')

    children_xml: list[str] = []
    for child in list(elem):
        rendered_child = _serialize_safe_element(child, is_root=False)
        if rendered_child:
            children_xml.append(rendered_child)
        if child.tail and child.tail.strip():
            children_xml.append(html.escape(child.tail))

    inner_text = html.escape(elem.text) if elem.text else ""
    attr_str = (" " + " ".join(attrs_out)) if attrs_out else ""
    body = inner_text + "".join(children_xml)
    if body:
        return f"<{tag}{attr_str}>{body}</{tag}>"
    return f"<{tag}{attr_str} />"


def sanitize_svg_schematic(raw_svg: str | None) -> str | None:
    """Strictly parse and whitelist safe geometric vector SVG primitives (zero XSS risk)."""
    if not raw_svg or not isinstance(raw_svg, str) or len(raw_svg) > 100_000:
        return None
    cleaned = raw_svg.strip()
    # Unwrap optional markdown fence if any slipped in
    cleaned = re.sub(r"^```(?:svg|xml)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    if "<!DOCTYPE" in cleaned.upper() or "<!ENTITY" in cleaned.upper():
        return None
    start = cleaned.find("<svg")
    end = cleaned.rfind("</svg>")
    if start == -1 or end == -1:
        return None
    fragment = cleaned[start : end + 6]
    try:
        root = ET.fromstring(fragment)
    except (ET.ParseError, RecursionError):
        return None
    if _strip_ns(root.tag) != "svg":
        return None
    safe_xml = _serialize_safe_element(root, is_root=True)
    # Require at least 2 visual primitives inside so blank shells fall back to our clean builder
    if not safe_xml or (
        safe_xml.count("<rect")
        + safe_xml.count("<circle")
        + safe_xml.count("<ellipse")
        + safe_xml.count("<path")
        + safe_xml.count("<line")
        + safe_xml.count("<text")
        < 2
    ):
        return None
    return safe_xml


def _build_fallback_schematic_svg(
    title: str,
    nodes: list[DiagramNode],
    edges: list[DiagramEdge],
    labels: list[str],
    relationships: list[str],
) -> str:
    """Build a crisp 420x260 vector schematic SVG from structured nodes, edges, or labels."""
    items = [n.label for n in nodes] if nodes else [lbl for lbl in labels if lbl]
    if not items:
        items = [title]
    items = items[:6]

    parts: list[str] = [
        '<svg viewBox="0 0 420 260" xmlns="http://www.w3.org/2000/svg" width="100%" role="img">',
        "<defs>",
        '<marker id="aiMedArrow" markerWidth="8" markerHeight="8" refX="7" refY="3.5" orient="auto">',
        '<polygon points="0 0, 8 3.5, 0 7" fill="#D96B43" />',
        "</marker>",
        "</defs>",
        '<rect x="4" y="4" width="412" height="252" rx="18" fill="#FFF8F2" stroke="#E8D7C8" stroke-width="2" />',
        f'<text x="210" y="30" text-anchor="middle" font-size="13" font-weight="700" font-family="sans-serif" fill="#4A2E25">{html.escape(title[:46])}</text>',
        '<line x1="36" y1="42" x2="384" y2="42" stroke="#F0E2D6" stroke-width="1.5" />',
    ]

    count = len(items)
    if count <= 3:
        box_w = 110
        gap = (380 - count * box_w) // (count + 1)
        y_top = 104
        centers: list[tuple[int, int]] = []
        for idx, label in enumerate(items):
            x = 20 + gap + idx * (box_w + gap)
            role = nodes[idx].role if idx < len(nodes) else ("highlight" if idx == 0 else "region")
            fill = "#FDEBE2" if role == "highlight" else "#EDF7F4"
            stroke = "#D96B43" if role == "highlight" else "#298C76"
            parts.append(
                f'<rect x="{x}" y="{y_top}" width="{box_w}" height="56" rx="14" fill="{fill}" stroke="{stroke}" stroke-width="2" />'
            )
            parts.append(
                f'<text x="{x + box_w // 2}" y="{y_top + 32}" text-anchor="middle" font-size="11.5" font-weight="700" font-family="sans-serif" fill="#2F2420">{html.escape(label[:18])}</text>'
            )
            centers.append((x, y_top + 28))

        for i in range(len(centers) - 1):
            x1 = centers[i][0] + box_w + 3
            x2 = centers[i + 1][0] - 4
            y = centers[i][1]
            parts.append(
                f'<line x1="{x1}" y1="{y}" x2="{x2}" y2="{y}" stroke="#D96B43" stroke-width="2.2" marker-end="url(#aiMedArrow)" />'
            )
    else:
        cols = 2
        box_w = 162
        box_h = 44
        for idx, label in enumerate(items):
            col = idx % cols
            row = idx // cols
            x = 34 + col * 190
            y = 58 + row * 58
            role = nodes[idx].role if idx < len(nodes) else ("highlight" if idx == 0 else "region")
            fill = "#FDEBE2" if role == "highlight" else "#EDF7F4"
            stroke = "#D96B43" if role == "highlight" else "#298C76"
            parts.append(
                f'<rect x="{x}" y="{y}" width="{box_w}" height="{box_h}" rx="12" fill="{fill}" stroke="{stroke}" stroke-width="2" />'
            )
            parts.append(
                f'<text x="{x + box_w // 2}" y="{y + 26}" text-anchor="middle" font-size="11" font-weight="700" font-family="sans-serif" fill="#2F2420">{html.escape(label[:22])}</text>'
            )

    footer_note = (
        relationships[0]
        if relationships
        else (f"{len(edges)} directional connection(s)" if edges else "Educational vector reconstruction of visible sketch")
    )
    parts.append(
        f'<text x="210" y="240" text-anchor="middle" font-size="10.5" font-family="sans-serif" fill="#7D6257">{html.escape(footer_note[:62])}</text>'
    )
    parts.append("</svg>")
    return "".join(parts)


def validate_diagram_item(raw: RawExtractedDiagram) -> ValidatedDiagramItem:
    """Normalize extracted diagram metadata, sanitize AI SVG, or generate clean fallback SVG."""
    clean_labels = [lbl.strip() for lbl in raw.labels if lbl and lbl.strip()]
    clean_rels = [rel.strip() for rel in raw.relationships if rel and rel.strip()]
    clean_anns = [ann.strip() for ann in raw.annotations if ann and ann.strip()]

    raw_desc = (raw.educational_description or "").strip()
    if not raw_desc:
        raw_desc = (
            f"Visual {raw.diagram_type} containing {len(clean_labels)} visible label(s). "
            "Description reflects visible annotations only, not a clinical diagnosis."
        )

    safe_desc = enforce_safe_output_text(raw_desc)
    safe_title = (raw.title or raw.diagram_type or "Medical Diagram").strip()

    sanitized_svg = sanitize_svg_schematic(raw.redrawn_svg)
    if not sanitized_svg:
        sanitized_svg = _build_fallback_schematic_svg(
            title=safe_title,
            nodes=raw.diagram_nodes,
            edges=raw.diagram_edges,
            labels=clean_labels,
            relationships=clean_rels,
        )

    return ValidatedDiagramItem(
        diagram_type=raw.diagram_type or "diagram",
        title=raw.title,
        labels=clean_labels,
        relationships=clean_rels,
        annotations=clean_anns,
        diagram_nodes=raw.diagram_nodes,
        diagram_edges=raw.diagram_edges,
        redrawn_svg=sanitized_svg,
        educational_description=safe_desc,
        page_number=max(1, raw.page_number),
        bbox=_clamp_bbox(raw.bbox),
    )
