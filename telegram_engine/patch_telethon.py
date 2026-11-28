"""
Telegram Engine Telethon MTProto Time-Sync & Clock Drift Resiliency Patch
========================================================================
Prevents:
  - "Server sent a very old message with ID ..., ignoring (see FAQ for details)"
  - "Security error while unpacking a received message: Too many messages had to be ignored consecutively"

Root cause:
  When the client's system clock drifts ahead or behind Telegram's servers by
  more than 300 seconds (5 minutes), Telethon's default logic discards server
  updates without recalculating MTProtoState.time_offset. When 16 consecutive
  messages are dropped, Telethon crashes the connection with SecurityError.

Fix:
  This patch automatically detects clock drift on valid, authenticated MTProto
  messages from Telegram DC and auto-synchronizes MTProtoState.time_offset.
"""

import struct
import time
import logging
from hashlib import sha256

logger = logging.getLogger("telegram_engine.time_sync")

_PATCH_APPLIED = False


def apply_telethon_time_sync_patch():
    global _PATCH_APPLIED
    if _PATCH_APPLIED:
        return

    try:
        import telethon.network.mtprotostate as m
        from telethon.crypto import AES
        from telethon.extensions import BinaryReader
        from telethon.errors import InvalidBufferError, SecurityError
        from telethon.tl.core import TLMessage
        from telethon.tl.types import BadServerSalt, BadMsgNotification

        MSG_TOO_OLD_DELTA = getattr(m, "MSG_TOO_OLD_DELTA", 300)
        MSG_TOO_NEW_DELTA = getattr(m, "MSG_TOO_NEW_DELTA", 30)

        def patched_decrypt_message_data(self, body):
            now = time.time()

            if len(body) < 8:
                raise InvalidBufferError(body)

            key_id = struct.unpack('<Q', body[:8])[0]
            if key_id != self.auth_key.key_id:
                raise SecurityError('Server replied with an invalid auth key')

            msg_key = body[8:24]
            aes_key, aes_iv = self._calc_key(self.auth_key.key, msg_key, False)
            body = AES.decrypt_ige(body[24:], aes_key, aes_iv)

            our_key = sha256(self.auth_key.key[96:96 + 32] + body)
            if msg_key != our_key.digest()[8:24]:
                raise SecurityError("Received msg_key doesn't match with expected one")

            reader = BinaryReader(body)
            reader.read_long()  # remote_salt
            if reader.read_long() != self.id:
                raise SecurityError('Server replied with a wrong session ID (see FAQ for details)')

            remote_msg_id = reader.read_long()

            if remote_msg_id % 2 != 1:
                raise SecurityError('Server sent an even msg_id')

            if remote_msg_id <= self._highest_remote_id and remote_msg_id in self._recent_remote_ids:
                self._log.warning('Server resent the older message %d, ignoring', remote_msg_id)
                self._count_ignored()
                return None

            remote_sequence = reader.read_int()
            reader.read_int()

            obj = reader.tgread_object()

            if obj.CONSTRUCTOR_ID in (BadServerSalt.CONSTRUCTOR_ID, BadMsgNotification.CONSTRUCTOR_ID):
                if not self._highest_remote_id and not self.time_offset:
                    self.update_time_offset(remote_msg_id)
            else:
                remote_msg_time = remote_msg_id >> 32
                time_delta = (now + self.time_offset) - remote_msg_time

                # Auto-resync when clock skew exceeds acceptable delta
                if time_delta > MSG_TOO_OLD_DELTA or -time_delta > MSG_TOO_NEW_DELTA:
                    old_offset = self.time_offset
                    self.update_time_offset(remote_msg_id)
                    logger.info(
                        "Auto-resynced Telethon MTProto time offset: %ds -> %ds (server drift was %ds)",
                        old_offset, self.time_offset, int(time_delta)
                    )
                    time_delta = (now + self.time_offset) - remote_msg_time

                if time_delta > MSG_TOO_OLD_DELTA:
                    self._log.warning('Server sent a very old message with ID %d, ignoring (see FAQ for details)', remote_msg_id)
                    self._count_ignored()
                    return None

                if -time_delta > MSG_TOO_NEW_DELTA:
                    self._log.warning('Server sent a very new message with ID %d, ignoring (see FAQ for details)', remote_msg_id)
                    self._count_ignored()
                    return None

            self._recent_remote_ids.append(remote_msg_id)
            self._highest_remote_id = remote_msg_id
            self._ignore_count = 0

            return TLMessage(remote_msg_id, remote_sequence, obj)

        m.MTProtoState.decrypt_message_data = patched_decrypt_message_data
        _PATCH_APPLIED = True
        logger.info("Telethon MTProto clock-drift resiliency patch active.")

    except Exception as exc:
        logger.warning("Could not apply Telethon time-sync patch: %s", exc)


# Auto-apply on import
apply_telethon_time_sync_patch()
