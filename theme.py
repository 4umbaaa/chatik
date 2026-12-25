BG, SURFACE, FIELD, BORDER = "#1C1C1E", "#2C2C2E", "#3A3A3C", "#48484A"
TEXT, TEXT_MUTED = "#F2F2F7", "#98989D"
ACCENT, ACCENT_HOVER, ON_ACCENT = "#FFFFFF", "#D9D9DE", "#1C1C1E"

STYLE = f"""
QWidget {{ color: {TEXT}; font-family: 'Inter', 'Segoe UI'; font-size: 13px; }}
#root {{ background: {BG}; border: 1px solid {BG}; border-radius: 18px; }}
#root[locked="true"] {{ background: transparent; border-color: transparent; }}
#card {{ background: {SURFACE}; border-radius: 14px; }}
QLineEdit, QSpinBox {{ background: {FIELD}; border: 1px solid transparent; border-radius: 9px; padding: 2px 8px; }}
QLineEdit:focus {{ border-color: {TEXT_MUTED}; }}
QPushButton {{ background: {FIELD}; border: none; border-radius: 13px; min-height: 24px; border-radius: 12px; padding: 0 9px; }}
QPushButton:hover {{ background: {BORDER}; }}
#primary {{ background: {ACCENT}; color: {ON_ACCENT}; font-weight: 600; border-radius: 16px; min-height: 32px; }}
#primary:hover {{ background: {ACCENT_HOVER}; }}
#round {{ min-width: 26px; max-width: 26px; min-height: 26px; max-height: 26px; border-radius: 12px; padding: 0; }}
QTextBrowser {{ background: transparent; border: none; }}
#muted {{ color: {TEXT_MUTED}; }}
"""
