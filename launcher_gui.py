import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox
import urllib.request
import webbrowser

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

NO_WINDOW = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
DOCKER_EXE = None

# Browser URLs (use localhost for SameSite cookie consistency across :5179/:4100/:5180)
FRONTEND_URL = "http://localhost:5179"
PATIENT_APP_URL = "http://localhost:5180"
DOCS_URL = "http://localhost:4100/docs"

# Fast IPv4 probe URLs (avoids Windows ::1 IPv6 connection-refused delays)
FRONTEND_PROBE_URL = "http://127.0.0.1:5179"
PATIENT_APP_PROBE_URL = "http://127.0.0.1:5180"
BACKEND_HEALTH_PROBE_URL = "http://127.0.0.1:4100/health"
AI_HEALTH_PROBE_URL = "http://127.0.0.1:8100/health"


def _find_docker() -> str:
    """Return the absolute path to docker (or docker.cmd), or raise RuntimeError."""
    found = shutil.which("docker")
    if found:
        return found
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
        "Please install Docker / WSL and make sure it is running,\n"
        "then restart AyurSutra Launcher."
    )


class AyurSutraLauncher(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("AyurSutra — Clinical Management System")
        self.geometry("560x640")
        self.resizable(False, False)
        self.configure(bg="#0f172a")

        ico_path = os.path.join(BASE_DIR, "AyurSutra.ico")
        if os.path.exists(ico_path):
            try:
                self.iconbitmap(ico_path)
            except Exception:
                pass

        self.is_busy = False
        self._closing = False
        self._wsl_keepalive: subprocess.Popen | None = None
        self.service_statuses = {
            "Frontend": False,
            "Patient App": False,
            "Backend API": False,
            "AI Service": False,
            "Database": False,
        }

        self.setup_ui()
        self._ensure_wsl_keepalive()
        self.protocol("WM_DELETE_WINDOW", self._on_close)
        self.start_monitoring()

    # ── Thread-safe Tkinter helpers ───────────────────────────────────────────
    def _ui(self, fn):
        """Schedule a callable onto the main Tkinter thread safely."""
        if self._closing:
            return
        try:
            self.after(0, fn)
        except Exception:
            pass

    def append_log(self, message: str):
        def _insert():
            self.log_text.config(state=tk.NORMAL)
            t = time.strftime("%H:%M:%S")
            self.log_text.insert(tk.END, f"[{t}] {message}\n")
            self.log_text.see(tk.END)
            self.log_text.config(state=tk.DISABLED)

        if threading.current_thread() is threading.main_thread():
            _insert()
        else:
            self._ui(_insert)

    def _set_launch_button(self, enabled: bool, text: str = "🚀  Launch AyurSutra (Open in Browser)"):
        def _cfg():
            self.launch_btn.config(state=tk.NORMAL if enabled else tk.DISABLED, text=text)

        if threading.current_thread() is threading.main_thread():
            _cfg()
        else:
            self._ui(_cfg)

    def _open_url(self, url: str) -> bool:
        """Reliably open URL in default Windows browser (including from frozen .exe)."""
        if os.name == "nt":
            try:
                os.startfile(url)
                return True
            except Exception:
                pass
            try:
                subprocess.Popen(["cmd", "/c", "start", "", url], creationflags=NO_WINDOW)
                return True
            except Exception:
                pass
        try:
            return bool(webbrowser.open_new_tab(url))
        except Exception:
            return False

    def _get_docker(self) -> str:
        global DOCKER_EXE
        if DOCKER_EXE is None:
            DOCKER_EXE = _find_docker()
            self.append_log(f"Docker found: {DOCKER_EXE}")
        return DOCKER_EXE

    def _docker_cmd(self, *args) -> list[str]:
        return [self._get_docker()] + list(args)

    def _ensure_wsl_keepalive(self):
        """Keep WSL2 VM responsive if docker wraps wsl docker."""
        if os.name != "nt":
            return
        try:
            docker_path = _find_docker()
            if docker_path.lower().endswith(".cmd"):
                self._wsl_keepalive = subprocess.Popen(
                    ["wsl", "-e", "sleep", "infinity"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    creationflags=NO_WINDOW,
                )
        except Exception:
            self._wsl_keepalive = None

    def _on_close(self):
        self._closing = True
        if self._wsl_keepalive is not None:
            try:
                self._wsl_keepalive.terminate()
            except Exception:
                pass
        self.destroy()

    # ── UI Setup ──────────────────────────────────────────────────────────────
    def setup_ui(self):
        header = tk.Frame(self, bg="#064e3b", padx=20, pady=16)
        header.pack(fill=tk.X)

        tk.Label(
            header,
            text="🌿 AyurSutra Platform",
            font=("Segoe UI", 18, "bold"),
            fg="#ecfdf5",
            bg="#064e3b",
        ).pack(anchor="w")

        tk.Label(
            header,
            text="KLE Ayurvedic Hospital & Research Centre · One-Click Launcher",
            font=("Segoe UI", 9),
            fg="#a7f3d0",
            bg="#064e3b",
        ).pack(anchor="w", pady=(2, 0))

        body = tk.Frame(self, bg="#0f172a", padx=24, pady=16)
        body.pack(fill=tk.BOTH, expand=True)

        status_box = tk.LabelFrame(
            body,
            text=" Live System Status ",
            font=("Segoe UI", 10, "bold"),
            fg="#94a3b8",
            bg="#1e293b",
            padx=14,
            pady=12,
            relief=tk.FLAT,
            bd=1,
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

        for display_name, key, port in services:
            row_frame = tk.Frame(status_box, bg="#1e293b")
            row_frame.pack(fill=tk.X, pady=3)

            tk.Label(
                row_frame,
                text=f"{display_name} ({port})",
                font=("Segoe UI", 9),
                fg="#f8fafc",
                bg="#1e293b",
            ).pack(side=tk.LEFT)

            pill = tk.Label(
                row_frame,
                text="Checking...",
                font=("Segoe UI", 8, "bold"),
                fg="#94a3b8",
                bg="#334155",
                padx=8,
                pady=1,
            )
            pill.pack(side=tk.RIGHT)
            self.status_labels[key] = pill

        self.launch_btn = tk.Button(
            body,
            text="🚀  Launch AyurSutra (Open in Browser)",
            font=("Segoe UI", 12, "bold"),
            bg="#059669",
            fg="#ffffff",
            activebackground="#047857",
            activeforeground="#ffffff",
            relief=tk.FLAT,
            padx=16,
            pady=12,
            cursor="hand2",
            command=self.handle_launch,
        )
        self.launch_btn.pack(fill=tk.X, pady=(0, 12))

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
            command=self.handle_reset_demo,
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
            command=self.handle_open_docs,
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
            command=self.handle_open_patient_app,
        )
        self.patient_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=4)

        self.stop_btn = tk.Button(
            btn_grid,
            text="⏹️ Stop Services",
            font=("Segoe UI", 9, "bold"),
            bg="#7f1d1d",
            fg="#fecdd3",
            activebackground="#991b1b",
            activeforeground="#ffffff",
            relief=tk.FLAT,
            pady=7,
            cursor="hand2",
            command=self.handle_stop_services,
        )
        self.stop_btn.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(4, 0))

        log_box = tk.LabelFrame(
            body,
            text=" Activity Console ",
            font=("Segoe UI", 9),
            fg="#64748b",
            bg="#0f172a",
            padx=8,
            pady=6,
            relief=tk.GROOVE,
        )
        log_box.pack(fill=tk.BOTH, expand=True)

        self.log_text = tk.Text(
            log_box,
            font=("Consolas", 8),
            bg="#020617",
            fg="#38bdf8",
            insertbackground="#38bdf8",
            height=7,
            relief=tk.FLAT,
            state=tk.DISABLED,
        )
        self.log_text.pack(fill=tk.BOTH, expand=True)

        self.append_log("AyurSutra Launcher initialized. Verifying system services...")

    # ── Fast Probing (thread-safe, no Tk calls) ───────────────────────────────
    def check_url(self, url: str, timeout: float = 1.0) -> bool:
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "AyurSutraLauncher"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.status in (200, 301, 302, 404)
        except Exception:
            return False

    def check_port(self, host: str, port: int, timeout: float = 0.6) -> bool:
        try:
            with socket.create_connection((host, port), timeout=timeout):
                return True
        except Exception:
            return False

    def probe_services(self) -> dict[str, bool]:
        fe_ok = self.check_url(FRONTEND_PROBE_URL)
        pa_ok = self.check_url(PATIENT_APP_PROBE_URL)
        be_ok = self.check_url(BACKEND_HEALTH_PROBE_URL)
        ai_ok = self.check_url(AI_HEALTH_PROBE_URL)
        db_ok = be_ok or self.check_port("127.0.0.1", 5439)
        return {
            "Frontend": fe_ok,
            "Patient App": pa_ok,
            "Backend API": be_ok,
            "AI Service": ai_ok,
            "Database": db_ok,
        }

    def apply_status_pills(self, statuses: dict[str, bool]):
        self.service_statuses.update(statuses)

        def style_pill(lbl, is_active: bool, label_text: str):
            if is_active:
                lbl.config(text=label_text, fg="#10b981", bg="#064e3b")
            else:
                lbl.config(text="○ OFFLINE", fg="#f87171", bg="#450a0a")

        style_pill(self.status_labels["Frontend"], statuses["Frontend"], "● READY")
        style_pill(self.status_labels["Patient App"], statuses["Patient App"], "● READY")
        style_pill(self.status_labels["Backend API"], statuses["Backend API"], "● HEALTHY")
        style_pill(self.status_labels["AI Service"], statuses["AI Service"], "● HEALTHY")
        style_pill(self.status_labels["Database"], statuses["Database"], "● HEALTHY")

    def update_status_pills(self):
        statuses = self.probe_services()
        if threading.current_thread() is threading.main_thread():
            self.apply_status_pills(statuses)
        else:
            self._ui(lambda s=statuses: self.apply_status_pills(s))

    def start_monitoring(self):
        def monitor_loop():
            while not self._closing:
                if not self.is_busy:
                    self.update_status_pills()
                time.sleep(2.5)

        threading.Thread(target=monitor_loop, daemon=True).start()

    # ── Button Actions ────────────────────────────────────────────────────────
    def handle_launch(self):
        if self.is_busy:
            return

        # Fast-path on main thread if already online
        if (
            self.check_url(FRONTEND_PROBE_URL, timeout=0.8)
            and self.check_url(PATIENT_APP_PROBE_URL, timeout=0.8)
            and self.check_url(BACKEND_HEALTH_PROBE_URL, timeout=0.8)
        ):
            self.append_log("Services are online! Opening Staff UI & Patient Dashboard in browser...")
            self._open_url(FRONTEND_URL)
            time.sleep(0.15)
            self._open_url(PATIENT_APP_URL)
            self.update_status_pills()
            return

        self.is_busy = True
        self._set_launch_button(False, "⏳  Starting Services...")

        def run_launch():
            try:
                self._ensure_wsl_keepalive()
                self.append_log("Starting AyurSutra Docker containers (DB, Backend, From-Scratch AI, Web UIs)...")

                proc = subprocess.run(
                    self._docker_cmd("compose", "up", "-d"),
                    cwd=BASE_DIR,
                    env=os.environ,
                    capture_output=True,
                    text=True,
                    timeout=120,
                    creationflags=NO_WINDOW,
                )
                if proc.returncode != 0:
                    err = (proc.stderr or proc.stdout or "").strip()
                    self.append_log(f"Docker retry after startup check: {err[:200]}")
                    time.sleep(2)
                    proc = subprocess.run(
                        self._docker_cmd("compose", "up", "-d"),
                        cwd=BASE_DIR,
                        env=os.environ,
                        capture_output=True,
                        text=True,
                        timeout=120,
                        creationflags=NO_WINDOW,
                    )
                if proc.returncode != 0:
                    err = (proc.stderr or proc.stdout or "Docker failed to start").strip()
                    self.append_log(f"ERROR starting containers: {err}")
                    self._ui(lambda msg=err: messagebox.showerror("Launch Error", f"Could not start Docker containers:\n\n{msg}"))
                    return

                self.append_log("Waiting for Staff UI (:5179), Patient App (:5180), and Backend (:4100)...")
                ready = False
                for _ in range(45):
                    statuses = self.probe_services()
                    self._ui(lambda s=statuses: self.apply_status_pills(s))
                    if statuses["Frontend"] and statuses["Patient App"] and statuses["Backend API"]:
                        ready = True
                        break
                    time.sleep(1)

                if ready:
                    self.append_log("SUCCESS: All services READY! Opening browsers...")
                else:
                    self.append_log("Services still warming up — opening browser tabs now...")

                opened_fe = self._open_url(FRONTEND_URL)
                time.sleep(0.2)
                opened_pa = self._open_url(PATIENT_APP_URL)
                self.append_log(
                    f"Opened browser -> Staff UI: {FRONTEND_URL} ({'OK' if opened_fe else 'FAILED'}), "
                    f"Patient App: {PATIENT_APP_URL} ({'OK' if opened_pa else 'FAILED'})"
                )
            except subprocess.TimeoutExpired:
                self.append_log("ERROR: Timed out waiting for Docker / WSL to start containers.")
                self._ui(lambda: messagebox.showerror(
                    "Startup Timeout",
                    "Docker / WSL took too long to respond.\nPlease verify WSL / Docker is running and try again.",
                ))
            except Exception as e:
                err_msg = str(e)
                self.append_log(f"ERROR: {err_msg}")
                self._ui(lambda m=err_msg: messagebox.showerror("Launch Error", m))
            finally:
                self.update_status_pills()
                self.is_busy = False
                self._set_launch_button(True)

        threading.Thread(target=run_launch, daemon=True).start()

    def handle_reset_demo(self):
        if self.is_busy:
            return
        self.is_busy = True

        def run_demo():
            try:
                self.append_log("Resetting and seeding demo database (Phase 4)...")
                py_exe = os.path.join(BASE_DIR, ".venv", "Scripts", "python.exe")
                if not os.path.exists(py_exe):
                    py_exe = sys.executable

                proc = subprocess.run(
                    [
                        py_exe,
                        "-c",
                        "from backend.app.db.session import SyncSessionLocal; "
                        "from backend.app.services.demo_service import seed_phase4_demo_data; "
                        "db = SyncSessionLocal(); seed_phase4_demo_data(db); db.commit(); print('OK')",
                    ],
                    cwd=BASE_DIR,
                    env=os.environ,
                    capture_output=True,
                    text=True,
                    timeout=60,
                    creationflags=NO_WINDOW,
                )
                if proc.returncode == 0:
                    self.append_log("SUCCESS: Phase 4 demo data loaded (Sunita Deshmukh, tokens, procedures active).")
                    self._ui(lambda: messagebox.showinfo(
                        "Demo Seeded",
                        "Phase 4 demo dataset successfully loaded!\nYou can now test consultations, vitals, shuddhi, and scheduling.",
                    ))
                else:
                    msg = (proc.stderr or proc.stdout or "").strip()
                    self.append_log(f"Notice: {msg}")
                    self._ui(lambda m=msg: messagebox.showwarning("Seed Notice", m[:400]))
            except Exception as e:
                self.append_log(f"Error seeding demo: {e}")
            finally:
                self.is_busy = False

        threading.Thread(target=run_demo, daemon=True).start()

    def handle_open_docs(self):
        if not self.check_url(BACKEND_HEALTH_PROBE_URL, timeout=0.8):
            messagebox.showwarning("Backend Offline", "Backend (:4100) is currently offline.\nClick 'Launch AyurSutra' first.")
            return
        self.append_log(f"Opening FastAPI documentation: {DOCS_URL}")
        self._open_url(DOCS_URL)

    def handle_open_patient_app(self):
        if not self.check_url(PATIENT_APP_PROBE_URL, timeout=0.8):
            messagebox.showwarning("Patient App Offline", "Patient App (:5180) is currently offline.\nClick 'Launch AyurSutra' first.")
            return
        self.append_log(f"Opening Patient Dashboard: {PATIENT_APP_URL}")
        self._open_url(PATIENT_APP_URL)

    def handle_stop_services(self):
        if self.is_busy:
            return
        self.is_busy = True

        def run_stop():
            try:
                self.append_log("Stopping AyurSutra containers...")
                proc = subprocess.run(
                    self._docker_cmd("compose", "stop"),
                    cwd=BASE_DIR,
                    env=os.environ,
                    capture_output=True,
                    text=True,
                    timeout=45,
                    creationflags=NO_WINDOW,
                )
                if proc.returncode == 0:
                    self.append_log("Containers safely stopped.")
                else:
                    self.append_log(f"Stop warning: {(proc.stderr or proc.stdout or '').strip()}")
                statuses = self.probe_services()
                self._ui(lambda s=statuses: self.apply_status_pills(s))
                self._ui(lambda: messagebox.showinfo("Services Stopped", "AyurSutra containers have been safely paused."))
            except Exception as e:
                self.append_log(f"Error stopping: {e}")
            finally:
                self.is_busy = False

        threading.Thread(target=run_stop, daemon=True).start()


if __name__ == "__main__":
    app = AyurSutraLauncher()
    app.mainloop()
