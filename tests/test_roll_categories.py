import pandas as pd
import pytest
from app.infrastructure.ml.evaluation.harness import add_roll_category_features
from app.infrastructure.ml.evaluation.roll_categories import (
    DEVELOPMENT_STATES,
    USE_CLASSES,
    classify_roll_category,
)


# Real labels from the four rolls, one naming scheme per municipality.
@pytest.mark.parametrize(
    ("label", "expected"),
    [
        # Hessequa: three letters of use, three of state.
        ("RESIMP", ("residential", "improved")),
        ("RESVAC", ("residential", "vacant")),
        ("FARAGR", ("agricultural", "unknown")),
        ("MUNVAC", ("municipal", "vacant")),
        ("BUSIMP", ("business", "improved")),
        ("PSINFR", ("public_service", "unknown")),
        ("PUBBNR", ("community", "unknown")),
        # Mossel Bay: long form.
        ("RESIDENTIAL PROPERTIES", ("residential", "improved")),
        ("VACANT LAND - RESIDENTIAL", ("residential", "vacant")),
        ("VACANT LAND - BUSINESS", ("business", "vacant")),
        ("UNREGISTERED PROPERTIES", ("unregistered", "unknown")),
        ("MUNICIPAL PROPERTIES", ("municipal", "unknown")),
        ("NATIONAL MONUMENTS", ("protected", "unknown")),
        # Oudtshoorn: upper case, some with a newline in the middle.
        ("RESIDENTIAL", ("residential", "improved")),
        ("VACANT LAND", ("unspecified", "vacant")),
        ("PUBLIC SERVICE\nPURPOSES", ("public_service", "unknown")),
        ("PUBLIC BENEFIT\nORGANISATION", ("community", "improved")),
        ("PLACE OF WORSHIP\nVACANT", ("community", "vacant")),
        ("MUNICIPAL RESIDENTIAL", ("municipal", "unknown")),
        # Theewaterskloof: title case, and two bare abbreviations.
        ("Residential", ("residential", "improved")),
        ("Residential Vacant", ("residential", "vacant")),
        ("Business & Commercial Vacant", ("business", "vacant")),
        ("Agriculture", ("agricultural", "unknown")),
        ("PSI", ("public_service", "unknown")),
        ("PBO", ("community", "improved")),
    ],
)
def test_every_roll_scheme_maps_onto_one_vocabulary(label, expected):
    assert classify_roll_category(label) == expected


def test_public_is_not_mistaken_for_a_hessequa_code():
    """PUBLIC is six letters starting PUB; only a whole-label token is a code."""
    assert classify_roll_category("PUBLIC SERVICE INFRASTRUCTURE") == (
        "public_service",
        "unknown",
    )


@pytest.mark.parametrize("label", [None, "", "   ", "\n"])
def test_a_missing_label_is_neutral_rather_than_guessed(label):
    assert classify_roll_category(label) == ("unspecified", "unknown")


def test_an_unseen_label_still_lands_in_the_vocabulary():
    use, dev = classify_roll_category("SOMETHING A FIFTH TOWN INVENTED")
    assert use in USE_CLASSES
    assert dev in DEVELOPMENT_STATES


def test_uk_rows_get_neutral_values_not_a_reading_of_their_district():
    """A UK row's category is its district, which is not a use or a state."""
    df = pd.DataFrame(
        {
            "country_code": ["ZA", "GB"],
            "category": ["Residential Vacant", "BUSINESS PARK DISTRICT"],
        }
    )
    out = add_roll_category_features(df)
    assert list(out["use_class"]) == ["residential", "unspecified"]
    assert list(out["development"]) == ["vacant", "unknown"]
