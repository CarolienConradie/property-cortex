"""
Every table this project actually uses.

Eighteen models were removed once the database was audited: Suburb, Street,
PropertySale, ForSaleListing, RentalListing, MLPrediction, CrimeRecord,
EconomicIndicator, CensusData, InvestmentScore, NeighbourhoodCluster, FloodZone,
FireRiskZone, PoliceStationSuburb, WeatherRecord, SuburbWindScore,
PublicTransportStop and Road. Every one of their tables held zero rows — their
pipelines were written but never run — while API endpoints, map layers and
README claims presented them as working features.

A schema larger than the code that uses it is not harmless: `properties` carried
a foreign key to a `suburbs` table with no rows, so property search joined it for
a name that was always null and searched it for a value that could never match.
"""

from app.infrastructure.db.models.amenity import Amenity  # noqa: F401
from app.infrastructure.db.models.auth import ApiKey, Session, User  # noqa: F401
from app.infrastructure.db.models.data_quality import (  # noqa: F401
    DataQualityExpectationResult,
    DataQualityRun,
)
from app.infrastructure.db.models.geography import (  # noqa: F401
    Municipality,
    Province,
)
from app.infrastructure.db.models.property import (  # noqa: F401
    Property,
    PropertyValuation,
)
from app.infrastructure.db.models.rag import DocumentEmbedding  # noqa: F401
from app.infrastructure.db.models.system_log import SystemLog  # noqa: F401
