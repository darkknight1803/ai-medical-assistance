"""Synthetic medical document dataset generator (100% synthetic educational data)."""

from __future__ import annotations

import argparse
import json
import random
import re
from pathlib import Path
from typing import Any

import pymupdf
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent / "generated"
LEXICON_PATH = Path(__file__).resolve().parents[2] / "app" / "data" / "medicine_lexicon.json"

_LAB_TEMPLATES = [
    ("Hemoglobin", "g/dL", 12.0, 16.0, (8.5, 18.0)),
    ("WBC Count", "cells/uL", 4000.0, 11000.0, (2500.0, 15000.0)),
    ("Platelets", "/uL", 150000.0, 450000.0, (90000.0, 520000.0)),
    ("Glucose (Fasting)", "mg/dL", 70.0, 99.0, (55.0, 165.0)),
    ("HbA1c", "%", 4.0, 5.6, (3.8, 8.5)),
    ("Serum Creatinine", "mg/dL", 0.6, 1.3, (0.4, 2.2)),
    ("Blood Urea", "mg/dL", 15.0, 40.0, (10.0, 62.0)),
    ("Total Cholesterol", "mg/dL", 120.0, 200.0, (100.0, 260.0)),
    ("TSH", "mIU/L", 0.4, 4.5, (0.1, 8.0)),
    ("SGPT / ALT", "U/L", 7.0, 56.0, (5.0, 95.0)),
    ("Vitamin D", "ng/mL", 30.0, 100.0, (12.0, 110.0)),
]

_DOSAGES = ["250 mg", "500 mg", "650 mg", "10 mg", "20 mg", "40 mg", "5 ml"]
_SHORTHANDS = [
    "od",
    "bd",
    "tds",
    "qid",
    "hs",
    "1-0-0",
    "0-0-1",
    "1-0-1",
    "1-1-1",
    "bd pc",
    "od ac",
    "tds af",
]
_DURATIONS = ["x 5 days", "for 1 week", "5 din", "7d", "x 10 days"]

_DIAGRAM_TOPICS = [
    ("Cardiovascular Flow", ["Lungs (O2)", "Left Atrium", "Aorta", "Body Tissues"]),
    ("Renal Filtration", ["Renal Artery", "Glomerulus", "Bowman Capsule", "Collecting Duct"]),
    ("Respiratory Pathway", ["Trachea", "Bronchi", "Bronchioles", "Alveoli"]),
    ("Digestive Tract", ["Esophagus", "Stomach", "Duodenum", "Small Intestine"]),
]


_STRENGTH_FROM_TEXT_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*(mg|mcg|g|ml|iu)\b", re.IGNORECASE)
_TRAILING_NUM_RE = re.compile(r"\b(\d+(?:\.\d+)?)\s*$")


def _valid_dosage_for_medicine(entry: dict[str, str], rng: random.Random) -> str:
    """Pick a valid, form-appropriate dosage/strength for a medicine from the lexicon."""
    form = (entry.get("form") or "Tab.").strip().lower()
    name = (entry.get("name") or "").strip()
    generic = (entry.get("generic") or "").strip()

    for source in (generic, name):
        m = _STRENGTH_FROM_TEXT_RE.search(source)
        if m:
            return f"{m.group(1)} {m.group(2).lower()}"

    m_num = _TRAILING_NUM_RE.search(name)
    if m_num:
        unit = "mcg" if "thyronorm" in name.lower() or "eltroxin" in name.lower() else "mg"
        return f"{m_num.group(1)} {unit}"

    if "syp" in form or "solution" in form:
        return rng.choice(["5 ml", "10 ml"])
    if "inhaler" in form:
        return rng.choice(["100 mcg", "200 mcg"])
    if "drops" in form:
        return rng.choice(["2 drops", "5 ml"])
    if "cream" in form or "oint" in form:
        return "1 application"
    return rng.choice(["250 mg", "500 mg", "10 mg", "20 mg"])


def _load_lexicon_medicines() -> list[dict[str, str]]:
    if LEXICON_PATH.exists():
        data = json.loads(LEXICON_PATH.read_text(encoding="utf-8"))
        meds = data.get("medicines", [])
        if meds:
            return meds
    return [
        {"name": "Paracetamol", "form": "Tab.", "generic": "Paracetamol"},
        {"name": "Amoxicillin", "form": "Cap.", "generic": "Amoxicillin"},
        {"name": "Pantop 40", "form": "Tab.", "generic": "Pantoprazole 40 mg"},
        {"name": "Cetirizine", "form": "Tab.", "generic": "Cetirizine"},
    ]


def _pick_font(rng: random.Random, size: int = 14) -> ImageFont.ImageFont:
    candidates = [
        "/System/Library/Fonts/Helvetica.ttc",
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ]
    rng.shuffle(candidates)
    for path in candidates:
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size=size)
            except Exception:
                continue
    return ImageFont.load_default()


def _apply_augmentations(img: Image.Image, rng: random.Random) -> Image.Image:
    # Subtle rotation up to +-5 degrees
    angle = rng.uniform(-5.0, 5.0)
    img = img.rotate(angle, expand=False, fillcolor=(250, 249, 245))

    # Brightness jitter
    img = ImageEnhance.Brightness(img).enhance(rng.uniform(0.88, 1.12))

    # Optional light Gaussian blur
    if rng.random() < 0.45:
        img = img.filter(ImageFilter.GaussianBlur(radius=rng.uniform(0.3, 1.1)))

    # Subtle salt/pepper pixel noise
    if rng.random() < 0.6:
        px = img.load()
        w, h = img.size
        for _ in range(int(w * h * 0.002)):
            x = rng.randrange(w)
            y = rng.randrange(h)
            delta = rng.randint(-22, 22)
            r, g, b = px[x, y]
            px[x, y] = (
                max(0, min(255, r + delta)),
                max(0, min(255, g + delta)),
                max(0, min(255, b + delta)),
            )
    return img


def _range_status(val: float, low: float, high: float) -> str:
    if val < low:
        return "below_report_range"
    if val > high:
        return "above_report_range"
    return "within_report_range"


def _create_lab_report_png(path: Path, rng: random.Random, idx: int) -> dict[str, Any]:
    img = Image.new("RGB", (900, 680), color=(252, 250, 246))
    draw = ImageDraw.Draw(img)
    font = _pick_font(rng, size=rng.choice([13, 14, 15]))
    draw.rectangle([32, 28, 868, 118], outline=(30, 58, 95), width=3)
    draw.text((52, 46), f"SYNTHETIC TEST SAMPLE #{idx:03d} - NOT REAL PATIENT DATA", fill=(180, 48, 36), font=font)
    draw.text((52, 76), "City Diagnostics Lab (Demo) - Laboratory Report", fill=(20, 35, 60), font=font)

    chosen = rng.sample(_LAB_TEMPLATES, k=rng.randint(3, 5))
    draw.text((52, 136), "Test Name                 Value        Unit          Reference Range", fill=(70, 70, 80), font=font)
    draw.line([52, 156, 848, 156], fill=(180, 180, 190), width=2)

    expected_tests: list[dict[str, Any]] = []
    text_parts: list[str] = []
    y = 172
    for name, unit, low, high, (v_min, v_max) in chosen:
        val = round(rng.uniform(v_min, v_max), 1 if high < 100 else 0)
        if high >= 100:
            val = float(int(val))
        val_str = f"{val:g}"
        ref_str = f"{low:g} - {high:g}"
        draw.text((52, y), f"{name:<24}  {val_str:<11}  {unit:<12}  {ref_str}", fill=(25, 25, 30), font=font)
        expected_tests.append(
            {
                "test_name": name,
                "value": float(val),
                "unit": unit,
                "ref_low": low,
                "ref_high": high,
                "range_status": _range_status(float(val), low, high),
            }
        )
        text_parts.append(f"{name} {val_str} {unit}")
        y += 54

    img = _apply_augmentations(img, rng)
    img.save(path, format="PNG")
    return {
        "file": path.name,
        "document_type": "report",
        "expected_text": " ".join(text_parts),
        "expected_tests": expected_tests,
        "expected_medicines": [],
        "expected_null_fields": [],
    }


def _create_prescription_png(
    path: Path,
    rng: random.Random,
    idx: int,
    lexicon_meds: list[dict[str, str]],
    valid_strengths: bool = False,
) -> dict[str, Any]:
    img = Image.new("RGB", (920, 640), color=(255, 253, 248))
    draw = ImageDraw.Draw(img)
    font = _pick_font(rng, size=rng.choice([13, 14, 15]))
    draw.rectangle([30, 30, 890, 110], outline=(42, 42, 60), width=2)
    draw.text((50, 48), f"SYNTHETIC RX SAMPLE #{idx:03d} - EDUCATIONAL DEMO ONLY", fill=(165, 42, 42), font=font)
    draw.text((50, 76), "Dr. Demo Clinic | Date: Synthetic", fill=(40, 40, 50), font=font)
    draw.text((50, 145), "Rx:", fill=(20, 20, 25), font=font)

    chosen = rng.sample(lexicon_meds, k=rng.randint(2, 4))
    expected_medicines: list[dict[str, Any]] = []
    expected_null_fields: list[str] = []
    text_parts: list[str] = []
    y = 190

    for m_idx, entry in enumerate(chosen):
        form = entry.get("form", "Tab.")
        full_name = f"{form} {entry['name']}".strip()
        dosage = (
            _valid_dosage_for_medicine(entry, rng)
            if valid_strengths
            else rng.choice(_DOSAGES)
        )
        freq = rng.choice(_SHORTHANDS)
        dur = rng.choice(_DURATIONS)

        make_illegible = idx % 5 == 0 and m_idx == len(chosen) - 1
        if make_illegible:
            line = f"{m_idx + 1}. {full_name} [ILLEGIBLE]"
            draw.text((64, y), line, fill=(25, 30, 65), font=font)
            smudge = (280, y - 4, 620, y + 28)
            img.paste(img.crop(smudge).filter(ImageFilter.GaussianBlur(radius=4.0)), smudge)
            expected_medicines.append(
                {
                    "medicine_name": full_name,
                    "dosage": None,
                    "frequency": None,
                    "duration": None,
                }
            )
            expected_null_fields.append(f"medicines[{m_idx}].dosage")
            text_parts.append(full_name)
        else:
            line = f"{m_idx + 1}. {full_name} {dosage}  -  {freq} {dur}"
            draw.text((64, y), line, fill=(25, 30, 65), font=font)
            expected_medicines.append(
                {
                    "medicine_name": full_name,
                    "dosage": dosage,
                    "frequency": freq,
                    "duration": dur,
                }
            )
            text_parts.append(f"{full_name} {dosage} {freq} {dur}")
        y += 62

    img = _apply_augmentations(img, rng)
    img.save(path, format="PNG")
    return {
        "file": path.name,
        "document_type": "prescription",
        "expected_text": " ".join(text_parts),
        "expected_tests": [],
        "expected_medicines": expected_medicines,
        "expected_null_fields": expected_null_fields,
    }


def _create_diagram_png(path: Path, rng: random.Random, idx: int) -> dict[str, Any]:
    topic, labels = _DIAGRAM_TOPICS[idx % len(_DIAGRAM_TOPICS)]
    img = Image.new("RGB", (900, 620), color=(250, 252, 255))
    draw = ImageDraw.Draw(img)
    font = _pick_font(rng, size=14)
    draw.text((40, 28), f"SYNTHETIC DIAGRAM #{idx:03d}: {topic}", fill=(150, 40, 40), font=font)

    coords_list = [
        (80, 140, 290, 250),
        (355, 140, 565, 250),
        (630, 140, 840, 250),
        (355, 380, 565, 480),
    ]
    for coords, label in zip(coords_list, labels):
        draw.rectangle(coords, outline=(28, 92, 120), width=3, fill=(236, 247, 252))
        draw.text((coords[0] + 20, coords[1] + 45), label, fill=(20, 40, 65), font=font)

    draw.line([290, 195, 355, 195], fill=(210, 75, 55), width=4)
    draw.line([565, 195, 630, 195], fill=(210, 75, 55), width=4)
    draw.line([735, 250, 565, 430], fill=(45, 95, 175), width=4)
    draw.line([355, 430, 185, 250], fill=(45, 95, 175), width=4)

    img = _apply_augmentations(img, rng)
    img.save(path, format="PNG")
    return {
        "file": path.name,
        "document_type": "diagram",
        "expected_text": f"{topic} " + " ".join(labels),
        "expected_tests": [],
        "expected_medicines": [],
        "expected_null_fields": [],
    }


def _create_multipage_pdf(path: Path, rng: random.Random, idx: int) -> dict[str, Any]:
    doc = pymupdf.open()
    chosen = rng.sample(_LAB_TEMPLATES, k=3)
    expected_tests: list[dict[str, Any]] = []
    text_parts: list[str] = []

    page1 = doc.new_page(width=595, height=842)
    page1.insert_text((50, 60), f"SYNTHETIC MULTIPAGE REPORT #{idx:03d} - PAGE 1", fontsize=15)
    y = 110
    for name, unit, low, high, (v_min, v_max) in chosen[:2]:
        val = round(rng.uniform(v_min, v_max), 1 if high < 100 else 0)
        if high >= 100:
            val = float(int(val))
        page1.insert_text((50, y), f"{name}: {val:g} {unit} (Ref: {low:g} - {high:g})", fontsize=12)
        expected_tests.append(
            {
                "test_name": name,
                "value": float(val),
                "unit": unit,
                "ref_low": low,
                "ref_high": high,
                "range_status": _range_status(float(val), low, high),
            }
        )
        text_parts.append(f"{name} {val:g} {unit}")
        y += 30

    page2 = doc.new_page(width=595, height=842)
    page2.insert_text((50, 60), f"SYNTHETIC MULTIPAGE REPORT #{idx:03d} - PAGE 2", fontsize=15)
    name, unit, low, high, (v_min, v_max) = chosen[2]
    val = round(rng.uniform(v_min, v_max), 1 if high < 100 else 0)
    if high >= 100:
        val = float(int(val))
    page2.insert_text((50, 110), f"{name}: {val:g} {unit} (Ref: {low:g} - {high:g})", fontsize=12)
    expected_tests.append(
        {
            "test_name": name,
            "value": float(val),
            "unit": unit,
            "ref_low": low,
            "ref_high": high,
            "range_status": _range_status(float(val), low, high),
        }
    )
    text_parts.append(f"{name} {val:g} {unit}")

    doc.save(path)
    doc.close()
    return {
        "file": path.name,
        "document_type": "report",
        "expected_text": " ".join(text_parts),
        "expected_tests": expected_tests,
        "expected_medicines": [],
        "expected_null_fields": [],
    }


def generate_samples(
    output_dir: Path | None = None,
    seed: int = 42,
    valid_strengths: bool = False,
    report_count: int = 40,
    rx_count: int = 40,
    diagram_count: int = 10,
    pdf_count: int = 10,
) -> list[dict[str, Any]]:
    """Create synthetic medical sample files + ground-truth manifest."""
    target_dir = output_dir or DEFAULT_OUTPUT_DIR
    target_dir.mkdir(parents=True, exist_ok=True)
    rng = random.Random(seed)
    lexicon_meds = _load_lexicon_medicines()

    manifest: list[dict[str, Any]] = []
    for i in range(1, report_count + 1):
        manifest.append(_create_lab_report_png(target_dir / f"report_{i:03d}.png", rng, i))
    for i in range(1, rx_count + 1):
        manifest.append(
            _create_prescription_png(
                target_dir / f"rx_{i:03d}.png",
                rng,
                i,
                lexicon_meds,
                valid_strengths=valid_strengths,
            )
        )
    for i in range(1, diagram_count + 1):
        manifest.append(_create_diagram_png(target_dir / f"diagram_{i:03d}.png", rng, i))
    for i in range(1, pdf_count + 1):
        manifest.append(_create_multipage_pdf(target_dir / f"multipage_{i:03d}.pdf", rng, i))

    manifest_path = target_dir / "synthetic_ground_truth.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate synthetic medical document samples.")
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--valid-strengths", action="store_true")
    parser.add_argument("--reports", type=int, default=40)
    parser.add_argument("--prescriptions", type=int, default=40)
    parser.add_argument("--diagrams", type=int, default=10)
    parser.add_argument("--pdfs", type=int, default=10)
    args = parser.parse_args()
    items = generate_samples(
        output_dir=args.output_dir,
        seed=args.seed,
        valid_strengths=args.valid_strengths,
        report_count=args.reports,
        rx_count=args.prescriptions,
        diagram_count=args.diagrams,
        pdf_count=args.pdfs,
    )
    print(f"Generated {len(items)} synthetic sample files in {args.output_dir}")
