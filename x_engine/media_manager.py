import os
import glob
from typing import Optional

try:
    from .config import config
except (ImportError, ValueError):
    from config import config


def get_media_image_to_post() -> Optional[str]:
    """
    Finds a valid interview cheat sheet or guide image if present in media directories.
    Returns None if no images are present or if attach_image is False.
    """
    if not config.attach_image:
        return None

    media_dirs = [
        os.path.abspath(config.media_image_path),
        os.path.join(os.path.dirname(os.path.abspath(__file__)), "media")
    ]

    all_cards = []
    for m_dir in media_dirs:
        if os.path.exists(m_dir):
            cards = glob.glob(os.path.join(m_dir, "*.jpg")) + glob.glob(os.path.join(m_dir, "*.png"))
            if cards:
                all_cards.extend(cards)

    if not all_cards:
        return None

    all_cards.sort(key=os.path.getmtime, reverse=True)
    return all_cards[0]

