import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pulse_ingame_discord as ingame
import pulse_ingame_operations as ops
from cogs.roblox_team_roster import notruf_hamburg_commands


class IngameOperationsTests(unittest.TestCase):
    def setUp(self):
        self.state = {"config": {}, "ic": {}, "crews": {}, "requests": {}}
        self.segments = dict.fromkeys(range(1, 7), "shift-start")
        self.entitled = {1, 2, 3, 4}
        self.trainees = {5, 6}

    def test_ic_floor_and_return_to_ooc(self):
        ops.change_status(self.state, 1, True, self.segments, self.entitled, set())
        with self.assertRaisesRegex(ops.OperationError, "Mindestens 3"):
            ops.change_status(self.state, 2, True, self.segments, self.entitled, set())
        self.assertEqual(ops.active_ic(self.state, self.segments, set()), {1})
        ops.change_status(self.state, 1, False, self.segments, self.entitled, set())
        ops.change_status(self.state, 2, True, self.segments, self.entitled, set())
        self.assertEqual(ops.active_ic(self.state, self.segments, set()), {2})

    def test_paused_or_blocked_members_do_not_count_towards_ooc_minimum(self):
        shifts = {
            "1": {"status": "online", "segment_start_iso": "start"},
            "2": {"status": "online", "segment_start_iso": "start"},
            "3": {"status": "online", "segment_start_iso": "start"},
            "4": {"status": "break", "segment_start_iso": None},
        }
        segments = ops.duty_segments(shifts, self.entitled)
        with self.assertRaises(ops.OperationError):
            ops.change_status(self.state, 1, True, segments, self.entitled, set())

        with self.assertRaisesRegex(ops.OperationError, "IC-Sperre"):
            ops.change_status(self.state, 1, True, self.segments, self.entitled - {1}, {1})

    def test_vehicle_pair_cannot_be_double_booked_and_expires_on_a_new_segment(self):
        ops.assign_vehicle(self.state, " Streife   01 ", 1, 5, self.segments, self.entitled, self.trainees)
        self.assertEqual(list(self.state["crews"]), ["streife 01"])
        with self.assertRaisesRegex(ops.OperationError, "anderen Fahrzeug"):
            ops.assign_vehicle(self.state, "Streife 02", 1, 6, self.segments, self.entitled, self.trainees)
        with self.assertRaisesRegex(ops.OperationError, "Test-Supporter"):
            ops.assign_vehicle(self.state, "Streife 02", 2, 3, self.segments, self.entitled, self.trainees)
        self.segments[5] = "resumed"
        self.assertEqual(ops.active_crews(self.state, self.segments, self.entitled, self.trainees), {})

    def test_request_claim_release_and_close_have_single_owner(self):
        key = ops.create_request(self.state, 5, "Ingame-Maßnahme prüfen")
        ops.change_request(self.state, key, 1)
        with self.assertRaises(ops.OperationError):
            ops.change_request(self.state, key, 2)
        with self.assertRaises(ops.OperationError):
            ops.change_request(self.state, key, 2, close=True, note="Erledigt")
        ops.release_request(self.state, key, 1)
        ops.change_request(self.state, key, 2)
        ops.change_request(self.state, key, 2, close=True, note="Ingame geprüft")
        self.assertEqual(self.state["requests"][key]["result"], "Ingame geprüft")

    def test_state_is_saved_under_the_guild_key(self):
        with patch("pulse_db.get_setting", return_value=self.state) as read, patch("pulse_db.set_setting") as write:
            ops.save(10, ops.load(10))
        read.assert_called_once_with("ingame_operations:10", {})
        write.assert_called_once_with("ingame_operations:10", self.state)

    def test_nametag_retains_existing_ooc_default(self):
        self.assertTrue(notruf_hamburg_commands("RobloxUser", "Mira", "Supporter")[0].endswith(" | OOC"))
        nametag, _ = notruf_hamburg_commands("RobloxUser", "Mira", "Supporter", in_character=True)
        self.assertTrue(nametag.endswith(" | IC"))


class IngameSupportNotificationTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_the_configured_role_is_pinged(self):
        state = {"requests": {}}
        role = SimpleNamespace(id=12, mention="<@&12>")
        channel = object()
        duty = SimpleNamespace(state=state, role=role, channel=channel)
        interaction = SimpleNamespace(
            guild=SimpleNamespace(id=5), user=SimpleNamespace(id=6, mention="<@6>"),
            response=SimpleNamespace(defer=AsyncMock(), is_done=lambda: True),
            followup=SimpleNamespace(send=AsyncMock()),
        )
        with patch.object(ingame, "_duty", return_value=duty), patch.object(
            ingame, "_channel_problem", return_value="",
        ), patch.object(ops, "save") as save, patch.object(ingame, "send_styled", new_callable=AsyncMock) as send:
            await ingame.request_support(interaction, "Prüfen: @everyone und <@&99>")
        save.assert_called_once_with(5, state)
        send.assert_awaited_once()
        self.assertEqual(send.await_args.args, (channel,))
        self.assertEqual(send.await_args.kwargs["content"], "<@&12>")
        allowed = send.await_args.kwargs["allowed_mentions"]
        self.assertEqual(allowed.roles, [role])
        self.assertFalse(allowed.everyone)
        self.assertFalse(allowed.users)
