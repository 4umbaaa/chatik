"""Власні прості значки та іконки платформ з їхніх сайтів."""
import threading
from curl_cffi import requests as browser
from PySide6.QtGui import QIcon, QPixmap

SHAPES = {
    "close": '<path d="M8 8l8 8M16 8l-8 8"/>',
    "gear": '<path d="M10 3h4l.5 2.500 2 1.2 2.500-.9 2 3.4-2 1.7v2.2l2 1.7-2 3.4-2.500-.9-2 1.2L14 21h-4l-.5-2.500-2-1.2-2.500.9-2-3.4 2-1.7v-2.200l-2-1.7 2-3.4 2.500.9 2-1.200z"/>',
    "globe": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c-7 6-7 12 0 18M12 3c7 6 7 12 0 18"/>',
    "size": '<path d="M3 19L9 5l6 14M5 14h8M16 19l3-8 3 8M17 16h4"/>',
    "keys": '<rect x="2" y="6" width="20" height="12" rx="3"/><path d="M6 10h.1M10 10h.1M14 10h.1M18 10h.1M7 14h10"/>',
    "link": '<path d="M10 14l4-4M8 11l-3 3a4 4 0 0 0 5 5l3-3M16 13l3-3a4 4 0 0 0-5-5l-3 3"/>',
    "chat": '<path d="M4 4h16v12H10l-5 4v-4H4z"/>',
}
SITES = {"twitch": "https://www.twitch.tv/favicon.ico", "youtube": "https://www.youtube.com/favicon.ico",
         "kick": "https://kick.com/favicon.ico"}

def pixmap(name, color="#F2F2F7", size=16):
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{size * 2}" height="{size * 2}" viewBox="0 0 24 24" '
           f'fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{SHAPES[name]}</svg>')
    result = QPixmap()
    result.loadFromData(svg.encode(), "SVG")
    result.setDevicePixelRatio(2)
    return result

def icon(name, color="#F2F2F7"):
    return QIcon(pixmap(name, color))

def load_sites(done):
    """Завантажує іконки платформ у фоні; done(назва, байти)."""
    def run():
        for name, url in SITES.items():
            try:
                reply = browser.get(url, impersonate="chrome", timeout=8)
                if reply.ok:
                    done(name, reply.content)
            except Exception:
                pass  # без інтернету лишається значок чату
    threading.Thread(target=run, daemon=True).start()
