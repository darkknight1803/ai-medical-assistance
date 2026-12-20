"""Unit tests for generic-alternative suggestions and safety wording enforcement."""

from app.schemas.analysis import ValidatedMedicineItem
from app.services.generic_service import get_generic_alternatives


def test_generic_alternatives_from_lexicon_brands():
    dolo = get_generic_alternatives({"name": "Tab. Dolo 650"})
    assert dolo is not None
    assert dolo["active_ingredient"] == "Paracetamol 650 mg"
    assert "Paracetamol" in dolo["generic_name"]
    assert "approximate" in dolo["approx_price_note"].lower()
    assert "pharmacist" in dolo["note"].lower()
    assert "switch" not in dolo["note"].lower()

    augmentin = get_generic_alternatives(
        ValidatedMedicineItem(name="Augmentin 625", dosage="625 mg")
    )
    assert augmentin is not None
    assert augmentin["active_ingredient"] == "Amoxicillin + Clavulanic Acid"
    assert augmentin["generic_names"] == ["Amoxicillin + Clavulanate Potassium"]


def test_generic_alternatives_unknown_medicine_returns_none():
    assert get_generic_alternatives({"name": "UnknownXYZBrand 999"}) is None
    assert get_generic_alternatives({}) is None
    assert get_generic_alternatives("") is None
