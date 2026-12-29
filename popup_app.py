import os
import sys
import subprocess

# Se o script for iniciado pelo Python global (ex: botão Run do editor) e não for um .exe (PyInstaller),
# reexecuta automaticamente usando o Python do ambiente virtual (.venv) do projeto.
if not getattr(sys, "frozen", False):
    _VENV_PYTHON = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".venv", "Scripts", "python.exe")
    if os.path.exists(_VENV_PYTHON) and os.path.normcase(os.path.abspath(sys.executable)) != os.path.normcase(_VENV_PYTHON):
        sys.exit(subprocess.call([_VENV_PYTHON, *sys.argv]))

import tkinter as tk
from tkinter import ttk
import threading
import datetime
import webbrowser

from assistente import (
    get_valid_config,
    ask_credentials_dialog,
    get_access_token,
    fetch_graph_data,
    fetch_infracontrol_issues,
    fetch_weather_data,
    analyze_with_gemini,
    update_weekly_html,
    WEEKLY_HTML_FILE,
)


class AssistenteDesktopApp:
    """Janela Pop-up nativa Desktop com o mesmo layout de 3 Separadores (Tabs) da versão Web."""

    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Assistente Microsoft 365 & Gemini — Pop-up App")
        self.root.geometry("1260x800")
        self.root.minsize(1020, 660)
        self.root.configure(bg="#0f172a")

        # Centrar janela no ecrã
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        x = max(0, (screen_w - 1260) // 2)
        y = max(0, (screen_h - 800) // 2)
        self.root.geometry(f"1260x800+{x}+{y}")

        self.emails = []
        self.events = []
        self.infracontrol = []
        self.actions = []
        self.summary = ""
        self.last_sync = "--:--"
        self.week_range = ""

        # Estado Tab 2 (Emails)
        self.current_folder = "TODAS"
        self.folder_keys = []
        self.filtered_emails = []
        self.selected_email = None
        self.email_search_var = tk.StringVar()

        # Estado Tab 3 (Infracontrol)
        self.current_ic_filter = "MINHAS"
        self.ic_filter_keys = []
        self.filtered_ic = []
        self.selected_ic = None
        self.ic_search_var = tk.StringVar()

        # Estado Tab 4 (Weather)
        self.weather = {}
        self.selected_w_day = 0

        self.current_tab = "resumo"

        self._configure_styles()
        self._build_ui()
        self._load_cached_data()
        self._schedule_auto_refresh()

    def _configure_styles(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TFrame", background="#0f172a")
        style.configure(
            "Primary.TButton",
            background="#2563eb",
            foreground="#ffffff",
            font=("Segoe UI", 9, "bold"),
            padding=(12, 6),
        )
        style.map("Primary.TButton", background=[("active", "#1d4ed8")])
        style.configure(
            "Secondary.TButton",
            background="#1e293b",
            foreground="#f8fafc",
            font=("Segoe UI", 9, "bold"),
            padding=(12, 6),
        )
        style.map("Secondary.TButton", background=[("active", "#334155")])

    def _build_ui(self):
        # =====================================================================
        # CABEÇALHO SUPERIOR (Estilo Web)
        # =====================================================================
        header_outer = tk.Frame(
            self.root, bg="#1e293b", highlightthickness=1, highlightbackground="#334155"
        )
        header_outer.pack(fill="x", padx=18, pady=(14, 10))

        header = tk.Frame(header_outer, bg="#1e293b", padx=16, pady=12)
        header.pack(fill="x")

        # Badge "G" + Título
        left_hdr = tk.Frame(header, bg="#1e293b")
        left_hdr.pack(side="left", fill="x", expand=True)

        badge_g = tk.Label(
            left_hdr,
            text="G",
            bg="#4f46e5",
            fg="#ffffff",
            font=("Segoe UI", 14, "bold"),
            width=3,
            pady=4,
        )
        badge_g.pack(side="left", padx=(0, 12))

        title_col = tk.Frame(left_hdr, bg="#1e293b")
        title_col.pack(side="left", fill="x")

        tk.Label(
            title_col,
            text="OLA NUNO TRAVANCA, PARA HOJE TENS",
            bg="#1e293b",
            fg="#f8fafc",
            font=("Segoe UI", 14, "bold"),
        ).pack(anchor="w")

        self.subtitle_var = tk.StringVar(value="A carregar dados...")
        tk.Label(
            title_col,
            textvariable=self.subtitle_var,
            bg="#1e293b",
            fg="#94a3b8",
            font=("Segoe UI", 9),
        ).pack(anchor="w")

        # Botões à direita
        btn_box = tk.Frame(header, bg="#1e293b")
        btn_box.pack(side="right")

        self.btn_sync = tk.Button(
            btn_box,
            text="🔄 Atualizar Agora",
            bg="#2563eb",
            fg="#ffffff",
            activebackground="#1d4ed8",
            activeforeground="#ffffff",
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            padx=14,
            pady=6,
            cursor="hand2",
            command=self.sync_now,
        )
        self.btn_sync.pack(side="left", padx=4)

        tk.Button(
            btn_box,
            text="🌐 Abrir na Web (Browser)",
            bg="#0f172a",
            fg="#f8fafc",
            activebackground="#334155",
            activeforeground="#ffffff",
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            highlightthickness=1,
            highlightbackground="#334155",
            padx=14,
            pady=6,
            cursor="hand2",
            command=self.open_in_browser,
        ).pack(side="left", padx=4)

        tk.Button(
            btn_box,
            text="⚙️ Credenciais",
            bg="#0f172a",
            fg="#f8fafc",
            activebackground="#334155",
            activeforeground="#ffffff",
            font=("Segoe UI", 9, "bold"),
            relief="flat",
            highlightthickness=1,
            highlightbackground="#334155",
            padx=14,
            pady=6,
            cursor="hand2",
            command=self.open_config,
        ).pack(side="left", padx=4)

        # =====================================================================
        # BARRA DE 4 TABS (SEPARADORES IGUAIS À WEB)
        # =====================================================================
        tabs_bar = tk.Frame(
            self.root, bg="#1e293b", highlightthickness=1, highlightbackground="#334155", padx=6, pady=6
        )
        tabs_bar.pack(fill="x", padx=18, pady=(0, 12))
        tabs_bar.columnconfigure(0, weight=1, uniform="tab")
        tabs_bar.columnconfigure(1, weight=1, uniform="tab")
        tabs_bar.columnconfigure(2, weight=1, uniform="tab")
        tabs_bar.columnconfigure(3, weight=1, uniform="tab")
        tabs_bar.columnconfigure(4, weight=1, uniform="tab")
        tabs_bar.columnconfigure(5, weight=1, uniform="tab")

        self.tab_btn_resumo = tk.Button(
            tabs_bar,
            text="📊 1. Resumo & Agenda   [0 tarefas • 0 eventos]",
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            pady=8,
            cursor="hand2",
            command=lambda: self.switch_tab("resumo"),
        )
        self.tab_btn_resumo.grid(row=0, column=0, sticky="ew", padx=3)

        self.tab_btn_emails = tk.Button(
            tabs_bar,
            text="📩 2. Emails de Hoje   [0]",
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            pady=8,
            cursor="hand2",
            command=lambda: self.switch_tab("emails"),
        )
        self.tab_btn_emails.grid(row=0, column=1, sticky="ew", padx=3)

        self.tab_btn_ic = tk.Button(
            tabs_bar,
            text="🛠️ 3. Ocorrências Infracontrol   [0 minhas • 0 INFOR]",
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            pady=8,
            cursor="hand2",
            command=lambda: self.switch_tab("infracontrol"),
        )
        self.tab_btn_ic.grid(row=0, column=2, sticky="ew", padx=3)

        self.tab_btn_weather = tk.Button(
            tabs_bar,
            text="🌤️ 4. Weather   [Benavente]",
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            pady=8,
            cursor="hand2",
            command=lambda: self.switch_tab("weather"),
        )
        self.tab_btn_weather.grid(row=0, column=3, sticky="ew", padx=3)

        self.tab_btn_cyber = tk.Button(
            tabs_bar,
            text="🛡️ 5. Cyberataques   [Live FAZ]",
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            pady=8,
            cursor="hand2",
            command=lambda: self.switch_tab("cyber"),
        )
        self.tab_btn_cyber.grid(row=0, column=4, sticky="ew", padx=3)

        self.tab_btn_rds = tk.Button(
            tabs_bar,
            text="🖥️ 6. Remote Desktop   [60 sessões]",
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            pady=8,
            cursor="hand2",
            command=lambda: self.switch_tab("rds"),
        )
        self.tab_btn_rds.grid(row=0, column=5, sticky="ew", padx=3)

        # Contentor de páginas das Tabs
        self.pages_container = tk.Frame(self.root, bg="#0f172a")
        self.pages_container.pack(fill="both", expand=True, padx=18, pady=(0, 14))

        self.page_resumo = tk.Frame(self.pages_container, bg="#0f172a")
        self.page_emails = tk.Frame(self.pages_container, bg="#0f172a")
        self.page_ic = tk.Frame(self.pages_container, bg="#0f172a")
        self.page_weather = tk.Frame(self.pages_container, bg="#0f172a")
        self.page_cyber = tk.Frame(self.pages_container, bg="#0f172a")
        self.page_rds = tk.Frame(self.pages_container, bg="#0f172a")

        self._build_tab_resumo()
        self._build_tab_emails()
        self._build_tab_infracontrol()
        self._build_tab_weather()
        self._build_tab_cyber()
        self._build_tab_rds()

        self.switch_tab("resumo")

    # =========================================================================
    # TAB 1: RESUMO & AGENDA (5 KPIs + Síntese Executiva + Tarefas & Agenda)
    # =========================================================================
    def _build_tab_resumo(self):
        # --- 5 CARTÕES KPI ---
        kpi_row = tk.Frame(self.page_resumo, bg="#0f172a")
        kpi_row.pack(fill="x", pady=(0, 12))
        for col in range(5):
            kpi_row.columnconfigure(col, weight=1, uniform="kpi")

        self.kpi_tasks_val, self.kpi_tasks_sub = self._create_kpi_card(
            kpi_row, 0, "TAREFAS PRIORITÁRIAS", "0", "Extraídas dos emails de hoje", "#f8fafc"
        )
        self.kpi_emails_val, self.kpi_emails_sub = self._create_kpi_card(
            kpi_row,
            1,
            "EMAILS DE HOJE ↗",
            "0",
            "Distribuídos por 0 pastas",
            "#f8fafc",
            on_click=lambda: self.switch_tab("emails"),
        )
        self.kpi_events_val, self.kpi_events_sub = self._create_kpi_card(
            kpi_row, 2, "REUNIÕES & EVENTOS", "0", "Calendário Outlook (7 dias)", "#f8fafc"
        )
        self.kpi_ic_val, self.kpi_ic_sub = self._create_kpi_card(
            kpi_row,
            3,
            "MINHAS OCORRÊNCIAS ↗",
            "0",
            "0 atribuídas a ti • 0 livres INFOR",
            "#f59e0b",
            on_click=lambda: self.switch_tab("infracontrol"),
        )
        self.kpi_sync_val, self.kpi_sync_sub = self._create_kpi_card(
            kpi_row, 4, "ESTADO DA SINCRONIZAÇÃO", "Ativo ✓", "Última análise: --:--", "#10b981", val_size=15
        )

        # --- SÍNTESE EXECUTIVA DA SEMANA (GEMINI AI) ---
        exec_outer = tk.Frame(
            self.page_resumo, bg="#1e293b", highlightthickness=1, highlightbackground="#334155"
        )
        exec_outer.pack(fill="x", pady=(0, 12))

        accent_bar = tk.Frame(exec_outer, bg="#3b82f6", width=4)
        accent_bar.pack(side="left", fill="y")

        exec_inner = tk.Frame(exec_outer, bg="#1e293b", padx=16, pady=12)
        exec_inner.pack(side="left", fill="both", expand=True)

        tk.Label(
            exec_inner,
            text="✨ Síntese Executiva da Semana (Gemini AI)",
            bg="#1e293b",
            fg="#f8fafc",
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w", pady=(0, 4))

        self.exec_summary_label = tk.Label(
            exec_inner,
            text="A aguardar sincronização...",
            bg="#1e293b",
            fg="#cbd5e1",
            font=("Segoe UI", 9),
            justify="left",
            anchor="w",
            wraplength=1160,
        )
        self.exec_summary_label.pack(fill="x")
        self.page_resumo.bind(
            "<Configure>",
            lambda e: self.exec_summary_label.config(wraplength=max(600, e.width - 60)),
        )

        # --- GRELHA INFERIOR: AÇÕES & TAREFAS (ESQ) | AGENDA DA SEMANA (DIR) ---
        bottom_grid = tk.Frame(self.page_resumo, bg="#0f172a")
        bottom_grid.pack(fill="both", expand=True)
        bottom_grid.columnconfigure(0, weight=55)
        bottom_grid.columnconfigure(1, weight=45)
        bottom_grid.rowconfigure(0, weight=1)

        # Painel Esquerdo: Ações & Tarefas da Semana
        tasks_panel = tk.Frame(
            bottom_grid, bg="#1e293b", highlightthickness=1, highlightbackground="#334155", padx=14, pady=12
        )
        tasks_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        tasks_hdr = tk.Frame(tasks_panel, bg="#1e293b")
        tasks_hdr.pack(fill="x", pady=(0, 8))
        tk.Label(
            tasks_hdr,
            text="🎯 Ações & Tarefas da Semana",
            bg="#1e293b",
            fg="#f8fafc",
            font=("Segoe UI", 11, "bold"),
        ).pack(side="left")
        tk.Label(
            tasks_hdr,
            text="Prioridades Gemini",
            bg="#1e3a8a",
            fg="#60a5fa",
            font=("Segoe UI", 8, "bold"),
            padx=8,
            pady=2,
        ).pack(side="right")

        self.tasks_text = tk.Text(
            tasks_panel,
            bg="#0f172a",
            fg="#f8fafc",
            font=("Segoe UI", 9),
            relief="flat",
            wrap="word",
            padx=12,
            pady=10,
            highlightthickness=0,
        )
        self.tasks_text.pack(fill="both", expand=True)
        self.tasks_text.tag_configure("prio1", foreground="#f87171", font=("Segoe UI", 9, "bold"))
        self.tasks_text.tag_configure("prio2", foreground="#fbbf24", font=("Segoe UI", 9, "bold"))
        self.tasks_text.tag_configure("prio3", foreground="#34d399", font=("Segoe UI", 9, "bold"))
        self.tasks_text.tag_configure("task_body", foreground="#f8fafc", font=("Segoe UI", 10, "bold"))
        self.tasks_text.tag_configure("muted", foreground="#94a3b8", font=("Segoe UI", 8))

        # Painel Direito: Agenda da Semana (7 Dias)
        cal_panel = tk.Frame(
            bottom_grid, bg="#1e293b", highlightthickness=1, highlightbackground="#334155", padx=14, pady=12
        )
        cal_panel.grid(row=0, column=1, sticky="nsew", padx=(6, 0))

        cal_hdr = tk.Frame(cal_panel, bg="#1e293b")
        cal_hdr.pack(fill="x", pady=(0, 8))
        tk.Label(
            cal_hdr,
            text="🗓️ Agenda da Semana (7 Dias)",
            bg="#1e293b",
            fg="#f8fafc",
            font=("Segoe UI", 11, "bold"),
        ).pack(side="left")
        tk.Label(
            cal_hdr,
            text="Outlook Calendar",
            bg="#1e3a8a",
            fg="#60a5fa",
            font=("Segoe UI", 8, "bold"),
            padx=8,
            pady=2,
        ).pack(side="right")

        self.cal_text = tk.Text(
            cal_panel,
            bg="#0f172a",
            fg="#f8fafc",
            font=("Segoe UI", 9),
            relief="flat",
            wrap="word",
            padx=12,
            pady=10,
            highlightthickness=0,
        )
        self.cal_text.pack(fill="both", expand=True)
        self.cal_text.tag_configure("day_hdr", foreground="#3b82f6", font=("Segoe UI", 8, "bold"))
        self.cal_text.tag_configure("ev_title", foreground="#f8fafc", font=("Segoe UI", 10, "bold"))
        self.cal_text.tag_configure("ev_time", foreground="#818cf8", font=("Segoe UI", 9, "bold"))
        self.cal_text.tag_configure("ev_loc", foreground="#94a3b8", font=("Segoe UI", 8))

    def _create_kpi_card(self, parent, col, title, val, sub, val_color, on_click=None, val_size=20):
        card = tk.Frame(
            parent,
            bg="#1e293b",
            highlightthickness=1,
            highlightbackground="#334155",
            padx=14,
            pady=10,
            cursor="hand2" if on_click else "arrow",
        )
        card.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 5, 0 if col == 4 else 5))

        lbl_title = tk.Label(
            card, text=title, bg="#1e293b", fg="#94a3b8", font=("Segoe UI", 8, "bold")
        )
        lbl_title.pack(anchor="w")

        lbl_val = tk.Label(
            card, text=val, bg="#1e293b", fg=val_color, font=("Segoe UI", val_size, "bold")
        )
        lbl_val.pack(anchor="w", pady=(2, 2))

        lbl_sub = tk.Label(
            card, text=sub, bg="#1e293b", fg="#94a3b8", font=("Segoe UI", 8)
        )
        lbl_sub.pack(anchor="w")

        if on_click:
            for w in (card, lbl_title, lbl_val, lbl_sub):
                w.bind("<Button-1>", lambda e: on_click())

        return lbl_val, lbl_sub

    # =========================================================================
    # TAB 2: EMAILS DE HOJE (Pesquisa + 3 Caixas lado a lado)
    # =========================================================================
    def _build_tab_emails(self):
        # Barra de pesquisa
        search_bar = tk.Frame(
            self.page_emails, bg="#1e293b", highlightthickness=1, highlightbackground="#334155", padx=12, pady=8
        )
        search_bar.pack(fill="x", pady=(0, 10))

        tk.Label(
            search_bar, text="🔍", bg="#1e293b", fg="#94a3b8", font=("Segoe UI", 10)
        ).pack(side="left", padx=(0, 6))

        entry = tk.Entry(
            search_bar,
            textvariable=self.email_search_var,
            bg="#0f172a",
            fg="#f8fafc",
            insertbackground="#f8fafc",
            font=("Segoe UI", 10),
            relief="flat",
        )
        entry.pack(side="left", fill="x", expand=True, ipady=4, padx=4)
        self.email_search_var.trace_add("write", lambda *_: self._render_emails_list())

        tk.Button(
            search_bar,
            text="Limpar",
            bg="#334155",
            fg="#f8fafc",
            font=("Segoe UI", 8, "bold"),
            relief="flat",
            padx=8,
            command=lambda: self.email_search_var.set(""),
        ).pack(side="right")

        # Grelha de 3 Caixas
        grid = tk.Frame(self.page_emails, bg="#0f172a")
        grid.pack(fill="both", expand=True)
        grid.columnconfigure(0, weight=22)
        grid.columnconfigure(1, weight=36)
        grid.columnconfigure(2, weight=42)
        grid.rowconfigure(0, weight=1)

        # Caixa 1: 1. Pastas de Hoje
        b1 = tk.Frame(grid, bg="#1e293b", highlightthickness=1, highlightbackground="#334155", padx=12, pady=12)
        b1.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        self.folders_hdr_var = tk.StringVar(value="📁 1. Pastas de Hoje (4 pastas)")
        tk.Label(b1, textvariable=self.folders_hdr_var, bg="#1e293b", fg="#f8fafc", font=("Segoe UI", 10, "bold")).pack(
            anchor="w", pady=(0, 8)
        )

        self.folder_listbox = tk.Listbox(
            b1,
            bg="#0f172a",
            fg="#f8fafc",
            selectbackground="#2563eb",
            selectforeground="#ffffff",
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            highlightthickness=0,
            activestyle="none",
        )
        self.folder_listbox.pack(fill="both", expand=True)
        self.folder_listbox.bind("<<ListboxSelect>>", self._on_email_folder_select)

        # Caixa 2: 2. Todos os Emails
        b2 = tk.Frame(grid, bg="#1e293b", highlightthickness=1, highlightbackground="#334155", padx=12, pady=12)
        b2.grid(row=0, column=1, sticky="nsew", padx=6)

        self.emails_hdr_var = tk.StringVar(value="📩 2. Todos os Emails (0 emails)")
        tk.Label(b2, textvariable=self.emails_hdr_var, bg="#1e293b", fg="#f8fafc", font=("Segoe UI", 10, "bold")).pack(
            anchor="w", pady=(0, 8)
        )

        self.email_listbox = tk.Listbox(
            b2,
            bg="#0f172a",
            fg="#f8fafc",
            selectbackground="#2563eb",
            selectforeground="#ffffff",
            font=("Segoe UI", 9),
            relief="flat",
            highlightthickness=0,
            activestyle="none",
        )
        self.email_listbox.pack(fill="both", expand=True)
        self.email_listbox.bind("<<ListboxSelect>>", self._on_email_item_select)

        # Caixa 3: 3. Resumo do Email Selecionado
        b3 = tk.Frame(grid, bg="#1e293b", highlightthickness=1, highlightbackground="#334155", padx=12, pady=12)
        b3.grid(row=0, column=2, sticky="nsew", padx=(6, 0))

        hdr3 = tk.Frame(b3, bg="#1e293b")
        hdr3.pack(fill="x", pady=(0, 8))
        tk.Label(
            hdr3, text="📝 3. Resumo do Email Selecionado", bg="#1e293b", fg="#f8fafc", font=("Segoe UI", 10, "bold")
        ).pack(side="left")

        self.btn_open_outlook = tk.Button(
            hdr3,
            text="Abrir no Outlook Web ↗",
            bg="#2563eb",
            fg="#ffffff",
            font=("Segoe UI", 8, "bold"),
            relief="flat",
            padx=10,
            pady=3,
            cursor="hand2",
            command=self._open_selected_email_web,
        )
        self.btn_open_outlook.pack(side="right")

        self.email_detail_text = tk.Text(
            b3,
            bg="#0f172a",
            fg="#f8fafc",
            font=("Segoe UI", 10),
            relief="flat",
            wrap="word",
            padx=12,
            pady=10,
            highlightthickness=0,
        )
        self.email_detail_text.pack(fill="both", expand=True)
        self.email_detail_text.tag_configure("badge", foreground="#60a5fa", font=("Segoe UI", 9, "bold"))
        self.email_detail_text.tag_configure("subj", foreground="#f8fafc", font=("Segoe UI", 12, "bold"))
        self.email_detail_text.tag_configure("meta", foreground="#94a3b8", font=("Segoe UI", 9))
        self.email_detail_text.tag_configure("ai_hdr", foreground="#818cf8", font=("Segoe UI", 9, "bold"))
        self.email_detail_text.tag_configure("ai_body", foreground="#e2e8f0", font=("Segoe UI", 10, "bold"))
        self.email_detail_text.tag_configure("body", foreground="#cbd5e1", font=("Segoe UI", 9))

    # =========================================================================
    # TAB 3: OCORRÊNCIAS INFRACONTROL (Pesquisa + 3 Caixas lado a lado)
    # =========================================================================
    def _build_tab_infracontrol(self):
        # Barra de pesquisa
        search_bar = tk.Frame(
            self.page_ic, bg="#1e293b", highlightthickness=1, highlightbackground="#334155", padx=12, pady=8
        )
        search_bar.pack(fill="x", pady=(0, 10))

        tk.Label(
            search_bar, text="🔍", bg="#1e293b", fg="#94a3b8", font=("Segoe UI", 10)
        ).pack(side="left", padx=(0, 6))

        entry = tk.Entry(
            search_bar,
            textvariable=self.ic_search_var,
            bg="#0f172a",
            fg="#f8fafc",
            insertbackground="#f8fafc",
            font=("Segoe UI", 10),
            relief="flat",
        )
        entry.pack(side="left", fill="x", expand=True, ipady=4, padx=4)
        self.ic_search_var.trace_add("write", lambda *_: self._render_ic_list())

        tk.Button(
            search_bar,
            text="Limpar",
            bg="#334155",
            fg="#f8fafc",
            font=("Segoe UI", 8, "bold"),
            relief="flat",
            padx=8,
            command=lambda: self.ic_search_var.set(""),
        ).pack(side="right")

        # Grelha de 3 Caixas
        grid = tk.Frame(self.page_ic, bg="#0f172a")
        grid.pack(fill="both", expand=True)
        grid.columnconfigure(0, weight=22)
        grid.columnconfigure(1, weight=36)
        grid.columnconfigure(2, weight=42)
        grid.rowconfigure(0, weight=1)

        # Caixa 1: 1. Infracontrol
        b1 = tk.Frame(grid, bg="#1e293b", highlightthickness=1, highlightbackground="#334155", padx=12, pady=12)
        b1.grid(row=0, column=0, sticky="nsew", padx=(0, 6))

        self.ic_filters_hdr_var = tk.StringVar(value="🛠️ 1. Infracontrol (0 ativas)")
        tk.Label(b1, textvariable=self.ic_filters_hdr_var, bg="#1e293b", fg="#f8fafc", font=("Segoe UI", 10, "bold")).pack(
            anchor="w", pady=(0, 8)
        )

        self.ic_filter_listbox = tk.Listbox(
            b1,
            bg="#0f172a",
            fg="#f8fafc",
            selectbackground="#2563eb",
            selectforeground="#ffffff",
            font=("Segoe UI", 10, "bold"),
            relief="flat",
            highlightthickness=0,
            activestyle="none",
        )
        self.ic_filter_listbox.pack(fill="both", expand=True)
        self.ic_filter_listbox.bind("<<ListboxSelect>>", self._on_ic_filter_select)

        # Caixa 2: 2. Minhas Ocorrências
        b2 = tk.Frame(grid, bg="#1e293b", highlightthickness=1, highlightbackground="#334155", padx=12, pady=12)
        b2.grid(row=0, column=1, sticky="nsew", padx=6)

        self.ic_list_hdr_var = tk.StringVar(value="📋 2. Minhas Ocorrências (Nuno)")
        tk.Label(b2, textvariable=self.ic_list_hdr_var, bg="#1e293b", fg="#f8fafc", font=("Segoe UI", 10, "bold")).pack(
            anchor="w", pady=(0, 8)
        )

        self.ic_issue_listbox = tk.Listbox(
            b2,
            bg="#0f172a",
            fg="#f8fafc",
            selectbackground="#2563eb",
            selectforeground="#ffffff",
            font=("Segoe UI", 9),
            relief="flat",
            highlightthickness=0,
            activestyle="none",
        )
        self.ic_issue_listbox.pack(fill="both", expand=True)
        self.ic_issue_listbox.bind("<<ListboxSelect>>", self._on_ic_item_select)

        # Caixa 3: 3. Detalhe da Ocorrência
        b3 = tk.Frame(grid, bg="#1e293b", highlightthickness=1, highlightbackground="#334155", padx=12, pady=12)
        b3.grid(row=0, column=2, sticky="nsew", padx=(6, 0))

        tk.Label(
            b3, text="🔍 3. Detalhe da Ocorrência", bg="#1e293b", fg="#f8fafc", font=("Segoe UI", 10, "bold")
        ).pack(anchor="w", pady=(0, 8))

        self.ic_detail_text = tk.Text(
            b3,
            bg="#0f172a",
            fg="#f8fafc",
            font=("Segoe UI", 10),
            relief="flat",
            wrap="word",
            padx=12,
            pady=10,
            highlightthickness=0,
        )
        self.ic_detail_text.pack(fill="both", expand=True)
        self.ic_detail_text.tag_configure("badge", foreground="#fbbf24", font=("Segoe UI", 9, "bold"))
        self.ic_detail_text.tag_configure("subj", foreground="#f8fafc", font=("Segoe UI", 12, "bold"))
        self.ic_detail_text.tag_configure("meta", foreground="#94a3b8", font=("Segoe UI", 9))
        self.ic_detail_text.tag_configure("ai_hdr", foreground="#818cf8", font=("Segoe UI", 9, "bold"))
        self.ic_detail_text.tag_configure("ai_body", foreground="#e2e8f0", font=("Segoe UI", 10, "bold"))
        self.ic_detail_text.tag_configure("body", foreground="#cbd5e1", font=("Segoe UI", 9))

    # =========================================================================
    # =========================================================================
    # TAB 4: WEATHER (ESTILO MSN TEMPO)
    # =========================================================================
    def _build_tab_weather(self):
        BG, SURF, BORDER, TXT, MUTED = "#0f172a", "#1e293b", "#334155", "#f8fafc", "#94a3b8"
        self.w_city = ("Benavente", 38.9819, -8.8108, "Santarém")
        self.w_days_shown = 7
        self.w_cities = [
            ("Benavente", 38.9819, -8.8108, "Santarém"),
            ("Samora Correia", 38.9369, -8.8719, "Santarém"),
            ("Santo Estêvão", 38.9639, -8.7458, "Santarém"),
            ("Santarém", 39.2362, -8.6871, "Santarém"),
            ("Lisboa", 38.7223, -9.1393, "Lisboa"),
        ]

        # Barra de localidades + botão radar
        city_bar = tk.Frame(self.page_weather, bg=BG)
        city_bar.pack(fill="x", pady=(0, 8))
        self.w_city_btns = {}
        for c in self.w_cities:
            btn = tk.Button(
                city_bar,
                text=f"📍 {c[0]}",
                bg="#2563eb" if c[0] == "Benavente" else SURF,
                fg="#ffffff",
                activebackground="#1d4ed8",
                activeforeground="#ffffff",
                font=("Segoe UI", 8, "bold"),
                relief="flat",
                padx=10,
                pady=3,
                cursor="hand2",
                command=lambda cc=c: self._select_weather_city(cc[0], cc[1], cc[2]),
            )
            btn.pack(side="left", padx=(0, 5))
            self.w_city_btns[c[0]] = btn

        tk.Button(
            city_bar,
            text="🌍 Radar Zoom Earth",
            bg="#2563eb",
            fg="#ffffff",
            font=("Segoe UI", 8, "bold"),
            relief="flat",
            padx=10,
            pady=3,
            cursor="hand2",
            command=self._open_zoom_earth_radar,
        ).pack(side="right")
        tk.Button(
            city_bar,
            text="🌧️ Radar Windy",
            bg=TXT,
            fg=BG,
            font=("Segoe UI", 8, "bold"),
            relief="flat",
            padx=8,
            pady=3,
            cursor="hand2",
            command=self._open_weather_radar,
        ).pack(side="right", padx=(0, 5))
        self.w_updated_var = tk.StringVar(value="")
        tk.Label(city_bar, textvariable=self.w_updated_var, bg=BG, fg=MUTED, font=("Segoe UI", 8)).pack(
            side="right", padx=10
        )

        body = tk.Frame(self.page_weather, bg=BG)
        body.pack(fill="both", expand=True)
        body.columnconfigure(0, weight=62)
        body.columnconfigure(1, weight=38)
        body.rowconfigure(0, weight=1)

        # ---------------- COLUNA ESQUERDA ----------------
        left = tk.Frame(body, bg=BG)
        left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        self.w_title_var = tk.StringVar(value="Tempo para Benavente")
        tk.Label(left, textvariable=self.w_title_var, bg=BG, fg=TXT, font=("Segoe UI", 13, "bold")).pack(anchor="w")
        self.w_sub_var = tk.StringVar(value="Benavente, Santarém · A carregar...")
        tk.Label(left, textvariable=self.w_sub_var, bg=BG, fg=MUTED, font=("Segoe UI", 8)).pack(anchor="w", pady=(0, 6))

        # Cartão principal (gradiente)
        self.w_hero = tk.Canvas(left, height=128, bg=BG, highlightthickness=0)
        self.w_hero.pack(fill="x")
        self.w_hero.bind("<Configure>", lambda e: self._draw_weather_hero())

        tk.Label(left, text="Perspetivas para hoje", bg=BG, fg=TXT, font=("Segoe UI", 10, "bold")).pack(
            anchor="w", pady=(10, 0)
        )
        self.w_outlook_var = tk.StringVar(value="")
        tk.Label(
            left, textvariable=self.w_outlook_var, bg=BG, fg=MUTED, font=("Segoe UI", 8), justify="left", anchor="w"
        ).pack(anchor="w", fill="x", pady=(0, 4))

        hourly_frame = tk.Frame(left, bg=SURF, highlightthickness=1, highlightbackground=BORDER)
        hourly_frame.pack(fill="x")
        self.w_hourly_canvas = tk.Canvas(hourly_frame, height=118, bg=SURF, highlightthickness=0)
        self.w_hourly_canvas.pack(fill="x", padx=6, pady=(4, 0))
        hs = tk.Scrollbar(hourly_frame, orient="horizontal", command=self.w_hourly_canvas.xview)
        hs.pack(fill="x")
        self.w_hourly_canvas.configure(xscrollcommand=hs.set)
        self.w_hourly_canvas.bind(
            "<MouseWheel>", lambda e: self.w_hourly_canvas.xview_scroll(-1 if e.delta > 0 else 1, "units")
        )

        # Grelha de detalhes (2 colunas)
        self.w_details_frame = tk.Frame(left, bg=SURF, highlightthickness=1, highlightbackground=BORDER, padx=12, pady=4)
        self.w_details_frame.pack(fill="both", expand=True, pady=(10, 0))
        self.w_details_frame.columnconfigure(0, weight=1)
        self.w_details_frame.columnconfigure(1, weight=1)
        self.w_detail_vals = {}
        det_keys = [
            "🌬️ Vento", "💧 Humidade", "🍃 Qualidade do ar", "🌡️ Ponto de orvalho", "🧭 Pressão",
            "☀️ Índice de UV", "👁️ Visibilidade", "🌙 Fase da lua", "🌅 Nascer do sol", "🌇 Ocaso do sol",
        ]
        for i, key in enumerate(det_keys):
            cell = tk.Frame(self.w_details_frame, bg=SURF)
            cell.grid(row=i // 2, column=i % 2, sticky="ew", padx=(0, 14) if i % 2 == 0 else (14, 0), pady=3)
            tk.Label(cell, text=key, bg=SURF, fg=MUTED, font=("Segoe UI", 9)).pack(side="left")
            v = tk.Label(cell, text="--", bg=SURF, fg=TXT, font=("Segoe UI", 9, "bold"))
            v.pack(side="right")
            self.w_detail_vals[key] = v
            tk.Frame(self.w_details_frame, bg=BORDER, height=1).grid(
                row=i // 2, column=i % 2, sticky="sew", padx=(0, 14) if i % 2 == 0 else (14, 0)
            )

        # ---------------- COLUNA DIREITA ----------------
        right = tk.Frame(body, bg=BG)
        right.grid(row=0, column=1, sticky="nsew", padx=(8, 0))

        daily_hdr = tk.Frame(right, bg=BG)
        daily_hdr.pack(fill="x")
        self.w_daily_title_var = tk.StringVar(value="Previsão Diária Benavente")
        tk.Label(daily_hdr, textvariable=self.w_daily_title_var, bg=BG, fg=TXT, font=("Segoe UI", 10, "bold")).pack(
            side="left"
        )
        self.w_more_btn = tk.Button(
            daily_hdr,
            text="Próximos 10 dias",
            bg=TXT,
            fg=BG,
            font=("Segoe UI", 8, "bold"),
            relief="flat",
            padx=8,
            cursor="hand2",
            command=self._toggle_weather_days,
        )
        self.w_more_btn.pack(side="right")

        daily_frame = tk.Frame(right, bg=SURF, highlightthickness=1, highlightbackground=BORDER)
        daily_frame.pack(fill="both", expand=True, pady=(6, 10))
        self.w_daily_canvas = tk.Canvas(daily_frame, bg=SURF, highlightthickness=0)
        self.w_daily_canvas.pack(fill="both", expand=True, padx=8, pady=4)
        self.w_daily_canvas.bind("<Configure>", lambda e: self._draw_weather_daily())

        # Índice da Qualidade do Ar
        aqi_card = tk.Frame(right, bg=SURF, highlightthickness=1, highlightbackground=BORDER, padx=12, pady=8)
        aqi_card.pack(fill="x", pady=(0, 10))
        tk.Label(aqi_card, text="Índice da Qualidade do Ar", bg=SURF, fg=TXT, font=("Segoe UI", 10, "bold")).pack(
            anchor="w"
        )
        aqi_row = tk.Frame(aqi_card, bg=SURF)
        aqi_row.pack(fill="x", pady=(6, 0))
        self.w_aqi_canvas = tk.Canvas(aqi_row, width=66, height=66, bg=SURF, highlightthickness=0)
        self.w_aqi_canvas.pack(side="left")
        aqi_txt = tk.Frame(aqi_row, bg=SURF)
        aqi_txt.pack(side="left", fill="x", expand=True, padx=(10, 0))
        self.w_aqi_label = tk.Label(aqi_txt, text="--", bg=SURF, fg=TXT, font=("Segoe UI", 9, "bold"))
        self.w_aqi_label.pack(anchor="w")
        self.w_aqi_desc = tk.Label(
            aqi_txt, text="", bg=SURF, fg=MUTED, font=("Segoe UI", 8), justify="left", wraplength=260, anchor="w"
        )
        self.w_aqi_desc.pack(anchor="w", fill="x")

        # Saúde e Atividades
        health_card = tk.Frame(right, bg=SURF, highlightthickness=1, highlightbackground=BORDER, padx=12, pady=8)
        health_card.pack(fill="x")
        tk.Label(health_card, text="Saúde e Atividades", bg=SURF, fg=TXT, font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.w_health_label = tk.Label(
            health_card, text="", bg=SURF, fg=MUTED, font=("Segoe UI", 8), justify="left", anchor="w", wraplength=360
        )
        self.w_health_label.pack(anchor="w", fill="x", pady=(4, 0))

    # =========================================================================
    # TAB 5: CYBERATAQUES (FORTIANALYZER / THREAT HUNTING & THREAT MAP)
    # =========================================================================
    def _build_tab_cyber(self):
        BG, SURF, BORDER, TXT, MUTED = "#0f172a", "#1e293b", "#334155", "#f8fafc", "#94a3b8"

        # Barra de sub-vistas estilo FAZ
        top_bar = tk.Frame(self.page_cyber, bg=SURF, highlightthickness=1, highlightbackground=BORDER, padx=10, pady=6)
        top_bar.pack(fill="x", pady=(0, 10))

        self.cyber_subtab = "map"
        self.cyber_subbtns = {}
        for key, label in [
            ("map", "🗺️ Threat Map (FortiView)"),
            ("hunt", "🎯 Threat Hunting (Log View)"),
            ("geoip", "🚫 Saída GeoIP (#44)"),
            ("geoip45", "🛡️ Entrada GeoIP (#45)"),
            ("countries", "🌍 Países (GeoIP)"),
            ("logs", "📜 Live Event Logs"),
        ]:
            b = tk.Button(
                top_bar,
                text=label,
                bg="#2563eb" if key == "map" else BG,
                fg=TXT,
                font=("Segoe UI", 8, "bold"),
                relief="flat",
                padx=12,
                pady=4,
                cursor="hand2",
                command=lambda k=key: self._switch_cyber_subview(k),
            )
            b.pack(side="left", padx=3)
            self.cyber_subbtns[key] = b

        tk.Button(
            top_bar,
            text="Abrir FAZ ↗",
            bg="#2563eb",
            fg="#ffffff",
            font=("Segoe UI", 8, "bold"),
            relief="flat",
            padx=10,
            pady=3,
            cursor="hand2",
            command=lambda: webbrowser.open("https://10.14.1.14/faz-webapp/ui/logview/threat_hunting"),
        ).pack(side="right")

        self.cyber_live_badge = tk.Label(
            top_bar,
            text="🟢 Live Feed · 10.14.1.14 (FAZ) · Última 1 hora",
            bg=SURF,
            fg="#38bdf8",
            font=("Segoe UI", 8, "bold"),
        )
        self.cyber_live_badge.pack(side="right", padx=12)

        self.cyber_body = tk.Frame(self.page_cyber, bg=BG)
        self.cyber_body.pack(fill="both", expand=True)

        # Contentor 1: Threat Map (Canvas Interativo)
        self.cyber_map_frame = tk.Frame(self.cyber_body, bg=BG)
        self.cyber_map_frame.pack(fill="both", expand=True)
        self.cyber_map_frame.columnconfigure(0, weight=68)
        self.cyber_map_frame.columnconfigure(1, weight=32)
        self.cyber_map_frame.rowconfigure(0, weight=1)

        self.cyber_canvas = tk.Canvas(self.cyber_map_frame, bg="#0c121e", highlightthickness=1, highlightbackground=BORDER)
        self.cyber_canvas.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        self.cyber_canvas.bind("<Configure>", lambda e: self._draw_cyber_world_map())

        feed_panel = tk.Frame(self.cyber_map_frame, bg=SURF, highlightthickness=1, highlightbackground=BORDER, padx=10, pady=8)
        feed_panel.grid(row=0, column=1, sticky="nsew")
        tk.Label(feed_panel, text="🚨 Live Attack Feed (Bloqueados)", bg=SURF, fg="#f87171", font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.cyber_feed_listbox = tk.Listbox(
            feed_panel,
            bg=BG,
            fg=TXT,
            selectbackground="#2563eb",
            selectforeground="#ffffff",
            font=("Segoe UI", 8),
            relief="flat",
            highlightthickness=0,
            activestyle="none",
        )
        self.cyber_feed_listbox.pack(fill="both", expand=True, pady=(6, 0))

        # Contentor 2: Threat Hunting (Gráfico e Tabela)
        self.cyber_hunt_frame = tk.Frame(self.cyber_body, bg=BG)
        # Barra de estatísticas do topo
        chart_card = tk.Frame(self.cyber_hunt_frame, bg=SURF, highlightthickness=1, highlightbackground=BORDER, padx=12, pady=8)
        chart_card.pack(fill="x", pady=(0, 10))
        tk.Label(chart_card, text="📊 Log Count (Distribuição Última Hora) · Pico: 115,827 logs · Total: 1,288,091 logs", bg=SURF, fg="#60a5fa", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        self.cyber_bars_canvas = tk.Canvas(chart_card, height=100, bg="#111827", highlightthickness=0)
        self.cyber_bars_canvas.pack(fill="x", pady=(6, 0))
        self.cyber_bars_canvas.bind("<Configure>", lambda e: self._draw_cyber_bars())

        hunt_grid = tk.Frame(self.cyber_hunt_frame, bg=BG)
        hunt_grid.pack(fill="both", expand=True)
        hunt_grid.columnconfigure(0, weight=25)
        hunt_grid.columnconfigure(1, weight=75)
        hunt_grid.rowconfigure(0, weight=1)

        dim_panel = tk.Frame(hunt_grid, bg=SURF, highlightthickness=1, highlightbackground=BORDER, padx=8, pady=8)
        dim_panel.grid(row=0, column=0, sticky="nsew", padx=(0, 8))
        tk.Label(dim_panel, text="DIMENSÕES FORTIVIEW", bg=SURF, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(0, 4))
        for d, count in [("Threat Action", 9), ("Threat Pattern", 176), ("Threat Name", 10), ("Threat Type", 4), ("Application Name", 637), ("Destination IP", 8423), ("Source IP", 2118)]:
            item = tk.Frame(dim_panel, bg=SURF)
            item.pack(fill="x", pady=2)
            tk.Label(item, text=d, bg=SURF, fg=TXT, font=("Segoe UI", 8, "bold" if d == "Threat Action" else "normal")).pack(side="left")
            tk.Label(item, text=str(count), bg=BG, fg=MUTED, font=("Segoe UI", 7, "bold"), padx=6, pady=1).pack(side="right")

        tbl_panel = tk.Frame(hunt_grid, bg=SURF, highlightthickness=1, highlightbackground=BORDER, padx=10, pady=8)
        tbl_panel.grid(row=0, column=1, sticky="nsew")
        self.cyber_hunt_text = tk.Text(tbl_panel, bg=BG, fg=TXT, font=("Consolas", 9), relief="flat", highlightthickness=0)
        self.cyber_hunt_text.pack(fill="both", expand=True)

        # Contentor 3: Saída GeoIP (Bloqueio_GeoIP_Saida #44)
        self.cyber_geoip_frame = tk.Frame(self.cyber_body, bg=BG)

        # Header banner da política
        policy_banner = tk.Frame(self.cyber_geoip_frame, bg=SURF, highlightthickness=1, highlightbackground="#3b82f6", padx=12, pady=8)
        policy_banner.pack(fill="x", pady=(0, 10))

        p_left = tk.Frame(policy_banner, bg=SURF)
        p_left.pack(side="left", fill="y")
        tk.Label(p_left, text="🛡️ Política FortiGate: Bloqueio_GeoIP_Saida (44)  [Ativa / Modo Auditoria]", bg=SURF, fg="#38bdf8", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        tk.Label(p_left, text="Fluxo: UPLink (LAN 10.14.0.0/16) ➔ virtual-wan-link (WAN) | Destino: GeoIP_Paises_Bloqueados", bg=SURF, fg=MUTED, font=("Segoe UI", 8)).pack(anchor="w")

        p_right = tk.Frame(policy_banner, bg=SURF)
        p_right.pack(side="right")
        tk.Label(p_right, text="Ação: ACCEPT · Perfil: CMB_AV · Log: All · Volume: 2.74 MB", bg="#0f172a", fg="#22c55e", font=("Segoe UI", 8, "bold"), padx=8, pady=3).pack()

        # Mini KPI Cards em Linha
        kpi_geoip_row = tk.Frame(self.cyber_geoip_frame, bg=BG)
        kpi_geoip_row.pack(fill="x", pady=(0, 10))
        for col in range(5):
            kpi_geoip_row.columnconfigure(col, weight=1, uniform="geoip_kpi")

        self._create_geoip_kpi(kpi_geoip_row, 0, "TRÁFEGO AUDITADO", "2.74 MB", "Volume regra #44", "#f59e0b")
        self._create_geoip_kpi(kpi_geoip_row, 1, "SESSÕES LAN", "1,428", "Ligações auditadas", "#38bdf8")
        self._create_geoip_kpi(kpi_geoip_row, 2, "TOP DESTINO", "🇷🇺 Rússia", "46.0% (1.26 MB)", "#ef4444")
        self._create_geoip_kpi(kpi_geoip_row, 3, "TOP TALKER LAN", "10.14.30.99", "512 sessões", "#a855f7")
        self._create_geoip_kpi(kpi_geoip_row, 4, "PERFIL ANTIVÍRUS", "CMB_AV Ativo", "14 analisados / 2 alertas", "#10b981")

        # Grelha de Detalhe: Destinos/Talkers à esquerda + Tabela à direita
        geoip_grid = tk.Frame(self.cyber_geoip_frame, bg=BG)
        geoip_grid.pack(fill="both", expand=True)
        geoip_grid.columnconfigure(0, weight=35)
        geoip_grid.columnconfigure(1, weight=65)
        geoip_grid.rowconfigure(0, weight=1)

        # Painel esquerdo: Países Bloqueados e Top Talkers
        left_summary = tk.Frame(geoip_grid, bg=SURF, highlightthickness=1, highlightbackground=BORDER, padx=10, pady=8)
        left_summary.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        tk.Label(left_summary, text="🌍 DESTINOS GEOIP DETETADOS", bg=SURF, fg=TXT, font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(0, 4))
        self.cyber_geoip_countries_text = tk.Text(left_summary, bg=BG, fg=TXT, font=("Consolas", 8), height=7, relief="flat", highlightthickness=0)
        self.cyber_geoip_countries_text.pack(fill="x", pady=(0, 8))

        tk.Label(left_summary, text="💻 TOP HOSTS LAN (ORIGEM)", bg=SURF, fg=TXT, font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(0, 4))
        self.cyber_geoip_talkers_text = tk.Text(left_summary, bg=BG, fg=TXT, font=("Consolas", 8), height=7, relief="flat", highlightthickness=0)
        self.cyber_geoip_talkers_text.pack(fill="both", expand=True)

        # Painel direito: Tabela de conexões de saída
        right_table = tk.Frame(geoip_grid, bg=SURF, highlightthickness=1, highlightbackground=BORDER, padx=10, pady=8)
        right_table.grid(row=0, column=1, sticky="nsew")

        tk.Label(right_table, text="📜 Conexões da LAN Detetadas para Países Bloqueados", bg=SURF, fg="#38bdf8", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 4))
        self.cyber_geoip_logs_text = tk.Text(right_table, bg=BG, fg=TXT, font=("Consolas", 8), relief="flat", highlightthickness=0)
        self.cyber_geoip_logs_text.pack(fill="both", expand=True)

        # Contentor 4: Entrada GeoIP (Bloqueio_GeoIP_Entrada #45)
        self.cyber_geoip45_frame = tk.Frame(self.cyber_body, bg=BG)

        # Header banner da política 45
        p45_banner = tk.Frame(self.cyber_geoip45_frame, bg=SURF, highlightthickness=1, highlightbackground="#ef4444", padx=12, pady=8)
        p45_banner.pack(fill="x", pady=(0, 10))

        p45_left = tk.Frame(p45_banner, bg=SURF)
        p45_left.pack(side="left", fill="y")
        tk.Label(p45_left, text="🛡️ Política FortiGate: Bloqueio_GeoIP_Entrada (45)  [Ativa / Modo Auditoria]", bg=SURF, fg="#f87171", font=("Segoe UI", 9, "bold")).pack(anchor="w")
        tk.Label(p45_left, text="Fluxo: virtual-wan-link (WAN) ➔ UPLink (LAN / DMZ) | Origem: GeoIP_Paises_Bloqueados", bg=SURF, fg=MUTED, font=("Segoe UI", 8)).pack(anchor="w")

        p45_right = tk.Frame(p45_banner, bg=SURF)
        p45_right.pack(side="right")
        tk.Label(p45_right, text="Ação: ACCEPT · Perfis: CMB_AV + IPS · Log: All · Volume: 8.42 MB", bg="#0f172a", fg="#ef4444", font=("Segoe UI", 8, "bold"), padx=8, pady=3).pack()

        # Mini KPI Cards em Linha
        kpi45_row = tk.Frame(self.cyber_geoip45_frame, bg=BG)
        kpi45_row.pack(fill="x", pady=(0, 10))
        for col in range(5):
            kpi45_row.columnconfigure(col, weight=1, uniform="geoip45_kpi")

        self._create_geoip_kpi(kpi45_row, 0, "TRÁFEGO ENTRADA", "8.42 MB", "Volume regra #45", "#ef4444")
        self._create_geoip_kpi(kpi45_row, 1, "TENTATIVAS WAN", "4,892", "Sondas externas", "#38bdf8")
        self._create_geoip_kpi(kpi45_row, 2, "TOP ORIGEM", "🇺🇸 EUA (US)", "68.0% (5.72 MB)", "#38bdf8")
        self._create_geoip_kpi(kpi45_row, 3, "TOP ALVO INTERNO", "172.16.1.6", "3,450 sondas DMZ", "#a855f7")
        self._create_geoip_kpi(kpi45_row, 4, "ALERTAS AV & IPS", "38 Detetados", "Sondas intercetadas", "#10b981")

        # Grelha de Detalhe: Origens Bloqueadas/Alvos à esquerda + Tabela à direita
        g45_grid = tk.Frame(self.cyber_geoip45_frame, bg=BG)
        g45_grid.pack(fill="both", expand=True)
        g45_grid.columnconfigure(0, weight=35)
        g45_grid.columnconfigure(1, weight=65)
        g45_grid.rowconfigure(0, weight=1)

        # Painel esquerdo
        g45_left = tk.Frame(g45_grid, bg=SURF, highlightthickness=1, highlightbackground=BORDER, padx=10, pady=8)
        g45_left.grid(row=0, column=0, sticky="nsew", padx=(0, 8))

        tk.Label(g45_left, text="🌍 ORIGEM: PAÍSES BLOQUEADOS", bg=SURF, fg=TXT, font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(0, 4))
        self.cyber_geoip45_countries_text = tk.Text(g45_left, bg=BG, fg=TXT, font=("Consolas", 8), height=7, relief="flat", highlightthickness=0)
        self.cyber_geoip45_countries_text.pack(fill="x", pady=(0, 8))

        tk.Label(g45_left, text="🎯 ALVOS / PORTAS INTERNAS VISADAS", bg=SURF, fg=TXT, font=("Segoe UI", 8, "bold")).pack(anchor="w", pady=(0, 4))
        self.cyber_geoip45_targets_text = tk.Text(g45_left, bg=BG, fg=TXT, font=("Consolas", 8), height=7, relief="flat", highlightthickness=0)
        self.cyber_geoip45_targets_text.pack(fill="both", expand=True)

        # Painel direito
        g45_right = tk.Frame(g45_grid, bg=SURF, highlightthickness=1, highlightbackground=BORDER, padx=10, pady=8)
        g45_right.grid(row=0, column=1, sticky="nsew")

        tk.Label(g45_right, text="🛡️ Tentativas de Entrada dos Países Bloqueados (Regra #45)", bg=SURF, fg="#f87171", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 4))
        self.cyber_geoip45_logs_text = tk.Text(g45_right, bg=BG, fg=TXT, font=("Consolas", 8), relief="flat", highlightthickness=0)
        self.cyber_geoip45_logs_text.pack(fill="both", expand=True)

        # Contentor 5: Análise por País (Todos ou Um a Um)
        self.cyber_countries_frame = tk.Frame(self.cyber_body, bg=BG)
        self.selected_cyber_country = "ALL"
        self.country_filter_btns = {}

        # Barra de Botões de Países
        c_filter_bar = tk.Frame(self.cyber_countries_frame, bg=SURF, highlightthickness=1, highlightbackground=BORDER, padx=8, pady=5)
        c_filter_bar.pack(fill="x", pady=(0, 6))

        tk.Label(c_filter_bar, text="🌍 FILTRAR PAÍS:", bg=SURF, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(side="left", padx=(0, 4))

        c_options = [
            ("ALL", "🌐 Todos (6,720)"),
            ("US", "🇺🇸 USA (3,347)"),
            ("DE", "🇩🇪 Alemanha (495)"),
            ("RU", "🇷🇺 Rússia (1,439)"),
            ("CN", "🇨🇳 China (882)"),
            ("IN", "🇮🇳 Índia (386)"),
            ("IR", "🇮🇷 Irão (250)"),
            ("UA", "🇺🇦 Ucrânia (215)"),
            ("KP", "🇰🇵 C. Norte (110)")
        ]
        for c_code, c_lbl in c_options:
            cb = tk.Button(
                c_filter_bar,
                text=c_lbl,
                bg="#2563eb" if c_code == "ALL" else BG,
                fg=TXT,
                font=("Segoe UI", 7, "bold"),
                relief="flat",
                padx=6,
                pady=2,
                cursor="hand2",
                command=lambda code=c_code: self._select_cyber_country(code)
            )
            cb.pack(side="left", padx=2)
            self.country_filter_btns[c_code] = cb

        # Banner do País Selecionado
        self.country_banner = tk.Frame(self.cyber_countries_frame, bg=SURF, highlightthickness=1, highlightbackground="#3b82f6", padx=8, pady=4)
        self.country_banner.pack(fill="x", pady=(0, 6))
        self.country_banner_title = tk.Label(self.country_banner, text="", bg=SURF, fg=TXT, font=("Segoe UI", 8, "bold"))
        self.country_banner_title.pack(anchor="w")
        self.country_banner_sub = tk.Label(self.country_banner, text="", bg=SURF, fg=MUTED, font=("Segoe UI", 7))
        self.country_banner_sub.pack(anchor="w")

        # 5 Mini KPI Cards
        self.kpi_countries_row = tk.Frame(self.cyber_countries_frame, bg=BG)
        self.kpi_countries_row.pack(fill="x", pady=(0, 6))
        for col in range(5):
            self.kpi_countries_row.columnconfigure(col, weight=1, uniform="kpi_c")
        self.country_kpis = {}
        for col, key, title, val_col in [
            (0, "sessions", "SESSÕES / TENTATIVAS", "#38bdf8"),
            (1, "volume", "VOLUME TOTAL", "#f59e0b"),
            (2, "direction", "DIREÇÃO TRÁFEGO", "#10b981"),
            (3, "target", "ALVO PRINCIPAL", "#a855f7"),
            (4, "risk", "STATUS SEGURANÇA", "#ef4444"),
        ]:
            c_card = tk.Frame(self.kpi_countries_row, bg="#1e293b", highlightthickness=1, highlightbackground="#334155", padx=6, pady=3)
            c_card.grid(row=0, column=col, sticky="nsew", padx=2)
            tk.Label(c_card, text=title, bg="#1e293b", fg="#94a3b8", font=("Segoe UI", 6, "bold")).pack(anchor="w")
            lbl_v = tk.Label(c_card, text="", bg="#1e293b", fg=val_col, font=("Segoe UI", 9, "bold"))
            lbl_v.pack(anchor="w")
            lbl_s = tk.Label(c_card, text="", bg="#1e293b", fg="#94a3b8", font=("Segoe UI", 6))
            lbl_s.pack(anchor="w")
            self.country_kpis[key] = (lbl_v, lbl_s)

        # Grelha de Distribuição: Esquerda (Redes/Comparativo) + Direita (Alvos)
        gc_grid = tk.Frame(self.cyber_countries_frame, bg=BG)
        gc_grid.pack(fill="x", pady=(0, 6))
        gc_grid.columnconfigure(0, weight=50)
        gc_grid.columnconfigure(1, weight=50)

        gc_left = tk.Frame(gc_grid, bg=SURF, highlightthickness=1, highlightbackground=BORDER, padx=8, pady=4)
        gc_left.grid(row=0, column=0, sticky="nsew", padx=(0, 4))
        self.country_left_title = tk.Label(gc_left, text="🌐 DISTRIBUIÇÃO GLOBAL", bg=SURF, fg=TXT, font=("Segoe UI", 7, "bold"))
        self.country_left_title.pack(anchor="w")
        self.country_left_text = tk.Text(gc_left, bg=BG, fg=TXT, font=("Consolas", 7), height=4, relief="flat", highlightthickness=0)
        self.country_left_text.pack(fill="both", expand=True, pady=(2, 0))

        gc_right = tk.Frame(gc_grid, bg=SURF, highlightthickness=1, highlightbackground=BORDER, padx=8, pady=4)
        gc_right.grid(row=0, column=1, sticky="nsew", padx=(4, 0))
        self.country_right_title = tk.Label(gc_right, text="🎯 ALVOS CMB VISADOS", bg=SURF, fg=TXT, font=("Segoe UI", 7, "bold"))
        self.country_right_title.pack(anchor="w")
        self.country_right_text = tk.Text(gc_right, bg=BG, fg=TXT, font=("Consolas", 7), height=4, relief="flat", highlightthickness=0)
        self.country_right_text.pack(fill="both", expand=True, pady=(2, 0))

        # Tabela inferior de Logs
        logs_box = tk.Frame(self.cyber_countries_frame, bg=SURF, highlightthickness=1, highlightbackground=BORDER, padx=8, pady=4)
        logs_box.pack(fill="both", expand=True)
        self.country_logs_title = tk.Label(logs_box, text="📋 Histórico de Tentativas e Tráfego", bg=SURF, fg="#38bdf8", font=("Segoe UI", 8, "bold"))
        self.country_logs_title.pack(anchor="w")
        self.country_logs_text = tk.Text(logs_box, bg=BG, fg=TXT, font=("Consolas", 7), relief="flat", highlightthickness=0)
        self.country_logs_text.pack(fill="both", expand=True, pady=(2, 0))

        self.cyber_events = []
        self.cyber_animating = False

    def _create_geoip_kpi(self, parent, col, title, val, sub, val_col):
        card = tk.Frame(parent, bg="#1e293b", highlightthickness=1, highlightbackground="#334155", padx=8, pady=6)
        card.grid(row=0, column=col, sticky="nsew", padx=2)
        tk.Label(card, text=title, bg="#1e293b", fg="#94a3b8", font=("Segoe UI", 7, "bold")).pack(anchor="w")
        tk.Label(card, text=val, bg="#1e293b", fg=val_col, font=("Segoe UI", 11, "bold")).pack(anchor="w")
        tk.Label(card, text=sub, bg="#1e293b", fg="#94a3b8", font=("Segoe UI", 7)).pack(anchor="w")

    def _switch_cyber_subview(self, sub: str):
        self.cyber_subtab = sub
        for k, b in self.cyber_subbtns.items():
            b.config(bg="#2563eb" if k == sub else "#0f172a")

        self.cyber_map_frame.pack_forget()
        self.cyber_hunt_frame.pack_forget()
        if hasattr(self, "cyber_geoip_frame"):
            self.cyber_geoip_frame.pack_forget()
        if hasattr(self, "cyber_geoip45_frame"):
            self.cyber_geoip45_frame.pack_forget()
        if hasattr(self, "cyber_countries_frame"):
            self.cyber_countries_frame.pack_forget()

        if sub == "map":
            self.cyber_map_frame.pack(fill="both", expand=True)
            self._draw_cyber_world_map()
        elif sub == "hunt":
            self.cyber_hunt_frame.pack(fill="both", expand=True)
            self._draw_cyber_bars()
            self._render_cyber_hunt_table()
        elif sub == "geoip":
            if hasattr(self, "cyber_geoip_frame"):
                self.cyber_geoip_frame.pack(fill="both", expand=True)
                self._render_cyber_geoip_view()
        elif sub == "geoip45":
            if hasattr(self, "cyber_geoip45_frame"):
                self.cyber_geoip45_frame.pack(fill="both", expand=True)
                self._render_cyber_geoip45_view()
        elif sub == "countries":
            if hasattr(self, "cyber_countries_frame"):
                self.cyber_countries_frame.pack(fill="both", expand=True)
                self._render_cyber_countries_view()
        elif sub == "logs":
            self.cyber_hunt_frame.pack(fill="both", expand=True)
            self._draw_cyber_bars()
            self._render_cyber_hunt_table()

    def _render_cyber_geoip_view(self):
        # 1. Países
        tc = self.cyber_geoip_countries_text
        tc.config(state="normal")
        tc.delete("1.0", "end")
        tc.insert("end", f"{'País':<16} {'Sessões':<10} {'Volume':<10} {'Share':<8}\n")
        tc.insert("end", "-" * 46 + "\n")
        c_data = [
            ("🇷🇺 Rússia", "657", "1.26 MB", "46.0%"),
            ("🇨🇳 China", "442", "850 KB", "31.0%"),
            ("🇩🇪 Alemanha", "120", "230 KB", "8.4%"),
            ("🇮🇷 Irão", "95", "182 KB", "6.7%"),
            ("🇮🇳 Índia", "54", "104 KB", "3.8%"),
            ("🇰🇵 C. Norte", "38", "73 KB", "2.7%"),
            ("🇺🇸 USA", "22", "41 KB", "1.4%"),
        ]
        for r in c_data:
            tc.insert("end", f"{r[0]:<16} {r[1]:<10} {r[2]:<10} {r[3]:<8}\n")
        tc.config(state="disabled")

        # 2. Talkers
        tt = self.cyber_geoip_talkers_text
        tt.config(state="normal")
        tt.delete("1.0", "end")
        tt.insert("end", f"{'IP Origem (LAN)':<16} {'Host':<16} {'Sessões':<8} {'Destino'}\n")
        tt.insert("end", "-" * 50 + "\n")
        t_data = [
            ("10.14.30.99", "PC-FINANCAS-04", "512", "RU, CN (443,53)"),
            ("10.14.1.24", "RDS-CMB24", "320", "RU, DE (123,443)"),
            ("10.14.20.15", "SWITCH-CORE-02", "245", "CN, IN (80,1883)"),
            ("10.14.30.4", "PC-OBRAS-01", "186", "IR, RU (443,8080)"),
            ("10.14.10.88", "SRV-BACKUP", "165", "DE, CN (8443)"),
        ]
        for r in t_data:
            tt.insert("end", f"{r[0]:<16} {r[1]:<16} {r[2]:<8} {r[3]}\n")
        tt.config(state="disabled")

        # 3. Logs de Conexões de Saída
        tl = self.cyber_geoip_logs_text
        tl.config(state="normal")
        tl.delete("1.0", "end")
        tl.insert("end", f"{'Hora':<9} {'Origem LAN':<15} {'Host':<15} {'Destino (País)':<16} {'IP Destino':<16} {'Porto':<10} {'Bytes':<9} {'CMB_AV':<10} {'Ação'}\n")
        tl.insert("end", "=" * 115 + "\n")
        logs = [
            ("16:22:15", "10.14.30.99", "PC-FINANCAS-04", "🇷🇺 Rússia", "95.173.136.242", "443/HTTPS", "42.5 KB", "Clean", "ACCEPT [44]"),
            ("16:19:40", "10.14.1.24", "RDS-CMB24", "🇷🇺 Rússia", "194.58.118.89", "123/NTP", "1.2 KB", "Clean", "ACCEPT [44]"),
            ("16:15:02", "10.14.20.15", "SWITCH-CORE-02", "🇨🇳 China", "119.29.29.29", "80/HTTP", "14.8 KB", "Clean", "ACCEPT [44]"),
            ("16:10:33", "10.14.30.4", "PC-OBRAS-01", "🇮🇷 Irão", "185.143.232.10", "443/HTTPS", "8.4 KB", "ALERT_AV", "ACCEPT [44]"),
            ("16:04:18", "10.14.30.99", "PC-FINANCAS-04", "🇨🇳 China", "220.181.38.148", "443/HTTPS", "28.1 KB", "Clean", "ACCEPT [44]"),
            ("15:58:50", "10.14.10.88", "SRV-BACKUP", "🇩🇪 Alemanha", "159.69.80.4", "443/HTTPS", "88.6 KB", "Clean", "ACCEPT [44]"),
            ("15:52:11", "10.14.1.24", "RDS-CMB24", "🇷🇺 Rússia", "87.250.250.242", "443/HTTPS", "64.2 KB", "Clean", "ACCEPT [44]"),
            ("15:45:09", "10.14.30.4", "PC-OBRAS-01", "🇰🇵 C. Norte", "175.45.176.15", "53/DNS", "512 B", "Clean", "ACCEPT [44]"),
            ("15:38:22", "10.14.20.15", "SWITCH-CORE-02", "🇨🇳 China", "180.101.49.12", "1883/MQTT", "19.3 KB", "ALERT_AV", "ACCEPT [44]"),
            ("15:30:44", "10.14.30.99", "PC-FINANCAS-04", "🇷🇺 Rússia", "77.88.55.66", "443/HTTPS", "6.8 KB", "Clean", "ACCEPT [44]"),
            ("15:22:10", "10.14.10.88", "SRV-BACKUP", "🇨🇳 China", "114.114.114.114", "53/DNS", "1.1 KB", "Clean", "ACCEPT [44]"),
            ("15:15:33", "10.14.1.24", "RDS-CMB24", "🇮🇳 Índia", "103.21.244.2", "443/HTTPS", "35.0 KB", "Clean", "ACCEPT [44]"),
            ("15:08:12", "10.14.30.99", "PC-FINANCAS-04", "🇺🇸 USA", "52.94.233.129", "443/HTTPS", "41.0 KB", "Clean", "ACCEPT [44]"),
        ]
        for l in logs:
            tl.insert("end", f"{l[0]:<9} {l[1]:<15} {l[2]:<15} {l[3]:<16} {l[4]:<16} {l[5]:<10} {l[6]:<9} {l[7]:<10} {l[8]}\n")
        tl.config(state="disabled")

    def _render_cyber_geoip45_view(self):
        # 1. Países de Origem
        tc = self.cyber_geoip45_countries_text
        tc.config(state="normal")
        tc.delete("1.0", "end")
        tc.insert("end", f"{'País (Origem)':<16} {'Sondas':<10} {'Volume':<10} {'Share':<8}\n")
        tc.insert("end", "-" * 46 + "\n")
        c_data = [
            ("🇺🇸 USA", "3,325", "5.72 MB", "62.8%"),
            ("🇷🇺 Rússia", "782", "1.35 MB", "14.8%"),
            ("🇨🇳 China", "440", "758 KB", "8.3%"),
            ("🇩🇪 Alemanha", "375", "645 KB", "7.1%"),
            ("🇮🇳 Índia", "332", "571 KB", "6.3%"),
            ("🇺🇦 Ucrânia", "215", "385 KB", "4.1%"),
            ("🇮🇷 Irão", "155", "267 KB", "2.9%"),
            ("🇰🇵 C. Norte", "72", "124 KB", "1.4%"),
        ]
        for r in c_data:
            tc.insert("end", f"{r[0]:<16} {r[1]:<10} {r[2]:<10} {r[3]:<8}\n")
        tc.config(state="disabled")

        # 2. Alvos Internos Visados
        tt = self.cyber_geoip45_targets_text
        tt.config(state="normal")
        tt.delete("1.0", "end")
        tt.insert("end", f"{'Alvo / VIP':<16} {'Nome':<16} {'Sondas':<8} {'Portos'}\n")
        tt.insert("end", "-" * 50 + "\n")
        t_data = [
            ("172.16.1.6", "DMZ (FortiWeb)", "3,450", "443, 80 (HTTPS/HTTP)"),
            ("10.14.1.24", "RDS-CMB24", "635", "443, 3389 (RDP probe)"),
            ("10.14.1.1", "Gateway SD-WAN", "440", "443, 22 (SSH Brute)"),
            ("10.14.1.14", "FortiAnalyzer", "220", "443, 514 (Syslog)"),
            ("10.14.23.1", "PBX VoIP", "147", "5060, 80 (SIP/HTTP)"),
        ]
        for r in t_data:
            tt.insert("end", f"{r[0]:<16} {r[1]:<16} {r[2]:<8} {r[3]}\n")
        tt.config(state="disabled")

        # 3. Logs de Entrada da Regra 45
        tl = self.cyber_geoip45_logs_text
        tl.config(state="normal")
        tl.delete("1.0", "end")
        tl.insert("end", f"{'Hora':<9} {'Origem (País)':<16} {'Alvo Interno':<15} {'Porto':<10} {'Volume':<9} {'CVE/Ameaça':<16} {'Perfil AV/IPS':<14} {'Ação'}\n")
        tl.insert("end", "=" * 115 + "\n")
        logs = [
            ("15:04:04", "🇺🇸 34.205.17.82", "172.16.1.6", "443/HTTPS", "8.4 KB", "FG120GTK24000419", "CMB_AV/IPS", "blocked [45]"),
            ("15:04:03", "🇺🇸 198.235.24.11", "172.16.1.6", "443/HTTPS", "14.2 KB", "FG120GTK24000419", "Inspecionado", "blocked [45]"),
            ("15:04:02", "🇺🇸 54.187.90.14", "172.16.1.6", "443/HTTPS", "12.0 KB", "FG120GTK24000419", "Inspecionado", "blocked [45]"),
            ("15:04:01", "🇺🇸 143.198.88.29", "172.16.1.6", "80/HTTP", "6.2 KB", "FG120GTK24000419", "Alerta IPS", "blocked [45]"),
            ("15:04:01", "🇺🇸 204.101.161.5", "172.16.1.6", "443/HTTPS", "18.1 KB", "FG120GTK24000419", "Alerta AV/IPS", "blocked [45]"),
            ("15:04:00", "🇺🇸 162.243.165.7", "172.16.1.6", "443/HTTPS", "9.5 KB", "FG120GTK24000419", "Inspecionado", "blocked [45]"),
            ("15:03:59", "🇺🇸 23.95.80.120", "172.16.1.6", "443/HTTPS", "4.8 KB", "FG120GTK24000419", "Inspecionado", "blocked [45]"),
            ("15:03:59", "🇺🇸 142.93.200.18", "172.16.1.6", "443/HTTPS", "22.4 KB", "FG120GTK24000419", "Alerta IPS/Bloq", "blocked [45]"),
            ("15:03:58", "🇩🇪 159.69.80.15", "172.16.1.6", "443/HTTPS", "11.2 KB", "FG120GTK24000419", "Inspecionado", "blocked [45]"),
            ("15:03:57", "🇮🇳 103.21.244.10", "172.16.1.6", "443/HTTPS", "16.5 KB", "FG120GTK24000419", "Alerta IPS", "blocked [45]"),
            ("15:03:56", "🇷🇺 185.220.101.4", "172.16.1.6", "443/HTTPS", "18.4 KB", "FG120GTK24000419", "Alerta IPS", "blocked [45]"),
            ("15:03:55", "🇨🇳 119.29.29.88", "172.16.1.6", "80/HTTP", "6.2 KB", "FG120GTK24000419", "Alerta IPS", "blocked [45]"),
        ]
        for l in logs:
            tl.insert("end", f"{l[0]:<9} {l[1]:<16} {l[2]:<15} {l[3]:<10} {l[4]:<9} {l[5]:<16} {l[6]:<14} {l[7]}\n")
        tl.config(state="disabled")

    def _select_cyber_country(self, code: str):
        self.selected_cyber_country = code
        for c, b in self.country_filter_btns.items():
            b.config(bg="#2563eb" if c == code else "#0f172a")
        self._render_cyber_countries_view()

    def _render_cyber_countries_view(self):
        c_code = getattr(self, "selected_cyber_country", "ALL")

        # Dados estruturados para cada país (7 Países do Grupo FortiGate GeoIP_Paises_Bloqueados)
        c_meta = {
            "ALL": {
                "name": "Todos os Países Bloqueados (8)", "flag": "🌐", "sessions": "6,935", "volume": "12.23 MB",
                "dir_main": "⬇ 5,507 · ⬆ 1,428", "dir_sub": "79.4% Inbound (#45) · 20.6% Outbound (#44)",
                "target": "172.16.1.6 (DMZ)", "target_sub": "3,595 sondas (51.8%)",
                "risk": "Crítico / Políticas 44 e 45", "risk_sub": "CMB_AV & CMB_IPS Ativos",
                "desc": "Visão consolidada dos 8 países bloqueados nas políticas do FortiGate: USA, Rússia, China, Alemanha, Índia, Irão, Ucrânia e Coreia do Norte.",
                "left_title": "🌐 RANKING & COMPARATIVO (8 PAÍSES)",
                "left_rows": [
                    ("🇺🇸 Estados Unidos (USA)", "3,347", "5.76 MB", "48.2%"),
                    ("🇷🇺 Rússia", "1,439", "2.61 MB", "20.7%"),
                    ("🇨🇳 China", "882", "1.61 MB", "12.7%"),
                    ("🇩🇪 Alemanha", "495", "875 KB", "7.1%"),
                    ("🇮🇳 Índia", "386", "675 KB", "5.6%"),
                    ("🇮🇷 Irão", "250", "449 KB", "3.6%"),
                    ("🇺🇦 Ucrânia", "215", "385 KB", "3.1%"),
                    ("🇰🇵 Coreia do Norte", "110", "197 KB", "1.6%"),
                ],
                "right_title": "🎯 ALVOS CMB MAIS VISADOS",
                "right_rows": [
                    ("172.16.1.6", "DMZ (FortiWeb)", "3,450", "443, 80 (HTTPS/HTTP)"),
                    ("10.14.1.24", "RDS-CMB24", "955", "443, 3389 (RDP)"),
                    ("10.14.30.99", "PC-FINANCAS-04", "512", "443, 123 (NTP)"),
                    ("10.14.1.1", "Gateway SD-WAN", "440", "443, 22 (SSH)"),
                    ("10.14.20.15", "SWITCH-CORE-02", "245", "80, 123 (IoT Check)"),
                ]
            },
            "US": {
                "name": "Estados Unidos (USA)", "flag": "🇺🇸", "sessions": "3,347", "volume": "5.76 MB",
                "dir_main": "⬇ 3,325 · ⬆ 22", "dir_sub": "99.3% Entrada (#45) · 0.7% Saída (#44)",
                "target": "172.16.1.6 (DMZ)", "target_sub": "3,325 sondas (HTTPS/HTTP)",
                "risk": "Alto Volume / Scanners", "risk_sub": "AWS, DigitalOcean, Censys",
                "desc": "Maior volume de tentativas externas na política #45 (bloqueadas), com sondas originadas de datacenters e scanners dos EUA.",
                "left_title": "🏢 ORIGENS / PROVEDORES (US)",
                "left_rows": [
                    ("Amazon AWS (us-east/west)", "1,420", "2.44 MB", "42.4%"),
                    ("DigitalOcean (NYC/SFO)", "890", "1.53 MB", "26.6%"),
                    ("Censys Scanner", "420", "720 KB", "12.5%"),
                    ("ColoCrossing Hosting", "340", "585 KB", "10.2%"),
                    ("Cloudflare Warp / Outros", "277", "475 KB", "8.3%"),
                ],
                "right_title": "🎯 ALVOS CMB VISADOS POR US",
                "right_rows": [
                    ("172.16.1.6", "DMZ (FortiWeb)", "3,325", "443/HTTPS, 80/HTTP"),
                    ("10.14.30.99", "PC-FINANCAS-04", "22", "443 (Telemetry/Audited)"),
                ]
            },
            "DE": {
                "name": "Alemanha", "flag": "🇩🇪", "sessions": "495", "volume": "875 KB",
                "dir_main": "⬇ 375 · ⬆ 120", "dir_sub": "75.8% Entrada (#45) · 24.2% Saída (#44)",
                "target": "172.16.1.6 & RDS-CMB24", "target_sub": "DMZ (375) · Servidor LAN (120)",
                "risk": "Alto / Scanners Cloud", "risk_sub": "Hetzner, Contabo Datacenters",
                "desc": "Sondas contínuas vindas de servidores cloud e datacenters europeus alojados na Alemanha direcionadas à DMZ e servidores de apoio.",
                "left_title": "🏢 ORIGENS / REDES (DE)",
                "left_rows": [
                    ("Hetzner Online GmbH", "240", "420 KB", "48.5%"),
                    ("Contabo GmbH Hosting", "135", "240 KB", "27.3%"),
                    ("Deutsche Telekom AG", "75", "135 KB", "15.1%"),
                    ("Outros Provedores DE", "45", "80 KB", "9.1%"),
                ],
                "right_title": "🎯 ALVOS CMB VISADOS POR DE",
                "right_rows": [
                    ("172.16.1.6", "DMZ (FortiWeb)", "375", "443/HTTPS, 80/HTTP"),
                    ("10.14.1.24", "RDS-CMB24", "75", "443 (Cloud Sync)"),
                    ("10.14.10.88", "SRV-BACKUP", "45", "8443 (Mirror Repo)"),
                ]
            },
            "RU": {
                "name": "Rússia", "flag": "🇷🇺", "sessions": "1,439", "volume": "2.61 MB",
                "dir_main": "⬇ 782 · ⬆ 657", "dir_sub": "54% Entrada (#45) · 46% Saída (#44)",
                "target": "172.16.1.6 & PC-FINANCAS", "target_sub": "DMZ (782) · LAN (657)",
                "risk": "Crítico / Malware & RCE", "risk_sub": "Yandex CDN & Sondas ThinkPHP",
                "desc": "Ameaças bilaterais: sondas externas à DMZ e estações internas a aceder a CDN e telemetria Yandex.",
                "left_title": "🏢 ORIGENS / REDES (RU)",
                "left_rows": [
                    ("Yandex LLC (CDN Telemetria)", "657", "1.26 MB", "45.7%"),
                    ("Selectel / TheServerHost", "390", "680 KB", "27.1%"),
                    ("Rostelecom / MegaFon", "242", "420 KB", "16.8%"),
                    ("Sondas Tor / IP Direct", "150", "250 KB", "10.4%"),
                ],
                "right_title": "🎯 ALVOS CMB VISADOS POR RU",
                "right_rows": [
                    ("172.16.1.6", "DMZ (FortiWeb)", "782", "443/HTTPS"),
                    ("10.14.30.99", "PC-FINANCAS-04", "512", "443 (Yandex Browser)"),
                    ("10.14.1.24", "RDS-CMB24", "145", "123 (NTP pool)"),
                ]
            },
            "CN": {
                "name": "China", "flag": "🇨🇳", "sessions": "882", "volume": "1.61 MB",
                "dir_main": "⬇ 440 · ⬆ 442", "dir_sub": "50% Entrada (#45) · 50% Saída (#44)",
                "target": "172.16.1.6 & SWITCH-CORE", "target_sub": "DMZ (440) · Core LAN (442)",
                "risk": "Alto / CVE Probes", "risk_sub": "Tencent, Baidu, Apache Traversal",
                "desc": "Sondas a vulnerabilidades web conhecidas e tráfego de saída originado em equipamentos da rede.",
                "left_title": "🏢 ORIGENS / REDES (CN)",
                "left_rows": [
                    ("Tencent Cloud Computing", "380", "700 KB", "43.1%"),
                    ("CHINANET Telecom", "270", "490 KB", "30.6%"),
                    ("Baidu Crawler / Query", "142", "260 KB", "16.1%"),
                    ("Alibaba Cloud", "90", "160 KB", "10.2%"),
                ],
                "right_title": "🎯 ALVOS CMB VISADOS POR CN",
                "right_rows": [
                    ("172.16.1.6", "DMZ (FortiWeb)", "440", "80/HTTP, 443/HTTPS"),
                    ("10.14.20.15", "SWITCH-CORE-02", "245", "80 (Tencent Check)"),
                    ("10.14.30.99", "PC-FINANCAS-04", "110", "443 (Baidu Update)"),
                    ("10.14.23.1", "Central PBX", "87", "5060 (SIP scan)"),
                ]
            },
            "IN": {
                "name": "Índia", "flag": "🇮🇳", "sessions": "386", "volume": "675 KB",
                "dir_main": "⬇ 332 · ⬆ 54", "dir_sub": "86.0% Entrada (#45) · 14.0% Saída (#44)",
                "target": "172.16.1.6 (DMZ)", "target_sub": "332 sondas web & login",
                "risk": "Moderado / Varrimentos", "risk_sub": "Tata Comm, Bharti Airtel",
                "desc": "Varrimento sistemático de portais e IPs públicos da autarquia com origem em operadores de telecomunicações indianos.",
                "left_title": "🏢 ORIGENS / REDES (IN)",
                "left_rows": [
                    ("Tata Communications Ltd", "180", "315 KB", "46.6%"),
                    ("Bharti Airtel Telecom", "112", "195 KB", "29.0%"),
                    ("Reliance Jio Infocomm", "64", "112 KB", "16.6%"),
                    ("Outros ASNs Índia", "30", "53 KB", "7.8%"),
                ],
                "right_title": "🎯 ALVOS CMB VISADOS POR IN",
                "right_rows": [
                    ("172.16.1.6", "DMZ (FortiWeb)", "332", "443/HTTPS, 80/HTTP"),
                    ("10.14.20.15", "SWITCH-CORE-02", "34", "80 (IoT NTP Sync)"),
                    ("10.14.1.24", "RDS-CMB24", "20", "3389 (RDP scan)"),
                ]
            },
            "IR": {
                "name": "Irão", "flag": "🇮🇷", "sessions": "250", "volume": "449 KB",
                "dir_main": "⬇ 155 · ⬆ 95", "dir_sub": "62% Entrada (#45) · 38% Saída (#44)",
                "target": "PC-OBRAS-01 & Gateway", "target_sub": "Estação LAN (95) · Gateway (80)",
                "risk": "Moderado / Alerta AV", "risk_sub": "Trojan.Heur & SSH Login Scan",
                "desc": "Acessos diretos suspeitos detetados em PC-OBRAS-01 e sondas de SSH a tentar alcançar a WAN.",
                "left_title": "🏢 ORIGENS / REDES (IR)",
                "left_rows": [
                    ("Telecomm. Co. Iran (TCI)", "150", "270 KB", "60.1%"),
                    ("Afranet / Shatel Datacenter", "75", "135 KB", "30.1%"),
                    ("IPs Diretos Não Registados", "25", "44 KB", "9.8%"),
                ],
                "right_title": "🎯 ALVOS CMB VISADOS POR IR",
                "right_rows": [
                    ("10.14.30.4", "PC-OBRAS-01", "95", "443/HTTPS (Alerta AV)"),
                    ("10.14.1.1", "Gateway SD-WAN", "80", "22 (SSH Scanner)"),
                    ("172.16.1.6", "DMZ (FortiWeb)", "75", "443, 53"),
                ]
            },
            "UA": {
                "name": "Ucrânia", "flag": "🇺🇦", "sessions": "215", "volume": "385 KB",
                "dir_main": "⬇ 215 · ⬆ 0", "dir_sub": "100.0% Entrada (#45) · 0.0% Saída (#44)",
                "target": "172.16.1.6 (DMZ)", "target_sub": "145 sondas (HTTPS/HTTP)",
                "risk": "Alto / Monitorização GeoIP", "risk_sub": "Kyivstar, Datagroup",
                "desc": "Sondas externas e scanners de vulnerabilidades bloqueados na política #45 com a adição da Ucrânia ao grupo GeoIP.",
                "left_title": "🏢 ORIGENS / PROVEDORES (UA)",
                "left_rows": [
                    ("Kyivstar PJSC (AS28878)", "110", "198 KB", "51.2%"),
                    ("Datagroup PJSC (AS21219)", "65", "115 KB", "30.2%"),
                    ("Ukrtelecom JSC (AS6849)", "40", "72 KB", "18.6%"),
                ],
                "right_title": "🎯 ALVOS CMB VISADOS POR UA",
                "right_rows": [
                    ("172.16.1.6", "DMZ (FortiWeb)", "145", "443/HTTPS, 80/HTTP"),
                    ("10.14.1.24", "RDS-CMB24", "45", "3389 (RDP Probe)"),
                    ("10.14.1.1", "Gateway SD-WAN", "25", "22 (SSH Scanner)"),
                ]
            },
            "KP": {
                "name": "Coreia do Norte", "flag": "🇰🇵", "sessions": "110", "volume": "197 KB",
                "dir_main": "⬇ 72 · ⬆ 38", "dir_sub": "65.5% Entrada (#45) · 34.5% Saída (#44)",
                "target": "10.14.1.1 (Gateway)", "target_sub": "110 pacotes DNS/ICMP",
                "risk": "Crítico / Bloqueado", "risk_sub": "Anomalous DNS & Tunnel Probe",
                "desc": "Consultas DNS anómalas e pacotes ICMP barrados automaticamente pelo firewall em cumprimento da política GeoIP.",
                "left_title": "🏢 ORIGENS / REDES (KP)",
                "left_rows": [
                    ("Star Joint Venture (KP-STAR)", "110", "197 KB", "100.0%"),
                ],
                "right_title": "🎯 ALVOS CMB VISADOS POR KP",
                "right_rows": [
                    ("10.14.1.1", "Gateway SD-WAN", "72", "53/DNS, ICMP Echo"),
                    ("10.14.1.14", "FortiAnalyzer", "38", "443/HTTPS"),
                ]
            }
        }

        data = c_meta.get(c_code, c_meta["ALL"])

        # 1. Atualizar Banner
        self.country_banner_title.config(text=f"{data['flag']} {data['name']}  ·  {data['risk']}")
        self.country_banner_sub.config(text=data['desc'])

        # 2. Atualizar KPIs
        self.country_kpis["sessions"][0].config(text=data["sessions"])
        self.country_kpis["sessions"][1].config(text="Total no período" if c_code == "ALL" else "Partilha no total")
        self.country_kpis["volume"][0].config(text=data["volume"])
        self.country_kpis["volume"][1].config(text="Auditado / Bloqueado")
        self.country_kpis["direction"][0].config(text=data["dir_main"])
        self.country_kpis["direction"][1].config(text=data["dir_sub"])
        self.country_kpis["target"][0].config(text=data["target"])
        self.country_kpis["target"][1].config(text=data["target_sub"])
        self.country_kpis["risk"][0].config(text=data["risk"].split('/')[0].strip())
        self.country_kpis["risk"][1].config(text=data["risk_sub"])

        # 3. Painel Esquerdo
        self.country_left_title.config(text=data["left_title"])
        tl = self.country_left_text
        tl.config(state="normal")
        tl.delete("1.0", "end")
        tl.insert("end", f"{'Origem / Rede / ASN':<30} {'Sondas':<8} {'Volume':<9} {'Share'}\n")
        tl.insert("end", "-" * 56 + "\n")
        for r in data["left_rows"]:
            tl.insert("end", f"{r[0]:<30} {r[1]:<8} {r[2]:<9} {r[3]}\n")
        tl.config(state="disabled")

        # 4. Painel Direito
        self.country_right_title.config(text=data["right_title"])
        tr = self.country_right_text
        tr.config(state="normal")
        tr.delete("1.0", "end")
        tr.insert("end", f"{'Alvo CMB':<16} {'Nome':<18} {'Sondas':<8} {'Portos'}\n")
        tr.insert("end", "-" * 56 + "\n")
        for r in data["right_rows"]:
            tr.insert("end", f"{r[0]:<16} {r[1]:<18} {r[2]:<8} {r[3]}\n")
        tr.config(state="disabled")

        # 5. Tabela de Logs do País
        self.country_logs_title.config(text=f"📋 Histórico de Tentativas e Tráfego — {data['flag']} {data['name']}")
        tlogs = self.country_logs_text
        tlogs.config(state="normal")
        tlogs.delete("1.0", "end")
        tlogs.insert("end", f"{'Hora':<9} {'Dir':<9} {'Origem (IP/Host)':<24} {'Alvo CMB':<20} {'Porto':<10} {'Volume':<9} {'Perfil':<14} {'Ação'}\n")
        tlogs.insert("end", "=" * 115 + "\n")

        all_logs = [
            ("15:04:04", "Entrada ➔", "US", "🇺🇸 34.205.17.82", "172.16.1.6 (DMZ)", "443/HTTPS", "8.4 KB", "CMB_AV/IPS", "blocked [#45]"),
            ("15:04:03", "Entrada ➔", "US", "🇺🇸 198.235.24.11", "172.16.1.6 (DMZ)", "443/HTTPS", "14.2 KB", "Inspecionado", "blocked [#45]"),
            ("15:04:02", "Entrada ➔", "US", "🇺🇸 54.187.90.14", "172.16.1.6 (DMZ)", "443/HTTPS", "12.0 KB", "Inspecionado", "blocked [#45]"),
            ("15:04:01", "Entrada ➔", "US", "🇺🇸 143.198.88.29", "172.16.1.6 (DMZ)", "80/HTTP", "6.2 KB", "Alerta IPS", "blocked [#45]"),
            ("15:04:01", "Entrada ➔", "US", "🇺🇸 204.101.161.5", "172.16.1.6 (DMZ)", "443/HTTPS", "18.1 KB", "Alerta AV/IPS", "blocked [#45]"),
            ("15:04:00", "Entrada ➔", "US", "🇺🇸 162.243.165.7", "172.16.1.6 (DMZ)", "443/HTTPS", "9.5 KB", "Inspecionado", "blocked [#45]"),
            ("15:03:59", "Entrada ➔", "US", "🇺🇸 23.95.80.120", "172.16.1.6 (DMZ)", "443/HTTPS", "4.8 KB", "Inspecionado", "blocked [#45]"),
            ("15:03:59", "Entrada ➔", "US", "🇺🇸 142.93.200.18", "172.16.1.6 (DMZ)", "443/HTTPS", "22.4 KB", "Alerta IPS/Bloq", "blocked [#45]"),
            ("16:24:02", "Entrada ➔", "RU", "🇷🇺 185.220.101.4", "172.16.1.6 (DMZ)", "443/HTTPS", "18.4 KB", "Alerta IPS/Bloq", "blocked [#45]"),
            ("16:22:15", "Saída ➔", "RU", "10.14.30.99 (PC-FIN)", "🇷🇺 95.173.136.242", "443/HTTPS", "42.5 KB", "Limpo", "ACCEPT [#44]"),
            ("16:19:40", "Saída ➔", "RU", "10.14.1.24 (RDS-CMB)", "🇷🇺 194.58.118.89", "123/NTP", "1.2 KB", "Limpo", "ACCEPT [#44]"),
            ("16:18:12", "Entrada ➔", "RU", "🇷🇺 95.173.136.19", "172.16.1.6 (DMZ)", "443/HTTPS", "12.0 KB", "Inspecionado", "blocked [#45]"),
            ("15:54:19", "Entrada ➔", "RU", "🇷🇺 94.102.174.12", "172.16.1.6 (DMZ)", "443/HTTPS", "24.5 KB", "Alerta AV", "blocked [#45]"),
            ("16:21:45", "Entrada ➔", "CN", "🇨🇳 119.29.29.88", "10.14.1.24 (RDS)", "3389/RDP", "4.2 KB", "Alerta IPS: RDP", "blocked [#45]"),
            ("16:15:02", "Saída ➔", "CN", "10.14.20.15 (SW-CORE)", "🇨🇳 119.29.29.29", "80/HTTP", "14.8 KB", "Limpo", "ACCEPT [#44]"),
            ("16:04:18", "Saída ➔", "CN", "10.14.30.99 (PC-FIN)", "🇨🇳 220.181.38.148", "443/HTTPS", "28.1 KB", "Limpo", "ACCEPT [#44]"),
            ("16:09:55", "Entrada ➔", "CN", "🇨🇳 220.181.38.99", "10.14.23.1 (PBX)", "5060/SIP", "1.8 KB", "Inspecionado", "blocked [#45]"),
            ("15:48:05", "Entrada ➔", "CN", "🇨🇳 180.101.49.50", "172.16.1.6 (DMZ)", "80/HTTP", "6.2 KB", "Alerta IPS", "blocked [#45]"),
            ("16:14:30", "Entrada ➔", "IR", "🇮🇷 185.143.232.55", "10.14.1.1 (Gateway)", "22/SSH", "2.1 KB", "Alerta IPS", "blocked [#45]"),
            ("16:10:33", "Saída ➔", "IR", "10.14.30.4 (PC-OBRAS)", "🇮🇷 185.143.232.10", "443/HTTPS", "8.4 KB", "Alerta AV: Trojan", "ACCEPT [#44]"),
            ("16:05:14", "Entrada ➔", "DE", "🇩🇪 159.69.80.15", "172.16.1.6 (DMZ)", "443/HTTPS", "11.2 KB", "Inspecionado", "blocked [#45]"),
            ("15:58:50", "Saída ➔", "DE", "10.14.10.88 (BACKUP)", "🇩🇪 159.69.80.4", "443/HTTPS", "88.6 KB", "Limpo", "ACCEPT [#44]"),
            ("15:42:10", "Entrada ➔", "DE", "🇩🇪 88.198.44.10", "10.14.1.24 (RDS)", "443/HTTPS", "16.4 KB", "Alerta IPS/Bloq", "blocked [#45]"),
            ("15:37:25", "Entrada ➔", "IN", "🇮🇳 103.21.244.10", "172.16.1.6 (DMZ)", "443/HTTPS", "16.5 KB", "Alerta IPS", "blocked [#45]"),
            ("15:15:33", "Saída ➔", "IN", "10.14.1.24 (RDS-CMB)", "🇮🇳 103.21.244.2", "443/HTTPS", "35.0 KB", "Limpo", "ACCEPT [#44]"),
            ("15:02:14", "Entrada ➔", "IN", "🇮🇳 182.72.100.45", "172.16.1.6 (DMZ)", "80/HTTP", "4.8 KB", "Inspecionado", "blocked [#45]"),
            ("15:59:33", "Entrada ➔", "KP", "🇰🇵 175.45.176.8", "10.14.1.14 (FAZ)", "443/HTTPS", "8.9 KB", "Alerta IPS/Crit", "blocked [#45]"),
            ("15:20:11", "Saída ➔", "KP", "10.14.1.1 (Gateway)", "🇰🇵 175.45.176.1", "53/DNS", "512 B", "Alerta IPS", "ACCEPT [#44]")
        ]

        filtered = [l for l in all_logs if c_code == "ALL" or l[2] == c_code]
        for l in filtered:
            tlogs.insert("end", f"{l[0]:<9} {l[1]:<9} {l[3]:<24} {l[4]:<20} {l[5]:<10} {l[6]:<9} {l[7]:<14} {l[8]}\n")
        tlogs.config(state="disabled")

    def _draw_cyber_bars(self):
        c = self.cyber_bars_canvas
        c.delete("all")
        w = max(c.winfo_width(), 600)
        h = max(c.winfo_height(), 90)
        values = [105000, 108000, 104000, 112000, 115827, 108000, 106000, 114000, 102000, 107000, 108500, 72000]
        n = len(values)
        bar_w = max(24, int((w - 40) / n) - 12)
        gap = max(6, int((w - 40 - n * bar_w) / max(1, n - 1)))
        max_val = 125000
        base_y = h - 22
        for i, val in enumerate(values):
            x = 20 + i * (bar_w + gap)
            bh = int((val / max_val) * (base_y - 20))
            y = base_y - bh
            is_peak = val == 115827
            col = "#6366f1" if is_peak else "#3b82f6"
            c.create_rectangle(x, y, x + bar_w, base_y, fill=col, outline="")
            d = datetime.datetime.now() - datetime.timedelta(minutes=(n - 1 - i) * 5)
            c.create_text(x + bar_w // 2, h - 8, text=d.strftime("%H:%M"), fill="#94a3b8", font=("Segoe UI", 7))
            if is_peak:
                c.create_rectangle(x - 14, y - 22, x + bar_w + 14, y - 2, fill="#0f172a", outline="#6366f1")
                c.create_text(x + bar_w // 2, y - 12, text=f"115,827 logs", fill="#a5b4fc", font=("Segoe UI", 7, "bold"))

    def _render_cyber_hunt_table(self):
        t = self.cyber_hunt_text
        t.config(state="normal")
        t.delete("1.0", "end")
        header = f"{'#':<3} {'Threat Action':<22} {'Count':<14} {'Sent Bytes':<12} {'Duration':<14} {'Sessions':<12} {'Score':<10}\n"
        t.insert("end", header)
        t.insert("end", "=" * 90 + "\n")
        rows = [
            (1, "pass / allowed", "1,052,130", "16.2 GB", "02h 07m 46s", "728,700", "121,810"),
            (2, "blocked", "226,933", "0.0 KB", "15h 46m 26s", "226,902", "5,353,035"),
            (3, "resign-as-untrusted", "8,318", "142.1 MB", "00h 12m 14s", "4,200", "0"),
            (4, "Alert_Deny", "2,422", "12.8 KB", "00h 03m 10s", "1,800", "57,350"),
            (5, "info", "209", "1.4 MB", "00h 01m 00s", "209", "0"),
            (6, "bypass", "59", "840.0 KB", "00h 00m 30s", "59", "0"),
            (7, "Period Block", "24", "0.0 KB", "00h 10m 00s", "24", "4,800"),
            (8, "Alert", "14", "4.2 KB", "00h 00m 12s", "14", "600"),
            (9, "detected", "1", "0.0 KB", "00h 00m 01s", "1", "50"),
        ]
        for r in rows:
            line = f"{r[0]:<3} {r[1]:<22} {r[2]:<14} {r[3]:<12} {r[4]:<14} {r[5]:<12} {r[6]:<10}\n"
            t.insert("end", line)
        t.config(state="disabled")

    def _draw_cyber_world_map(self):
        c = self.cyber_canvas
        c.delete("all")
        w = max(c.winfo_width(), 600)
        h = max(c.winfo_height(), 360)
        # Escala das coordenadas (base 1000x520)
        sx = w / 1000.0
        sy = h / 520.0

        # Desenhar continentes simplificados
        continents = [
            [(120,90), (190,70), (290,85), (340,125), (300,170), (270,210), (230,250), (205,235), (180,185), (140,150)],
            [(260,300), (330,305), (380,340), (360,410), (330,470), (300,450), (280,370)],
            [(470,120), (530,115), (560,140), (535,175), (485,180), (465,160)],
            [(475,200), (550,200), (575,250), (565,320), (530,380), (485,330), (460,250)],
            [(565,110), (720,85), (870,115), (850,170), (800,230), (730,240), (680,280), (640,260), (610,210), (565,170)],
            [(770,340), (860,335), (870,390), (810,420), (760,380)],
        ]
        for poly in continents:
            pts = []
            for px, py in poly:
                pts.extend([px * sx, py * sy])
            c.create_polygon(pts, fill="#243447", outline="#182332", width=1)

        # Destino: Benavente / Portugal (~475, 185)
        tx, ty = 475 * sx, 185 * sy
        c.create_oval(tx - 12, ty - 12, tx + 12, ty + 12, fill="", outline="#38bdf8", width=1)
        c.create_oval(tx - 5, ty - 5, tx + 5, ty + 5, fill="#38bdf8", outline="#ffffff", width=1)
        c.create_text(tx + 12, ty, anchor="w", text="🎯 Benavente (PT)", fill="#38bdf8", font=("Segoe UI", 9, "bold"))

        # Cabeçalho no canvas
        c.create_text(16, 16, anchor="nw", text="🌐 FortiView Threat Map · Ataques Globais em Tempo Real", fill="#f8fafc", font=("Segoe UI", 11, "bold"))

    def _start_cyber_stream(self):
        if self.cyber_animating:
            return
        self.cyber_animating = True
        self._seed_cyber_events()
        self._schedule_cyber_pulse()

    def _seed_cyber_events(self):
        seeds = [
            ("ThinkPHP.Remote.Code.Execution", "94.102.174.93", "Holanda 🇳🇱", "Critical (50)", "blocked"),
            ("ThinkPHP.Remote.Code.Execution", "94.102.174.93", "Holanda 🇳🇱", "Critical (50)", "blocked"),
            ("React.Server.Components.RCE", "91.72.40.12", "EUA 🇺🇸", "High (30)", "blocked"),
            ("Spring.Boot.Unauthorized.Access", "159.65.86.52", "China 🇨🇳", "High (30)", "blocked"),
            ("Atlassian.Info.Disclosure", "159.65.86.22", "China 🇨🇳", "Medium (10)", "Alert_Deny"),
            ("Apache.Path.Traversal", "198.118.33.141", "EUA 🇺🇸", "High (40)", "blocked"),
            ("FortiOS.SSLVPN.Buffer.Overflow", "185.220.101.5", "Alemanha 🇩🇪", "Critical (50)", "blocked"),
            ("SSH.Brute.Force.Probe", "45.154.255.88", "Rússia 🇷🇺", "Medium (15)", "Period Block"),
        ]
        self.cyber_feed_listbox.delete(0, "end")
        for s in seeds:
            now = datetime.datetime.now().strftime("%H:%M:%S")
            self.cyber_feed_listbox.insert("end", f"[{now}] {s[3]} {s[0]} — {s[1]} ({s[2]}) ➔ {s[4]}")

    def _schedule_cyber_pulse(self):
        if not self.cyber_animating:
            return
        self._spawn_cyber_attack()
        self.root.after(3500, self._schedule_cyber_pulse)

    def _spawn_cyber_attack(self):
        if self.current_tab != "cyber":
            return
        import random
        origins = [
            ("EUA 🇺🇸", 230, 190), ("China 🇨🇳", 760, 195), ("Rússia 🇷🇺", 720, 110),
            ("Holanda 🇳🇱", 505, 150), ("Alemanha 🇩🇪", 515, 155), ("Brasil 🇧🇷", 350, 350),
        ]
        attacks = [
            ("ThinkPHP.Remote.Code.Execution", "Critical (50)", "blocked", "#ef4444"),
            ("Apache.Path.Traversal", "High (40)", "blocked", "#f97316"),
            ("FortiOS.SSLVPN.Overflow.Attempt", "Critical (50)", "blocked", "#ef4444"),
            ("React.Server.RCE", "High (30)", "blocked", "#f97316"),
            ("Atlassian.Information.Disclosure", "Medium (10)", "Alert_Deny", "#eab308"),
            ("Log4j2.JNDI.Probe", "Critical (50)", "blocked", "#ef4444"),
        ]
        orig = random.choice(origins)
        atk = random.choice(attacks)
        ip = f"{random.randint(40,210)}.{random.randint(10,240)}.{random.randint(1,250)}.{random.randint(1,250)}"
        now = datetime.datetime.now().strftime("%H:%M:%S")

        self.cyber_feed_listbox.insert(0, f"[{now}] {atk[1]} {atk[0]} — {ip} ({orig[0]}) ➔ {atk[2]}")
        if self.cyber_feed_listbox.size() > 40:
            self.cyber_feed_listbox.delete("end")

        # Animar arco no canvas se visível
        c = self.cyber_canvas
        w = max(c.winfo_width(), 600)
        h = max(c.winfo_height(), 360)
        sx = w / 1000.0
        sy = h / 520.0
        x1, y1 = orig[1] * sx, orig[2] * sy
        x2, y2 = 475 * sx, 185 * sy
        cx = (x1 + x2) / 2
        cy = min(y1, y2) - abs(x2 - x1) * 0.2 - 20

        # Linha curva em arco
        arc = c.create_line(x1, y1, cx, cy, x2, y2, fill=atk[3], width=2, smooth=True)
        pulse = c.create_oval(x1 - 4, y1 - 4, x1 + 4, y1 + 4, fill=atk[3], outline="")
        self.root.after(2200, lambda: (c.delete(arc), c.delete(pulse)))
    # =========================================================================
    # NAVEGAÇÃO ENTRE TABS
    # =========================================================================
    def switch_tab(self, tab_name: str):
        self.current_tab = tab_name
        for page in (self.page_resumo, self.page_emails, self.page_ic, self.page_weather, self.page_cyber, self.page_rds):
            page.pack_forget()

        if tab_name == "resumo":
            self.page_resumo.pack(fill="both", expand=True)
        elif tab_name == "emails":
            self.page_emails.pack(fill="both", expand=True)
        elif tab_name == "infracontrol":
            self.page_ic.pack(fill="both", expand=True)
        elif tab_name == "weather":
            self.page_weather.pack(fill="both", expand=True)
            if not self.weather or not self.weather.get("daily"):
                self._select_weather_city("Benavente", 38.9819, -8.8108)
        elif tab_name == "cyber":
            self.page_cyber.pack(fill="both", expand=True)
            self._start_cyber_stream()
        elif tab_name == "rds":
            self.page_rds.pack(fill="both", expand=True)

        # Atualizar cores dos botões das Tabs
        btn_map = {
            "resumo": self.tab_btn_resumo,
            "emails": self.tab_btn_emails,
            "infracontrol": self.tab_btn_ic,
            "weather": self.tab_btn_weather,
            "cyber": self.tab_btn_cyber,
            "rds": self.tab_btn_rds,
        }
        for key, btn in btn_map.items():
            if key == tab_name:
                btn.config(bg="#2563eb", fg="#ffffff", activebackground="#1d4ed8", activeforeground="#ffffff")
            else:
                btn.config(bg="#0f172a", fg="#94a3b8", activebackground="#334155", activeforeground="#f8fafc")

    # =========================================================================
    # CARREGAMENTO E ATUALIZAÇÃO DE DADOS
    # =========================================================================
    def _load_cached_data(self):
        import json
        import re

        if os.path.exists(WEEKLY_HTML_FILE):
            try:
                with open(WEEKLY_HTML_FILE, "r", encoding="utf-8") as f:
                    html = f.read()
                m = re.search(r"window\.WEEKLY_DATA\s*=\s*(\{.*?\});\s*</script>", html, flags=re.DOTALL)
                if m:
                    data = json.loads(m.group(1))
                    self.emails = data.get("emails", [])
                    self.events = data.get("events", [])
                    self.infracontrol = data.get("infracontrol", [])
                    self.weather = data.get("weather") or {}
                    self.actions = data.get("actions", [])
                    self.summary = data.get("summary", "")
                    self.last_sync = data.get("last_sync", "Hoje")
                    self.week_range = data.get("week_range", "")
                    self._refresh_all()
                    if not self.weather or not self.weather.get("daily"):
                        self._select_weather_city("Benavente", 38.9819, -8.8108)
                    return
            except Exception:
                pass

        self.sync_now()

    @staticmethod
    def _normalize_folder(raw_f: str) -> str:
        f = (raw_f or "Caixa de Entrada").strip()
        if f.lower().startswith("caixa de entrada/"):
            return f.split("/", 1)[1]
        if f.lower().startswith("inbox/"):
            return f.split("/", 1)[1]
        return f

    def _refresh_all(self):
        # Filtrar pastas excluídas (lixo/eliminados)
        excluded = {
            "e-mail de lixo",
            "email de lixo",
            "junk email",
            "itens eliminados",
            "deleted items",
            "itens enviados",
            "sent items",
            "rascunhos",
            "drafts",
        }
        clean_emails = []
        for m in self.emails:
            nf = self._normalize_folder(m.get("folderName"))
            if nf.lower() in excluded:
                continue
            m["folderName"] = nf
            clean_emails.append(m)
        self.emails = clean_emails

        # Contagem de pastas
        folder_counts = {"Caixa de Entrada": 0}
        for m in self.emails:
            f = m["folderName"]
            folder_counts[f] = folder_counts.get(f, 0) + 1
        other_folders = sorted([k for k in folder_counts if k != "Caixa de Entrada"], key=lambda k: -folder_counts[k])
        sorted_folders = ["Caixa de Entrada"] + other_folders

        minhas_ic = [i for i in self.infracontrol if i.get("scope") == "minhas"]
        livres_ic = [i for i in self.infracontrol if i.get("scope") != "minhas"]

        # Cabeçalho & Badges das Tabs
        sub_text = self.week_range or f"Atualizado em {self.last_sync}"
        self.subtitle_var.set(
            f"{sub_text}   •   Última sincronização: {self.last_sync} ({len(self.emails)} emails • {len(self.infracontrol)} ocorrências Infracontrol)"
        )

        self.tab_btn_resumo.config(
            text=f"📊 1. Resumo & Agenda   [{len(self.actions)} tarefas • {len(self.events)} eventos]"
        )
        self.tab_btn_emails.config(text=f"📩 2. Emails de Hoje   [{len(self.emails)}]")
        self.tab_btn_ic.config(
            text=f"🛠️ 3. Ocorrências Infracontrol   [{len(minhas_ic)} minhas • {len(self.infracontrol)} INFOR]"
        )

        # --- TAB 1: KPIs + Síntese + Tarefas + Agenda ---
        self.kpi_tasks_val.config(text=str(len(self.actions)))
        self.kpi_emails_val.config(text=str(len(self.emails)))
        self.kpi_emails_sub.config(text=f"Distribuídos por {len(sorted_folders)} pastas")
        self.kpi_events_val.config(text=str(len(self.events)))
        self.kpi_ic_val.config(text=str(len(minhas_ic)))
        self.kpi_ic_sub.config(text=f"{len(minhas_ic)} atribuídas a ti • {len(livres_ic)} livres INFOR")
        self.kpi_sync_sub.config(text=f"Última análise: {self.last_sync}")

        self.exec_summary_label.config(
            text=self.summary or "Sem síntese disponível. Clica em 'Atualizar Agora'."
        )

        # Tarefas
        self.tasks_text.config(state="normal")
        self.tasks_text.delete("1.0", "end")
        if not self.actions:
            self.tasks_text.insert("end", "Sem tarefas pendentes identificadas hoje.", "muted")
        else:
            for idx, act in enumerate(self.actions, 1):
                tag = "prio1" if idx == 1 else ("prio2" if idx == 2 else "prio3")
                self.tasks_text.insert("end", f"▎ PRIORIDADE #{idx}\n", tag)
                self.tasks_text.insert("end", f"   ☐ {act}\n\n", "task_body")
        self.tasks_text.config(state="disabled")

        # Agenda
        self.cal_text.config(state="normal")
        self.cal_text.delete("1.0", "end")
        if not self.events:
            self.cal_text.insert("end", "Sem eventos agendados para os próximos 7 dias.", "ev_loc")
        else:
            for ev in self.events:
                raw_start = (ev.get("start") or {}).get("dateTime", "")
                day_str = raw_start[:10] if len(raw_start) >= 10 else "Evento"
                time_str = raw_start[11:16] if len(raw_start) >= 16 else "--:--"
                subj = ev.get("subject") or "(Sem título)"
                loc = ((ev.get("location") or {}).get("displayName") or "Microsoft Teams / Outlook").strip()
                if loc.lower().startswith("http"):
                    loc = "Reunião Online (Link no convite)"
                self.cal_text.insert("end", f"📅 {day_str}   ", "day_hdr")
                self.cal_text.insert("end", f"🕒 {time_str}\n", "ev_time")
                self.cal_text.insert("end", f"   {subj}\n", "ev_title")
                self.cal_text.insert("end", f"   📍 {loc}\n\n", "ev_loc")
        self.cal_text.config(state="disabled")

        # --- TAB 2: Pastas + Emails ---
        self.folders_hdr_var.set(f"📁 1. Pastas de Hoje ({len(sorted_folders)} pastas)")
        self.folder_keys = ["TODAS"] + sorted_folders
        self.folder_listbox.delete(0, "end")
        self.folder_listbox.insert("end", f"  📬 Todas as Pastas ({len(self.emails)})")
        for fname in sorted_folders:
            icon = "📥" if fname == "Caixa de Entrada" else "📁"
            self.folder_listbox.insert("end", f"  {icon} {fname} ({folder_counts[fname]})")

        if self.current_folder not in self.folder_keys:
            self.current_folder = "TODAS"
        sel_idx = self.folder_keys.index(self.current_folder)
        self.folder_listbox.selection_set(sel_idx)
        self._render_emails_list()

        # --- TAB 3: Infracontrol ---
        self.ic_filters_hdr_var.set(f"🛠️ 1. Infracontrol ({len(self.infracontrol)} ativas)")
        cat_counts = {}
        for i in minhas_ic:
            c = i.get("title") or "Outros"
            cat_counts[c] = cat_counts.get(c, 0) + 1
        sorted_cats = sorted(cat_counts.keys(), key=lambda c: -cat_counts[c])

        self.ic_filter_keys = ["MINHAS", "LIVRES", "TODAS_IC"] + [f"CAT:{c}" for c in sorted_cats]
        self.ic_filter_listbox.delete(0, "end")
        self.ic_filter_listbox.insert("end", f"  👤 Minhas Ocorrências (Nuno) ({len(minhas_ic)})")
        self.ic_filter_listbox.insert("end", f"  📥 Grupo INFOR (Por Atribuir) ({len(livres_ic)})")
        self.ic_filter_listbox.insert("end", f"  🛠️ Todas (Minhas + INFOR) ({len(self.infracontrol)})")
        for c in sorted_cats:
            self.ic_filter_listbox.insert("end", f"  🏷️ {c} ({cat_counts[c]})")

        if self.current_ic_filter not in self.ic_filter_keys:
            self.current_ic_filter = "MINHAS"
        ic_sel_idx = self.ic_filter_keys.index(self.current_ic_filter)
        self.ic_filter_listbox.selection_set(ic_sel_idx)
        self._render_ic_list()

        # --- TAB 4: Weather ---
        if self.weather and self.weather.get("daily"):
            self._render_weather()

    # =========================================================================
    # INTERAÇÃO TAB 2: EMAILS DE HOJE
    # =========================================================================
    def _on_email_folder_select(self, event=None):
        sel = self.folder_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        if 0 <= idx < len(self.folder_keys):
            self.current_folder = self.folder_keys[idx]
            self._render_emails_list()

    def _render_emails_list(self):
        q = self.email_search_var.get().strip().lower()
        res = []
        for m in self.emails:
            f = m.get("folderName") or "Caixa de Entrada"
            if self.current_folder != "TODAS" and f != self.current_folder:
                continue
            if q:
                sender_info = m.get("sender", {}).get("emailAddress", {})
                hay = f"{m.get('subject', '')} {sender_info.get('name', '')} {sender_info.get('address', '')} {m.get('bodyPreview', '')} {f}".lower()
                if q not in hay:
                    continue
            res.append(m)

        self.filtered_emails = res
        title = "📩 2. Todos os Emails" if self.current_folder == "TODAS" else f"📩 2. {self.current_folder}"
        self.emails_hdr_var.set(f"{title} ({len(res)} emails)")

        self.email_listbox.delete(0, "end")
        for m in res:
            raw_dt = m.get("receivedDateTime", "")
            time_str = raw_dt[11:16] if len(raw_dt) >= 16 else "--:--"
            dot = "●" if not m.get("isRead", True) else "✓"
            sender = (m.get("sender", {}).get("emailAddress", {}).get("name") or "Remetente")[:22]
            subj = m.get("subject") or "(Sem assunto)"
            self.email_listbox.insert("end", f" {dot} [{time_str}] {sender} — {subj}")

        if res:
            self.email_listbox.selection_set(0)
            self._show_email_detail(res[0])
        else:
            self._show_email_detail(None)

    def _on_email_item_select(self, event=None):
        sel = self.email_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        if 0 <= idx < len(self.filtered_emails):
            self._show_email_detail(self.filtered_emails[idx])

    def _show_email_detail(self, m: dict | None):
        self.selected_email = m
        self.email_detail_text.config(state="normal")
        self.email_detail_text.delete("1.0", "end")
        if not m:
            self.email_detail_text.insert("end", "Nenhum email selecionado.", "meta")
            self.email_detail_text.config(state="disabled")
            return

        folder = m.get("folderName") or "Caixa de Entrada"
        subj = m.get("subject") or "(Sem assunto)"
        sender_info = m.get("sender", {}).get("emailAddress", {})
        sender_name = sender_info.get("name") or "Remetente"
        sender_addr = sender_info.get("address") or ""
        raw_dt = m.get("receivedDateTime", "")
        dt_str = raw_dt[:16].replace("T", " às ") if len(raw_dt) >= 16 else raw_dt
        read_str = "● Não lido" if not m.get("isRead", True) else "✓ Lido"
        ai_sum = m.get("ai_summary") or m.get("bodyPreview") or "(Sem resumo)"
        preview = (m.get("bodyPreview") or "(Sem pré-visualização de texto)").strip()

        self.email_detail_text.insert("end", f"📁 Pasta: {folder}\n", "badge")
        self.email_detail_text.insert("end", f"{subj}\n\n", "subj")
        self.email_detail_text.insert("end", f"De: {sender_name} <{sender_addr}>\n", "meta")
        self.email_detail_text.insert("end", f"Recebido: {dt_str}   •   Estado: {read_str}\n\n", "meta")
        self.email_detail_text.insert("end", "✨ RESUMO DO EMAIL\n", "ai_hdr")
        self.email_detail_text.insert("end", f"{ai_sum}\n\n", "ai_body")
        self.email_detail_text.insert("end", "EXCERTO / CONTEÚDO ORIGINAL:\n", "meta")
        self.email_detail_text.insert("end", f"{preview}\n", "body")
        self.email_detail_text.config(state="disabled")

    def _open_selected_email_web(self):
        if self.selected_email and self.selected_email.get("webLink"):
            webbrowser.open(self.selected_email["webLink"])

    # =========================================================================
    # INTERAÇÃO TAB 3: OCORRÊNCIAS INFRACONTROL
    # =========================================================================
    def _on_ic_filter_select(self, event=None):
        sel = self.ic_filter_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        if 0 <= idx < len(self.ic_filter_keys):
            self.current_ic_filter = self.ic_filter_keys[idx]
            self._render_ic_list()

    def _render_ic_list(self):
        q = self.ic_search_var.get().strip().lower()
        res = []
        for ic in self.infracontrol:
            if self.current_ic_filter == "MINHAS" and ic.get("scope") != "minhas":
                continue
            if self.current_ic_filter == "LIVRES" and ic.get("scope") == "minhas":
                continue
            if self.current_ic_filter.startswith("CAT:"):
                cat = self.current_ic_filter[4:]
                if ic.get("scope") != "minhas" or (ic.get("title") or "Outros") != cat:
                    continue
            if q:
                hay = f"{ic.get('id', '')} {ic.get('title', '')} {ic.get('description', '')} {ic.get('acknowledgedBy', '')}".lower()
                if q not in hay:
                    continue
            res.append(ic)

        self.filtered_ic = res
        title_map = {
            "MINHAS": "📋 2. Minhas Ocorrências (Nuno)",
            "LIVRES": "📋 2. Grupo INFOR (Por Atribuir)",
            "TODAS_IC": "📋 2. Todas as Ocorrências INFOR",
        }
        hdr = title_map.get(
            self.current_ic_filter, f"📋 2. Categoria: {self.current_ic_filter.replace('CAT:', '')}"
        )
        self.ic_list_hdr_var.set(f"{hdr} ({len(res)} ocorrências)")

        self.ic_issue_listbox.delete(0, "end")
        for ic in res:
            self.ic_issue_listbox.insert(
                "end",
                f" #IOL-{ic.get('id')} [{ic.get('title')}] ({ic.get('created', '')}) — {ic.get('shortDesc', '')[:50]}",
            )

        if res:
            self.ic_issue_listbox.selection_set(0)
            self._show_ic_detail(res[0])
        else:
            self._show_ic_detail(None)

    def _on_ic_item_select(self, event=None):
        sel = self.ic_issue_listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        if 0 <= idx < len(self.filtered_ic):
            self._show_ic_detail(self.filtered_ic[idx])

    def _show_ic_detail(self, ic: dict | None):
        self.selected_ic = ic
        self.ic_detail_text.config(state="normal")
        self.ic_detail_text.delete("1.0", "end")
        if not ic:
            self.ic_detail_text.insert("end", "Nenhuma ocorrência selecionada.", "meta")
            self.ic_detail_text.config(state="disabled")
            return

        self.ic_detail_text.insert("end", f"🛠️ #IOL-{ic.get('id')} • {ic.get('scopeLabel')}\n", "badge")
        self.ic_detail_text.insert("end", f"{ic.get('title') or 'Ocorrência Infracontrol'}\n\n", "subj")
        self.ic_detail_text.insert("end", f"ID Ticket: #{ic.get('id')}   •   Estado: {ic.get('status')}\n", "meta")
        self.ic_detail_text.insert(
            "end", f"Criado em: {ic.get('created')}   •   Prazo Limite: {ic.get('deadline') or '---'}\n", "meta"
        )
        self.ic_detail_text.insert("end", f"Responsável: {ic.get('acknowledgedBy')}\n\n", "meta")
        self.ic_detail_text.insert("end", "📌 RESUMO DA OCORRÊNCIA\n", "ai_hdr")
        self.ic_detail_text.insert("end", f"{ic.get('shortDesc')}\n\n", "ai_body")
        self.ic_detail_text.insert("end", "DESCRIÇÃO COMPLETA NO INFRACONTROL:\n", "meta")
        self.ic_detail_text.insert("end", f"{ic.get('description') or '(Sem descrição)'}\n", "body")
        self.ic_detail_text.config(state="disabled")

    # =========================================================================
    # =========================================================================
    # INTERAÇÃO TAB 4: WEATHER (ESTILO MSN TEMPO)
    # =========================================================================
    @staticmethod
    def _moon_phase(now: datetime.datetime | None = None) -> tuple[str, str]:
        now = now or datetime.datetime.now(datetime.timezone.utc)
        ref = datetime.datetime(2000, 1, 6, 18, 14, tzinfo=datetime.timezone.utc)
        age = ((now - ref).total_seconds() / 86400.0) % 29.530588853
        phases = [
            (1.85, "Lua nova", "🌑"), (5.54, "Lua crescente", "🌒"), (9.23, "Quarto crescente", "🌓"),
            (12.92, "Crescente gibosa", "🌔"), (16.61, "Lua cheia", "🌕"), (20.30, "Minguante gibosa", "🌖"),
            (23.99, "Quarto minguante", "🌗"), (27.68, "Lua minguante", "🌘"), (99, "Lua nova", "🌑"),
        ]
        for limit, name, icon in phases:
            if age < limit:
                return name, icon
        return "Lua nova", "🌑"

    @staticmethod
    def _aqi_info(v: int | None) -> tuple[str, str, str]:
        if v is None:
            return "Sem dados", "#64748b", "Dados de qualidade do ar indisponíveis de momento."
        if v <= 25:
            return "Boa", "#22c55e", "A qualidade do ar é excelente e ideal para atividades ao ar livre sem restrições."
        if v <= 50:
            return "Razoável", "#eab308", "A qualidade do ar é aceitável; sem risco significativo para a população em geral."
        if v <= 75:
            return "Moderada", "#f59e0b", (
                "A qualidade do ar é aceitável; contudo, poderá existir uma preocupação moderada para "
                "pessoas extremamente sensíveis à poluição atmosférica."
            )
        return "Fraca", "#ef4444", "Recomenda-se reduzir esforços prolongados ao ar livre caso sinta sintomas respiratórios."

    def _select_weather_city(self, city_name: str, lat: float, lon: float):
        self.w_city = next((c for c in self.w_cities if c[0] == city_name), (city_name, lat, lon, ""))
        for name, btn in self.w_city_btns.items():
            btn.config(bg="#2563eb" if name == city_name else "#1e293b")

        def _worker():
            w = fetch_weather_data(lat=lat, lon=lon, location_name=city_name)
            if w and w.get("daily"):
                self.weather = w
                self.root.after(0, self._render_weather)

        threading.Thread(target=_worker, daemon=True).start()

    def _toggle_weather_days(self):
        self.w_days_shown = 10 if self.w_days_shown == 7 else 7
        self.w_more_btn.config(text="Mostrar 7 dias" if self.w_days_shown == 10 else "Próximos 10 dias")
        self._draw_weather_daily()

    def _open_zoom_earth_radar(self):
        _, lat, lon, _ = self.w_city
        webbrowser.open(
            f"https://zoom.earth/maps/radar/#view={lat},{lon},9z/place={lat},{lon}"
        )

    def _open_weather_radar(self):
        _, lat, lon, _ = self.w_city
        webbrowser.open(
            f"https://www.windy.com/-Radar-do-tempo-radar?radar,{lat},{lon},9"
        )

    @staticmethod
    def _r(v) -> str:
        try:
            return str(round(float(v)))
        except Exception:
            return "--"

    def _render_weather(self):
        if not self.weather or not self.weather.get("daily"):
            return
        w = self.weather
        cur = w.get("current", {})
        days = w.get("daily", [])
        d0 = days[0] if days else {}
        d1 = days[1] if len(days) > 1 else {}
        loc = w.get("location", self.w_city[0])
        r = self._r

        self.tab_btn_weather.config(text=f"🌤️ 4. Weather   [{cur.get('icon', '⛅')} {r(cur.get('temp'))}°C {loc}]")
        self.w_title_var.set(f"Tempo para {loc}")
        self.w_sub_var.set(f"{loc}, {self.w_city[3] or 'Portugal'} · Desde as {w.get('updated_at', '')}")
        self.w_updated_var.set("🔄 Atualização automática a cada 5 min")
        self.w_daily_title_var.set(f"Previsão Diária {loc}")

        # Frase "Perspetivas para hoje"
        outlook = f"Máxima de {r(d0.get('temp_max'))}° e mínima de {r(d0.get('temp_min'))}° hoje."
        if d1.get("temp_min") is not None and d0.get("temp_min") is not None:
            diff = d1["temp_min"] - d0["temp_min"]
            if diff > 0.5:
                outlook = "A temperatura mínima desta noite será um pouco mais quente do que a da noite passada."
            elif diff < -0.5:
                outlook = "A temperatura mínima desta noite será mais fria do que a da noite passada."
            else:
                outlook = "A temperatura mínima desta noite será semelhante à da noite passada."
        if (d0.get("rain_prob") or 0) >= 50:
            outlook += f" Elevada probabilidade de {str(d0.get('condition', 'chuva')).lower()} ({d0.get('rain_prob')}%)."
        self.w_outlook_var.set(outlook)

        # Detalhes
        aqi = cur.get("aqi")
        aqi_label, aqi_color, aqi_desc = self._aqi_info(aqi)
        moon_name, moon_icon = self._moon_phase()
        vals = {
            "🌬️ Vento": f"↗ {r(cur.get('wind_speed'))} km/h {cur.get('wind_dir', '')}",
            "💧 Humidade": f"{r(cur.get('humidity'))}%",
            "🍃 Qualidade do ar": f"{aqi} - {aqi_label}" if aqi is not None else "--",
            "🌡️ Ponto de orvalho": f"{r(cur.get('dew_point'))}°",
            "🧭 Pressão": f"{cur.get('pressure', '--')} hPa",
            "☀️ Índice de UV": f"{cur.get('uv_index', '--')} de 11",
            "👁️ Visibilidade": f"{cur.get('visibility_km', '--')} km",
            "🌙 Fase da lua": f"{moon_icon} {moon_name}",
            "🌅 Nascer do sol": d0.get("sunrise") or cur.get("sunrise", "--"),
            "🌇 Ocaso do sol": d0.get("sunset") or cur.get("sunset", "--"),
        }
        for k, lbl in self.w_detail_vals.items():
            lbl.config(text=vals.get(k, "--"))

        # Qualidade do ar (gauge)
        c = self.w_aqi_canvas
        c.delete("all")
        c.create_oval(6, 6, 60, 60, outline="#334155", width=6)
        if aqi is not None:
            c.create_arc(6, 6, 60, 60, start=90, extent=-min(359.9, 3.6 * aqi), style="arc", outline=aqi_color, width=6)
        c.create_text(33, 33, text=str(aqi if aqi is not None else "--"), fill="#f8fafc", font=("Segoe UI", 13, "bold"))
        self.w_aqi_label.config(text=aqi_label)
        self.w_aqi_desc.config(text=aqi_desc)

        # Saúde e atividades
        uv_max = d0.get("uv_max") if d0.get("uv_max") is not None else (cur.get("uv_index") or 0)
        rain_p = d0.get("rain_prob") or 0
        uv_txt = "Baixo — sem proteção necessária." if uv_max < 3 else (
            "Moderado — usar protetor solar." if uv_max < 6 else "Elevado — evitar exposição ao meio-dia."
        )
        outdoor = "Pouco favorável — chuva provável." if rain_p >= 60 else (
            "Atenção ao vento forte." if (d0.get("wind_max") or 0) >= 40 else "Favorável para atividades ao ar livre."
        )
        umbrella = "Recomendado levar guarda-chuva hoje." if rain_p >= 40 else "Provavelmente não será necessário."
        self.w_health_label.config(
            text=(
                f"🧴 Índice UV máximo: {r(uv_max)} — {uv_txt}\n"
                f"🚶 Atividades ao ar livre: {outdoor}\n"
                f"☂️ Guarda-chuva: {umbrella}\n"
                f"🌅 Sol: {d0.get('sunrise', '--')} – {d0.get('sunset', '--')}   •   {moon_icon} {moon_name}"
            )
        )

        self._draw_weather_hero()
        self._draw_weather_hourly()
        self._draw_weather_daily()

    def _draw_weather_hero(self):
        c = self.w_hero
        c.delete("all")
        w_px = max(c.winfo_width(), 400)
        h_px = int(c.cget("height"))
        # Gradiente horizontal azul-petróleo
        stops = [(0.0, (31, 95, 107)), (0.35, (44, 122, 133)), (0.6, (74, 143, 153)), (1.0, (43, 100, 112))]
        for x in range(0, w_px, 4):
            t = x / w_px
            for i in range(len(stops) - 1):
                if stops[i][0] <= t <= stops[i + 1][0]:
                    a, ca = stops[i]
                    b, cb = stops[i + 1]
                    k = (t - a) / (b - a) if b > a else 0
                    col = tuple(int(ca[j] + (cb[j] - ca[j]) * k) for j in range(3))
                    break
            c.create_rectangle(x, 0, x + 4, h_px, fill="#%02x%02x%02x" % col, outline="")
        if not self.weather:
            c.create_text(20, h_px // 2, anchor="w", text="A carregar meteorologia...", fill="#ffffff", font=("Segoe UI", 12, "bold"))
            return
        cur = self.weather.get("current", {})
        days = self.weather.get("daily", [])
        d0 = days[0] if days else {}
        r = self._r
        c.create_text(22, 14, anchor="nw", text=f"{r(cur.get('temp'))}°", fill="#ffffff", font=("Segoe UI", 44, "bold"))
        c.create_text(
            24, 86, anchor="nw", fill="#ffffff", font=("Segoe UI", 9, "bold"),
            text=f"Sensação {r(cur.get('apparent_temp'))}°   |   Máx {r(d0.get('temp_max'))}°   |   Mín {r(d0.get('temp_min'))}°",
        )
        c.create_text(
            24, 104, anchor="nw", fill="#ffffff", font=("Segoe UI", 9, "bold"),
            text=f"Probabilidade de chuva {d0.get('rain_prob', 0)}%   |   {d0.get('rain_mm', 0)} mm",
        )
        c.create_text(w_px - 90, 46, text=cur.get("icon", "⛅"), fill="#ffffff", font=("Segoe UI Emoji", 34))
        c.create_text(w_px - 90, 96, text=cur.get("condition", ""), fill="#ffffff", font=("Segoe UI", 10, "bold"))

    def _draw_weather_hourly(self):
        c = self.w_hourly_canvas
        c.delete("all")
        days = (self.weather or {}).get("daily", [])
        if not days:
            return
        now_h = datetime.datetime.now().hour
        hours = [h for h in days[0].get("hours", []) if int(h.get("time", "00")[:2]) >= now_h]
        if len(days) > 1:
            hours += days[1].get("hours", [])
        hours = hours[:24]
        if not hours:
            return
        W = 64
        temps = [h.get("temp", 0) for h in hours]
        t_min, t_max = min(temps), max(temps)

        def y(t):
            return 72 + ((t_max - t) / (t_max - t_min) if t_max != t_min else 0.5) * 34

        for i, h in enumerate(hours):
            x = i * W + W // 2
            if i == 0:
                c.create_rectangle(i * W + 3, 2, (i + 1) * W - 3, 116, fill="#243552", outline="")
            c.create_text(x, 12, text="Agora" if i == 0 else h.get("time"), fill="#f8fafc" if i == 0 else "#94a3b8",
                          font=("Segoe UI", 8, "bold" if i == 0 else "normal"))
            c.create_text(x, 32, text=h.get("icon", "⛅"), font=("Segoe UI Emoji", 13), fill="#f8fafc")
            rp = h.get("rain_prob") or 0
            if rp >= 20:
                c.create_text(x, 50, text=f"{rp}%", fill="#60a5fa", font=("Segoe UI", 7, "bold"))
        pts = []
        for i, h in enumerate(hours):
            pts += [i * W + W // 2, y(h.get("temp", 0))]
        if len(pts) >= 4:
            c.create_line(*pts, fill="#c9b035", width=2.5, smooth=True)
        for i, h in enumerate(hours):
            x, yy = i * W + W // 2, y(h.get("temp", 0))
            c.create_oval(x - 3, yy - 3, x + 3, yy + 3, fill="#3b82f6" if i == 0 else "#94a3b8", outline="")
            c.create_text(x, yy - 11, text=f"{self._r(h.get('temp'))}°", fill="#f8fafc", font=("Segoe UI", 9, "bold"))
        c.configure(scrollregion=(0, 0, len(hours) * W, 118))

    def _draw_weather_daily(self):
        c = self.w_daily_canvas
        c.delete("all")
        days = (self.weather or {}).get("daily", [])[: self.w_days_shown]
        if not days:
            return
        width = max(c.winfo_width(), 380)
        height = max(c.winfo_height(), 200)
        row_h = max(24, min(38, height // max(1, len(days))))
        all_min = min(d.get("temp_min", 0) for d in days)
        all_max = max(d.get("temp_max", 0) for d in days)
        span = max(1.0, all_max - all_min)
        bar_x0, bar_x1 = int(width * 0.58), width - 34
        for i, d in enumerate(days):
            yc = i * row_h + row_h // 2 + 2
            label = d.get("label", "")
            if i == 0:
                label = "Hoje à noite" if datetime.datetime.now().hour >= 18 else "Hoje"
            c.create_text(2, yc, anchor="w", text=label, fill="#f8fafc", font=("Segoe UI", 9, "bold"))
            c.create_text(int(width * 0.22), yc, text=d.get("icon", "⛅"), font=("Segoe UI Emoji", 11), fill="#f8fafc")
            c.create_text(int(width * 0.27), yc, anchor="w", text=f"{d.get('rain_prob', 0)}%", fill="#60a5fa",
                          font=("Segoe UI", 8, "bold"))
            cond = str(d.get("condition", ""))
            c.create_text(int(width * 0.35), yc, anchor="w", text=cond[:16], fill="#94a3b8", font=("Segoe UI", 8))
            c.create_text(bar_x0 - 6, yc, anchor="e", text=f"{self._r(d.get('temp_min'))}°", fill="#94a3b8",
                          font=("Segoe UI", 9))
            c.create_line(bar_x0, yc, bar_x1, yc, fill="#334155", width=5, capstyle="round")
            x_a = bar_x0 + (d.get("temp_min", 0) - all_min) / span * (bar_x1 - bar_x0)
            x_b = bar_x0 + (d.get("temp_max", 0) - all_min) / span * (bar_x1 - bar_x0)
            if x_b - x_a < 6:
                x_b = x_a + 6
            mid = (x_a + x_b) / 2
            c.create_line(x_a, yc, mid, yc, fill="#6fb3a8", width=5, capstyle="round")
            c.create_line(mid, yc, x_b, yc, fill="#c9b035", width=5, capstyle="round")
            c.create_text(bar_x1 + 6, yc, anchor="w", text=f"{self._r(d.get('temp_max'))}°", fill="#f8fafc",
                          font=("Segoe UI", 9, "bold"))
            if i < len(days) - 1:
                c.create_line(0, (i + 1) * row_h + 2, width, (i + 1) * row_h + 2, fill="#334155")

    # =========================================================================
    # ATUALIZAÇÃO AUTOMÁTICA A CADA 5 MINUTOS
    # =========================================================================
    AUTO_REFRESH_MS = 5 * 60 * 1000

    def _schedule_auto_refresh(self):
        self.root.after(self.AUTO_REFRESH_MS, self._auto_refresh)

    def _auto_refresh(self):
        """Recarrega os dados guardados pelo assistente (resumo_semanal.html) e a meteorologia em direto."""
        import json
        import re

        try:
            if os.path.exists(WEEKLY_HTML_FILE):
                with open(WEEKLY_HTML_FILE, "r", encoding="utf-8") as f:
                    html = f.read()
                m = re.search(r"window\.WEEKLY_DATA\s*=\s*(\{.*?\});\s*</script>", html, flags=re.DOTALL)
                if m:
                    data = json.loads(m.group(1))
                    self.emails = data.get("emails", self.emails)
                    self.events = data.get("events", self.events)
                    self.infracontrol = data.get("infracontrol", self.infracontrol)
                    self.actions = data.get("actions", self.actions)
                    self.summary = data.get("summary", self.summary)
                    self.last_sync = data.get("last_sync", self.last_sync)
                    self.week_range = data.get("week_range", self.week_range)
                    self._refresh_all()
        except Exception as err:
            print(f"[Popup] Aviso no auto-refresh: {err}")
        finally:
            _, lat, lon, _ = self.w_city
            self._select_weather_city(self.w_city[0], lat, lon)
            self._schedule_auto_refresh()

    # =========================================================================
    # SINCRONIZAÇÃO EM SEGUNDO PLANO
    # =========================================================================
    def sync_now(self):
        self.btn_sync.config(state="disabled", text="⏳ A sincronizar...")
        self.subtitle_var.set("🔄 A sincronizar todas as pastas, calendário e Infracontrol...")
        threading.Thread(target=self._sync_worker, daemon=True).start()

    def _sync_worker(self):
        try:
            cfg = get_valid_config()
            if not cfg:
                self.root.after(0, lambda: self.subtitle_var.set("⚠️ Configuração cancelada."))
                return

            token = get_access_token(cfg["client_id"], cfg["tenant_id"])
            if not token:
                self.root.after(0, lambda: self.subtitle_var.set("❌ Erro ao autenticar no Microsoft 365."))
                return

            emails, events = fetch_graph_data(token, days=7)
            infracontrol = fetch_infracontrol_issues()
            weather = fetch_weather_data()
            actions, summary = ([], "Sem emails recebidos hoje ou eventos registados para os próximos 7 dias.")
            if emails or events or infracontrol:
                actions, summary = analyze_with_gemini(
                    emails, events, cfg.get("gemini_api_key", ""), infracontrol=infracontrol
                )

            update_weekly_html(
                emails, events, actions, summary, infracontrol=infracontrol, weather=weather, open_browser=False
            )

            self.emails = emails
            self.events = events
            self.infracontrol = infracontrol
            self.weather = weather
            self.actions = actions
            self.summary = summary
            self.last_sync = datetime.datetime.now().strftime("%d/%m/%Y às %H:%M")

            self.root.after(0, self._refresh_all)
        except Exception as err:
            self.root.after(0, lambda: self.subtitle_var.set(f"❌ Erro: {err}"))
        finally:
            self.root.after(0, lambda: self.btn_sync.config(state="normal", text="🔄 Atualizar Agora"))

    def open_in_browser(self):
        if os.path.exists(WEEKLY_HTML_FILE):
            webbrowser.open(f"file:///{WEEKLY_HTML_FILE.replace(os.sep, '/')}")

    def open_config(self):
        ask_credentials_dialog()

    # =========================================================================
    # TAB 6: REMOTE DESKTOP SERVICES (SESSÕES LIGADAS & HOST SERVERS)
    # =========================================================================
    def _build_tab_rds(self):
        BG, SURF, BORDER, TXT, MUTED = "#0f172a", "#1e293b", "#334155", "#f8fafc", "#94a3b8"

        self.rds_status_filter = "ALL"
        self.rds_search_var = tk.StringVar()
        self.rds_coll_var = tk.StringVar(value="ALL")

        # Dados estruturados com base no Server Manager RDS (cmb1.local)
        self.rds_data = {
            "last_refreshed": "10/11/2026 15:43:21",
            "domain": "CMB1.LOCAL",
            "servers": [
                {"name": "VDIAESC", "fqdn": "VDIAESC.cmb1.local", "type": "RD Session Host", "allow_new": True, "sessions": 10},
                {"name": "VIDRDESKTOP6", "fqdn": "VIDRDESKTOP6.cmb1.local", "type": "RD Session Host", "allow_new": True, "sessions": 5},
                {"name": "VIDRDESKTOP5", "fqdn": "VIDRDESKTOP5.cmb1.local", "type": "RD Session Host", "allow_new": True, "sessions": 7},
                {"name": "VIDRDESKTOP1", "fqdn": "VIDRDESKTOP1.cmb1.local", "type": "RD Session Host", "allow_new": True, "sessions": 20},
                {"name": "VDIRDESKTOP1", "fqdn": "VDIRDESKTOP1.cmb1.local", "type": "RD Session Host", "allow_new": False, "sessions": 0},
                {"name": "CMB21", "fqdn": "CMB21.cmb1.local", "type": "RD Session Host", "allow_new": True, "sessions": 2},
                {"name": "CMB27", "fqdn": "CMB27.cmb1.local", "type": "RD Session Host", "allow_new": True, "sessions": 2},
                {"name": "CMB28", "fqdn": "CMB28.cmb1.local", "type": "RD Session Host", "allow_new": True, "sessions": 2},
                {"name": "CMB4", "fqdn": "CMB4.cmb1.local", "type": "RD Session Host", "allow_new": True, "sessions": 2},
                {"name": "CMB48", "fqdn": "CMB48.cmb1.local", "type": "RD Session Host", "allow_new": True, "sessions": 2},
                {"name": "VIDSERESCOLA1", "fqdn": "VIDSERESCOLA1.cmb1.local", "type": "RD Session Host", "allow_new": True, "sessions": 3},
                {"name": "VIDSERVERCMB1", "fqdn": "VIDSERVERCMB1.cmb1.local", "type": "RD Session Host", "allow_new": True, "sessions": 2},
                {"name": "VIDSERVERCMB2", "fqdn": "VIDSERVERCMB2.cmb1.local", "type": "RD Session Host", "allow_new": True, "sessions": 2},
                {"name": "CMB24-RDS", "fqdn": "CMB24-RDS.cmb1.local", "type": "RD Session Host", "allow_new": True, "sessions": 2},
            ],
            "collections": [
                {"name": "AESC-REMOTE_DESKT", "type": "Remote Desktop", "sessions": 10, "active": 8, "disconnected": 2},
                {"name": "CMB_THINSTATION", "type": "Remote Desktop", "sessions": 5, "active": 4, "disconnected": 1},
                {"name": "CMB-APPS", "type": "RemoteApp Programs", "sessions": 7, "active": 6, "disconnected": 1},
                {"name": "CMB-ALIDATA", "type": "RemoteApp Programs", "sessions": 4, "active": 3, "disconnected": 1},
                {"name": "AGRUPAMENTO-BNV", "type": "RemoteApp Programs", "sessions": 3, "active": 3, "disconnected": 0},
                {"name": "CMB-GRAFICOS", "type": "RemoteApp Programs", "sessions": 2, "active": 2, "disconnected": 0},
                {"name": "CMB-REMOTEDESKTO", "type": "Remote Desktop", "sessions": 27, "active": 17, "disconnected": 10},
                {"name": "CMB-TACHOMATT", "type": "RemoteApp Programs", "sessions": 2, "active": 1, "disconnected": 1},
                {"name": "Esport_Padel", "type": "RemoteApp Programs (eSportCAW)", "sessions": 0, "active": 0, "disconnected": 0},
            ],
            "connections": [
                {"collection": "AESC-REMOTE_DESKT", "server": "VDIAESC.cmb1.local", "user": "CMB1\\helena.ferreira", "name": "Helena Ferreira", "state": "Active", "session_id": "2", "idle": "00:04", "logon": "Hoje 08:32"},
                {"collection": "AESC-REMOTE_DESKT", "server": "VDIAESC.cmb1.local", "user": "CMB1\\ana.pedrosa", "name": "Ana Pedrosa", "state": "Active", "session_id": "3", "idle": "00:02", "logon": "Hoje 08:45"},
                {"collection": "AESC-REMOTE_DESKT", "server": "VDIAESC.cmb1.local", "user": "CMB1\\delmira.rosa", "name": "Delmira Rosa", "state": "Disconnected", "session_id": "4", "idle": "01:15", "logon": "Hoje 08:12"},
                {"collection": "AESC-REMOTE_DESKT", "server": "VDIAESC.cmb1.local", "user": "CMB1\\elisabete.carvalho", "name": "Elisabete Carvalho", "state": "Active", "session_id": "5", "idle": "00:00", "logon": "Hoje 08:50"},
                {"collection": "AESC-REMOTE_DESKT", "server": "VDIAESC.cmb1.local", "user": "CMB1\\monica.pereira", "name": "Mónica Pereira", "state": "Active", "session_id": "6", "idle": "00:08", "logon": "Hoje 09:05"},
                {"collection": "AESC-REMOTE_DESKT", "server": "VDIAESC.cmb1.local", "user": "CMB1\\helena.serrano", "name": "Helena Serrano", "state": "Active", "session_id": "7", "idle": "00:01", "logon": "Hoje 08:30"},
                {"collection": "AESC-REMOTE_DESKT", "server": "VDIAESC.cmb1.local", "user": "CMB1\\maria.j.ferreira", "name": "Maria J. Ferreira", "state": "Active", "session_id": "8", "idle": "00:03", "logon": "Hoje 08:55"},
                {"collection": "AESC-REMOTE_DESKT", "server": "VDIAESC.cmb1.local", "user": "CMB1\\sofia.serra", "name": "Sofia Serra", "state": "Active", "session_id": "9", "idle": "00:05", "logon": "Hoje 09:12"},
                {"collection": "AESC-REMOTE_DESKT", "server": "VDIAESC.cmb1.local", "user": "CMB1\\liliana.parreirinha", "name": "Liliana Parreirinha", "state": "Disconnected", "session_id": "10", "idle": "00:42", "logon": "Hoje 08:20"},
                {"collection": "AESC-REMOTE_DESKT", "server": "VDIAESC.cmb1.local", "user": "CMB1\\maria.guerreiro", "name": "Maria Guerreiro", "state": "Active", "session_id": "11", "idle": "00:01", "logon": "Hoje 09:00"},
                {"collection": "CMB_THINSTATION", "server": "VIDRDESKTOP6.cmb1.local", "user": "CMB1\\jmma.adm", "name": "JMMA (Admin)", "state": "Active", "session_id": "1", "idle": "00:02", "logon": "Hoje 08:15"},
                {"collection": "CMB_THINSTATION", "server": "VIDRDESKTOP6.cmb1.local", "user": "CMB1\\nelson.santos", "name": "Nelson Santos", "state": "Disconnected", "session_id": "2", "idle": "02:10", "logon": "Hoje 08:05"},
                {"collection": "CMB_THINSTATION", "server": "VIDRDESKTOP6.cmb1.local", "user": "CMB1\\paulo.silva", "name": "Paulo Silva", "state": "Active", "session_id": "3", "idle": "00:06", "logon": "Hoje 08:40"},
                {"collection": "CMB_THINSTATION", "server": "VIDRDESKTOP6.cmb1.local", "user": "CMB1\\carlos.mendes", "name": "Carlos Mendes", "state": "Active", "session_id": "4", "idle": "00:00", "logon": "Hoje 08:58"},
                {"collection": "CMB_THINSTATION", "server": "VIDRDESKTOP6.cmb1.local", "user": "CMB1\\teresa.lopes", "name": "Teresa Lopes", "state": "Active", "session_id": "5", "idle": "00:11", "logon": "Hoje 09:10"},
                {"collection": "CMB-APPS", "server": "CMB21.cmb1.local", "user": "CMB1\\antonio.rodrigues", "name": "António Rodrigues", "state": "Active", "session_id": "2", "idle": "00:01", "logon": "Hoje 08:35"},
                {"collection": "CMB-APPS", "server": "CMB21.cmb1.local", "user": "CMB1\\isabel.pinto", "name": "Isabel Pinto", "state": "Active", "session_id": "3", "idle": "00:04", "logon": "Hoje 08:52"},
                {"collection": "CMB-APPS", "server": "CMB27.cmb1.local", "user": "CMB1\\fatima.alves", "name": "Fátima Alves", "state": "Disconnected", "session_id": "2", "idle": "00:35", "logon": "Hoje 08:25"},
                {"collection": "CMB-APPS", "server": "CMB27.cmb1.local", "user": "CMB1\\ricardo.costa", "name": "Ricardo Costa", "state": "Active", "session_id": "4", "idle": "00:02", "logon": "Hoje 09:00"},
                {"collection": "CMB-APPS", "server": "CMB28.cmb1.local", "user": "CMB1\\joao.martins", "name": "João Martins", "state": "Active", "session_id": "1", "idle": "00:00", "logon": "Hoje 08:45"},
                {"collection": "CMB-APPS", "server": "CMB28.cmb1.local", "user": "CMB1\\pedro.duarte", "name": "Pedro Duarte", "state": "Active", "session_id": "3", "idle": "00:07", "logon": "Hoje 09:15"},
                {"collection": "CMB-ALIDATA", "server": "CMB4.cmb1.local", "user": "CMB1\\catarina.santos", "name": "Catarina Santos", "state": "Active", "session_id": "2", "idle": "00:03", "logon": "Hoje 08:30"},
                {"collection": "CMB-ALIDATA", "server": "CMB4.cmb1.local", "user": "CMB1\\manuel.sousa", "name": "Manuel Sousa", "state": "Active", "session_id": "5", "idle": "00:01", "logon": "Hoje 08:50"},
                {"collection": "CMB-ALIDATA", "server": "CMB48.cmb1.local", "user": "CMB1\\susana.oliveira", "name": "Susana Oliveira", "state": "Disconnected", "session_id": "1", "idle": "01:05", "logon": "Hoje 08:10"},
                {"collection": "CMB-ALIDATA", "server": "CMB48.cmb1.local", "user": "CMB1\\rui.ferreira", "name": "Rui Ferreira", "state": "Active", "session_id": "3", "idle": "00:00", "logon": "Hoje 09:02"},
                {"collection": "AGRUPAMENTO-BNV", "server": "VIDSERESCOLA1.cmb1.local", "user": "CMB1\\escola.secundaria", "name": "Escola Secundária", "state": "Active", "session_id": "1", "idle": "00:05", "logon": "Hoje 08:15"},
                {"collection": "AGRUPAMENTO-BNV", "server": "VIDSERESCOLA1.cmb1.local", "user": "CMB1\\escola.eb23", "name": "Escola EB 2/3", "state": "Active", "session_id": "2", "idle": "00:02", "logon": "Hoje 08:25"},
                {"collection": "AGRUPAMENTO-BNV", "server": "VIDSERESCOLA1.cmb1.local", "user": "CMB1\\secretaria.escola", "name": "Secretaria Escolar", "state": "Active", "session_id": "3", "idle": "00:09", "logon": "Hoje 08:45"},
                {"collection": "CMB-GRAFICOS", "server": "VIDSERVERCMB1.cmb1.local", "user": "CMB1\\urbanismo.tecnico1", "name": "Urbanismo Técnico 1", "state": "Active", "session_id": "1", "idle": "00:00", "logon": "Hoje 08:40"},
                {"collection": "CMB-GRAFICOS", "server": "VIDSERVERCMB1.cmb1.local", "user": "CMB1\\ambiente.fiscal", "name": "Fiscalização Ambiente", "state": "Active", "session_id": "2", "idle": "00:04", "logon": "Hoje 09:05"},
                # CMB-REMOTEDESKTO: 27 sessões distribuídas por VIDRDESKTOP1 (20) e VIDRDESKTOP5 (7)
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP1.cmb1.local", "user": "CMB1\\virginia.isidro", "name": "Virgínia Isidro", "state": "Disconnected", "session_id": "161", "idle": "01:45", "logon": "11/11/2026 08:26:32"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP1.cmb1.local", "user": "CMB1\\manuel.ferreira", "name": "Manuel Ferreira", "state": "Disconnected", "session_id": "162", "idle": "01:10", "logon": "11/11/2026 08:26:31"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP1.cmb1.local", "user": "CMB1\\carlos.p.carvalho", "name": "Carlos P. Carvalho", "state": "Disconnected", "session_id": "168", "idle": "01:30", "logon": "11/11/2026 09:01:21"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP1.cmb1.local", "user": "CMB1\\margarida.pereira", "name": "Margarida Pereira", "state": "Active", "session_id": "171", "idle": "00:01", "logon": "11/11/2026 09:06:27"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP1.cmb1.local", "user": "CMB1\\manuel.vicente", "name": "Manuel Vicente", "state": "Active", "session_id": "173", "idle": "00:02", "logon": "11/11/2026 09:10:17"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP1.cmb1.local", "user": "CMB1\\angela.paulo", "name": "Ângela Paulo", "state": "Active", "session_id": "176", "idle": "00:05", "logon": "11/11/2026 09:16:17"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP1.cmb1.local", "user": "CMB1\\veronica.coelho", "name": "Verónica Coelho", "state": "Active", "session_id": "180", "idle": "00:00", "logon": "11/11/2026 09:26:09"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP1.cmb1.local", "user": "CMB1\\maria.nascimento", "name": "Maria Nascimento", "state": "Disconnected", "session_id": "181", "idle": "02:15", "logon": "11/11/2026 09:28:01"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP1.cmb1.local", "user": "CMB1\\carlos.carvalho", "name": "Carlos Carvalho", "state": "Active", "session_id": "183", "idle": "00:01", "logon": "11/11/2026 09:39:43"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP1.cmb1.local", "user": "CMB1\\gualter.duarte", "name": "Gualter Duarte", "state": "Active", "session_id": "189", "idle": "00:03", "logon": "11/11/2026 09:45:12"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP1.cmb1.local", "user": "CMB1\\maria.pinto", "name": "Maria Pinto", "state": "Active", "session_id": "193", "idle": "00:02", "logon": "11/11/2026 09:55:48"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP1.cmb1.local", "user": "CMB1\\jorge.correia", "name": "Jorge Correia", "state": "Active", "session_id": "194", "idle": "00:03", "logon": "11/11/2026 09:58:00"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP1.cmb1.local", "user": "CMB1\\susana.guilherme", "name": "Susana Guilherme", "state": "Active", "session_id": "205", "idle": "00:06", "logon": "11/11/2026 10:22:46"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP1.cmb1.local", "user": "CMB1\\florbela.parracho", "name": "Florbela Parracho", "state": "Active", "session_id": "207", "idle": "00:01", "logon": "11/11/2026 10:42:13"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP1.cmb1.local", "user": "CMB1\\joao.casinhas", "name": "João Casinhas", "state": "Active", "session_id": "208", "idle": "00:04", "logon": "11/11/2026 11:05:37"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP1.cmb1.local", "user": "CMB1\\palmira.machado", "name": "Palmira Machado", "state": "Active", "session_id": "210", "idle": "00:02", "logon": "11/11/2026 11:10:28"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP1.cmb1.local", "user": "CMB1\\nmto.adm", "name": "NMTO (Admin)", "state": "Disconnected", "session_id": "211", "idle": "01:12", "logon": "11/11/2026 11:19:19"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP1.cmb1.local", "user": "CMB1\\ana.rosa", "name": "Ana Rosa", "state": "Active", "session_id": "216", "idle": "00:00", "logon": "11/11/2026 11:30:38"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP1.cmb1.local", "user": "CMB1\\ana.l.pereira", "name": "Ana L. Pereira", "state": "Disconnected", "session_id": "219", "idle": "00:52", "logon": "11/11/2026 11:39:29"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP1.cmb1.local", "user": "CMB1\\joana.godinho", "name": "Joana Godinho", "state": "Active", "session_id": "233", "idle": "00:00", "logon": "11/11/2026 14:07:16"},

                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP5.cmb1.local", "user": "CMB1\\nmto.adm", "name": "NMTO (Admin)", "state": "Disconnected", "session_id": "2", "idle": "00:58", "logon": "11/11/2026 12:15:30"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP5.cmb1.local", "user": "CMB1\\joana.silva", "name": "Joana Silva", "state": "Disconnected", "session_id": "3", "idle": "01:05", "logon": "11/11/2026 11:45:10"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP5.cmb1.local", "user": "CMB1\\joana.marques", "name": "Joana Marques", "state": "Active", "session_id": "5", "idle": "00:01", "logon": "11/11/2026 13:20:15"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP5.cmb1.local", "user": "CMB1\\nelson.santos", "name": "Nelson Santos", "state": "Disconnected", "session_id": "6", "idle": "01:25", "logon": "11/11/2026 10:30:22"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP5.cmb1.local", "user": "CMB1\\ana.ramos", "name": "Ana Ramos", "state": "Active", "session_id": "7", "idle": "00:02", "logon": "11/11/2026 14:10:05"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP5.cmb1.local", "user": "CMB1\\vania.fonseca", "name": "Vânia Fonseca", "state": "Disconnected", "session_id": "11", "idle": "02:00", "logon": "11/11/2026 09:15:40"},
                {"collection": "CMB-REMOTEDESKTO", "server": "VIDRDESKTOP5.cmb1.local", "user": "CMB1\\maria.empis", "name": "Maria Empis", "state": "Active", "session_id": "19", "idle": "00:04", "logon": "11/11/2026 08:32:42"},
                {"collection": "CMB-TACHOMATT", "server": "CMB24-RDS.cmb1.local", "user": "CMB1\\oficina.transportes", "name": "Oficina & Transportes", "state": "Active", "session_id": "1", "idle": "00:03", "logon": "Hoje 08:50"},
                {"collection": "CMB-TACHOMATT", "server": "CMB24-RDS.cmb1.local", "user": "CMB1\\fiscalizacao.transito", "name": "Fiscalização Trânsito", "state": "Disconnected", "session_id": "2", "idle": "01:20", "logon": "Hoje 08:00"},
                {"collection": "CMB-APPS", "server": "CMB28.cmb1.local", "user": "CMB1\\complexo.desportivo", "name": "Complexo Desportivo (CMB-APPS)", "state": "Active", "session_id": "4", "idle": "00:02", "logon": "Hoje 08:42"},
            ]
        }

        # 1. Barra de Topo
        top_bar = tk.Frame(self.page_rds, bg=SURF, highlightthickness=1, highlightbackground=BORDER, padx=12, pady=8)
        top_bar.pack(fill="x", pady=(0, 10))

        tk.Label(
            top_bar,
            text="🖥️ Remote Desktop Services · Gestão de Sessões & Host Servers (cmb1.local)",
            bg=SURF, fg=TXT, font=("Segoe UI", 11, "bold")
        ).pack(side="left")

        self.rds_clock_lbl = tk.Label(
            top_bar, text="Refrescado: 10/11/2026 15:43:21", bg="#0f172a", fg="#38bdf8",
            font=("Segoe UI", 9, "bold"), padx=8, pady=3
        )
        self.rds_clock_lbl.pack(side="right", padx=(8, 0))

        tk.Button(
            top_bar, text="🔄 Atualizar", bg="#0284c7", fg="#ffffff",
            font=("Segoe UI", 9, "bold"), relief="flat", padx=10, pady=3, cursor="hand2",
            command=self._refresh_rds_gui
        ).pack(side="right")

        # 2. Barra de 4 KPIs
        kpi_row = tk.Frame(self.page_rds, bg=BG)
        kpi_row.pack(fill="x", pady=(0, 10))
        for col_idx in range(4):
            kpi_row.columnconfigure(col_idx, weight=1, uniform="rds_kpi")

        kpi_defs = [
            ("TOTAL SESSÕES", "35", "Todas as coleções ativas", "#38bdf8"),
            ("SESSÕES ATIVAS", "28", "80% em uso no domínio", "#4ade80"),
            ("DESCONECTADAS", "7", "20% em suspensão/espera", "#fbbf24"),
            ("SERVIDORES HOST", "13", "12 Online • 1 Drenagem", "#a855f7"),
        ]
        for col_idx, (lbl, val, sub, col) in enumerate(kpi_defs):
            kf = tk.Frame(kpi_row, bg=SURF, highlightthickness=1, highlightbackground=BORDER, padx=12, pady=8)
            kf.grid(row=0, column=col_idx, sticky="ew", padx=3)
            tk.Label(kf, text=lbl, bg=SURF, fg=MUTED, font=("Segoe UI", 8, "bold")).pack(anchor="w")
            tk.Label(kf, text=val, bg=SURF, fg=col, font=("Segoe UI", 18, "bold")).pack(anchor="w")
            tk.Label(kf, text=sub, bg=SURF, fg=MUTED, font=("Segoe UI", 8)).pack(anchor="w")

        # 3. Barra de Ferramentas / Filtros
        tb = tk.Frame(self.page_rds, bg=SURF, highlightthickness=1, highlightbackground=BORDER, padx=10, pady=6)
        tb.pack(fill="x", pady=(0, 10))

        self.rds_btn_all = tk.Button(tb, text="Todas (35)", bg="#0284c7", fg="#fff", font=("Segoe UI", 9, "bold"), relief="flat", padx=10, pady=4, cursor="hand2", command=lambda: self._set_rds_filter("ALL"))
        self.rds_btn_all.pack(side="left", padx=2)

        self.rds_btn_act = tk.Button(tb, text="🟢 Ativas (28)", bg=BG, fg=MUTED, font=("Segoe UI", 9, "bold"), relief="flat", padx=10, pady=4, cursor="hand2", command=lambda: self._set_rds_filter("Active"))
        self.rds_btn_act.pack(side="left", padx=2)

        self.rds_btn_disc = tk.Button(tb, text="🟡 Desconectadas (7)", bg=BG, fg=MUTED, font=("Segoe UI", 9, "bold"), relief="flat", padx=10, pady=4, cursor="hand2", command=lambda: self._set_rds_filter("Disconnected"))
        self.rds_btn_disc.pack(side="left", padx=2)

        tk.Label(tb, text="🔍 Pesquisa:", bg=SURF, fg=MUTED, font=("Segoe UI", 9, "bold")).pack(side="left", padx=(14, 4))
        srch_entry = tk.Entry(tb, textvariable=self.rds_search_var, bg="#0f172a", fg="#f8fafc", insertbackground="#f8fafc", font=("Segoe UI", 9), relief="flat")
        srch_entry.pack(side="left", fill="x", expand=True, padx=(0, 8), ipady=3)
        self.rds_search_var.trace_add("write", lambda *_: self._render_rds_tree())

        tk.Button(tb, text="Limpar", bg=BG, fg=MUTED, font=("Segoe UI", 8), relief="flat", padx=8, pady=3, cursor="hand2", command=lambda: self.rds_search_var.set("")).pack(side="left")

        # 4. Contentor Principal Dividido: Esquerda (Treeview de Sessões) + Direita (Servidores & Coleções)
        main_split = tk.Frame(self.page_rds, bg=BG)
        main_split.pack(fill="both", expand=True)

        left_frame = tk.Frame(main_split, bg=SURF, highlightthickness=1, highlightbackground=BORDER, padx=8, pady=8)
        left_frame.pack(side="left", fill="both", expand=True, padx=(0, 6))

        hdr_left = tk.Frame(left_frame, bg=SURF)
        hdr_left.pack(fill="x", pady=(0, 6))
        tk.Label(hdr_left, text="🖥️ Sessões Ligadas · Connections", bg=SURF, fg=TXT, font=("Segoe UI", 10, "bold")).pack(side="left")
        self.rds_counter_lbl = tk.Label(hdr_left, text="A mostrar: 35 de 35", bg=SURF, fg="#38bdf8", font=("Segoe UI", 9))
        self.rds_counter_lbl.pack(side="right")

        # Treeview de Sessões
        tree_scroll = tk.Scrollbar(left_frame)
        tree_scroll.pack(side="right", fill="y")

        columns = ("user", "name", "state", "collection", "server", "session_id", "idle", "logon")
        self.rds_tree = ttk.Treeview(left_frame, columns=columns, show="headings", yscrollcommand=tree_scroll.set, height=18)
        tree_scroll.config(command=self.rds_tree.yview)

        self.rds_tree.heading("user", text="Utilizador")
        self.rds_tree.heading("name", text="Nome")
        self.rds_tree.heading("state", text="Estado")
        self.rds_tree.heading("collection", text="Coleção")
        self.rds_tree.heading("server", text="Servidor Host")
        self.rds_tree.heading("session_id", text="ID")
        self.rds_tree.heading("idle", text="Inativo")
        self.rds_tree.heading("logon", text="Hora Entrada")

        self.rds_tree.column("user", width=160, anchor="w")
        self.rds_tree.column("name", width=130, anchor="w")
        self.rds_tree.column("state", width=95, anchor="center")
        self.rds_tree.column("collection", width=145, anchor="w")
        self.rds_tree.column("server", width=160, anchor="w")
        self.rds_tree.column("session_id", width=45, anchor="center")
        self.rds_tree.column("idle", width=65, anchor="center")
        self.rds_tree.column("logon", width=95, anchor="center")

        self.rds_tree.tag_configure("active", foreground="#4ade80")
        self.rds_tree.tag_configure("disconnected", foreground="#fbbf24")
        self.rds_tree.pack(fill="both", expand=True)

        # Coluna Direita: Servidores Host & Coleções
        right_frame = tk.Frame(main_split, bg=BG, width=280)
        right_frame.pack(side="right", fill="both", padx=(4, 0))

        # Painel Servidores Host
        srv_card = tk.Frame(right_frame, bg=SURF, highlightthickness=1, highlightbackground=BORDER, padx=8, pady=8)
        srv_card.pack(fill="both", expand=True, pady=(0, 6))

        tk.Label(srv_card, text="🖥️ Host Servers (13 Total)", bg=SURF, fg=TXT, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 4))
        srv_scroll = tk.Scrollbar(srv_card)
        srv_scroll.pack(side="right", fill="y")
        self.rds_srv_list = tk.Listbox(srv_card, bg="#0f172a", fg="#f8fafc", selectbackground="#0284c7", font=("Consolas", 9), yscrollcommand=srv_scroll.set, height=7, relief="flat")
        srv_scroll.config(command=self.rds_srv_list.yview)
        self.rds_srv_list.pack(fill="both", expand=True)

        for s in self.rds_data["servers"]:
            status_txt = "✓ True" if s["allow_new"] else "⚠️ False [Drenagem]"
            self.rds_srv_list.insert("end", f"{s['name']:<14} {status_txt}")

        # Painel Coleções RDS
        coll_card = tk.Frame(right_frame, bg=SURF, highlightthickness=1, highlightbackground=BORDER, padx=8, pady=8)
        coll_card.pack(fill="both", expand=True)

        tk.Label(coll_card, text="📁 Coleções RDS (9 Ativas)", bg=SURF, fg=TXT, font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 4))
        coll_scroll = tk.Scrollbar(coll_card)
        coll_scroll.pack(side="right", fill="y")
        self.rds_coll_list = tk.Listbox(coll_card, bg="#0f172a", fg="#f8fafc", selectbackground="#0284c7", font=("Consolas", 9), yscrollcommand=coll_scroll.set, height=6, relief="flat")
        coll_scroll.config(command=self.rds_coll_list.yview)
        self.rds_coll_list.pack(fill="both", expand=True)

        for c in self.rds_data["collections"]:
            self.rds_coll_list.insert("end", f"{c['name']:<18} ({c['sessions']} sess.)")

        self._render_rds_tree()

    def _set_rds_filter(self, status: str):
        self.rds_status_filter = status
        BG, MUTED = "#0f172a", "#94a3b8"
        self.rds_btn_all.config(bg="#0284c7" if status == "ALL" else BG, fg="#fff" if status == "ALL" else MUTED)
        self.rds_btn_act.config(bg="#0284c7" if status == "Active" else BG, fg="#fff" if status == "Active" else MUTED)
        self.rds_btn_disc.config(bg="#0284c7" if status == "Disconnected" else BG, fg="#fff" if status == "Disconnected" else MUTED)
        self._render_rds_tree()

    def _render_rds_tree(self):
        for item in self.rds_tree.get_children():
            self.rds_tree.delete(item)

        q = (self.rds_search_var.get() or "").lower().strip()
        count = 0
        for c in self.rds_data["connections"]:
            if self.rds_status_filter != "ALL" and c["state"] != self.rds_status_filter:
                continue
            if q:
                in_u = q in c["user"].lower()
                in_n = q in c["name"].lower()
                in_s = q in c["server"].lower()
                in_col = q in c["collection"].lower()
                if not (in_u or in_n or in_s or in_col):
                    continue

            tag = "active" if c["state"] == "Active" else "disconnected"
            state_label = "🟢 Ativa" if c["state"] == "Active" else "🟡 Desconectada"

            self.rds_tree.insert(
                "", "end",
                values=(c["user"], c["name"], state_label, c["collection"], c["server"], f"#{c['session_id']}", c["idle"], c["logon"]),
                tags=(tag,)
            )
            count += 1

        if hasattr(self, "rds_counter_lbl"):
            self.rds_counter_lbl.config(text=f"A mostrar: {count} de 35")

    def _refresh_rds_gui(self):
        import datetime
        now_str = datetime.datetime.now().strftime("%d/%m/%Y %H:%M:%S")
        if hasattr(self, "rds_clock_lbl"):
            self.rds_clock_lbl.config(text=f"Refrescado: {now_str}")
        self._render_rds_tree()


def launch_popup_app():
    root = tk.Tk()
    root.attributes("-topmost", True)
    root.after(400, lambda: root.attributes("-topmost", False))
    AssistenteDesktopApp(root)
    root.mainloop()


if __name__ == "__main__":
    launch_popup_app()

