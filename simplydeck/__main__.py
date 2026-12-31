"""SimplyDeck native Qt Widgets dashboard. No embedded browser engine."""
import sys
from .telemetry import snapshot

def main():
    try:
        from PySide6.QtCore import Qt, QTimer
        from PySide6.QtWidgets import QApplication, QLabel, QMainWindow, QVBoxLayout, QWidget
    except ImportError:
        raise SystemExit("PySide6 is required. Install via install/install.sh --apply.")
    app = QApplication(sys.argv)
    app.setApplicationName("SimplyDeck")
    window = QMainWindow()
    window.setWindowTitle("SimplyDeck")
    panel = QWidget()
    panel.setStyleSheet("background: #171e19; color: #d8e6d5; font-family: monospace; font-size: 18px")
    layout = QVBoxLayout(panel)
    heading = QLabel("SIMPLYDECK  /  OFFLINE FIRST")
    heading.setStyleSheet("font-size: 24px; color: #a8d49d; padding: 12px")
    layout.addWidget(heading)
    stats = QLabel()
    stats.setTextInteractionFlags(Qt.TextSelectableByMouse)
    stats.setAlignment(Qt.AlignLeft | Qt.AlignTop)
    stats.setStyleSheet("padding: 20px")
    layout.addWidget(stats)
    layout.addStretch()
    footer = QLabel("GNSS: not configured   /   LoRa: not configured   /   Sensors: not configured")
    footer.setWordWrap(True)
    footer.setStyleSheet("font-size: 13px; color: #a6afa2; padding: 12px")
    layout.addWidget(footer)
    window.setCentralWidget(panel)
    window.resize(1024, 600)

    def refresh():
        data = snapshot()
        ram = data["memory"]["percent"]
        rows = [
            f"HOST       {data['host']}",
            f"CPU TEMP   {data['temperature_c']} °C" if data["temperature_c"] is not None else "CPU TEMP   unavailable",
            f"MEMORY     {ram}%" if ram is not None else "MEMORY     unavailable",
            f"UPTIME     {data['uptime_seconds']} sec" if data["uptime_seconds"] is not None else "UPTIME     unavailable",
            f"LOAD       {data['load_average']}",
        ]
        stats.setText("\n".join(rows))
    refresh()
    timer = QTimer(window)
    timer.timeout.connect(refresh)
    timer.start(2000)
    window.show()
    return app.exec()

if __name__ == "__main__":
    sys.exit(main())
