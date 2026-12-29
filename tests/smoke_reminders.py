"""Run with the isolated gateway fixture and a throwaway HA config."""

import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import aiohttp
from homeassistant import bootstrap, runner

DOMAIN = "whatsapp_reminders"
HOST = "http://gateway:18766"


async def main():
    hass = await bootstrap.async_setup_hass(
        runner.RuntimeConfig("/config", skip_pip=True)
    )
    assert hass
    await hass.async_start()
    pushes = []

    async def notify(call):
        pushes.append(call.data)

    hass.services.async_register("notify", "mobile_app_test", notify)
    client = SimpleNamespace(host=HOST, session_id="secondary", api_key="test-key")
    hass.data["whatsapp"] = {"entry": {"client": client}}
    source = SimpleNamespace(
        entry_id="entry",
        title="Test",
        domain="whatsapp",
        data={"session_id": "secondary"},
        options={},
    )
    config = hass.config_entries
    original = config.async_get_entry
    entries = config.async_entries

    def find(manager, key):
        return source if key == "entry" else original(key)

    def all_entries(manager, domain=None, *args, **kwargs):
        return [source] if domain == "whatsapp" else entries(domain, *args, **kwargs)

    async def send(mid, chat="123@lid", own=False, account="entry"):
        key = {"id": mid, "remoteJid": chat, "fromMe": own}
        hass.bus.async_fire(
            "whatsapp_message_received",
            {
                "entry_id": account,
                "session_id": "secondary",
                "raw": {"key": key, "message": {"conversation": "private"}},
            },
        )
        await asyncio.sleep(0.03)

    async def read(mid):
        async with (
            aiohttp.ClientSession() as session,
            session.post(f"{HOST}/test/read/{mid}") as response,
        ):
            assert response.status == 200

    with (
        patch.object(type(config), "async_get_entry", find),
        patch.object(type(config), "async_entries", all_entries),
    ):
        flow = config.flow
        result = await flow.async_init(DOMAIN, context={"source": "user"})
        assert result["type"] == "form", result
        settings = {
            "source": "entry",
            "notify": "notify.mobile_app_test",
            "excluded": "+555",
            "quiet_start": "00:00:00",
            "quiet_end": "00:00:00",
        }
        result = await flow.async_configure(result["flow_id"], settings)
        assert result["type"] == "create_entry", result
        await hass.async_block_till_done()
        entry = result["result"]
        await asyncio.sleep(0.4)
        mgr = entry.runtime_data
        assert mgr.health == "idle", mgr.health
        assert "test-key" not in repr(entry.options)
        for key in [
            "sensor.whatsapp_pending_messages",
            "sensor.whatsapp_pending_conversations",
            "sensor.whatsapp_reminder_status",
            "binary_sensor.whatsapp_reminder_authentication",
            "switch.whatsapp_unread_reminders",
        ]:
            assert hass.states.get(key), key
        print("PASS setup, key authentication, five entities", flush=True)
        from custom_components.whatsapp_reminders.manager import quiet

        assert (
            quiet("22:00", "07:00", "23:00")
            and quiet("22:00", "07:00", "01:00")
            and not quiet("22:00", "07:00", "07:00")
        )
        assert not quiet("00:00", "00:00", "01:00")
        assert quiet("09:00", "11:00", "09:00")
        await send("ignored", "555@s.whatsapp.net")
        await send("ignored", "1@g.us")
        await send("ignored", own=True)
        await send("ignored", account="other")
        assert not mgr.batches
        await send("one")
        await send("two")
        await send("two")
        assert hass.states.get("sensor.whatsapp_pending_messages").state == "2"
        assert hass.states.get("sensor.whatsapp_pending_conversations").state == "1"
        for mid in ("21", "22", "23"):
            await send(mid, mid + "@lid")
        await mgr.cycle()
        assert not pushes
        batch = mgr.batches["123@lid"]
        # All chats except one cross the deadline at the same instant.
        import time

        received = time.time() - 299
        for chat, pending in mgr.batches.items():
            if chat != "23@lid":
                for mid in pending.ids:
                    pending.ids[mid] = received
        mgr.wake.set()
        async with asyncio.timeout(6):
            while not pushes:
                await asyncio.sleep(0.05)
        assert (
            len(pushes) == 1 and pushes[0]["title"] == "WhatsApp · 5 unread messages"
        ), pushes
        assert pushes[0]["message"] == "From Maya (2) · Leo · Ava · +1 more"
        assert pushes[0]["data"]["notification_icon"] == "mdi:message-badge"
        assert pushes[0]["data"]["color"] == "#008765"
        assert pushes[0]["data"]["push"]["sound"] == "default"
        first_action = pushes[0]["data"]["actions"][0]
        assert first_action["title"] == "Stop reminders"
        mgr.batches["23@lid"].ids["23"] -= 301
        assert "Maya" not in repr(mgr.snapshot())
        assert "private" not in repr(pushes) and "test preview" not in repr(pushes)
        await mgr.cycle()
        assert len(pushes) == 1
        await read("one")
        mgr.digest.last -= 301
        client.api_key = None
        mgr.wake.set()
        async with asyncio.timeout(3):
            while mgr.health != "missing_api_key":
                await asyncio.sleep(0.05)
        assert mgr.auth is False and len(pushes) == 1
        client.api_key = "test-key"
        with patch(
            "custom_components.whatsapp_reminders.manager.quiet", return_value=True
        ):
            await mgr.cycle()
        assert mgr.auth is True and len(pushes) == 1
        for mid in ("21", "22", "23"):
            await read(mid)
        print(
            "PASS automatic timer, missing key suppression, recovery and quiet hours",
            flush=True,
        )
        await mgr.cycle()
        assert len(pushes) == 2 and len(batch.ids) == 1
        assert pushes[1]["message"] == "From Maya"
        assert pushes[1]["title"] == "WhatsApp · 1 unread message"
        print(
            "PASS fresh cross-chat overview, sender cap and notification icon",
            flush=True,
        )
        assert pushes[0]["data"]["tag"] == pushes[1]["data"]["tag"]
        print("PASS filtering, timing, grouping, repeat and partial read", flush=True)
        await config.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        await asyncio.sleep(0.3)
        mgr = entry.runtime_data
        assert mgr.digest.sent == 2
        # An action on a superseded alert cannot stop the current notification.
        hass.bus.async_fire(
            "mobile_app_notification_action", {"action": first_action["action"]}
        )
        await asyncio.sleep(0.05)
        assert mgr.batches and len(pushes) == 2
        await read("two")
        await mgr.cycle()
        assert not mgr.batches and pushes[-1]["message"] == "clear_notification"
        assert pushes[-1]["data"]["tag"] == pushes[0]["data"]["tag"]
        print("PASS reload, read-self and tagged clear", flush=True)
        await send("missing")
        for _ in range(3):
            await mgr.cycle()
        assert len(pushes) == 3 and not mgr.batches
        await send("three")
        await read("three")
        await mgr.cycle()
        assert not mgr.batches and len(pushes) == 3
        options = config.options
        result = await options.async_init(entry.entry_id)
        assert result["type"] == "form", result
        result = await options.async_configure(
            result["flow_id"], dict(entry.options, preview=True, maximum=1)
        )
        assert result["type"] == "create_entry", result
        await hass.async_block_till_done()
        await asyncio.sleep(0.25)
        mgr = entry.runtime_data
        await send("four")
        batch = mgr.batches["123@lid"]
        batch.ids["four"] -= 301
        await mgr.cycle()
        assert len(pushes) == 3  # previous global cooldown survived clear and reload
        mgr.digest.last -= 301
        await mgr.cycle()
        assert pushes[-1]["message"] == "From Maya\ntest preview"
        mgr.digest.last -= 301
        await mgr.cycle()
        assert len(pushes) == 4
        # Undo the maximum-count test's simulated time jump before testing stop.
        mgr.digest.last += 301
        stop = pushes[-1]["data"]["actions"][0]["action"]
        await config.async_reload(entry.entry_id)
        await hass.async_block_till_done()
        await asyncio.sleep(0.3)
        mgr = entry.runtime_data
        await send("five")
        await send("six", "24@lid")
        hass.bus.async_fire("mobile_app_notification_action", {"action": stop})
        await asyncio.sleep(0.3)
        assert mgr.enabled and mgr.digest.sent == 0
        assert set(mgr.batches["123@lid"].ids) == {"five"}
        assert "24@lid" in mgr.batches
        assert len(pushes) == 5 and pushes[-1]["message"] == "clear_notification"
        assert pushes[-1]["data"]["tag"] == pushes[-2]["data"]["tag"]
        hass.bus.async_fire("mobile_app_notification_action", {"action": stop})
        await asyncio.sleep(0.1)
        assert len(pushes) == 5
        mgr.batches["123@lid"].ids["five"] -= 301
        mgr.batches["24@lid"].ids["six"] -= 301
        await mgr.cycle()
        assert len(pushes) == 5
        mgr.digest.last -= 301
        await mgr.cycle()
        assert (
            len(pushes) == 6 and pushes[-1]["title"] == "WhatsApp · 2 unread messages"
        )
        assert "Maya" in pushes[-1]["message"] and "Leo" in pushes[-1]["message"]
        hass.bus.async_fire(
            "mobile_app_notification_action",
            {"action": pushes[-1]["data"]["actions"][0]["action"]},
        )
        await asyncio.sleep(0.3)
        assert not mgr.batches and mgr.enabled and len(pushes) == 7
        assert pushes[-1]["message"] == "clear_notification"
        print(
            "PASS one shared deadline, stale action, post-reload stop and new messages",
            flush=True,
        )
        from custom_components.whatsapp_reminders.volume import reminder_sound

        assert reminder_sound({}, 200) == "default"
        assert reminder_sound(entry.options, 200) == "default"
        result = await options.async_init(entry.entry_id)
        params = dict(
            entry.options,
            escalate_volume=True,
            volume_after=2,
            volume_start=35,
            volume_step=20,
            volume_every=2,
            volume_cap=65,
        )
        result = await options.async_configure(result["flow_id"], params)
        assert result["errors"]["volume_after"] == "unreachable_volume"
        params.update(maximum=0, volume_cap=25)
        result = await options.async_configure(result["flow_id"], params)
        assert result["errors"]["volume_cap"] == "invalid_volume_cap"
        params["volume_cap"] = 65
        result = await options.async_configure(result["flow_id"], params)
        assert result["type"] == "create_entry", result
        await hass.async_block_till_done()
        await asyncio.sleep(0.25)
        mgr = entry.runtime_data
        await send("seven")
        mgr.batches["123@lid"].ids["seven"] -= 301
        for index, volume in enumerate(
            [None, None, 0.35, 0.35, 0.55, 0.55, 0.65, 0.65, 0.65]
        ):
            if index == 3:
                await config.async_reload(entry.entry_id)
                await hass.async_block_till_done()
                await asyncio.sleep(0.25)
                mgr = entry.runtime_data
            assert mgr.digest.sent == index
            mgr.digest.last -= 301
            if index == 2:
                with patch(
                    "custom_components.whatsapp_reminders.manager.quiet",
                    return_value=True,
                ):
                    await mgr.cycle()
                with patch.object(mgr, "notify", return_value=False):
                    await mgr.cycle()
                assert mgr.digest.sent == index and len(pushes) == 7 + index
            await mgr.cycle()
            sound = pushes[-1]["data"]["push"]["sound"]
            expected = (
                "default"
                if volume is None
                else {"name": "default", "critical": 1, "volume": volume}
            )
            assert sound == expected, (index, sound)
            assert len(pushes) == 8 + index
        hass.bus.async_fire(
            "mobile_app_notification_action",
            {"action": pushes[-1]["data"]["actions"][0]["action"]},
        )
        await asyncio.sleep(0.3)
        assert mgr.digest.sent == 0 and pushes[-1]["message"] == "clear_notification"
        assert "push" not in pushes[-1]["data"]
        await send("eight")
        mgr.batches["123@lid"].ids["eight"] -= 301
        mgr.digest.last -= 301
        await mgr.cycle()
        assert pushes[-1]["data"]["push"]["sound"] == "default"
        await read("eight")
        await mgr.cycle()
        assert mgr.digest.sent == 0 and not mgr.batches
        print(
            "PASS opt-in critical volume, validation, steps, cap, reload, quiet hours, failed sends and reset",
            flush=True,
        )
        await hass.services.async_call(
            "switch",
            "turn_off",
            {"entity_id": "switch.whatsapp_unread_reminders"},
            blocking=True,
        )
        assert not mgr.batches and not mgr.enabled
        assert len(pushes) == 19
        print(
            "PASS missing, early read, options, preview, maximum and switch", flush=True
        )
        await config.async_remove(entry.entry_id)
        await hass.async_block_till_done()
        print("PASS removal", flush=True)
        from custom_components.whatsapp_reminders.manager import Manager

        migrated = Manager(
            hass,
            SimpleNamespace(
                entry_id="upgrade",
                options=settings | {"exclude_groups": True, "clear": True},
            ),
        )
        await migrated.store.async_save(
            {
                "source": "entry",
                "combine": False,
                "batches": {
                    mid: {
                        "chat": "123@lid",
                        "aliases": ["123@lid"],
                        "ids": {mid: 10},
                        "tag": mid,
                        "last": last,
                        "sent": 1,
                        "destination": "notify.mobile_app_test",
                    }
                    for mid, last in (("x", 100), ("y", 200))
                },
            }
        )
        await migrated.restore()
        assert migrated.digest.last == 200 and set(migrated.batches["123@lid"].ids) == {
            "x",
            "y",
        }
        assert [p["data"]["tag"] for p in pushes[-2:]] == ["x", "y"]
        await migrated.store.async_remove()
        print("PASS 1.1 per-message upgrade and legacy tag cleanup", flush=True)
    await hass.async_stop()


if __name__ == "__main__":
    assert not Path("/config/configuration.yaml").exists()
    Path("/config/configuration.yaml").write_text(
        "homeassistant:\n  name: Reminders\n  time_zone: UTC\npersistent_notification:\n"
    )
    with asyncio.Runner(loop_factory=runner.create_event_loop) as loop:
        loop.run(asyncio.wait_for(main(), 60))
