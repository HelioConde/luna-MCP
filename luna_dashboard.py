"""Luna's local Tk dashboard. No web server, no additional AI provider."""
import os
import sqlite3
import subprocess
import sys
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from pathlib import Path

from luna_bridge import STATE, load_config
from luna_history import recent, stopped, set_stop, clear_stop, read_health, instance_lock

ROOT = Path(__file__).resolve().parent
BG, PANEL, TEXT, MUTED, ACCENT = "#101822", "#172533", "#e4edf5", "#8ea6bd", "#61d5ee"

class Dashboard:
    def __init__(self, root):
        self.root = root
        self.worker = None
        self.capture = None
        root.title("LUNA MCP | ChatGPT Web")
        root.geometry("880x570")
        root.minsize(680, 460)
        root.configure(bg=BG)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", background=PANEL, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Treeview", background=PANEL, fieldbackground=PANEL, foreground=TEXT, rowheight=28)
        style.configure("Treeview.Heading", background="#23384b", foreground=TEXT)
        style.configure("TButton", padding=9)
        style.map("TButton", background=[("active", "#2b4355")])
        header = tk.Frame(root, bg=BG)
        header.pack(fill="x", padx=22, pady=(20, 10))
        tk.Label(header, text="L U N A  /  MCP", font=("Segoe UI", 24, "bold"), fg=ACCENT, bg=BG).pack(anchor="w")
        tk.Label(header, text="Executor Windows  |  ChatGPT Web  |  v0.4", fg=MUTED, bg=BG).pack(anchor="w")
        self.status = tk.StringVar()
        self.summary = tk.StringVar()
        tk.Label(root, textvariable=self.status, fg=ACCENT, bg=BG, font=("Segoe UI", 13, "bold")).pack(anchor="w", padx=22)
        tk.Label(root, textvariable=self.summary, fg=TEXT, bg=BG, wraplength=800, justify="left").pack(anchor="w", padx=22, pady=(4, 10))
        buttons = tk.Frame(root, bg=BG)
        buttons.pack(fill="x", padx=22, pady=(0, 12))
        self.start_button = ttk.Button(buttons, text="Iniciar ponte", command=self.start)
        self.start_button.pack(side="left", padx=(0, 8))
        tk.Button(buttons, text="PARADA DE EMERGENCIA", command=self.stop,
                  bg="#a52e42", fg="white", activebackground="#c43b50", activeforeground="white",
                  relief="flat", padx=12, pady=10).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="Configuracao", command=self.config).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="Log local", command=self.log).pack(side="left", padx=(0, 8))
        self.capture_button = ttk.Button(buttons, text="Capturar PNG", command=self.capture_screen)
        self.capture_button.pack(side="left")
        frame = tk.Frame(root, bg=BG)
        frame.pack(fill="both", expand=True, padx=22, pady=(0, 12))
        tk.Label(frame, text="HISTORICO LOCAL DE TAREFAS", fg=MUTED, bg=BG, font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(0, 8))
        self.tree = ttk.Treeview(frame, columns=("time", "issue", "action", "stage"), show="headings")
        for key, title, width in [("time", "UTC", 220), ("issue", "Issue", 65), ("action", "Acao", 160), ("stage", "Etapa", 145)]:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, minwidth=55)
        bar = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        tk.Label(root, text="Parar a ponte nao fecha programas ja abertos. Dados e historico ficam no PC.",
                 fg=MUTED, bg=BG, wraplength=800).pack(anchor="w", padx=22, pady=(0, 14))
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh()

    def start(self):
        if self.worker and self.worker.poll() is None:
            return
        try:
            load_config(STATE / "config.json")
            STATE.mkdir(parents=True, exist_ok=True)
            with instance_lock(STATE):
                if stopped(STATE):
                    if not messagebox.askyesno("Liberar parada", "Liberar a parada de emergencia e iniciar a ponte?"):
                        return
                    clear_stop(STATE)
            with (STATE / "worker.log").open("w", encoding="utf-8") as log:
                self.worker = subprocess.Popen(
                    [sys.executable, "-u", str(ROOT / "luna_bridge.py"), "--unattended"],
                    cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                    shell=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except (OSError, ValueError, RuntimeError) as exc:
            messagebox.showerror("Luna", "Falha ao iniciar. Confira a configuracao local. " + type(exc).__name__)

    def stop(self):
        try:
            set_stop(STATE)
            if self.capture and self.capture.poll() is None:
                self.capture.terminate()
            if self.worker and self.worker.poll() is None:
                self.worker.terminate()
        except OSError:
            messagebox.showerror("Luna", "Nao foi possivel gravar a parada. Encerre a ponte no terminal.")

    def capture_screen(self):
        if self.capture and self.capture.poll() is None:
            return
        if stopped(STATE):
            messagebox.showwarning("Luna", "Parada de emergencia ativa.")
            return
        try:
            cfg = load_config(STATE / "config.json")
            if not cfg.get("windows_mcp", {}).get("enabled"):
                messagebox.showinfo("Luna", "Configure Windows MCP primeiro.")
                return
            if not messagebox.askyesno("Captura local", "Capturar a tela principal inteira? Feche antes senhas, mensagens e dados privados. O arquivo fica no PC e nao sera enviado ao GitHub."):
                return
            output = filedialog.asksaveasfilename(title="Salvar captura local", defaultextension=".png", filetypes=[("PNG", "*.png")])
            if not output:
                return
            if Path(output).exists():
                messagebox.showwarning("Luna", "Escolha um arquivo novo para evitar sobrescrever.")
                return
            with (STATE / "capture.log").open("w", encoding="utf-8") as log:
                self.capture = subprocess.Popen(
                    [sys.executable, "-u", str(ROOT / "luna_windows.py"), "--capture-local", output],
                    cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                    shell=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self.root.after(400, self.check_capture)
        except (OSError, ValueError, RuntimeError):
            messagebox.showerror("Luna", "Falha ao iniciar captura. Confira a configuracao.")

    def check_capture(self):
        if self.capture is None:
            return
        code = self.capture.poll()
        if code is None:
            self.root.after(400, self.check_capture)
        else:
            self.capture = None
            if code == 0:
                messagebox.showinfo("Luna", "PNG salvo no caminho escolhido. Nenhuma imagem foi enviada.")
            else:
                messagebox.showwarning("Luna", "Captura nao confirmada. Consulte capture.log na pasta local.")

    def config(self):
        path = STATE / "config.json"
        if not path.exists():
            messagebox.showinfo("Configuracao", "Execute configurar.ps1 primeiro.")
            return
        self.open_local(path)

    def log(self):
        path = STATE / "worker.log"
        if not path.exists():
            messagebox.showinfo("Log", "Inicie a ponte pelo painel primeiro.")
            return
        self.open_local(path)

    def open_local(self, path):
        if os.name != "nt":
            messagebox.showinfo("Arquivo local", str(path))
            return
        try:
            subprocess.Popen([str(Path(os.environ["WINDIR"]) / "System32" / "notepad.exe"), str(path)], shell=False)
        except (OSError, KeyError):
            messagebox.showerror("Luna", "Nao foi possivel abrir o arquivo.")

    def refresh(self):
        running = self.worker is not None and self.worker.poll() is None
        self.capture_button.configure(state="disabled" if stopped(STATE) or (self.capture and self.capture.poll() is None) else "normal")
        self.start_button.configure(state="disabled" if running else "normal")
        if stopped(STATE):
            self.status.set("PARADA ATIVA")
        elif running:
            health = read_health(STATE, self.worker.pid)
            self.status.set({
                "connected": "ONLINE | Consulta a fila privada confirmada",
                "error": "FALHA DE CONEXAO | Consulte o log",
                "stale": "AGUARDANDO | Ultima consulta desatualizada",
            }.get(health, "INICIANDO | Conexao ainda nao confirmada"))
        elif self.worker is not None:
            self.status.set("PONTE ENCERRADA | Consulte o log")
        else:
            self.status.set("PAINEL PRONTO | Nenhuma ponte iniciada por este painel")
        try:
            cfg = load_config(STATE / "config.json")
            self.summary.set("Fila configurada | %d projetos | %d apps | %d apps pre-autorizados" %
                             (len(cfg.get("projects", {})), len(cfg.get("apps", {})), len(cfg.get("unattended_apps", []))))
        except (OSError, ValueError, TypeError):
            self.summary.set("Configuracao ausente ou invalida. Execute configurar.ps1.")
        try:
            rows = recent(STATE)
            if rows != getattr(self, "_last_rows", None):
                self.tree.delete(*self.tree.get_children())
                for row in rows:
                    self.tree.insert("", "end", values=row)
                self._last_rows = rows
        except (OSError, sqlite3.Error):
            pass
        self.root.after(1500, self.refresh)

    def close(self):
        if (self.worker and self.worker.poll() is None) or (self.capture and self.capture.poll() is None):
            if not messagebox.askyesno("Fechar Luna", "Encerrar a ponte ou captura iniciada pelo painel e fechar?"):
                return
            self.stop()
        self.root.destroy()

def main():
    root = tk.Tk()
    Dashboard(root)
    root.mainloop()

if __name__ == "__main__":
    main()
