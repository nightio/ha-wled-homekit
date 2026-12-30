"""Run inside the official Core container with the checkout on PYTHONPATH."""
import inspect
# The container includes the dependencies of HomeKit Bridge.
from custom_components import wled_homekit as integration
from custom_components.wled_homekit.config_flow import Flow
from homeassistant.components import homekit as hk, network
from homeassistant.components.homekit.type_lights import Light

assert Flow.VERSION == 1
assert integration.DOMAIN == "wled_homekit"
assert integration.Bridge.__bases__ == (hk.HomeKit,)
inspect.signature(hk.HomeKit).bind(*([None] * 11))
inspect.signature(Light.async_call_service_and_wait).bind(*([None] * 5))
for module, names in [
    (hk, ("_DEFAULT_BIND", "FILTER_SCHEMA", "STATUS_RUNNING", "async_port_is_available",
          "async_unload_entry", "async_remove_entry")),
    (hk.HomeKit, ("_async_remove_accessories_by_entity_id", "_async_update_accessories_hash",
                  "async_start", "async_stop")),
    (network, ("async_get_announce_addresses",)),
    (Light, ("async_update_state_callback", "async_update_state", "add_preload_service")),
]:
    for name in names:
        assert hasattr(module, name), f"Missing {module}.{name}"
print("Core imports and bridge API checks passed")
