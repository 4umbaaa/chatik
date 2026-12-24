"""Читання чатів Twitch, YouTube і Kick без входу в акаунт."""
import json, random, re, threading, time, uuid
import requests, websocket
from curl_cffi import requests as browser

PALETTE = ["#FF0000", "#0000FF", "#00FF00", "#B22222", "#FF7F50", "#9ACD32",
           "#FF4500", "#2E8B57", "#DAA520", "#D2691E", "#5F9EA0", "#1E90FF",
           "#FF69B4", "#8A2BE2", "#00FF7F"]
images = {}

def image(url):
    if url not in images:
        try:
            r = requests.get(url, timeout=5)
            r.raise_for_status()
            images[url] = r.content
        except requests.RequestException:
            return None
    return (url, images[url])

def emote(url, word):
    """Картинка смайла, а якщо не завантажилась, то його назва."""
    return image(url) or word

def seventv(platform, user_id):
    found = {}
    for path in ("emote-sets/global", f"users/{platform}/{user_id}"):
        try:
            data = requests.get(f"https://7tv.io/v3/{path}", timeout=8).json()
            for e in data.get("emote_set", data).get("emotes") or []:
                found[e["name"]] = f"https://cdn.7tv.app/emote/{e['id']}/2x.webp"
        except Exception:
            pass  # у каналу може не бути 7TV
    return found

def add_7tv(parts, emotes):
    result = []
    for part in parts:
        if isinstance(part, str):
            result += [emote(emotes[w], w) if w in emotes else w for w in re.split(r"(\s+)", part)]
        else:
            result.append(part)
    return result

def twitch_parts(text, tag):
    """Замінює смайли Twitch за позиціями з тегу emotes."""
    spots = []
    for group in filter(None, tag.split("/")):
        emote_id, ranges = group.split(":")
        spots += [(*map(int, r.split("-")), emote_id) for r in ranges.split(",")]
    parts, last = [], 0
    for a, b, emote_id in sorted(spots):
        url = f"https://static-cdn.jtvnw.net/emoticons/v2/{emote_id}/default/dark/2.0"
        parts += [text[last:a], emote(url, text[a:b + 1])]
        last = b + 1
    return parts + [text[last:]]

def twitch(name, emit, status, stop):
    stv = None
    badges = {}
    for path in ("global", f"channel?login={name}"):
        try:
            data = requests.get(f"https://api.ivr.fi/v2/twitch/badges/{path}", timeout=8).json()
            for group in data:
                for v in group["versions"]:
                    badges[f"{group['set_id']}/{v['id']}"] = v["image_url_1x"]
        except Exception:
            status("badges")
    ws = websocket.create_connection("wss://irc-ws.chat.twitch.tv:443", timeout=600)
    for line in ("CAP REQ :twitch.tv/tags", f"NICK justinfan{random.randint(1000, 99999)}", f"JOIN #{name}"):
        ws.send(line)
    status("connected")
    while not stop.is_set():
        data = ws.recv()
        if not data:
            raise ConnectionError("closed")
        for line in data.split("\r\n"):
            if line.startswith("PING"):
                ws.send("PONG :tmi.twitch.tv")
            m = re.match(r"@(\S+) :(\w+)!\S+ PRIVMSG #\S+ :(.*)", line)
            if not m:
                continue
            tags = dict(t.split("=", 1) for t in m[1].split(";"))
            icons = [image(badges[b]) for b in tags.get("badges", "").split(",") if b in badges]
            if stv is None:
                stv = seventv("twitch", tags.get("room-id"))
            text = m[3].replace("\x01ACTION ", "").strip("\x01")
            emit(tags.get("display-name") or m[2],
                 tags.get("color") or PALETTE[sum(map(ord, m[2])) % len(PALETTE)],
                 add_7tv(twitch_parts(text, tags.get("emotes", "")), stv), icons)

def youtube(name, emit, status, stop):
    web = requests.Session()
    web.headers.update({"User-Agent": "Mozilla/5.0", "Accept-Language": "en"})
    web.cookies.set("SOCS", "CAI", domain=".youtube.com")  # згода на cookies у ЄС
    page = web.get(f"https://www.youtube.com/@{name}/live", timeout=10).text
    video = re.search(r'rel="canonical" href="https://www\.youtube\.com/watch\?v=([\w-]{11})', page)
    if not video:
        raise RuntimeError("offline")
    channel = re.search(r'"channelId":"(UC[\w-]{22})"', page)
    stv = seventv("youtube", channel[1]) if channel else {}
    page = web.get(f"https://www.youtube.com/live_chat?is_popout=1&v={video[1]}", timeout=10).text
    find = lambda key: re.search(rf'"{key}":"([^"]+)"', page)[1]
    key, version, token = find("INNERTUBE_API_KEY"), find("INNERTUBE_CLIENT_VERSION"), find("continuation")
    status("connected")
    first = True
    while not stop.is_set():
        body = {"context": {"client": {"clientName": "WEB", "clientVersion": version}}, "continuation": token}
        data = web.post(f"https://www.youtube.com/youtubei/v1/live_chat/get_live_chat?key={key}", json=body, timeout=10).json()
        chat = data["continuationContents"]["liveChatContinuation"]
        for action in ([] if first else chat.get("actions", [])):
            msg = action.get("addChatItemAction", {}).get("item", {}).get("liveChatTextMessageRenderer")
            if not msg:
                continue
            parts = []
            for r in msg["message"]["runs"]:
                e = r.get("emoji")
                if not e:
                    parts.append(r.get("text", ""))
                elif e.get("isCustomEmoji"):
                    parts.append(emote(e["image"]["thumbnails"][-1]["url"], e.get("shortcuts", [""])[0]))
                else:
                    parts.append(e.get("emojiId", ""))
            icons, color = [], "#AAAAAA"
            for badge in msg.get("authorBadges", []):
                b = badge["liveChatAuthorBadgeRenderer"]
                if "customThumbnail" in b:
                    icons.append(image(b["customThumbnail"]["thumbnails"][0]["url"]))
                    color = "#2BA640"
                else:
                    kind = b.get("icon", {}).get("iconType")
                    icons.append({"OWNER": "👑", "MODERATOR": "🔧", "VERIFIED": "✔"}.get(kind))
                    color = {"OWNER": "#FFD600", "MODERATOR": "#5E84F1"}.get(kind, color)
            emit(msg["authorName"]["simpleText"], color, add_7tv(parts, stv), icons)
        first = False
        cont = next(iter(chat["continuations"][0].values()))
        token = cont["continuation"]
        stop.wait(min(cont.get("timeoutMs", 2000) / 1000, 5))

def find_message(node):
    """Шукає повідомлення у відповіді Kick незалежно від обгортки."""
    if isinstance(node, str) and node.startswith("{"):
        node = json.loads(node)
    if isinstance(node, dict):
        if "content" in node and "sender" in node:
            return node
        return next(filter(None, map(find_message, node.values())), None)

def kick(name, emit, status, stop):
    web = browser.Session(impersonate="chrome")
    info = web.get(f"https://kick.com/api/v2/channels/{name.replace('_', '-')}", timeout=10).json()
    stv = seventv("kick", info.get("user_id"))
    head = {"Origin": "https://kick.com", "Referer": "https://kick.com/"}
    api, client = "https://web.kick.com/api/v1/realtime", str(uuid.uuid4())
    offer = web.post(f"{api}/channels/{info['id']}/chat/connection", headers=head, timeout=10, json={
        "client": {"id": client, "type": "web"},
        "capabilities": {"accepted_providers": [{"provider": "centrifugo"}]}}).json()
    url = offer["data"]["connections"][0]["credentials"]["url"]
    token = web.post(f"{api}/auth/connection", headers=head, json={"client_id": client}, timeout=10).json()["data"]["token"]
    ws = websocket.create_connection(url, origin="https://kick.com", timeout=60)
    ws.send(json.dumps({"id": 1, "connect": {"token": token, "name": "js"}}))
    ws.send(json.dumps({"id": 2, "subscribe": {"channel": f"chatrooms.{info['chatroom']['id']}.v2"}}))
    status("connected")
    subs = sorted(info.get("subscriber_badges", []), key=lambda b: b["months"])
    while not stop.is_set():
        data = ws.recv()
        if not data:
            raise ConnectionError("closed")
        for line in data.splitlines():
            packet = json.loads(line)
            if not packet:
                ws.send("{}")  # відповідь на ping
                continue
            if "error" in packet:
                raise ConnectionError(packet["error"].get("message"))
            msg = find_message(packet.get("push"))
            if not msg:
                continue
            identity = msg["sender"].get("identity", {})
            icons = []
            for b in identity.get("badges", []):
                fit = [s for s in subs if s["months"] <= b.get("count", 0)]
                if b["type"] == "subscriber" and fit:
                    icons.append(image(fit[-1]["badge_image"]["src"]))
                else:
                    icons.append({"broadcaster": "👑", "moderator": "🔧", "vip": "💎", "verified": "✔",
                                  "og": "🏆", "founder": "⭐", "sub_gifter": "🎁"}.get(b["type"], "⭐"))
            split = re.split(r"\[emote:(\d+):([^\]]*)\]", msg["content"])
            parts = [split[0]]
            for emote_id, word, tail in zip(split[1::3], split[2::3], split[3::3]):
                parts += [emote(f"https://files.kick.com/emotes/{emote_id}/fullsize", word), tail]
            emit(msg["sender"]["username"], identity.get("color") or "#53FC18", add_7tv(parts, stv), icons)

def start(source, name, emit, status):
    """Запускає чат у фоні. Повертає Event для зупинки."""
    stop = threading.Event()
    def run():
        while not stop.is_set():
            try:
                source(name, lambda *a: stop.is_set() or emit(*a), status, stop)
            except Exception as e:
                status(f"error|{e}")
                stop.wait(10)
    threading.Thread(target=run, daemon=True).start()
    return stop
