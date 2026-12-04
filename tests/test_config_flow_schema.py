"""The setup and options forms must serialise with real Home Assistant code (the frontend does this).

Skipped when homeassistant is not installed. CI installs it.
"""
import os, sys, unittest

try:
    from homeassistant.helpers import config_validation as cv
    HAVE_HA = True
except ImportError:
    HAVE_HA = False

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


@unittest.skipUnless(HAVE_HA, "homeassistant not installed")
class FormsSerialise(unittest.TestCase):
    def setUp(self):
        from custom_components.sungrow_export_limit import config_flow
        self.flow = config_flow

    def _fields(self, current):
        schema = self.flow._rule_schema(current)
        try:
            import probatio  # HA 2026.11 and later
            return probatio.to_field_list(schema, custom_serializer=cv.custom_serializer)
        except ImportError:
            import voluptuous_serialize  # older HA
            return voluptuous_serialize.convert(schema, custom_serializer=cv.custom_serializer)

    def test_options_form_with_saved_values(self):
        fields = self._fields({"price_entity": "sensor.price", "grid_entity": "sensor.grid", "enter_price": -0.01})
        names = {f["name"] for f in fields}
        self.assertTrue({"price_entity", "grid_entity", "load_entity", "soc_entity", "shadow_mode", "enter_price",
                         "exit_price", "min_limit_kw", "max_hours"} <= names)
        self.assertNotIn("full_kw", names)
        self.assertNotIn("trigger_price", names)

    def test_every_tunable_is_a_form_field(self):
        from custom_components.sungrow_export_limit import const
        names = {f["name"] for f in self._fields({})}
        for key in const.DEFAULTS:
            self.assertIn(key, names, f"{key} has a default but no form field")

    def test_every_form_field_is_translated(self):
        import json
        path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "custom_components",
                            "sungrow_export_limit", "translations", "en.json")
        t = json.load(open(path))
        names = {f["name"] for f in self._fields({})} | {"host"}
        for step in (t["config"]["step"]["user"], t["options"]["step"]["init"]):
            self.assertEqual(names - set(step["data"]), set())
            self.assertEqual(names - set(step["data_description"]), set())

    def test_setup_form_starts_in_shadow_mode(self):
        shadow = next(f for f in self._fields({}) if f["name"] == "shadow_mode")
        self.assertTrue(shadow["default"])
        req_soc = next(f for f in self._fields({}) if f["name"] == "require_soc_high")
        self.assertFalse(req_soc["default"])

    def test_legacy_battery_charge_w_prefills_battery_discharge_w(self):
        field = next(f for f in self._fields({"battery_charge_w": 220}) if f["name"] == "battery_discharge_w")
        self.assertEqual(field["default"], 220)
        field2 = next(f for f in self._fields({"battery_charge_w": 220, "battery_discharge_w": 310})
                      if f["name"] == "battery_discharge_w")
        self.assertEqual(field2["default"], 310)

    def test_rule_check_needs_exit_price_above_enter_price(self):
        self.assertTrue(self.flow._check_rule({"enter_price": 0.0, "exit_price": 0.0}))
        self.assertFalse(self.flow._check_rule({"enter_price": -0.005, "exit_price": 0.005}))

    def test_rule_check_require_soc_high_needs_soc_entity(self):
        self.assertEqual(
            self.flow._check_rule({"enter_price": -0.005, "exit_price": 0.005, "require_soc_high": True}),
            {"base": "require_soc_high_needs_soc_entity"})
        self.assertEqual(
            self.flow._check_rule({"enter_price": -0.005, "exit_price": 0.005, "require_soc_high": True,
                                   "soc_entity": ""}),
            {"base": "require_soc_high_needs_soc_entity"})
        self.assertEqual(
            self.flow._check_rule({"enter_price": -0.005, "exit_price": 0.005, "require_soc_high": True,
                                   "soc_entity": "sensor.soc"}),
            {})

    def test_cleared_optional_sensors_are_stored_as_none(self):
        out = self.flow._with_cleared({"price_entity": "sensor.p"})
        self.assertIsNone(out["load_entity"])
        self.assertEqual(self.flow._with_cleared({"load_entity": "sensor.l"})["load_entity"], "sensor.l")

    def test_setup_form_with_nothing_saved(self):
        self.assertTrue(self._fields({}))

    def test_no_selector_gets_a_none_unit(self):
        for f in self._fields({}):
            unit = f.get("selector", {}).get("number", {}).get("unit_of_measurement", "")
            self.assertIsNotNone(unit, f["name"])


@unittest.skipUnless(HAVE_HA, "homeassistant not installed")
class OptionsFlowHost(unittest.TestCase):
    """Drive the real options flow with a stub entry."""

    def _flow(self, host="192.0.2.10"):
        import asyncio
        from types import SimpleNamespace
        from unittest import mock
        from custom_components.sungrow_export_limit import config_flow as cf
        entry = SimpleNamespace(entry_id="e1", data={"host": host, "price_entity": "sensor.price"}, options={})
        flow = cf.SungrowOptionsFlow()
        flow.hass = mock.MagicMock()
        flow.hass.config_entries.async_get_known_entry.return_value = entry
        flow.handler = "e1"
        return cf, flow, entry, asyncio

    def test_form_shows_the_dongle_address_first(self):
        import probatio
        cf, flow, entry, asyncio = self._flow()
        result = asyncio.run(flow.async_step_init())
        fields = probatio.to_field_list(result["data_schema"], custom_serializer=cv.custom_serializer)
        self.assertEqual(fields[0]["name"], "host")

    def _submit(self, new_host, probe_errors):
        from unittest import mock
        cf, flow, entry, asyncio = self._flow()
        values = {"host": new_host, "price_entity": "sensor.price", "grid_entity": "sensor.grid",
                  "enter_price": -0.005, "exit_price": 0.005, "sun_entity": "sun.sun", "min_sun_elevation": 12, "restore_after_minutes": 15,
                  "min_interval_seconds": 120}

        async def probe(*_a):
            return probe_errors
        with mock.patch.object(cf, "_probe", probe):
            return flow, entry, asyncio.run(flow.async_step_init(values))

    def test_unreachable_new_address_is_rejected(self):
        flow, entry, result = self._submit("192.0.2.99", {"base": "cannot_connect"})
        self.assertEqual(result["type"].value, "form")
        self.assertEqual(result["errors"], {"base": "cannot_connect"})
        flow.hass.config_entries.async_update_entry.assert_not_called()

    def test_new_address_is_saved_to_the_entry_not_the_options(self):
        flow, entry, result = self._submit("192.0.2.99", {})
        self.assertEqual(result["type"].value, "create_entry")
        self.assertNotIn("host", result["data"])
        kwargs = flow.hass.config_entries.async_update_entry.call_args.kwargs
        self.assertEqual(kwargs["data"]["host"], "192.0.2.99")

    def test_unchanged_address_is_not_probed_or_rewritten(self):
        flow, entry, result = self._submit("192.0.2.10", {"base": "cannot_connect"})
        self.assertEqual(result["type"].value, "create_entry")
        flow.hass.config_entries.async_update_entry.assert_not_called()


if __name__ == "__main__":
    unittest.main()
