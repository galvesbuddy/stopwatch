"""Qt paints the caption. Windows handles non-client dragging and resizing."""
import ctypes
from ctypes import wintypes

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QWidget

from ui.widgets import button, font

WM_NCCALCSIZE = 0x0083
WM_NCHITTEST = 0x0084
HTCLIENT, HTCAPTION = 1, 2
HTLEFT, HTRIGHT, HTTOP, HTTOPLEFT, HTTOPRIGHT = range(10, 15)
HTBOTTOM, HTBOTTOMLEFT, HTBOTTOMRIGHT = range(15, 18)


class FramedWindow(QWidget):
    def __init__(self, compact=False):
        flags = Qt.Window | Qt.FramelessWindowHint
        if compact:
            flags |= Qt.WindowStaysOnTopHint
        super().__init__(None, flags)
        self.compact = compact
        self._framed = False

    def showEvent(self, event):
        super().showEvent(event)
        if self._framed or QApplication.platformName() != "windows":
            return
        self._framed = True
        hwnd = wintypes.HWND(int(self.winId()))
        user = ctypes.windll.user32
        # Retain native sizing, Snap and the system menu without painting
        # a second caption over our own. Compact mode has no maximize action.
        style = user.GetWindowLongW(hwnd, -16)
        style |= 0x00040000  # WS_THICKFRAME
        if not self.compact:
            style |= 0x00CF0000  # WS_OVERLAPPEDWINDOW
        user.SetWindowLongW(hwnd, -16, style)
        user.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x37)  # SWP_FRAMECHANGED

    def nativeEvent(self, kind, message):
        if kind != b"windows_generic_MSG":
            return False, 0
        msg = wintypes.MSG.from_address(int(message))
        if msg.message == WM_NCCALCSIZE:
            # Windows places the thick frame outside the desktop when maximized.
            # Exclude it so the title and page scrollbar remain fully visible.
            hwnd = wintypes.HWND(msg.hWnd)
            user = ctypes.windll.user32
            if msg.wParam and user.IsZoomed(hwnd):
                rect = wintypes.RECT.from_address(msg.lParam)
                dpi = user.GetDpiForWindow(hwnd)
                padding = user.GetSystemMetricsForDpi(92, dpi)  # SM_CXPADDEDBORDER
                x = user.GetSystemMetricsForDpi(32, dpi) + padding
                y = user.GetSystemMetricsForDpi(33, dpi) + padding
                rect.left += x
                rect.top += y
                rect.right -= x
                rect.bottom -= y
            return True, 0
        if msg.message != WM_NCHITTEST:
            return False, 0

        # Screen coordinates in LPARAM are signed, including on left monitors.
        pt = wintypes.POINT(ctypes.c_short(msg.lParam).value,
                            ctypes.c_short(msg.lParam >> 16).value)
        ctypes.windll.user32.ScreenToClient(wintypes.HWND(msg.hWnd), ctypes.byref(pt))
        ratio = self.devicePixelRatioF()
        return True, self.hit_test(pt.x / ratio, pt.y / ratio)

    def hit_test(self, x, y):
        if not self.isMaximized():
            edge = 5
            left, right = x < edge, x >= self.width() - edge
            if y < edge:
                return HTTOPLEFT if left else HTTOPRIGHT if right else HTTOP
            if y >= self.height() - edge:
                return HTBOTTOMLEFT if left else HTBOTTOMRIGHT if right else HTBOTTOM
            if left or right:
                return HTLEFT if left else HTRIGHT
        if not self.compact and y < TitleBar.HEIGHT and x < self.width() - TitleBar.BUTTONS:
            return HTCAPTION
        return HTCLIENT


class TitleBar(QWidget):
    HEIGHT = 32
    BUTTONS = 3 * 46

    def __init__(self, window):
        super().__init__(window)
        self.setFixedHeight(self.HEIGHT)
        row = QHBoxLayout(self)
        row.setContentsMargins(16, 0, 0, 0)
        row.setSpacing(0)
        icon = QLabel()
        icon.setPixmap(window.windowIcon().pixmap(16, 16))
        row.addWidget(icon)
        row.addSpacing(12)
        title = QLabel(window.windowTitle())
        title.setFont(font(12))
        row.addWidget(title)
        row.addStretch()
        self.minimize = button("\ue921", "Minimize", window.showMinimized)
        self.maximize = button("", "Maximize", self.toggle)
        self.close_button = button("\ue8bb", "Close", window.close)
        for b in (self.minimize, self.maximize, self.close_button):
            b.setToolTip("")
            b.setFixedWidth(46)
            b.setFont(font(10, "Segoe MDL2 Assets"))
            b.setFocusPolicy(Qt.NoFocus)
            b.setObjectName("caption")
            row.addWidget(b)
        self.close_button.setObjectName("captionClose")
        self.sync()

    def toggle(self):
        window = self.window()
        if window.isMaximized():
            window.showNormal()
        else:
            window.showMaximized()

    def sync(self):
        full = self.window().isMaximized()
        self.maximize.setText("\ue923" if full else "\ue922")
        label = "Restore" if full else "Maximize"
        self.maximize.setAccessibleName(label)
