"""Native, capability-driven Qt dashboard."""
import sys
from .runtime import Runtime
from .appearance import NAVY

def main(smoke=False):
    try:
        from PySide6.QtCore import Qt, QTimer
        from PySide6.QtWidgets import QApplication,QLabel,QMainWindow,QVBoxLayout,QWidget,QScrollArea
    except ImportError as pyside_error:
        try:
            from PyQt6.QtCore import Qt,QTimer
            from PyQt6.QtWidgets import QApplication,QLabel,QMainWindow,QVBoxLayout,QWidget,QScrollArea
        except ImportError as pyqt_error:
            raise SystemExit(f"Qt Widgets unavailable. Install or repair the desktop profile. PySide6: {pyside_error}; PyQt6: {pyqt_error}") from None
    app=QApplication(sys.argv)
    app.setApplicationName("SimplyDeck")
    window=QMainWindow()
    window.setWindowTitle("SimplyDeck")
    panel=QWidget()
    app.setStyleSheet(f"QWidget {{ background:{NAVY['bg']}; color:{NAVY['fg']}; font-family: 'JetBrainsMono Nerd Font Mono', monospace; font-size:16px; }} QScrollArea {{ border:0; }} QScrollBar {{ background:{NAVY['deep']}; }} QScrollBar::handle {{ background:{NAVY['border']}; min-height:20px; }}")
    layout=QVBoxLayout(panel)
    title=QLabel("SIMPLYDECK  /  OFFLINE FIRST")
    title.setStyleSheet(f"font-size:24px;color:{NAVY['blue']};padding:12px;font-weight:bold")
    layout.addWidget(title)
    notice=QLabel(); notice.setTextFormat(Qt.TextFormat.PlainText); notice.setWordWrap(True); layout.addWidget(notice)
    scroll=QScrollArea(); scroll.setWidgetResizable(True)
    cards=QWidget(); card_layout=QVBoxLayout(cards); scroll.setWidget(cards)
    layout.addWidget(scroll)
    labels={}
    runtime=Runtime(); runtime.start()
    def refresh():
        rows,status,error=runtime.snapshot()
        notice.setText(error or ("Local system • "+str(len(status))+" responding providers"))
        groups={}
        for cap,row in sorted(rows.items()):
            group,key=cap.split(".",1)
            r=row["reading"]
            value="Unavailable" if r is None else f"{r.value:.4g} {r.unit}"
            if r is not None and r.unit=="K": value=f"{r.value-273.15:.1f} °C"
            if row["simulated"]: value="SIMULATED "+value
            groups.setdefault(group,[]).append(f"{key.replace('_',' ').title()}: {value}  [{row['quality']}; {row['source']}]")
        for group in set(labels)-set(groups):
            label=labels.pop(group); card_layout.removeWidget(label); label.deleteLater()
        for group,lines in groups.items():
            if group not in labels:
                label=QLabel(); label.setTextFormat(Qt.TextFormat.PlainText); label.setWordWrap(True)
                label.setStyleSheet(f"background:{NAVY['panel']};border:1px solid {NAVY['border']};padding:12px;border-radius:6px")
                card_layout.addWidget(label); labels[group]=label
            labels[group].setText(group.upper()+"\n"+"\n".join(lines))
    timer=QTimer(window); timer.timeout.connect(refresh); timer.start(400)
    app.aboutToQuit.connect(runtime.stop)
    window.setCentralWidget(panel); window.resize(1024,600); window.show()
    if smoke: QTimer.singleShot(800,app.quit)
    result=app.exec()
    runtime.stop(); runtime.thread.join(5)
    return result

if __name__=="__main__":
    sys.exit(main("--smoke-test" in sys.argv))
