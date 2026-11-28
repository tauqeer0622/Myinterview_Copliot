import os
import asyncio
import logging
from typing import Dict, Any, List, Optional
from collections import deque

from .config import get_discord_config
from .database import save_lead, log_activity, get_connection

logger = logging.getLogger("discord_engine.member_scanner")

class DiscordMemberScanner:
    """
    Adaptive Prefix Search Tree Member Scanner.
    Executes high-speed guild member discovery using Discord Gateway/API
    when DISCORD_TOKEN is present in .env.
    """
    def __init__(self):
        self.config = get_discord_config()
        self.token = self.config.discord_token
        self.client = None
        self.is_running = False

    async def scan_guild_members(self, guild_id: int, max_depth: int = 2) -> Dict[str, Any]:
        """Runs the adaptive character prefix tree to harvest member rosters into discord_users."""
        if not self.token:
            return {"success": False, "error": "DISCORD_TOKEN not provided in .env"}

        try:
            import discord
        except ImportError:
            return {"success": False, "error": "discord.py package not installed. Run 'pip install discord.py'"}

        START_CHARS = list("abcdefghijklmnopqrstuvwxyz0123456789_.-!$[~*+")
        EXPAND_CHARS = list("abcdefghijklmnopqrstuvwxyz0123456789_")

        intents = discord.Intents.default()
        intents.members = True

        client = discord.Client(intents=intents)
        found_members = {}

        @client.event
        async def on_ready():
            guild = client.get_guild(guild_id)
            if not guild:
                try:
                    guild = await client.fetch_guild(guild_id)
                except Exception:
                    guild = None

            if not guild:
                log_activity("WARNING", f"Could not access guild {guild_id}")
                await client.close()
                return

            log_activity("INFO", f"Starting Adaptive Prefix Scan on '{guild.name}' ({getattr(guild, 'member_count', 0):,} members)")
            queue = deque(START_CHARS)
            visited = set()
            total_discovered = 0

            while queue:
                prefix = queue.popleft()
                if prefix in visited:
                    continue
                visited.add(prefix)

                try:
                    # Query members matching prefix
                    matched = await guild.query_members(query=prefix, limit=100, presences=False)
                    for m in matched:
                        if m.id not in found_members and not m.bot:
                            found_members[m.id] = m
                            total_discovered += 1
                            # Save to SQLite
                            save_lead(
                                username=m.name,
                                display_name=m.display_name or m.name,
                                server_name=guild.name,
                                channel_name="Member Directory",
                                content=f"Member of {guild.name} (Role: {', '.join([r.name for r in m.roles if r.name != '@everyone'][:3])})",
                                intent_tag="candidate_profile",
                                author_id=str(m.id)
                            )

                    # Dynamic expansion: If 100 hit and under max_depth, branch deeper
                    if len(matched) >= 100 and len(prefix) < max_depth:
                        for c in EXPAND_CHARS:
                            sub = prefix + c
                            if sub not in visited:
                                queue.append(sub)

                    await asyncio.sleep(0.15) # Gentle pacing to prevent gateway backoff
                except Exception as ex:
                    logger.debug(f"Prefix '{prefix}' query note: {ex}")

            log_activity("INFO", f"Prefix scan complete for '{guild.name}': {total_discovered:,} candidate profiles saved.")
            await client.close()

        try:
            await client.start(self.token)
            return {"success": True, "discovered": len(found_members)}
        except Exception as e:
            return {"success": False, "error": str(e)}

