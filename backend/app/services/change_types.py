"""The four PRD change categories (FR-2) and how the stored, more specific event types map onto them.

Events keep the specific type they arrived with (`storage_changed`); the category is derived, so no data changes.
`market_addition` has no event type yet: adding a market is not modelled in the data.
"""
from __future__ import annotations

CATEGORY_OF = {
    "storage_changed": "product_parameter_change",
    "shelf_life_changed": "product_parameter_change",
    "nrl_flag_changed": "product_parameter_change",
    "gtin_changed": "product_parameter_change",
    "manufacturer_address_changed": "product_parameter_change",
    "ec_rep_changed": "product_parameter_change",
    "product_renamed": "product_parameter_change",
    "required_symbols_revised": "symbol_standard_update",
    "approved_text_revised": "regulation_update",
    "approved_text_source_revised": "regulation_update",
}


def category_of(event_type: str) -> str | None:
    return CATEGORY_OF.get(event_type)
