"""Seed 3 synthetic demo documents (2 lab reports + 1 prescription) so Trends & History work on first launch."""

from __future__ import annotations

import asyncio
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[2]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.schemas.analysis import (  # noqa: E402
    AnalysisResultResponse,
    DocumentMetadata,
    QualityMetrics,
    ReferenceRange,
    ValidatedMedicineItem,
    ValidatedTestItem,
)
from app.services.generic_service import get_generic_alternatives  # noqa: E402
from app.services.interaction_service import check_medicine_safety  # noqa: E402
from app.services.medical_validator import check_critical_threshold, check_reference_range  # noqa: E402
from app.services.schedule_parser import parse_schedule  # noqa: E402
from app.services.storage_service import save_analysis_record  # noqa: E402


async def seed_demo_data(user_id: str = "demo_guest") -> list[str]:
    """Insert 3 synthetic demo analyses (idempotent) for `user_id`."""
    now = datetime.now(timezone.utc)
    quality = QualityMetrics(
        status="clear",
        blur_score=185.0,
        brightness=200.0,
        width=900,
        height=680,
    )

    # 1. Older CBC Lab Report (Hemoglobin 10.4 g/dL)
    r1_date = (now - timedelta(days=30)).date().isoformat()
    report_1 = AnalysisResultResponse(
        analysis_id="demo_report_001",
        filename="demo_cbc_jan.png",
        document_type="medical_report",
        requested_document_type="Medical Report",
        provider="synthetic_demo",
        model="demo-seed-v1",
        language="en",
        page_count=1,
        metadata=DocumentMetadata(
            clinic_name="City Diagnostics Lab (Demo)",
            document_date=r1_date,
        ),
        quality_summary=quality,
        created_at=now - timedelta(days=30),
        summary="Synthetic CBC report showing Hemoglobin 10.4 g/dL and WBC Count 7200 cells/uL.",
        tests=[
            ValidatedTestItem(
                name="Hemoglobin",
                value=10.4,
                unit="g/dL",
                reference_range=ReferenceRange(lower=12.0, upper=16.0, raw="12.0 - 16.0"),
                range_status=check_reference_range(10.4, 12.0, 16.0),
                critical=check_critical_threshold("Hemoglobin", 10.4),
                source_text="Hemoglobin 10.4 g/dL (Ref: 12.0 - 16.0)",
                readability="clear",
                reliability="high_reliability",
            ),
            ValidatedTestItem(
                name="WBC Count",
                value=7200.0,
                unit="cells/uL",
                reference_range=ReferenceRange(lower=4000.0, upper=11000.0, raw="4000 - 11000"),
                range_status=check_reference_range(7200.0, 4000.0, 11000.0),
                critical=check_critical_threshold("WBC Count", 7200.0),
                source_text="WBC Count 7200 cells/uL",
                readability="clear",
                reliability="high_reliability",
            ),
        ],
    )

    # 2. Newer CBC Lab Report (Hemoglobin 12.6 g/dL -> populates Lab Trends!)
    r2_date = (now - timedelta(days=5)).date().isoformat()
    report_2 = AnalysisResultResponse(
        analysis_id="demo_report_002",
        filename="demo_cbc_feb.png",
        document_type="medical_report",
        requested_document_type="Medical Report",
        provider="synthetic_demo",
        model="demo-seed-v1",
        language="en",
        page_count=1,
        metadata=DocumentMetadata(
            clinic_name="City Diagnostics Lab (Demo)",
            document_date=r2_date,
        ),
        quality_summary=quality,
        created_at=now - timedelta(days=5),
        summary="Follow-up synthetic CBC report showing Hemoglobin 12.6 g/dL within reference range.",
        tests=[
            ValidatedTestItem(
                name="Hemoglobin",
                value=12.6,
                unit="g/dL",
                reference_range=ReferenceRange(lower=12.0, upper=16.0, raw="12.0 - 16.0"),
                range_status=check_reference_range(12.6, 12.0, 16.0),
                critical=check_critical_threshold("Hemoglobin", 12.6),
                source_text="Hemoglobin 12.6 g/dL (Ref: 12.0 - 16.0)",
                readability="clear",
                reliability="high_reliability",
            ),
        ],
    )

    # 3. Synthetic Prescription
    med_1 = ValidatedMedicineItem(
        name="Tab. Dolo 650",
        dosage="650 mg",
        frequency="1-0-1",
        duration="x 5 days",
        food_instruction="after food",
        schedule=parse_schedule("1-0-1 pc x 5 days"),
        generic_composition="Paracetamol 650 mg",
        generic_info=get_generic_alternatives({"name": "Tab. Dolo 650"}),
        readability="clear",
        reliability="high_reliability",
        agreement="matched",
        source_text="Tab. Dolo 650 1-0-1 pc x 5 days",
    )
    med_2 = ValidatedMedicineItem(
        name="Cap. Pan-D",
        dosage="1 cap",
        frequency="od ac",
        duration="for 1 week",
        food_instruction="before breakfast",
        schedule=parse_schedule("od ac for 1 week"),
        generic_composition="Pantoprazole + Domperidone",
        generic_info=get_generic_alternatives({"name": "Cap. Pan-D"}),
        readability="clear",
        reliability="high_reliability",
        agreement="matched",
        source_text="Cap. Pan-D od ac for 1 week",
    )
    safety = await check_medicine_safety([med_1, med_2])

    rx_1 = AnalysisResultResponse(
        analysis_id="demo_rx_001",
        filename="demo_prescription.png",
        document_type="prescription",
        requested_document_type="Prescription",
        provider="synthetic_demo",
        model="demo-seed-v1",
        language="en",
        page_count=1,
        metadata=DocumentMetadata(
            doctor_name="Dr. Demo Clinic",
            document_date=r2_date,
        ),
        quality_summary=quality,
        created_at=now - timedelta(days=2),
        summary="Synthetic prescription with Paracetamol 650 mg and Pantoprazole + Domperidone.",
        medicines=[med_1, med_2],
        safety_check=safety,
    )

    for fname, rec in (
        ("demo_cbc_jan.png", report_1),
        ("demo_cbc_feb.png", report_2),
        ("demo_prescription.png", rx_1),
    ):
        save_analysis_record(user_id=user_id, filename=fname, result=rec)

    return [report_1.analysis_id, report_2.analysis_id, rx_1.analysis_id]


if __name__ == "__main__":
    ids = asyncio.run(seed_demo_data())
    print(f"Seeded {len(ids)} synthetic demo documents: {ids}")
