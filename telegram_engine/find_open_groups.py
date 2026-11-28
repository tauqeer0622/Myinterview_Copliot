import asyncio
from telethon import TelegramClient
from telethon.tl.functions.contacts import SearchRequest
from telegram_engine.config import TELEGRAM_API_ID, TELEGRAM_API_HASH, SESSION_FILE

async def search_tg():
    client = TelegramClient(SESSION_FILE, int(TELEGRAM_API_ID), str(TELEGRAM_API_HASH))
    await client.connect()
    
    queries = [
        'leetcode discussion',
        'coding interview',
        'placement preparation',
        'python developers',
        'off campus jobs',
        'data structures algorithms',
        'web development discussion'
    ]
    
    discovered = []
    for q in queries:
        print(f"\nSearching for: '{q}'...")
        res = await client(SearchRequest(q=q, limit=10))
        for chat in res.chats:
            is_megagroup = getattr(chat, 'megagroup', False)
            p_count = getattr(chat, 'participants_count', 0)
            username = getattr(chat, 'username', None)
            if username and (is_megagroup or p_count > 1000):
                info = (chat.title, p_count, username, is_megagroup)
                if info not in discovered:
                    discovered.append(info)
                    print(f"  Found: {chat.title} | Members: {p_count} | @{username} | Group: {is_megagroup}")

    print(f"\nTotal discovered public tech communities: {len(discovered)}")
    await client.disconnect()

asyncio.run(search_tg())

