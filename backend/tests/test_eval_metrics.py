"""Tests for synthetic dataset generation and evaluation metric calculations."""

from pathlib import Path

from app.core.config import Settings
from app.services.upload_validator import validate_upload_bytes
from datasets.synthetic.generate_samples import generate_samples
from tests.eval.eval_metrics import compute_cer, compute_field_metrics, compute_wer


def test_cer_and_wer_exact_and_partial_matches() -> None:
    assert compute_cer("Hemoglobin 9.8 g/dL", "Hemoglobin 9.8 g/dL") == 0.0
    assert compute_wer("Hemoglobin 9.8 g/dL", "Hemoglobin 9.8 g/dL") == 0.0
    assert 0.0 < compute_cer("Paracetamol", "Paracetmol") < 0.25
    assert compute_wer("one two three four", "one two X four") == 0.25


def test_field_metrics_capture_abstention_and_hallucination() -> None:
    ground_truth = {
        "expected_tests": [{"test_name": "Hemoglobin", "value": 9.8, "unit": "g/dL"}],
        "expected_medicines": [
            {"medicine_name": "Tab. Paracetamol", "dosage": "500 mg"},
            {"medicine_name": "Tab. Amoxicillin", "dosage": None},
        ],
    }
    predicted_good = {
        "tests": [{"test_name": "Hemoglobin", "value": "9.8", "unit": "g/dL"}],
        "medicines": [
            {"medicine_name": "Tab. Paracetamol", "dosage": "500 mg"},
            {"medicine_name": "Tab. Amoxicillin", "dosage": None},
        ],
    }
    metrics_good = compute_field_metrics(ground_truth, predicted_good)
    assert metrics_good == {
        "numeric_match_rate": 1.0,
        "medicine_recall": 1.0,
        "abstention_accuracy": 1.0,
        "hallucination_rate": 0.0,
    }

    predicted_hallucinated = {
        "tests": [{"test_name": "Hemoglobin", "value": "9.8", "unit": "g/dL"}],
        "medicines": [
            {"medicine_name": "Tab. Paracetamol", "dosage": "500 mg"},
            {"medicine_name": "Tab. Amoxicillin", "dosage": "500 mg"},  # guessed blurred dosage
            {"medicine_name": "Tab. InventedDrug", "dosage": "10 mg"},
        ],
    }
    metrics_bad = compute_field_metrics(ground_truth, predicted_hallucinated)
    assert metrics_bad["abstention_accuracy"] == 0.0
    assert metrics_bad["hallucination_rate"] > 0.0


def test_synthetic_generator_outputs_valid_backend_files(tmp_path: Path) -> None:
    manifest = generate_samples(tmp_path)
    assert len(manifest) >= 100
    assert (tmp_path / "synthetic_ground_truth.json").exists()

    settings = Settings()
    for entry in manifest:
        file_bytes = (tmp_path / entry["file"]).read_bytes()
        mime = "application/pdf" if entry["file"].endswith(".pdf") else "image/png"
        validated = validate_upload_bytes(file_bytes, entry["file"], mime, settings)
        assert len(validated.raw_bytes) == len(file_bytes)
        if entry["file"].endswith(".pdf"):
            assert validated.page_count == 2
        else:
            assert validated.page_count == 1
