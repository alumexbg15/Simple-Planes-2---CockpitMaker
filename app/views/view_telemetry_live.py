"""Vista de tabla en vivo con las variables de telemetría UDP de SimplePlanes 2."""

import tkinter as tk
from tkinter import ttk
import customtkinter as ctk

from app.telemetry_engine import TELEMETRY_VARS, parse_float
from app.ui_theme import PALETTE, make_card


class TelemetryLiveView(ctk.CTkFrame):
    """Muestra en tiempo real las variables recibidas por UDP 5555."""

    def __init__(self, parent, telemetry_mgr):
        super().__init__(parent, fg_color="transparent")
        self.tm = telemetry_mgr
        self._build_ui()

    def _build_ui(self):
        hdr = make_card(self)
        hdr.pack(fill="x", padx=6, pady=(0, 10))
        ctk.CTkLabel(
            hdr,
            text="TELEMETRÍA COMPLETA EN VIVO (UDP 127.0.0.1:5555)",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).pack(side="left", padx=16, pady=12)

        self.search_var = tk.StringVar()
        self.search_var.trace_add("write", lambda *_: self._apply_filter())
        ctk.CTkEntry(
            hdr,
            textvariable=self.search_var,
            placeholder_text="🔍 Filtrar variable…",
            width=240,
        ).pack(side="right", padx=16, pady=10)

        self.lbl_mode = ctk.CTkLabel(hdr, text="Esperando paquetes…", text_color=PALETTE["warning"], font=ctk.CTkFont(weight="bold"))
        self.lbl_mode.pack(side="right", padx=12)

        table_card = make_card(self)
        table_card.pack(fill="both", expand=True, padx=6, pady=(0, 6))

        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "DarkTelem.Treeview",
            background=PALETTE["bg_card"],
            foreground=PALETTE["text_primary"],
            fieldbackground=PALETTE["bg_card"],
            rowheight=28,
            font=("Consolas", 10),
        )
        style.configure(
            "DarkTelem.Treeview.Heading",
            background=PALETTE["bg_card_alt"],
            foreground=PALETTE["text_primary"],
            font=("Segoe UI", 10, "bold"),
        )
        style.map("DarkTelem.Treeview", background=[("selected", PALETTE["accent"])])

        inner = ctk.CTkFrame(table_card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=12, pady=12)

        self.tree = ttk.Treeview(
            inner,
            columns=("idx", "nombre", "valor"),
            show="headings",
            style="DarkTelem.Treeview",
        )
        self.tree.heading("idx", text="Campo #")
        self.tree.heading("nombre", text="Variable de Telemetría")
        self.tree.heading("valor", text="Valor en Vivo")
        self.tree.column("idx", width=90, anchor="center")
        self.tree.column("nombre", width=360, anchor="w")
        self.tree.column("valor", width=200, anchor="e")

        scroll = ttk.Scrollbar(inner, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        self._all_items = list(TELEMETRY_VARS.items())
        self._apply_filter()

    def _apply_filter(self):
        q = self.search_var.get().strip().lower()
        for row in self.tree.get_children():
            self.tree.delete(row)
        for name, (idx, _) in self._all_items:
            if not q or q in name.lower():
                idx_lbl = f"{idx[0]}.{idx[2]}" if isinstance(idx, tuple) else idx
                self.tree.insert("", tk.END, iid=name, values=(idx_lbl, name, "—"))

    def refresh_data(self):
        fields = self.tm.get_active_fields()
        if self.tm.sim_enabled:
            self.lbl_mode.configure(text="🧪 Modo Simulación Activo", text_color=PALETTE["accent"])
        elif fields is not None:
            self.lbl_mode.configure(text=f"🟢 Señal Activa ({self.tm.packet_count} pkts)", text_color=PALETTE["success"])
        else:
            self.lbl_mode.configure(text="⏳ Esperando SimplePlanes 2…", text_color=PALETTE["warning"])

        if fields is None:
            return
        for name in self.tree.get_children():
            idx, mult = TELEMETRY_VARS[name]
            self.tree.set(name, "valor", f"{parse_float(fields, idx, mult):.3f}")
