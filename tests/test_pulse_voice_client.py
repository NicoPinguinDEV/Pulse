import asyncio
import struct
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import discord
from discord.voice_state import VoiceConnectionState

from pulse_voice_client import PulseVoiceClient, PulseVoiceConnectionState, PulseVoiceWebSocket


class PulseVoiceClientTests(unittest.TestCase):
    def test_welcome_prepares_keys_before_acknowledging_transition(self):
        state = Mock()
        state.dave_protocol_version = 1
        state.dave_pending_transitions = {}
        ws = object.__new__(PulseVoiceWebSocket)
        ws._connection = state
        ws.send_transition_ready = AsyncMock(side_effect=lambda _: state.dave_session.prepare_transition.assert_called_once_with(7, 1))

        packet = struct.pack(">HBH", 12, ws.MLS_WELCOME, 7) + b"welcome"
        asyncio.run(ws.received_binary_message(packet))

        state.dave_session.process_welcome.assert_called_once_with(b"welcome")
        self.assertEqual(ws.seq_ack, 12)
        self.assertEqual(state.dave_pending_transitions, {7: 1})
        ws.send_transition_ready.assert_awaited_once_with(7)

    def test_execute_activates_keys_and_leaves_initial_transition_to_davey(self):
        state = object.__new__(PulseVoiceConnectionState)
        state.dave_session = Mock(can_encrypt=False)
        state.dave_pending_transitions = {7: 1}
        with patch.object(VoiceConnectionState, "_execute_transition", new_callable=AsyncMock) as execute:
            asyncio.run(state._execute_transition(7))
            asyncio.run(state._execute_transition(0))

        state.dave_session.execute_transition.assert_called_once_with(7)
        self.assertEqual(execute.await_count, 2)

    def test_audio_waits_until_dave_can_encrypt(self):
        voice = object.__new__(PulseVoiceClient)
        session = SimpleNamespace(can_encrypt=False)
        voice._connection = SimpleNamespace(can_encrypt=True, dave_session=session)
        with patch.object(discord.VoiceClient, "send_audio_packet") as send:
            voice.send_audio_packet(b"opus", encode=False)
            send.assert_not_called()
            session.can_encrypt = True
            voice.send_audio_packet(b"opus", encode=False)
            send.assert_called_once_with(b"opus", encode=False)
