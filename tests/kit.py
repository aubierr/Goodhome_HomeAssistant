"""Outils du kit de test : officiel (Home Assistant récent) ou ancien (HA 2025.1)."""
try:
    from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
    from pytest_homeassistant.test_util.aiohttp import AiohttpClientMockResponse
except ModuleNotFoundError as err:
    if err.name != "pytest_homeassistant":
        raise
    from pytest_homeassistant_custom_component.common import (
        MockConfigEntry,
        async_fire_time_changed,
    )
    from pytest_homeassistant_custom_component.test_util.aiohttp import (
        AiohttpClientMockResponse,
    )

__all__ = ["AiohttpClientMockResponse", "MockConfigEntry", "async_fire_time_changed"]
