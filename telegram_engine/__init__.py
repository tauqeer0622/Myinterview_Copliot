"""Telegram Harvester Engine for d:\Copilot"""

# Ensure Telethon MTProto time-sync and clock drift resiliency is applied
from telegram_engine import patch_telethon

def __getattr__(name):
    if name == "telegram_engine_instance":
        from telegram_engine.engine import telegram_engine_instance
        return telegram_engine_instance
    if name == "telegram_outreach_instance":
        from telegram_engine.outreach import telegram_outreach_instance
        return telegram_outreach_instance
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
