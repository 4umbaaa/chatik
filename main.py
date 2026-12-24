import ctypes, html, sys
from ctypes import wintypes
from PySide6.QtCore import Qt, QKeyCombination, QAbstractNativeEventFilter, QSettings, QUrl, Signal
from PySide6.QtGui import QImage, QKeySequence, QTextCursor, QTextDocument
from PySide6.QtWidgets import *
from PySide6.QtCore import QBuffer, QByteArray, QTimer
from PySide6.QtGui import QImageReader, QMovie
from lang import TEXTS
import os
import icons, sources, theme
from PySide6.QtGui import QFontDatabase, QPixmap

EDGE = 8  # ширина зони, за яку тягнуть край вікна

class HotkeyButton(QPushButton):
    """Натисніть кнопку, а потім бажану комбінацію. Esc скасовує."""
    changed = Signal(int, int, str)
    recording = False

    def start(self):
        ctypes.windll.user32.UnregisterHotKey(None, 1)
        self.old, self.recording = self.text(), True
        self.setText(self.prompt)
        self.grabKeyboard()

    def stop(self):
        self.recording = False
        self.releaseKeyboard()

    def keyPressEvent(self, event):
        key = event.key()
        if not self.recording:
            return super().keyPressEvent(event)
        if key in (Qt.Key_Control, Qt.Key_Shift, Qt.Key_Alt, Qt.Key_Meta, Qt.Key_AltGr):
            return
        pressed = event.modifiers()
        mods = sum(bit for flag, bit in ((Qt.AltModifier, 1), (Qt.ControlModifier, 2),
                   (Qt.ShiftModifier, 4), (Qt.MetaModifier, 8)) if pressed & flag)
        if key == Qt.Key_Escape:
            self.stop()
            self.changed.emit(-1, -1, self.old)
        elif mods or Qt.Key_F1 <= key <= Qt.Key_F24:  # звичайна літера без Ctrl/Alt заважала б друкувати
            self.stop()
            label = QKeySequence(QKeyCombination(pressed, Qt.Key(key))).toString()
            self.changed.emit(mods, event.nativeVirtualKey(), label)

class Chatik(QWidget):
    message = Signal(str, str, str, list, list)
    status = Signal(str, str)
    site_icon = Signal(str, bytes)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("chatik v0.5")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.cfg = QSettings("chatik", "chatik")
        self.locked, self.stops = False, []

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.root = QFrame(objectName="root")
        outer.addWidget(self.root)
        box = QVBoxLayout(self.root)

        self.lang = self.cfg.value("lang", "en")
        self.movies, self.dirty = {}, False
        self.panel = QWidget()
        form = QVBoxLayout(self.panel)
        form.setContentsMargins(4, 4, 4, 0)
        head = QHBoxLayout()

        def button(text, action, row, name=""):
            b = QPushButton(text, objectName=name)
            b.clicked.connect(action)
            row.addWidget(b)
            return b

        def picture(name):
            mark = QLabel()
            mark.setPixmap(icons.pixmap(name))
            return mark

        head.addWidget(picture("chat"))
        head.addWidget(QLabel("<b>chatik</b> v0.5"), 1)
        self.lang_button = button("", self.switch_lang, head)
        self.lang_button.setIcon(icons.icon("globe"))
        self.settings_button = button("", self.toggle_settings, head, "round")
        self.settings_button.setIcon(icons.icon("gear"))
        button("", self.close, head, "round").setIcon(icons.icon("close"))
        form.addLayout(head)

        self.settings = QFrame(objectName="card")
        fields = QFormLayout(self.settings)
        fields.setContentsMargins(10, 10, 10, 10)
        fields.setSpacing(6)
        fields.setFormAlignment(Qt.AlignHCenter)
        self.marks = {}

        def titled(mark, text):
            holder = QWidget()
            row = QHBoxLayout(holder)
            row.setContentsMargins(0, 0, 0, 0)
            row.addWidget(mark)
            row.addWidget(text, 1)
            return holder
        self.names = {}
        for platform in ("twitch", "youtube", "kick"):
            self.names[platform] = QLineEdit(self.cfg.value(platform, ""))
            self.names[platform].setFixedWidth(150)
            self.marks[platform] = picture("chat")
            title = QLabel(platform.title().replace("tube", "Tube"))
            fields.addRow(titled(self.marks[platform], title), self.names[platform])
        self.size_box = QSpinBox(minimum=8, maximum=48)
        self.size_box.setButtonSymbols(QSpinBox.NoButtons)
        self.size_box.setAlignment(Qt.AlignCenter)
        self.size_box.setValue(int(self.cfg.value("size", 14)))
        self.size_box.valueChanged.connect(self.set_size)
        sizes = QHBoxLayout()
        button("−", self.size_box.stepDown, sizes)
        self.size_box.setFixedWidth(40)
        sizes.addWidget(self.size_box)
        button("+", self.size_box.stepUp, sizes)
        sizes.addStretch()
        self.size_label, self.key_label = QLabel(), QLabel()
        fields.addRow(titled(picture("size"), self.size_label), sizes)
        self.key = (int(self.cfg.value("mods", 0)), int(self.cfg.value("vk", 0x77)), self.cfg.value("label", "F8"))
        self.key_button = HotkeyButton(self.key[2])
        self.key_button.clicked.connect(self.key_button.start)
        self.key_button.changed.connect(self.set_hotkey)
        self.key_button.setFixedWidth(150)
        fields.addRow(titled(picture("keys"), self.key_label), self.key_button)
        self.connect_button = QPushButton(objectName="primary")
        self.connect_button.setIcon(icons.icon("link", theme.ON_ACCENT))
        self.connect_button.clicked.connect(self.connect_chats)
        fields.addRow(self.connect_button)
        form.addWidget(self.settings)
        self.info = QLabel(objectName="muted", wordWrap=True)
        form.addWidget(self.info)
        box.addWidget(self.panel)

        self.chat = QTextBrowser()
        self.chat.document().setMaximumBlockCount(200)
        self.chat.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        box.addWidget(self.chat, 1)
        keep = self.panel.sizePolicy()
        keep.setRetainSizeWhenHidden(True)  # щоб текст не стрибав у прозорому режимі
        self.panel.setSizePolicy(keep)
        box.setContentsMargins(EDGE, EDGE, EDGE, EDGE)
        for widget in (self, self.root):
            widget.setMouseTracking(True)

        self.states = {}
        self.message.connect(self.add_message)
        self.status.connect(self.show_status)
        self.site_icon.connect(self.set_site_icon)
        icons.load_sites(self.site_icon.emit)
        self.resize(380, 560)
        self.set_size(self.size_box.value())
        self.set_hotkey(*self.key)
        self.retranslate()
        self.add_message("", "chatik", "#FFFFFF", [self.t("hello")], [])
        timer = QTimer(self)
        timer.timeout.connect(self.repaint_emotes)
        timer.start(40)

    def t(self, key):
        return TEXTS[self.lang][key]

    def switch_lang(self):
        self.lang = "ru" if self.lang == "en" else "en"
        self.cfg.setValue("lang", self.lang)
        self.retranslate()

    def retranslate(self):
        self.lang_button.setText(self.lang.upper())
        self.settings_button.setToolTip(self.t("settings"))
        self.size_label.setText(self.t("size"))
        self.key_label.setText(self.t("overlay"))
        self.connect_button.setText(self.t("connect"))
        self.key_button.prompt = self.t("press")
        for field in self.names.values():
            field.setPlaceholderText(self.t("nick"))
        self.show_info()

    def show_info(self):
        lines = []
        for platform, state in self.states.items():
            key, _, detail = state.partition("|")
            detail = TEXTS[self.lang].get(detail, detail)
            lines.append(f"{platform}: {self.t(key).format(detail)}")
        self.info.setText("\n".join(lines) or self.t("ready" if self.key_ok else "busy").format(self.key[2]))

    def set_site_icon(self, platform, data):
        image = QPixmap()
        if image.loadFromData(data):
            image = image.scaled(32, 32, Qt.KeepAspectRatio, Qt.SmoothTransformation)
            image.setDevicePixelRatio(2)
            self.marks[platform].setPixmap(image)

    def repaint_emotes(self):
        if self.dirty:
            self.dirty = False
            self.chat.viewport().update()

    def animate(self, url, data):
        """Запускає анімацію GIF/WebP: кожен кадр замінює картинку в чаті."""
        if url in self.movies:
            return
        buffer = QBuffer(self)
        buffer.setData(QByteArray(data))
        buffer.open(QBuffer.ReadOnly)
        reader = QImageReader(buffer)
        if not reader.supportsAnimation() or reader.imageCount() == 1:
            return
        buffer.seek(0)
        movie = QMovie(buffer, QByteArray(), self)

        def frame():
            self.chat.document().addResource(QTextDocument.ImageResource, QUrl(url), movie.currentImage())
            self.dirty = True

        movie.frameChanged.connect(frame)
        self.movies[url] = movie
        movie.start()

    def toggle_settings(self):
        self.settings.setVisible(not self.settings.isVisible())

    def set_size(self, size):
        self.chat.setStyleSheet(f"font-size: {size}px;")
        self.cfg.setValue("size", size)

    def set_hotkey(self, mods, vk, label):
        if vk != -1:
            self.key = (mods, vk, label)
        mods, vk, label = self.key
        user32 = ctypes.windll.user32
        user32.UnregisterHotKey(None, 1)
        self.key_ok = user32.RegisterHotKey(None, 1, mods | 0x4000, vk)
        for name, value in zip(("mods", "vk", "label"), self.key):
            self.cfg.setValue(name, value)
        self.key_button.setText(label)
        if hasattr(self, "states"):
            self.show_info()

    def connect_chats(self):
        for stop in self.stops:
            stop.set()
        self.stops, self.states = [], {}
        for movie in self.movies.values():
            movie.stop()
        self.movies = {}
        self.chat.clear()
        for platform, field in self.names.items():
            name = field.text().strip().lstrip("@").lower()
            self.cfg.setValue(platform, name)
            if name:
                self.stops.append(sources.start(
                    getattr(sources, platform), name,
                    lambda *a, p=platform: self.message.emit(p, *a),
                    lambda s, p=platform: self.status.emit(p, s)))
        self.settings.hide()

    def show_status(self, platform, text):
        self.states[platform] = text
        self.show_info()

    def add_message(self, platform, nick, color, parts, icons):
        doc, marks = self.chat.document(), ""
        size = self.size_box.value()

        def picture(item, height):
            url, data = item
            doc.addResource(QTextDocument.ImageResource, QUrl(url), QImage.fromData(data))
            self.animate(url, data)
            return f'<img src="{html.escape(url)}" height="{height}" style="vertical-align: middle">'

        text = "".join(html.escape(p) if isinstance(p, str) else picture(p, int(size * 1.8)) for p in parts)
        for icon in filter(None, icons):
            if isinstance(icon, str):
                marks += icon + " "
                continue
            marks += picture(icon, size) + " "
        cursor = QTextCursor(doc)
        cursor.movePosition(QTextCursor.End)
        if not doc.isEmpty():
            cursor.insertBlock()
        cursor.insertHtml(f'{marks}<b style="color:{html.escape(color)}">{html.escape(nick)}</b>'
                          f'<span style="color:{theme.TEXT}">: {text}</span>')
        bar = self.chat.verticalScrollBar()
        bar.setValue(bar.maximum())

    def toggle_lock(self):
        self.locked = not self.locked
        self.panel.setVisible(not self.locked)
        self.root.setProperty("locked", self.locked)
        self.root.style().polish(self.root)
        self.setWindowFlag(Qt.WindowTransparentForInput, self.locked)
        self.show()

    def edges(self, pos):
        found = Qt.Edges()
        if pos.x() <= EDGE: found |= Qt.LeftEdge
        if pos.x() >= self.width() - EDGE: found |= Qt.RightEdge
        if pos.y() <= EDGE: found |= Qt.TopEdge
        if pos.y() >= self.height() - EDGE: found |= Qt.BottomEdge
        return found

    def mouseMoveEvent(self, event):
        e = self.edges(event.position())
        x = bool(e & (Qt.LeftEdge | Qt.RightEdge))
        y = bool(e & (Qt.TopEdge | Qt.BottomEdge))
        if x and y:
            same = bool(e & Qt.LeftEdge) == bool(e & Qt.TopEdge)
            self.setCursor(Qt.SizeFDiagCursor if same else Qt.SizeBDiagCursor)
        elif x or y:
            self.setCursor(Qt.SizeHorCursor if x else Qt.SizeVerCursor)
        else:
            self.unsetCursor()

    def mousePressEvent(self, event):
        if event.button() != Qt.LeftButton:
            return
        e = self.edges(event.position())
        if e:
            self.windowHandle().startSystemResize(e)
        else:
            self.windowHandle().startSystemMove()

class Hotkey(QAbstractNativeEventFilter):
    def __init__(self, action):
        super().__init__()
        self.action = action

    def nativeEventFilter(self, kind, message):
        if wintypes.MSG.from_address(int(message)).message == 0x0312:  # WM_HOTKEY
            self.action()
        return False, 0

if __name__ == "__main__":
    app = QApplication(sys.argv)
    folder = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    QFontDatabase.addApplicationFont(os.path.join(folder, "fonts", "Inter.ttf"))
    app.setStyleSheet(theme.STYLE)
    app.setWindowIcon(icons.QIcon(os.path.join(folder, "chatik.ico")))
    window = Chatik()
    hotkey = Hotkey(window.toggle_lock)
    app.installNativeEventFilter(hotkey)
    window.show()
    sys.exit(app.exec())
