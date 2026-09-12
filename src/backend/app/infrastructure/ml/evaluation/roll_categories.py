"""
One vocabulary for four municipalities' valuation-roll categories.

Each roll names its rating categories its own way, and the model took them raw:

  Hessequa         RESIMP, RESVAC, FARAGR, MUNVAC      three-letter use + state
  Mossel Bay       VACANT LAND - RESIDENTIAL, ...       long form, upper case
  Oudtshoorn       RESIDENTIAL, PUBLIC SERVICE\\nPURPOSES  upper case, embedded newlines
  Theewaterskloof  Residential, Residential Vacant       title case

So "residential improved" was four unrelated category levels. Within a town
LightGBM can still learn each one, but nothing learned about `RESIMP` transfers
to `RESIDENTIAL PROPERTIES`, and in cross-town validation every label of the
held-out town is simply unseen. The single most useful thing these labels carry
— whether anything is built on the plot — was the least usable.

This maps every observed label onto two shared axes:

  use_class    residential, agricultural, business, industrial, municipal,
               public_service, community, protected, unregistered, unspecified
  development  vacant, improved, unknown

`improved` is stated outright by Hessequa's `...IMP` codes. For the long-form
rolls it is an inference, and a deliberate one: each of those rolls carries a
separate vacant category for residential, business, industrial and worship use,
so a plain "Residential" there means "not rated as vacant". Agricultural,
municipal, public-service and similar land has no vacant counterpart in those
rolls, so it is left `unknown` rather than guessed.
"""

from __future__ import annotations

import re

USE_CLASSES = (
    "residential",
    "agricultural",
    "business",
    "industrial",
    "municipal",
    "public_service",
    "community",
    "protected",
    "unregistered",
    "unspecified",
)
DEVELOPMENT_STATES = ("vacant", "improved", "unknown")

# Hessequa's six-letter codes: three letters of use, three of state.
_CODE_USE = {
    "RES": "residential",
    "FAR": "agricultural",
    "BUS": "business",
    "IND": "industrial",
    "MUN": "municipal",
    "PSP": "public_service",
    "PSI": "public_service",
    "PUB": "community",
}
_CODE_STATE = {"IMP": "improved", "VAC": "vacant"}

# Long-form keywords, most specific first: "MUNICIPAL RESIDENTIAL" is municipal
# land that happens to be residential, and "PUBLIC BENEFIT" must be read before
# anything could mistake it for public service.
_KEYWORD_USE = (
    (("UNREGISTERED",), "unregistered"),
    (("PROTECTED", "MONUMENT"), "protected"),
    (("WORSHIP", "PUBLIC BENEFIT"), "community"),
    (("PUBLIC SERVICE", "ORGANS OF STATE"), "public_service"),
    (("MUNICIPAL",), "municipal"),
    (("AGRICULT",), "agricultural"),
    (("INDUSTRIAL", "MINING"), "industrial"),
    (("BUSINESS", "COMMERCIAL", "MULTIPURPOSE"), "business"),
    (("RESIDENTIAL",), "residential"),
)
# Bare abbreviations that only ever appear as the whole label.
_EXACT_USE = {"PSI": "public_service", "PBO": "community"}

# Uses whose long-form rolls carry an explicit vacant variant, so the plain
# label is read as improved. See the module docstring.
_HAS_VACANT_COUNTERPART = {"residential", "business", "industrial", "community"}

_CODE = re.compile(r"[A-Z]{6}")


def classify_roll_category(raw: str | None) -> tuple[str, str]:
    """Return (use_class, development) for one valuation-roll category label."""
    if not raw or not raw.strip():
        return "unspecified", "unknown"

    # Collapse case and whitespace, including the newlines Oudtshoorn's service
    # embeds mid-label ("PUBLIC SERVICE\\nPURPOSES").
    label = " ".join(raw.upper().split())

    # A code only when the whole label is one six-letter token. Matching words
    # instead would read the "PUBLIC" in "PUBLIC SERVICE" as a PUB code.
    if _CODE.fullmatch(label) and label[:3] in _CODE_USE:
        return _CODE_USE[label[:3]], _CODE_STATE.get(label[3:], "unknown")

    use = _EXACT_USE.get(label)
    if use is None:
        use = next(
            (cls for keywords, cls in _KEYWORD_USE if any(k in label for k in keywords)),
            "unspecified",
        )

    if "VACANT" in label.split():
        return use, "vacant"
    if use in _HAS_VACANT_COUNTERPART:
        return use, "improved"
    return use, "unknown"
