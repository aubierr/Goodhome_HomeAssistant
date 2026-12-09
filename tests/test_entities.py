"""Tests des entités : valeurs lues et identifiants conservés depuis la v1."""
import pytest
from homeassistant.components.climate import ClimateEntity
from homeassistant.const import STATE_OFF, STATE_ON, STATE_UNAVAILABLE, STATE_UNKNOWN, EntityCategory
from homeassistant.helpers import entity_registry as er

from custom_components.goodhome.climate import GoodHomeClimate

from .conftest import DEVICE_ID, async_setup_entry_with, entity_id

D = DEVICE_ID


@pytest.mark.parametrize(
    ("platform", "unique_id", "expected"),
    [
        ("climate", f"goodhome_climate_{D}", "auto"),
        ("sensor", f"goodhome_{D}_temperature", "19.6"),
        ("sensor", f"goodhome_{D}_target_temperature", "19"),
        ("sensor", f"goodhome_{D}_humidity", "58.2"),
        ("sensor", f"goodhome_{D}_duty_cycle", "40"),
        # 40 % de 1000 W (DLRIRDH1000)
        ("sensor", f"goodhome_{D}_power_consumption", "400.0"),
        ("sensor", f"goodhome_{D}_energy", "0.0"),
        ("sensor", f"goodhome_{D}_self_learning_days", "0"),
        ("sensor", f"goodhome_{D}_device_info", "FW: 01206.3 TO100 | HW: 0001"),
        ("binary_sensor", f"goodhome_{D}_connectivity", STATE_ON),
        ("binary_sensor", f"goodhome_{D}_problem", STATE_OFF),
        ("binary_sensor", f"goodhome_{D}_self_learning_improve", STATE_OFF),
        ("switch", f"goodhome_{D}_window", STATE_ON),
        ("switch", f"goodhome_{D}_occupancyStatus", STATE_ON),
        ("switch", f"goodhome_{D}_selfLearning", STATE_OFF),
        ("switch", f"goodhome_{D}_noprog", STATE_OFF),
        ("number", f"goodhome_{D}_comfTemp", "19"),
        ("number", f"goodhome_{D}_ecoTemp", "16"),
        ("number", f"goodhome_{D}_antifTemp", "7"),
        ("select", f"goodhome_target_mode_{D}", "auto_comfort"),
        ("button", f"goodhome_{D}_identify", STATE_UNKNOWN),
    ],
)
async def test_entity_states(hass, setup_integration, platform, unique_id, expected):
    assert hass.states.get(entity_id(hass, platform, unique_id)).state == expected


async def test_climate_attributes(hass, setup_integration):
    state = hass.states.get(entity_id(hass, "climate", f"goodhome_climate_{D}"))
    assert state.attributes["current_temperature"] == 19.6
    assert state.attributes["temperature"] == 19
    assert state.attributes["preset_mode"] == "comfort"
    assert state.attributes["hvac_action"] == "heating"
    assert state.attributes["eco_reason"] is None
    assert state.attributes["target_mode_value"] == 60
    # Rien en attente de confirmation
    assert "pending_confirmation" not in state.attributes


@pytest.mark.skipif(
    not hasattr(ClimateEntity, "native_temperature_unit"), reason="Home Assistant antérieur à 2026.11"
)
def test_climate_avoids_deprecated_temperature_names():
    deprecated = {"_attr_temperature_unit", "current_temperature", "target_temperature"}
    assert not deprecated & set(vars(GoodHomeClimate))


async def test_duplicate_temperature_sensors_disabled_by_default(hass, setup_integration):
    registry = er.async_get(hass)
    entry = registry.async_get(entity_id(hass, "sensor", f"goodhome_{D}_comfort_temp"))
    assert entry.disabled_by is er.RegistryEntryDisabler.INTEGRATION


@pytest.mark.parametrize(
    ("target_mode", "hvac_mode", "preset"),
    [
        (0, "heat", "manual"),
        (1, "heat", "manual"),
        (2, "heat", "eco"),
        (3, "off", "manual"),
        (5, "heat", "away"),
        (8, "heat", "manual"),
        (12, "heat", "sleep"),
        # Planning actif : automatique, y compris pendant un forçage (9, 10)
        (9, "auto", "comfort"),
        (10, "auto", "eco"),
        (30, "auto", "eco"),
        (60, "auto", "comfort"),
        (61, "auto", "eco"),
        (99, "heat", "manual"),
    ],
)
async def test_climate_mode_mapping(hass, config_entry, aioclient_mock, target_mode, hvac_mode, preset):
    await async_setup_entry_with(hass, config_entry, aioclient_mock, targetMode=target_mode)

    state = hass.states.get(entity_id(hass, "climate", f"goodhome_climate_{D}"))
    assert state.state == hvac_mode
    assert state.attributes["preset_mode"] == preset


async def test_unknown_mode_is_unknown_in_select(hass, config_entry, aioclient_mock):
    await async_setup_entry_with(hass, config_entry, aioclient_mock, targetMode=99)

    state = hass.states.get(entity_id(hass, "select", f"goodhome_target_mode_{D}"))
    assert state.state == STATE_UNKNOWN
    assert state.attributes["target_mode_value"] == 99


async def test_disconnected_device_is_unavailable(hass, config_entry, aioclient_mock):
    await async_setup_entry_with(hass, config_entry, aioclient_mock, connected=False)

    assert hass.states.get(entity_id(hass, "climate", f"goodhome_climate_{D}")).state == STATE_UNAVAILABLE
    # La connectivité reste lisible pour montrer la déconnexion
    assert hass.states.get(entity_id(hass, "binary_sensor", f"goodhome_{D}_connectivity")).state == STATE_OFF


async def test_device_info_shows_unused_api_fields(hass, config_entry, aioclient_mock):
    """Un champ de l'API qu'aucune entité n'exploite reste visible pour le débogage."""
    await async_setup_entry_with(hass, config_entry, aioclient_mock, holidayTimeout=1767225600)

    attributes = hass.states.get(entity_id(hass, "sensor", f"goodhome_{D}_device_info")).attributes
    assert attributes["other_fields"] == {"holidayTimeout": 1767225600}


async def test_known_api_fields_are_not_repeated(hass, setup_integration):
    attributes = hass.states.get(entity_id(hass, "sensor", f"goodhome_{D}_device_info")).attributes
    # Tous les champs du radiateur réel sont exploités ; userHash reste masqué
    assert attributes["other_fields"] == {}


@pytest.mark.parametrize(
    ("platform", "unique_id"),
    [("switch", f"goodhome_{D}_window"), ("switch", f"goodhome_{D}_noprog"), ("number", f"goodhome_{D}_comfTemp")],
)
async def test_settings_are_configuration_entities(hass, setup_integration, platform, unique_id):
    entry = er.async_get(hass).async_get(entity_id(hass, platform, unique_id))
    assert entry.entity_category is EntityCategory.CONFIG


def _count_state_updates():
    """Compter les mises à jour d'entités que le coordinator transmet vraiment à Home Assistant."""
    from unittest.mock import patch

    from homeassistant.helpers.update_coordinator import CoordinatorEntity

    return patch.object(CoordinatorEntity, "_handle_coordinator_update")


async def test_unchanged_data_does_not_rewrite_entities(hass, setup_integration):
    """Mêmes données (relecture 304) : seul le compteur d'énergie, qui suit le temps, se met à jour."""
    coordinator = setup_integration.runtime_data.coordinator
    entities = len(er.async_entries_for_config_entry(er.async_get(hass), setup_integration.entry_id))
    assert entities > 10

    with _count_state_updates() as handler:
        coordinator.async_update_listeners()
        coordinator.async_update_listeners()
    # Un seul compteur d'énergie, appelé aux deux notifications ; les autres entités ont une première
    # notification (rien de comparable avant), puis plus rien
    first_round = handler.call_count
    with _count_state_updates() as handler:
        coordinator.async_update_listeners()
    assert handler.call_count == 1, "seul le compteur d'énergie doit être écrit"
    assert first_round >= 2


async def test_changed_data_rewrites_entities(hass, setup_integration):
    """Un événement push change les données du radiateur : les entités sont mises à jour."""
    coordinator = setup_integration.runtime_data.coordinator
    coordinator.async_update_listeners()  # mémoriser les données actuelles

    coordinator.async_apply_push_event("report", {"objectType": "device", "objectId": D, "data": {"currentTemp": 21.4}})
    await hass.async_block_till_done()

    assert hass.states.get(entity_id(hass, "sensor", f"goodhome_{D}_temperature")).state == "21.4"
    assert hass.states.get(entity_id(hass, "climate", f"goodhome_climate_{D}")).attributes["current_temperature"] == 21.4


async def test_availability_change_rewrites_entities(hass, setup_integration):
    """Même objet de données, mais relecture échouée : les entités passent quand même indisponibles."""
    coordinator = setup_integration.runtime_data.coordinator
    coordinator.async_update_listeners()
    temperature = entity_id(hass, "sensor", f"goodhome_{D}_temperature")
    assert hass.states.get(temperature).state == "19.6"

    coordinator.last_update_success = False
    coordinator.async_update_listeners()
    await hass.async_block_till_done()

    assert hass.states.get(temperature).state == STATE_UNAVAILABLE


async def test_state_data_is_shared_unless_a_command_is_pending(hass, setup_integration):
    """Sans commande en attente, pas de copie de l'état ; avec une, l'état du coordinator reste intact."""
    coordinator = setup_integration.runtime_data.coordinator
    entity = next(
        entity
        for platform in hass.data["entity_components"].values()
        if hasattr(platform, "entities")
        for entity in platform.entities
        if getattr(entity, "_device_id", None) == D and entity.unique_id == f"goodhome_climate_{D}"
    )
    assert entity.state_data is coordinator.data[D]["state"]

    entity._pending["targetTemp"] = 22.5
    shown = entity.state_data
    assert shown["targetTemp"] == 22.5
    assert coordinator.data[D]["state"]["targetTemp"] == 19
