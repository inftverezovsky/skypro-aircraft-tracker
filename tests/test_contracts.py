"""The abstract contracts must not admit incomplete connector implementations."""
import pytest

from aircraft_tracker.api import API, CountryLocator, StateSource
from aircraft_tracker.storage import AircraftStorage


def test_storage_requires_all_declared_operations():
    class Incomplete(AircraftStorage):
        def add_aeroplane(self, aeroplane):
            pass

        def get_aeroplanes(self, **criteria):
            return []

        def delete_aeroplane(self, aeroplane):
            return False

    with pytest.raises(TypeError):
        Incomplete()


@pytest.mark.parametrize("contract", [API, CountryLocator, StateSource, AircraftStorage])
def test_abstract_services_cannot_be_instantiated(contract):
    with pytest.raises(TypeError):
        contract()
