import ctypes, html, sys
from ctypes import wintypes
from PySide6.QtCore import Qt, QKeyCombination, QAbstractNativeEventFilter, QSettings, QUrl, Signal
from PySide6.QtGui import QImage, QKeySequence, QTextCursor, QTextDocument
from PySide6.QtWidgets import *
from PySide6.QtCore import QBuffer, QByteArray, QTimer
from PySide6.QtGui import QImageReader, QMovie
from lang import TEXTS
import os
from PySide6.QtCore import QRect, QSize
import icons, sources, theme
from PySide6.QtGui import QFontDatabase, QPixmap

FIELD = 200  # однакова ширина всіх полів
EDGE = 8
PAD = 12  # однаковий відступ з усіх боків
WIDTH, HEIGHT = FIELD + 44 + 2 * PAD, 300  # стартовий розмір  # ширина зони, за яку тягнуть край вікна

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
        self.setWindowTitle("chatik v0.8")
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.cfg = QSettings("chatik", "chatik")
        self.locked, self.stops, self.drag = False, [], None
        self.online, self.before = False, None

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.root = QFrame(objectName="root")
        outer.addWidget(self.root)
        box = QVBoxLayout(self.root)

        self.lang = self.cfg.value("lang", "en")
        self.movies, self.dirty = {}, False
        self.panel = QWidget()
        form = QVBoxLayout(self.panel)
        form.setContentsMargins(0, 0, 0, 0)
        self.header = QWidget()
        head = QHBoxLayout(self.header)
        head.setContentsMargins(0, 0, 0, 0)

        def button(text, action, row, name=""):
            b = QPushButton(text, objectName=name)
            b.clicked.connect(action)
            row.addWidget(b)
            return b

        def picture(name):
            mark = QLabel()
            mark.setPixmap(icons.pixmap(name))
            return mark

        logo = QLabel()
        folder = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
        logo.setPixmap(icons.QIcon(os.path.join(folder, "chatik.ico")).pixmap(20, 20))
        head.addWidget(logo)
        head.addWidget(QLabel("<b>chatik</b> v0.8"), 1)
        self.lang_button = button("", self.switch_lang, head)
        self.settings_button = button("", self.toggle_settings, head, "round")
        self.settings_button.setIcon(icons.icon("gear"))
        close_button = button("", self.close, head, "round")
        close_button.setIcon(icons.icon("close"))
        for round_button in (self.settings_button, close_button):
            round_button.setFixedSize(26, 26)

        def card():
            frame = QFrame(objectName="card")
            grid = QGridLayout(frame)
            grid.setContentsMargins(10, 10, 10, 10)
            grid.setHorizontalSpacing(8)
            grid.setVerticalSpacing(6)
            return frame, grid

        def add(grid, mark, widget):
            row = grid.rowCount()
            mark.setFixedWidth(16)
            widget.setFixedWidth(FIELD)
            grid.addWidget(mark, row, 0)
            grid.addWidget(widget, row, 1)

        self.settings, fields = card()
        self.marks, self.names = {}, {}
        for platform in ("twitch", "youtube", "kick"):
            self.names[platform] = QLineEdit(self.cfg.value(platform, ""), placeholderText=platform)
            self.marks[platform] = picture("chat")
            add(fields, self.marks[platform], self.names[platform])
        self.connect_button = QPushButton(objectName="primary")
        self.connect_button.setIcon(icons.icon("link", theme.ON_ACCENT))
        self.connect_button.clicked.connect(self.connect_chats)
        fields.addWidget(self.connect_button, fields.rowCount(), 0, 1, 2)

        self.extra, more = card()
        self.size_box = QSpinBox(minimum=8, maximum=48)
        self.size_box.setButtonSymbols(QSpinBox.NoButtons)
        self.size_box.setAlignment(Qt.AlignCenter)
        self.size_box.setValue(int(self.cfg.value("size", 14)))
        self.size_box.valueChanged.connect(self.set_size)
        stepper = QWidget()
        sizes = QHBoxLayout(stepper)
        sizes.setContentsMargins(0, 0, 0, 0)
        button("−", self.size_box.stepDown, sizes, "round")
        sizes.addWidget(self.size_box, 1)
        button("+", self.size_box.stepUp, sizes, "round")
        self.size_mark = picture("size")
        add(more, self.size_mark, stepper)
        self.key = (int(self.cfg.value("mods", 0)), int(self.cfg.value("vk", 0x77)), self.cfg.value("label", "F8"))
        self.key_button = HotkeyButton(self.key[2])
        self.key_button.clicked.connect(self.key_button.start)
        self.key_button.changed.connect(self.set_hotkey)
        self.key_mark = picture("keys")
        add(more, self.key_mark, self.key_button)

        for frame in (self.settings, self.extra):
            frame.setFixedWidth(FIELD + 44)
        form.addWidget(self.settings, 0, Qt.AlignLeft)
        self.side = QWidget()
        self.side_box = QVBoxLayout(self.side)
        self.side_box.setContentsMargins(0, 0, 0, 0)
        self.side_box.addWidget(self.extra)
        self.side_box.addStretch()
        self.side.hide()
        self.info = QLabel(objectName="muted", wordWrap=True)
        form.addWidget(self.info)
        box.addWidget(self.header)
        body = QHBoxLayout()
        body.setSpacing(PAD)
        left = QVBoxLayout()
        left.addWidget(self.panel)
        body.addLayout(left, 1)
        body.addWidget(self.side)
        box.addLayout(body, 1)

        self.chat = QTextBrowser()
        self.chat.document().setMaximumBlockCount(200)
        self.chat.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        left.addWidget(self.chat, 1)
        keep = self.panel.sizePolicy()
        keep.setRetainSizeWhenHidden(True)  # щоб текст не стрибав у прозорому режимі
        self.panel.setSizePolicy(keep)
        self.header.setSizePolicy(keep)
        box.setContentsMargins(PAD, PAD, PAD, PAD)
        for widget in (self, self.root):
            widget.setMouseTracking(True)

        self.states = {}
        self.message.connect(self.add_message)
        self.status.connect(self.show_status)
        self.site_icon.connect(self.set_site_icon)
        icons.load_sites(self.site_icon.emit)
        self.setFixedSize(WIDTH, HEIGHT)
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
        for widget, key in ((self.size_mark, "size"), (self.key_button, "overlay"), (self.key_mark, "overlay")):
            widget.setToolTip(self.t(key))
        self.connect_button.setText(self.t("connect"))
        self.key_button.prompt = self.t("press")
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
        if self.side.isVisible():
            return self.close_settings()
        size, pos = self.size(), self.pos()
        width = max(size.width(), (2 * WIDTH - PAD) if not self.online else WIDTH + FIELD + 44 + PAD)
        height = max(size.height(), HEIGHT)
        self.side.show()
        self.setFixedSize(width, height)
        right = self.screen().availableGeometry().right()
        if pos.x() + width > right:  # не виходимо за край екрана
            self.move(right - width, pos.y())
        self.before = (size, pos, self.pos())

    def close_settings(self):
        if not self.side.isVisible():
            return
        size, pos, moved = self.before
        self.side.hide()
        if self.pos() == moved:
            self.move(pos)
        self.allow_resize(size)

    def allow_resize(self, size):
        """Розмір можна змінювати лише після підключення."""
        if self.online:
            self.setMinimumSize(WIDTH, 200)
            self.setMaximumSize(16777215, 16777215)
            self.resize(size)
        else:
            self.setFixedSize(WIDTH, HEIGHT)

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
        self.close_settings()
        if not self.stops:  # нема каналів: назад до стартового вигляду
            self.online = False
            self.panel.layout().insertWidget(0, self.settings, 0, Qt.AlignLeft)
            self.settings.show()
            self.allow_resize(self.size())

    def show_status(self, platform, text):
        self.states[platform] = text
        if text == "connected" and not self.online:
            self.close_settings()
            self.online = True
            self.side_box.insertWidget(0, self.settings)
            self.settings.show()
            self.allow_resize(self.size())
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
        self.close_settings()
        self.locked = not self.locked
        self.panel.setVisible(not self.locked)
        self.header.setVisible(not self.locked)
        self.root.setProperty("locked", self.locked)
        self.root.style().polish(self.root)
        self.setWindowFlag(Qt.WindowTransparentForInput, self.locked)
        self.show()

    def resize_to(self, pos):
        edges, start, old = self.drag
        delta, rect = pos - start, QRect(old)
        low = self.minimumSizeHint().expandedTo(QSize(WIDTH, 200))
        if edges & Qt.LeftEdge:
            rect.setLeft(min(old.left() + delta.x(), old.right() - low.width() + 1))
        if edges & Qt.RightEdge:
            rect.setRight(max(old.right() + delta.x(), old.left() + low.width() - 1))
        if edges & Qt.TopEdge:
            rect.setTop(min(old.top() + delta.y(), old.bottom() - low.height() + 1))
        if edges & Qt.BottomEdge:
            rect.setBottom(max(old.bottom() + delta.y(), old.top() + low.height() - 1))
        self.setGeometry(rect)
        self.repaint()

    def mouseReleaseEvent(self, event):
        self.drag = None

    def edges(self, pos):
        found = Qt.Edges()
        if not self.online or self.side.isVisible():
            return found
        if pos.x() <= EDGE: found |= Qt.LeftEdge
        if pos.x() >= self.width() - EDGE: found |= Qt.RightEdge
        if pos.y() <= EDGE: found |= Qt.TopEdge
        if pos.y() >= self.height() - EDGE: found |= Qt.BottomEdge
        return found

    def mouseMoveEvent(self, event):
        if self.drag:
            return self.resize_to(event.globalPosition().toPoint())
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
            # власна зміна розміру: системна змушує прозоре вікно блимати
            self.drag = (e, event.globalPosition().toPoint(), self.geometry())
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
