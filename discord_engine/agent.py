import os
import asyncio
import logging
from collections import deque
from datetime import datetime, timezone
import discord

from .config import get_discord_config
from .database import (
    save_lead,
    record_channel_scan,
    log_activity,
    get_connection,
    get_guild_checkpoint,
    save_guild_checkpoint,
    get_indexed_user_ids_for_server,
)

logger = logging.getLogger("discord_engine.agent")

def _utc_now_iso():
    return datetime.now(timezone.utc).isoformat()

class DiscordAgentClient(discord.Client):
    """
    Exact production-grade client matching D:\discord_agent architecture:
    - Runs via discord.py-self (User Token connection)
    - Step 1: Real-time message listener with intent tagging (mock_interview, resume_review, oa_help, job_hunting)
    - Step 2: Adaptive Prefix Search Tree (zero-bubble query_members limit=100 discovery)
    - Step 3: Paced historical message ingestion
    - Step 4: Direct upsert into independent SQLite database (discord_data.db)
    """

    def __init__(self, config=None):
        super().__init__(
            guild_subscriptions=False,
            chunk_guilds_at_startup=False,
            max_messages=50
        )
        self.config = config or get_discord_config()
        self.is_syncing_members = False
        self._sync_task = None

    async def on_ready(self):
        log_activity("INFO", f"Discord Agent logged in as {self.user.name}#{self.user.discriminator} (ID: {self.user.id})")
        print(f"\n✅ Discord Agent active as: {self.user.name}#{self.user.discriminator}")
        print(f"📊 Connected to {len(self.guilds)} guilds across your account.\n")

        # Launch background sync across joined guilds
        if not self._sync_task or self._sync_task.done():
            self._sync_task = asyncio.create_task(self.sync_all_guilds())

    async def on_message(self, message: discord.Message):
        """Real-time message listener matching D:\discord_agent priority tagging."""
        if not message.guild or message.author.id == self.user.id:
            return

        content = (message.content or "").strip()
        if len(content) < 5:
            return

        channel_name = message.channel.name.lower()
        server_name = message.guild.name

        # Match against our monitored target channels or intent keywords
        intent = self._classify_intent(content)
        is_target_channel = any(
            tc["channel"].lower() in channel_name 
            for tc in self.config.target_channels
        )

        if intent != "general" or is_target_channel:
            # Extract links if any
            extracted_links = [
                word for word in content.split() 
                if word.startswith("http://") or word.startswith("https://")
            ]

            saved = save_lead(
                username=message.author.name,
                display_name=getattr(message.author, "display_name", message.author.name),
                server_name=server_name,
                channel_name=message.channel.name,
                content=content,
                intent_tag=intent,
                author_id=str(message.author.id),
                links=extracted_links
            )
            if saved:
                log_activity("INFO", f"[LIVE MATCH] Saved lead @{message.author.name} ({intent}) from {server_name}/#{message.channel.name}")

    def _classify_intent(self, text: str) -> str:
        lower = text.lower()
        for intent, keywords in self.config.intent_keywords.items():
            if any(k in lower for k in keywords):
                return intent
        return "general"

    async def sync_all_guilds(self):
        """Iterate over all joined guilds and run member + history synchronization with full checkpoint resumption."""
        self.is_syncing_members = True
        log_activity("INFO", f"Beginning member discovery & channel history scan across {len(self.guilds)} guilds...")

        # 1. Query existing indexed counts per server from SQLite
        already_indexed = {}
        try:
            conn = get_connection()
            cur = conn.cursor()
            rows = cur.execute("SELECT server_name, COUNT(*) FROM discord_leads GROUP BY server_name").fetchall()
            already_indexed = {r[0].lower().strip(): r[1] for r in rows if r[0]}
            conn.close()
        except Exception as db_err:
            logger.debug(f"Could not check existing guild counts: {db_err}")

        # 2. Check persistent checkpoints for each guild
        def guild_sort_key(g: discord.Guild):
            cp = get_guild_checkpoint(str(g.id))
            status = cp.get("status") if cp else "pending"
            count = already_indexed.get(g.name.lower().strip(), 0)
            
            # Priority:
            # 0: In-progress guilds (resume immediately where stopped!)
            # 1: Untouched / Pending guilds
            # 2: Completed guilds (skip)
            if status == "in_progress":
                return (0, count)
            elif status == "completed":
                return (2, count)
            else:
                return (1, count)

        sorted_guilds = sorted(self.guilds, key=guild_sort_key)

        for guild in sorted_guilds:
            cp = get_guild_checkpoint(str(guild.id))
            status = cp.get("status") if cp else "pending"
            existing_count = already_indexed.get(guild.name.lower().strip(), 0)

            # Checkpoint Skip: If already marked completed or has > 50,000 indexed leads and completed
            if status == "completed":
                log_activity("INFO", f"⏭️ [CHECKPOINT] Skipping '{guild.name}' (Prefix discovery already completed with {cp.get('discovered_count', existing_count):,} candidates).")
                continue

            try:
                await self.sync_single_guild(guild)
                await asyncio.sleep(3.0) # Rest between guilds
            except Exception as e:
                logger.error(f"Error syncing guild {guild.name}: {e}")
                log_activity("ERROR", f"Guild sync error on {guild.name}: {str(e)}")

        self.is_syncing_members = False
        log_activity("INFO", "Full guild member discovery & channel scan complete.")

    async def sync_single_guild(self, guild: discord.Guild):
        """
        Exact Adaptive Prefix Search Tree with Persistent Resumption:
        Resumes from exact search tree queue and visited prefixes if interrupted or restarted.
        """
        official_count = getattr(guild, "member_count", 0) or 0
        log_activity("INFO", f"Syncing '{guild.name}' ({official_count:,} official members)...")

        # ── Step 1: Paced Channel History Scraping ──
        for channel in guild.text_channels:
            ch_name_lower = channel.name.lower()
            # Match target interview/resume/job channels
            is_target = any(k in ch_name_lower for k in [
                "interview", "mock", "resume", "prep", "job", "career", "oa", "hiring", "seeking"
            ])
            if is_target:
                try:
                    msgs_count = 0
                    leads_count = 0
                    async for msg in channel.history(limit=self.config.max_messages_per_channel):
                        if not msg.content or len(msg.content.strip()) < 5:
                            continue
                        msgs_count += 1
                        intent = self._classify_intent(msg.content)
                        saved = save_lead(
                            username=msg.author.name,
                            display_name=getattr(msg.author, "display_name", msg.author.name),
                            server_name=guild.name,
                            channel_name=channel.name,
                            content=msg.content,
                            intent_tag=intent,
                            author_id=str(msg.author.id)
                        )
                        if saved:
                            leads_count += 1
                    record_channel_scan(guild.name, channel.name, msgs_count, leads_count)
                    await asyncio.sleep(1.0)
                except discord.Forbidden:
                    pass
                except Exception as ex:
                    logger.debug(f"History read note on #{channel.name}: {ex}")

        # ── Step 2: Adaptive Prefix Search Tree with Persistent Checkpoint ──
        START_CHARS  = list("abcdefghijklmnopqrstuvwxyz0123456789_.-!$[~*+")
        EXPAND_CHARS = list("abcdefghijklmnopqrstuvwxyz0123456789_")
        MAX_DEPTH = 3 if official_count > 50000 else 2

        # Check for existing checkpoint
        cp = get_guild_checkpoint(str(guild.id))
        if cp and cp.get("status") == "in_progress" and cp.get("queue"):
            queue = deque(cp["queue"])
            visited = set(cp.get("visited", []))
            total_discovered = cp.get("discovered_count", 0)
            log_activity("INFO", f"🔄 [RESUME] Resuming '{guild.name}' from checkpoint! {len(queue)} prefixes queued, {len(visited)} already visited.")
        else:
            queue = deque(START_CHARS)
            visited = set()
            total_discovered = 0
            save_guild_checkpoint(str(guild.id), guild.name, "in_progress", list(queue), list(visited), total_discovered)

        # Pre-seed seen user IDs from local database to minimize duplicates
        seen_ids = get_indexed_user_ids_for_server(guild.name)
        prefixes_since_save = 0

        try:
            while queue:
                prefix = queue.popleft()
                if prefix in visited:
                    continue
                visited.add(prefix)
                prefixes_since_save += 1

                try:
                    matched = await asyncio.wait_for(
                        guild.query_members(query=prefix, limit=100, presences=False, cache=False),
                        timeout=8.0
                    )
                    if matched:
                        for m in matched:
                            if m.id not in seen_ids and not m.bot:
                                seen_ids.add(m.id)
                                total_discovered += 1
                                roles_str = ", ".join([r.name for r in m.roles if r.name != "@everyone"][:3])
                                save_lead(
                                    username=m.name,
                                    display_name=getattr(m, "display_name", m.name),
                                    server_name=guild.name,
                                    channel_name="Member Directory",
                                    content=f"Member of {guild.name} (Role: {roles_str or 'Candidate'})",
                                    intent_tag="candidate_profile",
                                    author_id=str(m.id)
                                )

                        # Dynamic Tree Expansion: If 100 limit hit, branch deeper
                        if len(matched) >= 100 and len(prefix) < MAX_DEPTH:
                            for c in EXPAND_CHARS:
                                sub = prefix + c
                                if sub not in visited:
                                    queue.append(sub)

                    await asyncio.sleep(0.12) # Rate limiter pacing
                except Exception as q_exc:
                    logger.debug(f"query_members issue with prefix '{prefix}': {q_exc}")
                    await asyncio.sleep(1.0)

                # Commit checkpoint every 10 prefixes
                if prefixes_since_save >= 10:
                    save_guild_checkpoint(str(guild.id), guild.name, "in_progress", list(queue), list(visited), total_discovered)
                    prefixes_since_save = 0

        finally:
            # Checkpoint save on completion or interruption/server restart
            if len(queue) == 0:
                save_guild_checkpoint(str(guild.id), guild.name, "completed", [], list(visited), total_discovered)
                log_activity("INFO", f"✅ [COMPLETED] Adaptive search finished for '{guild.name}': {total_discovered:,} candidate profiles saved.")
            else:
                save_guild_checkpoint(str(guild.id), guild.name, "in_progress", list(queue), list(visited), total_discovered)
                log_activity("INFO", f"💾 [CHECKPOINT SAVED] Interrupted! Saved state for '{guild.name}' ({len(queue)} prefixes queued, {len(visited)} visited).")


async def main():
    config = get_discord_config()
    token = config.discord_token
    if not token:
        print("[ERROR] DISCORD_TOKEN is missing in .env! Please add your Discord token.")
        return
    client = DiscordAgentClient(config)
    print("=" * 70)
    print("  🚀 Starting Autonomous Discord Candidate & Member Harvester")
    print("  Adaptive Prefix Search Tree + Channel Intent Listener")
    print("=" * 70)
    await client.start(token)


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("\n[INFO] Discord Harvester stopped by user.")

