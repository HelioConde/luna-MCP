"""Luna's local Tk dashboard. No web server, no additional AI provider."""
import os
import luna_workspace as workspace
import luna_transfer as transfer
import luna_selftest as selftest
import luna_media_selftest as media_selftest
import luna_update_resume as update_resume
import luna_update_audit as update_audit
import luna_graphics as graphics
import time
import argparse
import json
import sqlite3
import subprocess
import sys
import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from pathlib import Path

from luna_bridge import STATE, VERSION, load_config
from luna_history import recent, stopped, set_stop, clear_stop, read_health, instance_lock, update_paused, request_update_pause, clear_update_pause
from luna_history_summary import stage_label, summarize_recent
from luna_dashboard_visual import draw_connection_core, CORE_BACKGROUND
from luna_visual_audit import audit_dashboard, CONTROL_LABELS, format_layout_findings

from luna_update import enabled as auto_enabled, enable as auto_enable, disable as auto_disable
from luna_review import (enabled as review_enabled, enable as review_enable,
                         disable as review_disable, supported as review_supported,
                         read_state as review_state)

ROOT = Path(__file__).resolve().parent
BG, PANEL, TEXT, MUTED, ACCENT = "#101822", "#172533", "#e4edf5", "#8ea6bd", "#61d5ee"

class Dashboard:
    def __init__(self, root):
        self.root = root
        self.worker = None
        self.capture = None
        self.update_process = None
        self.update_phase = None
        self.update_target = None
        self.resume_worker = False
        self.update_workspace_root = None
        self.exit_code = 0
        workspace.revoke(STATE)
        transfer.revoke(STATE)
        graphics.revoke(STATE)
        try:
            with instance_lock(STATE):
                clear_update_pause(STATE)
        except (OSError, RuntimeError):
            pass
        root.title("LUNA MCP | ChatGPT Web")
        root.geometry("880x720")
        root.minsize(760, 590)
        root.configure(bg=BG)
        style = ttk.Style(root)
        style.theme_use("clam")
        style.configure(".", background=PANEL, foreground=TEXT, font=("Segoe UI", 10))
        style.configure("Treeview", background="#12202e", fieldbackground="#12202e",
                        foreground=TEXT, rowheight=31, bordercolor="#264157",
                        lightcolor="#264157", darkcolor="#264157")
        style.map("Treeview", background=[("selected", "#20546b")],
                  foreground=[("selected", "#ffffff")])
        style.configure("Treeview.Heading", background="#1a3447", foreground=ACCENT,
                        font=("Segoe UI", 10, "bold"), padding=(10, 8),
                        bordercolor="#264157", lightcolor="#264157", darkcolor="#264157")
        style.configure("TButton", padding=(12, 9), background="#1a3043", foreground=TEXT,
                        bordercolor="#36556e", lightcolor="#1a3043", darkcolor="#1a3043",
                        focuscolor=ACCENT)
        style.map("TButton",
                  background=[("disabled", PANEL), ("pressed", "#19465d"), ("active", "#2d4962")],
                  foreground=[("disabled", MUTED), ("!disabled", TEXT)],
                  bordercolor=[("disabled", "#304354"), ("focus", ACCENT), ("active", "#6487a3")])
        # The visual core mirrors the existing bridge status, not microphone
        # activity or ChatGPT connectivity. No additional polling or timers.
        style.configure("Card.TCheckbutton", background=PANEL, foreground=TEXT,
                        font=("Segoe UI", 10))
        style.map("Card.TCheckbutton", background=[("active", "#23384b"), ("!active", PANEL)],
                  foreground=[("disabled", MUTED), ("!disabled", TEXT)])
        header = tk.Frame(root, bg=CORE_BACKGROUND, highlightthickness=1,
                          highlightbackground="#315064")
        header.pack(fill="x", padx=22, pady=(14, 12))
        self.core_canvas = tk.Canvas(header, width=112, height=112, bg=CORE_BACKGROUND,
                                     highlightthickness=0, takefocus=0)
        self.core_canvas.pack(side="left", padx=(12, 8), pady=8)
        connection_card = tk.Frame(header, bg=CORE_BACKGROUND)
        connection_card.pack(side="left", fill="both", expand=True, padx=(4, 14), pady=10)
        brand_row = tk.Frame(connection_card, bg=CORE_BACKGROUND)
        brand_row.pack(anchor="w")
        tk.Label(brand_row, text="LUNA", font=("Segoe UI", 24, "bold"),
                 fg=TEXT, bg=CORE_BACKGROUND).pack(side="left")
        tk.Label(brand_row, text="MCP", font=("Segoe UI", 10, "bold"),
                 fg=ACCENT, bg="#173849", padx=9, pady=3).pack(side="left", padx=(10, 0))
        tk.Label(connection_card, text="Assistente Windows  |  ChatGPT Web  |  v" + VERSION,
                 fg=MUTED, bg=CORE_BACKGROUND).pack(anchor="w")
        self.status = tk.StringVar()
        self.summary = tk.StringVar()
        self.connection_label = tk.Label(connection_card, textvariable=self.status,
                                         font=("Segoe UI", 12, "bold"), fg=MUTED,
                                         bg=CORE_BACKGROUND, wraplength=520, justify="left")
        self.connection_label.pack(anchor="w", pady=(8, 3))
        tk.Label(connection_card, textvariable=self.summary, fg=TEXT, bg=CORE_BACKGROUND,
                 wraplength=520, justify="left").pack(anchor="w")
        self._core_phase = 0
        self.status.trace_add("write", self.refresh_connection_core)
        self.refresh_connection_core()
        buttons = tk.Frame(root, bg=BG)
        buttons.pack(fill="x", padx=22, pady=(0, 12))
        self.start_button = ttk.Button(buttons, text="Iniciar ponte", command=self.start)
        self.start_button.pack(side="left", padx=(0, 8))
        self.stop_button = tk.Button(buttons, text="PARADA DE EMERGENCIA", command=self.stop,
                                     bg="#a52e42", fg="white", activebackground="#c43b50", activeforeground="white",
                                     relief="flat", padx=12, pady=10)
        self.stop_button.pack(side="left", padx=(0, 8))
        self.config_button = ttk.Button(buttons, text="Configuracao", command=self.config)
        self.config_button.pack(side="left", padx=(0, 8))
        self.log_button = ttk.Button(buttons, text="Log local", command=self.log)
        self.log_button.pack(side="left", padx=(0, 8))
        self.capture_button = ttk.Button(buttons, text="Capturar PNG", command=self.capture_screen)
        self.capture_button.pack(side="left")
        update_row = tk.Frame(root, bg=PANEL, highlightthickness=1, highlightbackground="#263f51")
        update_row.pack(fill="x", padx=22, pady=(0, 5))
        self.auto_var = tk.BooleanVar(value=auto_enabled(STATE))
        self.auto_button = ttk.Checkbutton(update_row, text="Atualizacao automatica", variable=self.auto_var,
                                           command=self.toggle_auto, style="Card.TCheckbutton")
        self.auto_button.pack(side="left", padx=(10, 8), pady=4)
        self.check_button = ttk.Button(update_row, text="Verificar agora", command=self.check_update)
        self.check_button.pack(side="left", padx=(0, 10), pady=4)
        self.update_text = tk.StringVar(value="Atualizador pronto")
        tk.Label(update_row, textvariable=self.update_text, fg=MUTED, bg=PANEL,
                 wraplength=350, justify="left", anchor="w").pack(side="left", fill="x", expand=True, padx=(0, 10))
        review_row = tk.Frame(root, bg=PANEL, highlightthickness=1, highlightbackground="#263f51")
        review_row.pack(fill="x", padx=22, pady=(0, 5))
        self.review_var = tk.BooleanVar(value=review_enabled(STATE))
        self.review_button = ttk.Checkbutton(review_row, text="Melhorias automaticas", variable=self.review_var, command=self.toggle_review, style="Card.TCheckbutton")
        self.review_button.pack(side="left", padx=(10, 12), pady=5)
        self.review_text = tk.StringVar(value="Desativadas")
        tk.Label(review_row, textvariable=self.review_text, fg=MUTED, bg=PANEL, wraplength=500,
                 justify="left", anchor="w").pack(side="left", fill="x", expand=True, padx=(0, 10))
        workspace_row = tk.Frame(root, bg=PANEL, highlightthickness=1, highlightbackground="#263f51")
        workspace_row.pack(fill="x", padx=22, pady=(0, 5))
        self.workspace_var = tk.BooleanVar(value=False)
        self.workspace_button = ttk.Checkbutton(workspace_row, text="Acesso ampliado (enquanto ativo)", variable=self.workspace_var, command=self.toggle_workspace, style="Card.TCheckbutton")
        self.workspace_button.pack(side="left", padx=(10, 12), pady=5)
        self.workspace_text = tk.StringVar(value="Desativado")
        tk.Label(workspace_row, textvariable=self.workspace_text, fg=ACCENT, bg=PANEL, wraplength=460,
                 justify="left", anchor="w").pack(side="left", fill="x", expand=True, padx=(0, 10))
        graphics_row = tk.Frame(root, bg=PANEL, highlightthickness=1, highlightbackground="#263f51")
        graphics_row.pack(fill="x", padx=22, pady=(0, 5))
        self.graphics_var = tk.BooleanVar(value=False)
        self.graphics_button = ttk.Checkbutton(
            graphics_row, text="Controle total da tela (5 min)",
            variable=self.graphics_var, command=self.toggle_graphics, style="Card.TCheckbutton")
        self.graphics_button.pack(side="left", padx=(10, 12), pady=5)
        self.graphics_text = tk.StringVar(value="Desativado | Requer autorizacao local especifica")
        tk.Label(graphics_row, textvariable=self.graphics_text, fg=ACCENT, bg=PANEL,
                 wraplength=450, justify="left", anchor="w").pack(side="left", fill="x", expand=True, padx=(0, 10))
        transfer_row = tk.Frame(root, bg=BG)
        transfer_row.pack(fill="x", padx=22, pady=(0, 10))
        self.offer_button = ttk.Button(transfer_row, text="Oferecer arquivo", command=lambda: self.start_transfer("send"))
        self.offer_button.pack(side="left", padx=(0, 8))
        self.receive_button = ttk.Button(transfer_row, text="Receber arquivo", command=lambda: self.start_transfer("receive"))
        self.receive_button.pack(side="left", padx=(0, 8))
        self.cancel_button = ttk.Button(transfer_row, text="Cancelar transferencia", command=self.cancel_transfer)
        self.cancel_button.pack(side="left")
        self.transfer_text = tk.StringVar(value="Nenhum arquivo autorizado")
        tk.Label(root, textvariable=self.transfer_text, fg=ACCENT, bg=BG, wraplength=800, justify="left").pack(anchor="w", padx=22, pady=(0, 4))
        self.selftest_text = tk.StringVar(value="Autoteste: requer acesso ampliado ativo")
        tk.Label(root, textvariable=self.selftest_text, fg=MUTED, bg=BG, wraplength=800, justify="left").pack(anchor="w", padx=22, pady=(0, 4))
        self.media_text = tk.StringVar(value="Autoteste PNG: requer acesso ampliado ativo")
        tk.Label(root, textvariable=self.media_text, fg=MUTED, bg=BG, wraplength=800, justify="left").pack(anchor="w", padx=22, pady=(0, 10))
        audit_row = tk.Frame(root, bg=PANEL)
        audit_row.pack(fill="x", padx=22, pady=(0, 6))
        self.audit_var = tk.BooleanVar(value=False)
        self.audit_report = None
        self.audit_preview = None
        self.audit_toggle = ttk.Checkbutton(audit_row, text="Auditoria visual local",
                                             variable=self.audit_var, command=self.toggle_visual_audit,
                                             style="Card.TCheckbutton")
        self.audit_toggle.pack(side="left", padx=(8, 8), pady=3)
        self.audit_view = ttk.Button(audit_row, text="Ver relatório", command=self.show_visual_audit,
                                     state="disabled")
        self.audit_view.pack(side="left", padx=(0, 8), pady=3)
        self.audit_text = tk.StringVar(value="Desativada | Sem envio")
        tk.Label(audit_row, textvariable=self.audit_text, bg=PANEL, fg=MUTED,
                 justify="left", anchor="w").pack(side="left", fill="x", expand=True)
        frame = tk.Frame(root, bg=BG)
        frame.pack(fill="both", expand=True, padx=22, pady=(0, 12))
        self.history_text = tk.StringVar(value="Histórico local | Aguardando leitura")
        tk.Label(frame, textvariable=self.history_text, fg=MUTED, bg=BG,
                 font=("Segoe UI", 10, "bold"), wraplength=650, justify="left").pack(anchor="w", pady=(0, 8))
        self.tree = ttk.Treeview(frame, columns=("time", "issue", "action", "stage"), show="headings")
        for key, title, width in [("time", "UTC", 195), ("issue", "Issue", 65), ("action", "Ação", 140), ("stage", "Etapa", 275)]:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, minwidth=55)
        bar = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        self.tree.pack(fill="both", expand=True)
        tk.Label(root, text="Parar a ponte nao fecha programas ja abertos. Dados e historico ficam no PC.",
                 fg=MUTED, bg=BG, wraplength=800).pack(anchor="w", padx=22, pady=(0, 14))
        self.audit_widgets = {
            "core": self.core_canvas, "connection": self.connection_label,
            "start": self.start_button, "stop": self.stop_button,
            "config": self.config_button, "log": self.log_button,
            "capture": self.capture_button, "auto": self.auto_button,
            "check": self.check_button, "review": self.review_button,
            "workspace": self.workspace_button, "graphics": self.graphics_button,
            "offer": self.offer_button, "receive": self.receive_button,
            "cancel": self.cancel_button, "audit_toggle": self.audit_toggle,
            "audit_view": self.audit_view, "history": self.tree,
        }
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.refresh()
        root.after(1200, self.periodic_update)

    def refresh_connection_core(self, *_):
        """Redraw only on existing status updates; no simulated AI activity."""
        color, self._core_phase = draw_connection_core(
            self.core_canvas, self.status.get(), self._core_phase)
        self.connection_label.configure(fg=color)

    def clear_visual_audit(self):
        self.audit_var.set(False)
        self.audit_report = None
        self.audit_text.set("Desativada | Sem envio")
        self.audit_view.configure(state="disabled")
        if self.audit_preview is not None:
            try:
                self.audit_preview.destroy()
            except tk.TclError:
                pass
            self.audit_preview = None

    def toggle_visual_audit(self):
        if not self.audit_var.get():
            self.clear_visual_audit()
            return
        if (self.update_phase is not None or self.status.get() == "PARADA ATIVA"
                or not messagebox.askyesno("Auditoria visual local",
                    "Medir somente as posições e dimensões dos controles da janela LUNA "
                    "durante esta sessão? O relatório e o esquema ficam em memória. "
                    "Não são capturados pixels da tela, textos dinâmicos nem arquivos; "
                    "nada é enviado. Desmarque para descartar o relatório.")):
            self.clear_visual_audit()
            return
        self.refresh_visual_audit()

    def refresh_visual_audit(self):
        if not self.audit_var.get():
            return
        if self.update_phase is not None or self.status.get() == "PARADA ATIVA":
            self.clear_visual_audit()
            return
        try:
            # Only preselected child-widget geometry: never the screen, text,
            # configuration, history values, paths, or other applications.
            report = audit_dashboard(self.root, self.audit_widgets)
        except (tk.TclError, ValueError):
            self.audit_report = None
            self.audit_text.set("Layout indisponível | Sem envio")
            self.audit_view.configure(state="disabled")
            if self.audit_preview is not None:
                try:
                    self.audit_preview.destroy()
                except tk.TclError:
                    pass
                self.audit_preview = None
            return
        self.audit_report = report
        self.audit_text.set("Relatório local | %d alertas | Sem envio" % len(report["findings"]))
        self.audit_view.configure(state="normal")

    def show_visual_audit(self):
        report = self.audit_report
        if not self.audit_var.get() or report is None:
            return
        # A static, sanitized diagram of the measured arrangement. It is not
        # a screenshot; names are fixed labels and no dynamic text is read.
        if self.audit_preview is not None:
            try:
                self.audit_preview.destroy()
            except tk.TclError:
                pass
        preview = self.audit_preview = tk.Toplevel(self.root)
        preview.title("LUNA | Esquema visual local (sem envio)")
        preview.configure(bg=BG)
        preview.geometry("760x660")
        tk.Label(preview, text="Esquema do painel no momento da abertura — sem pixels da tela",
                 bg=BG, fg=TEXT, font=("Segoe UI", 11, "bold")).pack(pady=8)
        width, height = report["viewport"]
        scale = min(680 / width, 340 / height)
        canvas = tk.Canvas(preview, width=int(width * scale) + 2,
                           height=int(height * scale) + 2, bg=CORE_BACKGROUND,
                           highlightthickness=1, highlightbackground="#315064")
        canvas.pack(padx=12, pady=(0, 8))
        for control in report["controls"]:
            bounds = control["bounds"]
            if bounds is None:
                continue
            x, y, w, h = bounds
            x1, y1 = max(0, x), max(0, y)
            x2, y2 = min(width, x + w), min(height, y + h)
            if x2 <= x1 or y2 <= y1:
                continue
            coords = (x1 * scale, y1 * scale, x2 * scale, y2 * scale)
            canvas.create_rectangle(*coords, outline=ACCENT, fill="#173849")
            if (x2 - x1) * scale >= 75 and (y2 - y1) * scale >= 12:
                canvas.create_text(coords[0] + 3, (coords[1] + coords[3]) / 2,
                                   text=CONTROL_LABELS[control["id"]], fill=TEXT,
                                   font=("Segoe UI", 7), anchor="w")
        report_area = tk.Frame(preview, bg=PANEL)
        report_area.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        scrollbar = ttk.Scrollbar(report_area, orient="vertical")
        scrollbar.pack(side="right", fill="y")
        text = tk.Text(report_area, bg=PANEL, fg=TEXT, wrap="word", height=12,
                       yscrollcommand=scrollbar.set)
        text.pack(side="left", fill="both", expand=True)
        scrollbar.configure(command=text.yview)
        text.insert("1.0", format_layout_findings(report["findings"]) +
                    "\n\nDados geométricos (JSON)\n" +
                    json.dumps(report, ensure_ascii=False, indent=2))
        text.configure(state="disabled")

    def toggle_auto(self):
        try:
            if self.auto_var.get():
                if not messagebox.askyesno("Atualizacoes Luna", "Permitir atualizacoes automaticas do codigo da branch main do repositorio oficial, apos testes aprovados? A Luna reiniciara quando estiver seguro. Ative apenas se voce confia em quem tem acesso de escrita ao repositorio."):
                    self.auto_var.set(False)
                    return
                auto_enable(STATE)
                self.check_update()
            else:
                auto_disable(STATE)
                self.update_text.set("Atualizacao automatica desativada")
        except OSError:
            self.auto_var.set(auto_enabled(STATE))
            messagebox.showerror("Luna", "Nao foi possivel alterar a preferencia local.")

    def toggle_review(self):
        try:
            if self.review_var.get():
                cfg = load_config(STATE / "config.json")
                if not review_supported(cfg):
                    self.review_var.set(False)
                    messagebox.showwarning("Melhorias Luna", "A tarefa do ChatGPT esta vinculada a fila privada HelioConde/luna-control.")
                    return
                if not auto_enabled(STATE):
                    self.review_var.set(False)
                    messagebox.showwarning("Melhorias Luna", "Habilite primeiro Atualizacao automatica.")
                    return
                if not messagebox.askyesno("Autorizar melhorias automaticas",
                    "Permitir ao ChatGPT receber diagnosticos limitados e preparar, testar e publicar melhorias na propria Luna sem nova confirmacao? "
                    "O atualizador podera instala-las. Sem acesso a arquivos pessoais ou outros projetos por este modo. "
                    "Desmarque para suspender novos pedidos; a autorizacao remota vence em ate 5 minutos. Mudancas ja publicadas nao sao desfeitas."):
                    self.review_var.set(False)
                    return
                review_enable(STATE)
            else:
                review_disable(STATE)
        except (OSError, ValueError):
            self.review_var.set(review_enabled(STATE))
            messagebox.showerror("Luna", "Nao foi possivel alterar a preferencia de melhorias.")

    def toggle_workspace(self):
        if not self.workspace_var.get():
            try:
                workspace.revoke(STATE)
            except OSError:
                messagebox.showerror("Luna", "Nao foi possivel revogar. Use a parada de emergencia.")
            return
        try:
            if not self.worker or self.worker.poll() is not None or self.update_phase is not None or stopped(STATE):
                raise workspace.WorkspaceError("Inicie a ponte e aguarde a manutencao.")
            worker_pid = self.worker.pid
            cfg = load_config(STATE / "config.json")
            if not workspace.supported(cfg):
                raise workspace.WorkspaceError("O acesso ampliado exige a fila privada vinculada e o ID de autor verificado.")
            choice = messagebox.askyesnocancel("Escopo do acesso",
                "Autorizar arquivos acessiveis no disco local C: inteiro?\n\n"
                "Sim: disco C: (com exclusoes de seguranca).\n"
                "Nao: escolher uma pasta especifica.\n"
                "Cancelar: manter desativado.")
            if choice is None:
                self.workspace_var.set(False)
                return
            chosen = "C:/" if choice else filedialog.askdirectory(title="Escolher pasta autorizada", mustexist=True)
            if not chosen:
                self.workspace_var.set(False)
                return
            path = workspace.validate_root(chosen, STATE)
            if not messagebox.askyesno("Autorizar acesso ampliado",
                "Sem prazo fixo: enquanto esta caixa estiver marcada e o painel e a ponte estiverem ativos, "
                "o ChatGPT podera listar, ler, criar e editar arquivos de texto no local autorizado, sem nova confirmacao a cada acao. "
                "Pedidos e respostas ficam na fila privada GitHub. Evite dados pessoais e segredos; os filtros nao identificam todos. "
                "Diretorios protegidos, terminal livre e exclusao continuam bloqueados. Desmarcar, fechar, parar ou reiniciar manualmente revoga o acesso. "
                "Uma atualizacao automatica bem-sucedida podera restaurar este mesmo escopo durante a retomada do painel; a autorizacao nao sobrevive a um encerramento normal. "
                "Acoes ja efetuadas nao serao desfeitas.\n\nLocal autorizado: " + str(path)):
                self.workspace_var.set(False)
                return
            if not self.worker or self.worker.pid != worker_pid or self.worker.poll() is not None or self.update_phase is not None:
                raise workspace.WorkspaceError("A ponte mudou. Ative novamente.")
            workspace.create_session(STATE, path, worker_pid)
            self.workspace_var.set(True)
        except (OSError, ValueError) as exc:
            self.workspace_var.set(False)
            messagebox.showerror("Acesso ampliado", str(exc) if isinstance(exc, workspace.WorkspaceError) else "Nao foi possivel ativar.")

    def toggle_graphics(self):
        if not self.graphics_var.get():
            try:
                graphics.revoke(STATE)
            except OSError:
                messagebox.showerror("Controle da tela", "Falha ao revogar. Use a parada de emergencia.")
            return
        try:
            if (not self.worker or self.worker.poll() is not None or self.update_phase is not None
                    or stopped(STATE)):
                raise graphics.GraphicsError("Inicie a ponte e aguarde a manutencao.")
            pid = self.worker.pid
            cfg = load_config(STATE / "config.json")
            if not graphics.supported(cfg):
                raise graphics.GraphicsError("O controle requer fila privada e autor verificado.")
            if not messagebox.askyesno("Autorizar controle TOTAL da tela",
                "Autorizar o ChatGPT a mover o mouse e clicar em QUALQUER ponto visivel da sua tela, "
                "incluindo desktop, barra de tarefas e janelas de todos os programas, e a digitar "
                "na janela em foco? Isso pode acionar botoes com efeitos reais (inclusive apagar "
                "arquivos ou confirmar operacoes). Nao exige autorizar o acesso a arquivos. "
                "Duracao maxima: 5 minutos. Desmarcar, fechar a Luna, atualizar ou usar PARADA DE "
                "EMERGENCIA revoga. Nunca digite senhas ou dados privados: o texto enviado "
                "permanece na fila privada GitHub. O Windows ainda pode bloquear telas protegidas. "
                "Atalhos de sistema e comandos livres nao estao habilitados.\n\n"
                "Deseja autorizar agora?"):
                self.graphics_var.set(False)
                return
            if (not self.worker or self.worker.pid != pid or self.worker.poll() is not None
                    or self.update_phase is not None or stopped(STATE)):
                raise graphics.GraphicsError("A ponte mudou. Autorize novamente.")
            graphics.grant(STATE, cfg, pid)
            self.graphics_var.set(True)
        except (OSError, ValueError) as exc:
            self.graphics_var.set(False)
            messagebox.showerror("Controle da tela",
                str(exc) if isinstance(exc, graphics.GraphicsError)
                else "Nao foi possivel ativar o controle.")

    def start_transfer(self, mode):
        try:
            if not self.worker or self.worker.poll() is not None or self.update_phase is not None or stopped(STATE):
                raise transfer.TransferError("Inicie a ponte e aguarde a manutencao.")
            pid = self.worker.pid
            if not workspace.supported(load_config(STATE / "config.json")):
                raise transfer.TransferError("Transferencia exige a fila privada vinculada.")
            kinds = [("Imagens e documentos", "*.png *.jpg *.jpeg *.webp *.gif *.pdf *.txt *.md *.csv *.json")]
            path = (filedialog.askopenfilename(title="Escolha UM arquivo para oferecer", filetypes=kinds)
                    if mode == "send" else filedialog.asksaveasfilename(title="Escolha um arquivo novo para receber", filetypes=kinds, defaultextension=".png"))
            if not path:
                return
            direction = "enviar esta copia ao ChatGPT" if mode == "send" else "receber neste novo arquivo"
            if not messagebox.askyesno("Autorizar transferencia", 
                "Permitir " + direction + "?\n\n" + str(path) +
                "\n\nLimite: 1 MiB. Dados passam pela fila privada GitHub e podem permanecer no historico; nunca envie senhas ou segredos. "
                "Nao sobrescreve arquivos nem executa conteudo. Cancela a oferta anterior. Fechar ou parar revoga a autorizacao."):
                return
            if not self.worker or self.worker.pid != pid or self.worker.poll() is not None or self.update_phase is not None:
                raise transfer.TransferError("A ponte mudou. Autorize novamente.")
            transfer.prepare(STATE, mode, path, pid)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Transferencia", str(exc) if isinstance(exc, transfer.TransferError) else "Nao foi possivel autorizar o arquivo.")

    def cancel_transfer(self):
        try:
            transfer.revoke(STATE)
        except OSError:
            messagebox.showerror("Transferencia", "Nao foi possivel cancelar. Use a parada de emergencia.")

    def periodic_update(self):
        if auto_enabled(STATE) and not stopped(STATE):
            self.check_update()
        self.root.after(600000, self.periodic_update)

    def check_update(self):
        if self.update_phase is not None:
            return
        if stopped(STATE):
            self.update_text.set("Parada ativa: atualizacao suspensa")
            return
        self.launch_update(None)

    def launch_update(self, target):
        try:
            args = [sys.executable, str(ROOT / "luna_update.py")]
            if target is not None:
                args += ["--apply", target]
            self.update_process = subprocess.Popen(args, cwd=str(ROOT), stdin=subprocess.DEVNULL,
                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, encoding="utf-8",
                errors="replace", shell=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            self.update_phase = "apply" if target else "check"
            if target:
                graphics.revoke(STATE)
                self.graphics_var.set(False)
            self.update_text.set("Aplicando atualizacao..." if target else "Consultando GitHub...")
            self.root.after(500, self.poll_update)
        except (OSError, ValueError):
            self.finish_update("Falha ao iniciar atualizador")

    def poll_update(self):
        proc = self.update_process
        if proc is None:
            return
        if proc.poll() is None:
            self.root.after(500, self.poll_update)
            return
        try:
            output, _ = proc.communicate()
            result = json.loads(output)
        except (OSError, ValueError):
            result = {"stage":"blocked", "reason":"Resposta invalida do atualizador"}
        self.update_process = None
        stage = result.get("stage")
        if self.update_phase == "check" and stage == "available":
            if not auto_enabled(STATE):
                self.finish_update("Nova versao disponivel; habilite atualizacao automatica")
                return
            if stopped(STATE):
                self.finish_update("Parada ativa: atualizacao suspensa")
                return
            self.update_target = result.get("target")
            self.update_phase = "waiting"
            self.update_workspace_root = None
            if self.worker and self.worker.poll() is None and self.workspace_var.get():
                current_session = workspace.active(STATE, self.worker.pid)
                if current_session:
                    self.update_workspace_root = current_session["root"]
            try:
                workspace.revoke(STATE)
                transfer.revoke(STATE)
            except OSError:
                self.finish_update("Nao foi possivel revogar acesso ampliado")
                return
            self.resume_worker = bool(self.worker and self.worker.poll() is None)
            self.update_text.set("Nova versao aprovada; aguardando tarefas terminarem")
            if self.resume_worker:
                try:
                    request_update_pause(STATE)
                except OSError:
                    self.finish_update("Nao foi possivel pausar a ponte")
                    return
            self.root.after(500, self.wait_for_idle)
            return
        if stage == "updated":
            self.finish_update("Atualizada: " + str(result.get("current", ""))[:8], restart=True)
        elif stage == "current":
            self.finish_update("Luna atualizada")
        elif stage == "waiting_ci":
            self.finish_update("Nova versao aguardando testes aprovados")
        else:
            self.finish_update("Bloqueada: " + str(result.get("reason", "falha de verificacao"))[:180])

    def wait_for_idle(self):
        if self.worker and self.worker.poll() is None:
            self.root.after(500, self.wait_for_idle)
            return
        if self.capture and self.capture.poll() is None:
            self.root.after(500, self.wait_for_idle)
            return
        if stopped(STATE) or not auto_enabled(STATE):
            self.finish_update("Atualizacao cancelada")
            return
        self.launch_update(self.update_target)

    def finish_update(self, message, restart=False):
        self.update_text.set(message)
        try:
            STATE.mkdir(parents=True, exist_ok=True)
            from luna_history import utc_now
            with (STATE / "update.log").open("a", encoding="utf-8") as f:
                f.write(utc_now() + " " + message.replace("\\n", " ") + "\\n")
        except OSError:
            pass
        if self.resume_worker:
            try:
                clear_update_pause(STATE)
            except OSError:
                self.update_text.set("Manutencao bloqueada: nao foi possivel liberar a pausa")
                self.resume_worker = False
                restart = False
        resume = self.resume_worker and not stopped(STATE)
        self.resume_worker = False
        self.update_target = None
        self.update_phase = None
        if restart:
            # Graphical control NEVER survives an update, even if workspace does.
            graphics.revoke(STATE)
            # Only an updater-confirmed successful restart may carry a one-use
            # workspace scope. Ordinary restarts have no access handoff.
            try:
                update_resume.discard(STATE)
                if resume and self.update_workspace_root and auto_enabled(STATE) and not stopped(STATE):
                    update_resume.prepare(STATE, self.update_workspace_root)
                    update_audit.write(STATE, "handoff_prepared")
                else:
                    update_audit.write(STATE, "no_handoff")
            except (OSError, ValueError):
                try:
                    update_audit.write(STATE, "reauthorization_required")
                except OSError:
                    pass
                self.update_text.set("Atualizada; autorize o acesso ampliado novamente")
            self.exit_code = 76 if resume else 75
            self.root.destroy()
        elif resume:
            self.start()
        self.update_workspace_root = None

    def start(self):
        if self.update_phase is not None or (self.worker and self.worker.poll() is None):
            return
        try:
            load_config(STATE / "config.json")
            STATE.mkdir(parents=True, exist_ok=True)
            with instance_lock(STATE):
                workspace.revoke(STATE)
                transfer.revoke(STATE)
                graphics.revoke(STATE)
                clear_update_pause(STATE)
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

    def start_after_update(self, scope):
        """Only invoked by the launcher after a successful update exit code."""
        self.start()
        if not scope:
            last = update_audit.read(STATE)
            if last and last["result"] == "handoff_prepared":
                try:
                    update_audit.write(STATE, "reauthorization_required")
                except OSError:
                    pass
                self.update_text.set("Atualizada; acesso ampliado precisa ser autorizado novamente")
            return
        try:
            if (not self.worker or self.worker.poll() is not None or stopped(STATE)
                    or self.update_phase is not None or not auto_enabled(STATE)):
                raise workspace.WorkspaceError("Nao foi possivel iniciar a ponte para restaurar.")
            cfg = load_config(STATE / "config.json")
            if not workspace.supported(cfg):
                raise workspace.WorkspaceError("Fila nao autorizada para restauracao.")
            # Creates a fresh leased session with a fresh nonce and new worker PID.
            workspace.create_session(STATE, scope, self.worker.pid)
            restored = workspace.active(STATE, self.worker.pid)
            if not restored or restored.get("root") != str(scope):
                raise workspace.WorkspaceError("Restauracao do acesso nao confirmada.")
            self.workspace_var.set(True)
            try:
                update_audit.write(STATE, "restored")
            except OSError:
                pass
            self.update_text.set("Atualizada | acesso ampliado restaurado automaticamente")
        except (OSError, ValueError):
            # A failed verification must never leave an unconfirmed session behind.
            try:
                workspace.revoke(STATE)
            except OSError:
                pass
            self.workspace_var.set(False)
            try:
                update_audit.write(STATE, "reauthorization_required")
            except OSError:
                pass
            self.update_text.set("Atualizada; acesso ampliado precisa ser autorizado novamente")

    def stop(self):
        try:
            self.update_workspace_root = None
            update_resume.discard(STATE)
            set_stop(STATE)
            workspace.revoke(STATE)
            transfer.revoke(STATE)
            graphics.revoke(STATE)
            if self.capture and self.capture.poll() is None:
                self.capture.terminate()
            if self.worker and self.worker.poll() is None:
                self.worker.terminate()
        except OSError:
            messagebox.showerror("Luna", "Nao foi possivel gravar a parada. Encerre a ponte no terminal.")

    def capture_screen(self):
        if self.update_phase in ("waiting", "apply") or (self.capture and self.capture.poll() is None):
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

    def refresh_history(self):
        """Present the existing history snapshot, without inferring task success."""
        try:
            rows = recent(STATE)
            summary = summarize_recent(rows)
        except (OSError, sqlite3.Error, ValueError):
            # Keep the last displayed rows, but never imply they are current.
            self.history_text.set("Histórico indisponível | Últimos registros podem estar desatualizados")
            return
        if rows != getattr(self, "_last_rows", None):
            self.tree.delete(*self.tree.get_children())
            for row in rows:
                if type(row) in (list, tuple) and len(row) == 4:
                    values = (*row[:3], stage_label(row[3]))
                else:
                    values = ("—", "—", "—", stage_label(None))
                self.tree.insert("", "end", values=values)
            self._last_rows = rows
        self.history_text.set("Histórico local | " + summary.format_pt_br())

    def refresh(self):
        running = self.worker is not None and self.worker.poll() is None
        busy = self.update_phase is not None
        self.capture_button.configure(state="disabled" if self.update_phase in ("waiting", "apply") or stopped(STATE) or (self.capture and self.capture.poll() is None) else "normal")
        self.start_button.configure(state="disabled" if running or busy else "normal")
        self.auto_button.configure(state="disabled" if busy else "normal")
        self.check_button.configure(state="disabled" if busy else "normal")
        self.review_button.configure(state="disabled" if busy else "normal")
        session = None
        if running and self.workspace_var.get():
            try:
                session = workspace.renew(STATE, self.worker.pid)
            except OSError:
                pass
        self.workspace_var.set(bool(session))
        self.workspace_button.configure(state="normal" if session or (running and not busy and not stopped(STATE)) else "disabled")
        graphic = None
        if running and self.graphics_var.get():
            try:
                graphic = graphics.renew(STATE, self.worker.pid)
            except OSError:
                pass
        self.graphics_var.set(bool(graphic))
        self.graphics_button.configure(
            state="normal" if graphic or (running and not busy and not stopped(STATE)) else "disabled")
        if graphic:
            remaining = max(0, int(graphic["deadline"] - time.time()))
            self.graphics_text.set("ATIVO | Desktop e todos os programas | Restam " + str(remaining) + " s")
        else:
            self.graphics_text.set("Desativado | Controle separado do acesso ampliado")
        if session:
            self.workspace_text.set("ATIVO | Ate desativar ou fechar a Luna | " + session["root"])
        else:
            self.workspace_text.set("Desativado | Disco C: ou pasta autorizada")
        offer = None
        if running:
            try:
                offer = transfer.renew(STATE, self.worker.pid)
                if offer:
                    name = Path(offer["path"]).name
                    if offer["mode"] == "send":
                        self.transfer_text.set("OFERTA ATIVA | " + name + " | " + str(offer["size"]) + " bytes")
                    else:
                        progress = transfer.progress(STATE, offer["id"])
                        self.transfer_text.set(("RECEBIDO | " if progress["complete"] else "AGUARDANDO | ") + name + " | " + str(progress["received"]) + " bytes")
            except (OSError, ValueError, KeyError):
                self.transfer_text.set("Falha de transferencia; cancele e autorize novamente")
        if not offer:
            self.transfer_text.set("Nenhum arquivo autorizado | Limite 1 MiB por arquivo")
        available = running and not busy and not stopped(STATE)
        self.offer_button.configure(state="normal" if available else "disabled")
        self.receive_button.configure(state="normal" if available else "disabled")
        self.cancel_button.configure(state="normal" if offer else "disabled")
        diagnostic = selftest.read_state(STATE)
        if session and diagnostic.get("session") == session["id"]:
            stage = diagnostic.get("status")
            if stage == "passed":
                self.selftest_text.set("AUTOTESTE OK | Arquivo sintetico validado na fila GitHub | ChatGPT: nao verificado | "
                                       + str(diagnostic.get("duration_seconds", "?")) + " s")
            elif stage == "failed":
                self.selftest_text.set("AUTOTESTE FALHOU | Nova tentativa automatica em 5 min | ChatGPT: nao verificado")
            elif stage == "running":
                self.selftest_text.set("AUTOTESTE EM EXECUCAO | Criando e conferindo arquivo sintetico")
            else:
                self.selftest_text.set("Autoteste aguardando nova verificacao")
        elif session:
            self.selftest_text.set("Autoteste agendado | Inicia automaticamente com o acesso ampliado")
        else:
            self.selftest_text.set("Autoteste inativo | Requer acesso ampliado e Luna aberta")
        media_diagnostic = media_selftest.read_state(STATE)
        if session and media_diagnostic.get("session") == session["id"]:
            media_status = media_diagnostic.get("status")
            if media_status == "passed":
                self.media_text.set("PNG OK | Imagem sintetica validada na fila GitHub | ChatGPT: nao verificado | "
                                    + str(media_diagnostic.get("duration_seconds", "?")) + " s")
            elif media_status == "failed":
                self.media_text.set("PNG FALHOU | Nova tentativa automatica em 5 min | ChatGPT: nao verificado")
            elif media_status == "running":
                self.media_text.set("PNG EM EXECUCAO | Enviando e conferindo imagem sintetica")
            else:
                self.media_text.set("PNG aguardando nova verificacao")
        elif session:
            self.media_text.set("PNG agendado | Executa automaticamente com acesso ampliado ativo")
        else:
            self.media_text.set("PNG inativo | Requer acesso ampliado e Luna aberta")
        if not review_enabled(STATE):
            self.review_text.set("Desativadas")
        elif not auto_enabled(STATE) or stopped(STATE):
            self.review_text.set("Suspensas (atualizacao desativada ou parada)")
        elif not running:
            self.review_text.set("Ativadas; inicie a ponte")
        else:
            info = review_state(STATE)
            self.review_text.set(str(info.get("status", "Aguardando envio"))[:100] + " | ChatGPT: consulta horaria")
        if stopped(STATE):
            self.status.set("PARADA ATIVA")
        elif running:
            health = read_health(STATE, self.worker.pid)
            self.status.set({
                "connected": "ONLINE (GitHub) | MCP direto nao verificado",
                "error": "FALHA NA FILA GITHUB | Consulte Log local",
                "stale": "AGUARDANDO GITHUB | Ultima consulta desatualizada",
                "stopped": "PONTE FINALIZANDO | Consulte Log local",
            }.get(health, "INICIANDO | Conexao ainda nao confirmada"))
        elif self.worker is not None:
            self.status.set("PONTE ENCERRADA | Codigo de saida: %s | Consulte Log local" % self.worker.poll())
        else:
            self.status.set("PAINEL PRONTO | Nenhuma ponte iniciada por este painel")
        try:
            cfg = load_config(STATE / "config.json")
            self.summary.set("Fila configurada | %d projetos | %d apps | %d apps pre-autorizados" %
                             (len(cfg.get("projects", {})), len(cfg.get("apps", {})), len(cfg.get("unattended_apps", []))))
        except (OSError, ValueError, TypeError):
            self.summary.set("Configuracao ausente ou invalida. Execute configurar.ps1.")
        self.refresh_history()
        self.refresh_visual_audit()
        self.root.after(1500, self.refresh)

    def close(self):
        if self.update_phase is not None:
            messagebox.showinfo("Luna", "Aguarde a verificacao/manutencao concluir. A parada de emergencia continua disponivel.")
            return
        if (self.worker and self.worker.poll() is None) or (self.capture and self.capture.poll() is None):
            if not messagebox.askyesno("Fechar Luna", "Encerrar a ponte ou captura iniciada pelo painel e fechar?"):
                return
            self.stop()
        try:
            update_resume.discard(STATE)
            workspace.revoke(STATE)
            transfer.revoke(STATE)
            graphics.revoke(STATE)
        except OSError:
            messagebox.showwarning("Luna", "Nao foi possivel remover a sessao local; ela expira automaticamente.")
        self.root.destroy()

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--resume-bridge", action="store_true")
    parser.add_argument("--resume-workspace", default=None)
    args = parser.parse_args()
    with instance_lock(STATE / "dashboard"):
        scope = (update_resume.consume(STATE, args.resume_workspace)
                 if args.resume_bridge and args.resume_workspace else None)
        root = tk.Tk()
        panel = Dashboard(root)
        if args.resume_bridge and not stopped(STATE):
            root.after(100, lambda: panel.start_after_update(scope))
        root.mainloop()
        return panel.exit_code

if __name__ == "__main__":
    raise SystemExit(main())
