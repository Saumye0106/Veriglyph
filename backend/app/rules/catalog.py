"""What each hard check is called in the rule base: title, severity, the label element it points at, a fix template.

The regulatory clause behind each check is TODO(verify) until it is checked against the source standard
(AGENTS.md rule 7). Severity decides whether an open finding blocks release: critical and major block.
"""
from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from app.rules.hard_checks import Finding

BLOCKING_SEVERITIES = ("critical", "major")
CODE_PREFIX = "HARD."


@dataclass(frozen=True)
class HardRule:
    rule_id: str
    title: str
    severity: str
    element_key: str | None
    fix: Callable[[Finding], str]


def _replace(f: Finding) -> str:
    return f"Change '{f.found}' to '{f.expected}'."


RULES: dict[str, HardRule] = {r.rule_id: r for r in (
    HardRule("gtin_check_digit", "GTIN check digit is valid", "critical", "udi_barcode",
             lambda f: "Correct the GTIN so its GS1 check digit is valid, using the GTIN in the product master."),
    HardRule("gtin_wrong_variant", "GTIN belongs to this variant and packaging level", "critical", "udi_barcode",
             _replace),
    HardRule("barcode_structure", "Barcode application identifiers are well formed", "critical", "udi_barcode",
             lambda f: f"Regenerate the barcode data: expected {f.expected}, found {f.found}."),
    HardRule("barcode_hri_mismatch", "Printed UDI text matches the barcode data", "critical", "udi_hri",
             lambda f: "Regenerate the human-readable UDI text from the barcode data."),
    HardRule("expiry_invalid_date", "Barcode dates are real calendar dates", "critical", "udi_barcode",
             lambda f: f"Correct the date in the barcode ({f.found})."),
    HardRule("expiry_exceeds_shelf_life", "Expiry is within the validated shelf life", "critical", "udi_barcode",
             lambda f: f"Set the expiry date {f.expected}."),
    HardRule("missing_symbol", "All required symbols are present", "major", None,
             lambda f: f"Add the required symbol(s): {f.found.removeprefix('missing: ')}."),
    HardRule("stale_approved_text", "Wording is the current approved text", "major", "text_single_use", _replace),
    HardRule("claim_contradicts_master", "Claims agree with the product master", "critical", "text_nrl_claim",
             lambda f: "Remove the latex-free claim, or correct the product master if the claim is right."),
    HardRule("storage_range_mismatch", "Storage range agrees with the product master", "major", "storage_c",
             lambda f: f"Change the storage range to {f.expected} C as in the product master."),
    HardRule("check_not_run", "Every check could run", "major", None,
             lambda f: f"Provide the missing input ({f.found}) and run the check again."),
)}

# rule id whose rule_version is chosen by market instead of from this catalog
MARKET_RULE = "missing_symbol"
