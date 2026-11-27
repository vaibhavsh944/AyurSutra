import os
import sys
import subprocess
import threading
import time
import webbrowser
import urllib.request
import shutil
import tkinter as tk
from tkinter import messagebox

# Determine actual project base directory (handles PyInstaller bundle vs script)
if getattr(sys, "frozen", False):
    EXE_DIR = os.path.dirname(os.path.abspath(sys.executable))
    if os.path.exists(os.path.join(EXE_DIR, "docker-compose.yml")):
        BASE_DIR = EXE_DIR
    elif os.path.exists(os.path.join(EXE_DIR, "..", "docker-compose.yml")):
        BASE_DIR = os.path.abspath(os.path.join(EXE_DIR, ".."))
    else:
        BASE_DIR = r"d:\DL"
else:
    BASE_DIR = os.path.dirname(os.path.abspath(__file__))

os.chdir(BASE_DIR)

# ── Docker discovery ──────────────────────────────────────────────────────────
# Inject every known Docker location into PATH so subprocesses can find it.
_DOCKER_SEARCH_PATHS = [
    os.path.join(os.environ.get("USERPROFILE", ""), ".local", "bin"),
    os.path.expanduser("~/.local/bin"),
    r"C:\Program Files\Docker\Docker\resources\bin",
    r"C:\ProgramData\DockerDesktop\version-bin",
    r"C:\Program Files\Docker\Docker\resources",
]
_current_path = os.environ.get("PATH", "")
for _p in _DOCKER_SEARCH_PATHS:
    if os.path.isdir(_p) and _p.lower() not in _current_path.lower():
        _current_path = _p + os.pathsep + _current_path
os.environ["PATH"] = _current_path

def _find_docker() -> str:
    """Return the absolute path to docker (or docker.cmd), or raise RuntimeError."""
    # 1. Already on PATH?
    found = shutil.which("docker")
    if found:
        return found
    # 2. Explicit known locations
    candidates = [
        os.path.join(os.environ.get("USERPROFILE", ""), ".local", "bin", "docker.cmd"),
        os.path.join(os.environ.get("USERPROFILE", ""), ".local", "bin", "docker.exe"),
        r"C:\Program Files\Docker\Docker\resources\bin\docker.exe",
        r"C:\ProgramData\DockerDesktop\version-bin\docker.exe",
    ]
    for c in candidates:
        if os.path.isfile(c):
            return c
    raise RuntimeError(
        "Docker CLI not found.\n\n"
        "Please install Docker Desktop and make sure it is running,\n"
        "then restart AyurSutra Launcher."
    )

DOCKER_EXE = None   # resolved lazily on first use

FRONTEND_URL = "http://localhost:5179"
PATIENT_APP_URL = "http://localhost:5180"
BACKEND_HEALTH_URL = "http://localhost:4100/health"
AI_HEALTH_URL = "http://localhost:8100/health"
DOCS_URL = "http://localhost:4100/docs"


class AyurSutraLauncher(tk.Tk):
    def _get_docker(self) -> str:
        """Resolve and cache docker executable path; show error dialog on failure."""
        global DOCKER_EXE
        if DOCKER_EXE is None:
            try:
                DOCKER_EXE = _find_docker()
                self.append_log(f"Docker found: {DOCKER_EXE}")
            except RuntimeError as e:
                messagebox.showerror("Docker Not Found", str(e))
                raise
        return DOCKER_EXE

    def _docker_cmd(self, *args) -> list:
        """Build a docker command list using the resolved docker path."""
        return [self._get_docker()] + list(args)

    def __init__(self):
        super().__init__()
        self.title("AyurSutra — Clinical Management System")
        self.geometry("540x620")
        self.resizable(False, False)
        self.configure(bg="#0f172a") # Slate-900

        # Try to set icon
        ico_path = os.path.join(BASE_DIR, "AyurSutra.ico")
        if os.path.exists(ico_path):
            try:
                self.iconbitmap(ico_path)
            except Exception:
                pass

        self.is_busy = False
        self.service_statuses = {
            "Frontend": False,
            "Patient App": False,
            "Backend API": False,
            "AI Service": False,
            "Database": False,
        }

        self.setup_ui()
        self.start_monitoring()

    def setup_ui(self):
        # Header Frame
        header = tk.Frame(self, bg="#064e3b", padx=20, pady=16)
        header.pack(fill=tk.X)

        title_lbl = tk.Label(
            header,
            text="🌿 AyurSutra Platform",
            font=("Segoe UI", 18, "bold"),
            fg="#ecfdf5",
            bg="#064e3b"
        )
        title_lbl.pack(anchor="w")

        subtitle_lbl = tk.Label(
            header,
            text="KLE Ayurvedic Hospital & Research Centre · One-Click Launcher",
            font=("Segoe UI", 9),
            fg="#a7f3d0",
            bg="#064e3b"
        )
        subtitle_lbl.pack(anchor="w", pady=(2, 0))

        # Main Body Frame
        body = tk.Frame(self, bg="#0f172a", padx=24, pady=16)
        body.pack(fill=tk.BOTH, expand=True)

        # Status Cards Container
        status_box = tk.LabelFrame(
            body,
            text=" Live System Status ",
            font=("Segoe UI", 10, "bold"),
            fg="#94a3b8",
            bg="#1e293b",
            padx=14,
            pady=12,
            relief=tk.FLAT,
            bd=1
        )
        status_box.pack(fill=tk.X, pady=(0, 16))

        self.status_labels = {}
        services = [
            ("Frontend Web UI", "Frontend", ":5179"),
            ("Patient Dashboard / Kiosk", "Patient App", ":5180"),
            ("Backend FastAPI", "Backend API", ":4100"),
            ("AI Model Service", "AI Service", ":8100"),
            ("PostgreSQL 16", "Database", ":5439"),
        ]

        for idx, (display_name, key, port) in enumerate(services):
            row_frame = tk.Frame(status_box, bg="#1e293b")
            row_frame.pack(fill=tk.X, pady=3)

            name_lbl = tk.Label(
                row_frame,
                text=f"{display_name} ({port})",
                font=("Segoe UI", 9),
                fg="#f8fafc",
                bg="#1e293b"
            )
            name_lbl.pack(side=tk.LEFT)

            pill = tk.Label(
                row_frame,
                text="Checking...",
                font=("Segoe UI", 8, "bold"),
                fg="#94a3b8",
                bg="#334155",
                padx=8,
                pady=1
            )
            pill.pack(side=tk.RIGHT)
            self.status_labels[key] = pill

        # Big Launch Button
        self.launch_btn = tk.Button(
            body,
            text="🚀  Launch AyurSutra (Open in Browser)",
            font=("Segoe UI", 12, "bold"),
            bg="#059669", # Emerald 600
            fg="#ffffff",
            activebackground="#047857",
            activeforeground="#ffffff",
            relief=tk.FLAT,
            padx=16,
            pady=12,
            cursor="hand2",
            command=self.handle_launch
        )
        self.launch_btn.pack(fill=tk.X, pady=(0, 12))

        # Secondary Actions
        btn_grid = tk.Frame(body, bg="#0f172a")
        btn_grid.pack(fill=tk.X, pady=(0, 12))

        self.reset_btn = tk.Button(
            btn_grid,
            text="🔄 Reset & Seed Demo",
            font=("Segoe UI", 9, "bold"),
            bg="#334155",
            fg="#e2e8f0",
            activebackground="#475569",
            activeforeground="#ffffff",
            relief=tk.FLAT,
            pady=7,
            cursor="hand2",
            command=self.handle_reset_demo
        )
        self.reset_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 4))

        self.docs_btn = tk.Button(
            btn_grid,
            text="🌐 API Docs",
            font=("Segoe UI", 9, "bold"),
            bg="#334155",
            fg="#e2e8f0",
            activebackground="#475569",
            activeforeground="#ffffff",
            relief=tk.FLAT,
            pady=7,
            cursor="hand2",
            command=self.handle_open_docs
        )
        self.docs_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)

        self.patient_btn = tk.Button(
            btn_grid,
            text="🧑‍⚕️ Patient App",
            font=("Segoe UI", 9, "bold"),
            bg="#0f766e",
            fg="#ecfdf5",
            activebackground="#115e59",
            activeforeground="#ffffff",
            relief=tk.FLAT,
            pady=7,
            cursor="hand2",
            command=self.handle_open_patient_app
        )
        self.patient_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)

        self.stop_btn = tk.Button(
            btn_grid,
            text="⏹️ Stop Services",
            font=("Segoe UI", 9, "bold"),
            bg="#7f1d1d", # Rose 900
            fg="#fecdd3",
            activebackground="#991b1b",
            activeforeground="#ffffff",
            relief=tk.FLAT,
            pady=7,
            cursor="hand2",
            command=self.handle_stop_services
        )
        self.stop_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 0))

        # Status / Log Box
        log_box = tk.LabelFrame(
            body,
            text=" Activity Console ",
            font=("Segoe UI", 9),
            fg="#64748b",
            bg="#0f172a",
            padx=8,
            pady=6,
            relief=tk.GROOVE
        )
        log_box.pack(fill=tk.BOTH, expand=True)

        self.log_text = tk.Text(
            log_box,
            font=("Consolas", 8),
            bg="#020617",
            fg="#38bdf8",
            insertbackground="#38bdf8",
            height=6,
            relief=tk.FLAT,
            state=tk.DISABLED
        )
        self.log_text.pack(fill=tk.BOTH, expand=True)

        self.append_log("AyurSutra Launcher initialized. Verifying system services...")

    def append_log(self, message):
        self.log_text.config(state=tk.NORMAL)
        t = time.strftime("%H:%M:%S")
        self.log_text.insert(tk.END, f"[{t}] {message}\n")
        self.log_text.see(tk.END)
        self.log_text.config(state=tk.DISABLED)

    def check_url(self, url, timeout=1.5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "AyurSutraLauncher"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status in (200, 301, 302, 404)
        except Exception:
            return False

    def update_status_pills(self):
        fe_ok = self.check_url(FRONTEND_URL)
        pa_ok = self.check_url(PATIENT_APP_URL)
        be_ok = self.check_url(BACKEND_HEALTH_URL)
        ai_ok = self.check_url(AI_HEALTH_URL)
        db_ok = be_ok # If backend is up, database is connected and healthy

        if not db_ok:
            try:
                res = subprocess.run(
                    self._docker_cmd("inspect", "-f", "{{.State.Health.Status}}", "ayursutra-db"),
                    capture_output=True,
                    text=True,
                    env=os.environ,
                    cwd=BASE_DIR,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
                )
                db_ok = "healthy" in res.stdout
            except Exception:
                db_ok = False

        self.service_statuses["Frontend"] = fe_ok
        self.service_statuses["Patient App"] = pa_ok
        self.service_statuses["Backend API"] = be_ok
        self.service_statuses["AI Service"] = ai_ok
        self.service_statuses["Database"] = db_ok

        def style_pill(lbl, is_active, label_text=None):
            if is_active:
                lbl.config(
                    text=label_text or "● RUNNING",
                    fg="#10b981", # Emerald 500
                    bg="#064e3b"
                )
            else:
                lbl.config(
                    text="○ OFFLINE",
                    fg="#f87171", # Red 400
                    bg="#450a0a"
                )

        style_pill(self.status_labels["Frontend"], fe_ok, "● READY")
        style_pill(self.status_labels["Patient App"], pa_ok, "● READY")
        style_pill(self.status_labels["Backend API"], be_ok, "● HEALTHY")
        style_pill(self.status_labels["AI Service"], ai_ok, "● HEALTHY")
        style_pill(self.status_labels["Database"], db_ok, "● HEALTHY")

    def start_monitoring(self):
        def monitor_loop():
            while True:
                if not self.is_busy:
                    self.update_status_pills()
                time.sleep(2.5)

        t = threading.Thread(target=monitor_loop, daemon=True)
        t.start()

    def handle_launch(self):
        if self.is_busy:
            return

        def run_launch():
            self.is_busy = True
            self.launch_btn.config(state=tk.DISABLED, text="⏳  Starting / Connecting...")

            # 1. Check if both frontends are ALREADY responsive (Instant Launch!)
            if self.check_url(FRONTEND_URL) and self.check_url(PATIENT_APP_URL):
                self.append_log("AyurSutra services (Staff UI & Patient App) are already online and ready!")
                self.append_log(f"Opening Staff UI: {FRONTEND_URL}")
                self.append_log(f"Opening Patient Dashboard: {PATIENT_APP_URL}")
                webbrowser.open(FRONTEND_URL)
                webbrowser.open(PATIENT_APP_URL)
                self.update_status_pills()
                self.launch_btn.config(state=tk.NORMAL, text="🚀  Launch AyurSutra (Open in Browser)")
                self.is_busy = False
                return

            self.append_log("Starting/syncing Docker containers (Staff UI + Patient App)...")

            # 2. Start containers using docker compose up -d
            try:
                proc = subprocess.run(
                    self._docker_cmd("compose", "up", "-d"),
                    cwd=BASE_DIR,
                    env=os.environ,
                    capture_output=True,
                    text=True,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
                )
                if proc.returncode != 0:
                    self.append_log(f"Docker message: {proc.stderr.strip() or proc.stdout.strip()}")
            except Exception as e:
                self.append_log(f"Error starting docker: {e}")

            # 3. Wait for frontend & patient app to be responsive
            self.append_log("Waiting for Staff UI (:5179) & Patient Dashboard (:5180)...")
            retries = 35
            ready = False
            for _ in range(retries):
                if self.check_url(FRONTEND_URL) and self.check_url(PATIENT_APP_URL):
                    ready = True
                    break
                time.sleep(1)

            if ready:
                self.append_log("SUCCESS: Staff UI & Patient Dashboard are READY!")
            else:
                self.append_log("Services are initializing. Opening browsers (:5179 & :5180)...")

            self.append_log(f"Opening Staff UI: {FRONTEND_URL}")
            self.append_log(f"Opening Patient Dashboard: {PATIENT_APP_URL}")
            webbrowser.open(FRONTEND_URL)
            webbrowser.open(PATIENT_APP_URL)

            self.update_status_pills()
            self.launch_btn.config(state=tk.NORMAL, text="🚀  Launch AyurSutra (Open in Browser)")
            self.is_busy = False

        threading.Thread(target=run_launch, daemon=True).start()

    def handle_reset_demo(self):
        if self.is_busy:
            return

        def run_demo():
            self.is_busy = True
            self.append_log("Resetting and seeding demo database (Phase 4)...")
            py_exe = os.path.join(BASE_DIR, ".venv", "Scripts", "python.exe")
            if not os.path.exists(py_exe):
                py_exe = sys.executable

            try:
                cmd = (
                    f'"{py_exe}" -c '
                    '"from backend.app.db.session import SyncSessionLocal; '
                    'from backend.app.services.demo_service import seed_phase4_demo_data; '
                    'db = SyncSessionLocal(); seed_phase4_demo_data(db); db.commit(); print(\'OK\')"'
                )
                proc = subprocess.run(
                    cmd,
                    shell=True,
                    cwd=BASE_DIR,
                    env=os.environ,
                    capture_output=True,
                    text=True,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
                )
                if proc.returncode == 0:
                    self.append_log("SUCCESS: Phase 4 demo data loaded (Sunita Deshmukh, tokens, procedures active).")
                    messagebox.showinfo("Demo Seeded", "Phase 4 demo dataset successfully loaded!\nYou can now test consultations, vitals, shuddhi, and scheduling.")
                else:
                    self.append_log(f"Notice: {proc.stderr.strip() or proc.stdout.strip()}")
            except Exception as e:
                self.append_log(f"Error seeding demo: {e}")
            self.is_busy = False

        threading.Thread(target=run_demo, daemon=True).start()

    def handle_open_docs(self):
        self.append_log(f"Opening FastAPI documentation: {DOCS_URL}")
        webbrowser.open(DOCS_URL)

    def handle_open_patient_app(self):
        self.append_log(f"Opening Patient Dashboard: {PATIENT_APP_URL}")
        webbrowser.open(PATIENT_APP_URL)

    def handle_stop_services(self):
        if self.is_busy:
            return

        def run_stop():
            self.is_busy = True
            self.append_log("Stopping AyurSutra containers...")
            try:
                subprocess.run(
                    self._docker_cmd("compose", "stop"),
                    cwd=BASE_DIR,
                    env=os.environ,
                    capture_output=True,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
                )
                self.append_log("Containers safely stopped.")
            except Exception as e:
                self.append_log(f"Error stopping: {e}")
            self.update_status_pills()
            self.is_busy = False
            messagebox.showinfo("Services Stopped", "AyurSutra containers have been safely paused.")

        threading.Thread(target=run_stop, daemon=True).start()


if __name__ == "__main__":
    app = AyurSutraLauncher()
    app.mainloop()
