"""Canonical lab test name normalization across common clinical synonyms and abbreviations."""

from __future__ import annotations

import re

# Mapping of canonical lab test label -> list of known synonyms/abbreviations (45+ common tests).
LAB_SYNONYMS: dict[str, list[str]] = {
    "Hemoglobin": ["hb", "hgb", "haemoglobin", "hemoglobin", "hb%"],
    "Fasting Glucose": ["fbs", "fasting blood sugar", "fasting glucose", "fasting plasma glucose", "fpg", "blood sugar fasting"],
    "Postprandial Glucose": ["ppbs", "ppbg", "postprandial blood sugar", "postprandial glucose", "post meal blood sugar", "2hr ppbs"],
    "Random Blood Sugar": ["rbs", "random blood sugar", "random glucose", "random blood glucose"],
    "HbA1c": ["hba1c", "a1c", "glycated hemoglobin", "glycosylated hemoglobin", "glycated haemoglobin"],
    "WBC Count": ["wbc", "tlc", "total leukocyte count", "total leucocyte count", "white blood cell count", "wbc count", "leukocytes"],
    "RBC Count": ["rbc", "rbc count", "red blood cell count", "erythrocytes", "total rbc"],
    "Platelet Count": ["platelets", "plt", "platelet count", "thrombocytes"],
    "Hematocrit / PCV": ["pcv", "hct", "hematocrit", "haematocrit", "packed cell volume"],
    "MCV": ["mcv", "mean corpuscular volume"],
    "MCH": ["mch", "mean corpuscular hemoglobin", "mean corpuscular haemoglobin"],
    "MCHC": ["mchc", "mean corpuscular hemoglobin concentration"],
    "RDW": ["rdw", "rdw-cv", "red cell distribution width"],
    "ESR": ["esr", "erythrocyte sedimentation rate"],
    "Neutrophils": ["neutrophils", "polymorphs", "neut"],
    "Lymphocytes": ["lymphocytes", "lymphs", "lymph"],
    "Eosinophils": ["eosinophils", "eos"],
    "Monocytes": ["monocytes", "mono"],
    "Basophils": ["basophils", "baso"],
    "Serum Creatinine": ["creatinine", "serum creatinine", "s. creatinine", "cr", "creat"],
    "Blood Urea": ["urea", "blood urea", "serum urea"],
    "BUN": ["bun", "blood urea nitrogen"],
    "Uric Acid": ["uric acid", "serum uric acid", "urate"],
    "eGFR": ["egfr", "estimated gfr", "gfr"],
    "Total Cholesterol": ["cholesterol", "total cholesterol", "tc", "serum cholesterol"],
    "LDL Cholesterol": ["ldl", "ldl-c", "ldl cholesterol", "low density lipoprotein"],
    "HDL Cholesterol": ["hdl", "hdl-c", "hdl cholesterol", "high density lipoprotein"],
    "VLDL Cholesterol": ["vldl", "vldl-c", "vldl cholesterol", "very low density lipoprotein"],
    "Triglycerides": ["triglycerides", "tg", "tgl", "trigs", "serum triglycerides"],
    "TSH": ["tsh", "thyroid stimulating hormone", "thyrotropin"],
    "Free T3": ["ft3", "free t3", "free triiodothyronine"],
    "Free T4": ["ft4", "free t4", "free thyroxine"],
    "Total T3": ["t3", "total t3", "triiodothyronine"],
    "Total T4": ["t4", "total t4", "thyroxine"],
    "SGPT / ALT": ["sgpt", "alt", "sgpt/alt", "alt/sgpt", "alanine aminotransferase", "alanine transaminase"],
    "SGOT / AST": ["sgot", "ast", "sgot/ast", "ast/sgot", "aspartate aminotransferase", "aspartate transaminase"],
    "Alkaline Phosphatase": ["alp", "alkp", "alkaline phosphatase"],
    "Total Bilirubin": ["total bilirubin", "bilirubin total", "t. bilirubin", "tbil"],
    "Direct Bilirubin": ["direct bilirubin", "bilirubin direct", "conjugated bilirubin", "dbil"],
    "Total Protein": ["total protein", "serum total protein", "tp"],
    "Albumin": ["albumin", "serum albumin", "alb"],
    "Globulin": ["globulin", "serum globulin"],
    "Sodium": ["sodium", "na", "na+", "serum sodium"],
    "Potassium": ["potassium", "k", "k+", "serum potassium"],
    "Chloride": ["chloride", "cl", "cl-", "serum chloride"],
    "Calcium": ["calcium", "ca", "serum calcium", "total calcium"],
    "Vitamin D": ["vitamin d", "vit d", "25-oh vitamin d", "25 hydroxy vitamin d", "vitamin d3"],
    "Vitamin B12": ["vitamin b12", "vit b12", "b12", "cobalamin", "cyanocobalamin"],
    "Ferritin": ["ferritin", "serum ferritin"],
    "Serum Iron": ["iron", "serum iron", "fe"],
    "CRP": ["crp", "c-reactive protein", "c reactive protein", "hs-crp"],
}


def _clean_key(raw: str) -> str:
    cleaned = re.sub(r"\(.*?\)", " ", raw.lower())
    cleaned = re.sub(r"[^a-z0-9+/\-\s]", " ", cleaned)
    return " ".join(cleaned.split())


_SYNONYM_LOOKUP: dict[str, str] = {}
for _canonical, _aliases in LAB_SYNONYMS.items():
    _SYNONYM_LOOKUP[_clean_key(_canonical)] = _canonical
    for _alias in _aliases:
        _SYNONYM_LOOKUP[_clean_key(_alias)] = _canonical


def normalize_lab_test_name(name: str | None) -> str:
    """Normalize a lab test name or abbreviation to its canonical label."""
    if not name or not name.strip():
        return ""
    key = _clean_key(name)
    if key in _SYNONYM_LOOKUP:
        return _SYNONYM_LOOKUP[key]
    # Also try collapsing spaces/slashes/hyphens
    compact = re.sub(r"[\s/\-]+", "", key)
    for syn_key, canonical in _SYNONYM_LOOKUP.items():
        if re.sub(r"[\s/\-]+", "", syn_key) == compact:
            return canonical
    return " ".join(name.strip().split())
