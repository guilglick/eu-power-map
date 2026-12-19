from collections.abc import Iterator

import httpx
import pytest
import stamina


@pytest.fixture(autouse=True)
def _fast_retries() -> Iterator[None]:
    """Retry without sleeping so retry tests stay instant."""
    with stamina.set_testing(True, attempts=3):
        yield


@pytest.fixture
def client() -> Iterator[httpx.Client]:
    with httpx.Client() as c:
        yield c
