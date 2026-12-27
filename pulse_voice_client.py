"""Use davey's explicit key transitions with discord.py 2.7's voice gateway."""
import logging
import struct

import discord
from discord.gateway import DiscordVoiceWebSocket
from discord.utils import MISSING
from discord.voice_state import ConnectionFlowState, VoiceConnectionState

log = logging.getLogger("discord.voice_state.pulse")


class PulseVoiceWebSocket(DiscordVoiceWebSocket):
    async def received_message(self, message):
        state = self._connection
        if message["op"] == self.DAVE_PREPARE_TRANSITION and state.dave_session is not None:
            data = message["d"]
            state.dave_session.prepare_transition(data["transition_id"], data["protocol_version"])
        await super().received_message(message)

    async def received_binary_message(self, message):
        opcode = message[2]
        if opcode not in (self.MLS_ANNOUNCE_COMMIT_TRANSITION, self.MLS_WELCOME):
            await super().received_binary_message(message)
            return

        self.seq_ack, _, transition_id = struct.unpack_from(">HBH", message)
        state = self._connection
        session = state.dave_session
        if session is None:
            return
        try:
            if opcode == self.MLS_WELCOME:
                session.process_welcome(message[5:])
            elif not session.process_commit(message[5:]):
                return
            session.prepare_transition(transition_id, state.dave_protocol_version)
        except Exception as exc:
            log.warning("DAVE transition %s could not be prepared (%s)", transition_id, type(exc).__name__)
            await state._recover_from_invalid_commit(transition_id)
            return

        if transition_id:
            state.dave_pending_transitions[transition_id] = state.dave_protocol_version
            await self.send_transition_ready(transition_id)
        elif session.can_encrypt:
            log.info("DAVE audio ready in voice channel %s", state.voice_client.channel.id)


class PulseVoiceConnectionState(VoiceConnectionState):
    async def _connect_websocket(self, resume: bool) -> DiscordVoiceWebSocket:
        seq_ack = self.ws.seq_ack if self.ws is not MISSING else -1
        ws = await PulseVoiceWebSocket.from_connection_state(self, resume=resume, hook=self.hook, seq_ack=seq_ack)
        self.state = ConnectionFlowState.websocket_connected
        return ws

    async def _execute_transition(self, transition_id: int) -> None:
        session = self.dave_session
        if transition_id and session is not None and transition_id in self.dave_pending_transitions:
            try:
                session.execute_transition(transition_id)
            except Exception as exc:
                self.dave_pending_transitions.pop(transition_id, None)
                log.warning("DAVE transition %s could not be applied (%s)", transition_id, type(exc).__name__)
                await self._recover_from_invalid_commit(transition_id)
                return
        await super()._execute_transition(transition_id)
        if session is not None and session.can_encrypt:
            log.info("DAVE audio ready in voice channel %s", self.voice_client.channel.id)


class PulseVoiceClient(discord.VoiceClient):
    """Compatibility client until discord.py handles davey 0.2 transitions upstream."""

    def create_connection_state(self) -> VoiceConnectionState:
        return PulseVoiceConnectionState(self)

    def send_audio_packet(self, data: bytes, *, encode: bool = True) -> None:
        session = self._connection.dave_session
        if self._connection.can_encrypt and session is not None and session.can_encrypt:
            super().send_audio_packet(data, encode=encode)
