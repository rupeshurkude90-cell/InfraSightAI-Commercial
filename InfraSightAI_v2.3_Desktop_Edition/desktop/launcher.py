"""InfraSight AI desktop launcher with non-blocking startup and health checks."""
import os, sys, time, subprocess, webbrowser, logging
from pathlib import Path
from urllib.request import urlopen
from PySide6.QtCore import QTimer, QThread, Signal
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
    QLabel, QPushButton, QSystemTrayIcon, QMenu, QMessageBox)
from PySide6.QtGui import QAction

APP_NAME = "InfraSight AI"
BASE_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parents[1]
URL = os.environ.get("INFRASIGHT_URL", "http://127.0.0.1:8000").rstrip("/")
PYTHON = BASE_DIR / ".venv" / "Scripts" / "pythonw.exe"
ENGINE_SCRIPT = BASE_DIR / "service" / "engine_host.py"
LOG_DIR = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "InfraSightAI" / "logs"
LOG_DIR.mkdir(parents=True, exist_ok=True)
logging.basicConfig(filename=LOG_DIR / "launcher.log", level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")

def healthy():
    try:
        with urlopen(URL + "/api/health", timeout=1.2) as response:
            return response.status == 200
    except Exception:
        return False

class StartupWorker(QThread):
    result = Signal(bool, str)
    def __init__(self, start_if_needed=True):
        super().__init__()
        self.start_if_needed = start_if_needed
    def run(self):
        try:
            if healthy():
                self.result.emit(True, "Monitoring engine is already running.")
                return
            if self.start_if_needed:
                if not ENGINE_SCRIPT.exists():
                    self.result.emit(False, f"Engine script not found: {ENGINE_SCRIPT}")
                    return
                if not PYTHON.exists():
                    self.result.emit(False, f"Python runtime not found: {PYTHON}")
                    return
                flags = getattr(subprocess, "DETACHED_PROCESS", 0x00000008) | getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                subprocess.Popen([str(PYTHON), str(ENGINE_SCRIPT)], cwd=str(BASE_DIR),
                                 creationflags=flags, close_fds=True,
                                 stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
            for _ in range(50):
                if healthy():
                    self.result.emit(True, "Monitoring engine is running.")
                    return
                time.sleep(0.4)
            self.result.emit(False, "Engine did not become healthy within 20 seconds. Check ProgramData\\InfraSightAI\\logs\\engine-console.log.")
        except Exception as exc:
            logging.exception("Startup worker failed")
            self.result.emit(False, str(exc))

class Launcher(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("InfraSight AI – Desktop Control Centre")
        self.setMinimumSize(500, 350)
        self.worker = None
        w = QWidget(); layout = QVBoxLayout(w); layout.setSpacing(14)
        title = QLabel("InfraSight AI"); title.setStyleSheet("font-size:26px;font-weight:700")
        self.status = QLabel("Checking monitoring engine…")
        self.detail = QLabel("Local monitoring · Hybrid AI · Network discovery")
        self.open_btn = QPushButton("Open Operations Dashboard")
        self.open_btn.setEnabled(False)
        self.open_btn.clicked.connect(self.open_dashboard)
        self.start_btn = QPushButton("Start / check monitoring engine")
        self.start_btn.clicked.connect(self.check_engine)
        layout.addWidget(title); layout.addWidget(self.status); layout.addWidget(self.detail)
        layout.addStretch(); layout.addWidget(self.open_btn); layout.addWidget(self.start_btn)
        self.setCentralWidget(w)
        self.tray = QSystemTrayIcon(self)
        self.tray.setToolTip(APP_NAME)
        menu = QMenu(); open_action = QAction("Open dashboard", self); open_action.triggered.connect(self.open_dashboard)
        show_action = QAction("Show control centre", self); show_action.triggered.connect(self.show)
        quit_action = QAction("Exit launcher", self); quit_action.triggered.connect(QApplication.quit)
        menu.addAction(open_action); menu.addAction(show_action); menu.addSeparator(); menu.addAction(quit_action)
        self.tray.setContextMenu(menu); self.tray.show()
        self.timer = QTimer(self); self.timer.timeout.connect(self.refresh_status); self.timer.start(5000)
        self.check_engine()
    def set_status(self, ok, message):
        self.status.setText(("● " if ok else "● ") + message)
        self.status.setStyleSheet("color:#16a34a;font-weight:600" if ok else "color:#dc2626;font-weight:600")
        self.open_btn.setEnabled(ok)
        self.start_btn.setEnabled(True)
    def refresh_status(self):
        if self.worker and self.worker.isRunning():
            return
        if healthy():
            self.set_status(True, "Monitoring engine is running")
        else:
            self.set_status(False, "Monitoring engine is not responding")
    def check_engine(self):
        if self.worker and self.worker.isRunning():
            return
        self.start_btn.setEnabled(False)
        self.status.setText("Starting / checking monitoring engine…")
        self.status.setStyleSheet("color:#b7791f;font-weight:600")
        self.worker = StartupWorker(True)
        self.worker.result.connect(self.on_startup_result)
        self.worker.start()
    def on_startup_result(self, ok, message):
        self.set_status(ok, message)
        if not ok:
            logging.error("Engine startup failed: %s", message)
    def open_dashboard(self):
        if healthy():
            webbrowser.open(URL)
        else:
            self.check_engine()
    def closeEvent(self, event):
        # Closing the control window leaves the background engine running.
        event.accept()

def main():
    app = QApplication(sys.argv)
    app.setQuitOnLastWindowClosed(False)
    window = Launcher(); window.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
