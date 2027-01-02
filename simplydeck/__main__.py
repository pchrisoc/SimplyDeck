"""Native Qt rendering of the same configurable cards as the terminal dashboard."""
import sys
from .shared_runtime import SharedRuntime
from .dashboard_model import display_cards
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
    title=QLabel("SIMPLYDECK"); title.setTextFormat(Qt.TextFormat.PlainText)
    title.setStyleSheet(f"font-size:24px;color:{NAVY['blue']};padding:12px;font-weight:bold")
    layout.addWidget(title)
    notice=QLabel(); notice.setTextFormat(Qt.TextFormat.PlainText); notice.setWordWrap(True); layout.addWidget(notice)
    scroll=QScrollArea(); scroll.setWidgetResizable(True)
    cards=QWidget(); card_layout=QVBoxLayout(cards); scroll.setWidget(cards)
    card_layout.addStretch()
    layout.addWidget(scroll)
    labels={}
    order=[]
    runtime=SharedRuntime(); runtime.start()
    timer=QTimer(window)
    def refresh():
        rows,status,error,prefs=runtime.dashboard_snapshot()
        title.setText(prefs.title.upper())
        window.setWindowTitle(prefs.title)
        notice.setText(error or f"{sum(v == 'healthy' for v in status.values())}/{len(status)} providers healthy")
        notice.setStyleSheet(f"color:{NAVY['warning'] if error else NAVY['muted']}")
        groups=display_cards(rows,prefs)
        ids=[cid for cid,_,_ in groups]
        if ids!=order:
            for label in labels.values():
                card_layout.removeWidget(label)
                label.deleteLater()
            labels.clear(); order[:]=ids
            for pos,(cid,_,_) in enumerate(groups):
                label=QLabel(); label.setTextFormat(Qt.TextFormat.PlainText); label.setWordWrap(True)
                label.setStyleSheet(f"background:{NAVY['panel']};border:1px solid {NAVY['border']};padding:12px;border-radius:6px")
                card_layout.insertWidget(pos,label); labels[cid]=label
        for cid,heading,lines in groups:
            labels[cid].setText(heading.upper()+"\n"+"\n".join(lines))
        interval=round(prefs.refresh_seconds*1000)
        if timer.interval()!=interval: timer.setInterval(interval)
    timer.timeout.connect(refresh); timer.start(500)
    app.aboutToQuit.connect(runtime.stop)
    window.setCentralWidget(panel); window.resize(1024,600); window.show()
    refresh()
    if smoke: QTimer.singleShot(2500,app.quit)
    result=app.exec()
    runtime.stop(); runtime.thread.join(5)
    return result

if __name__=="__main__":
    sys.exit(main("--smoke-test" in sys.argv))
