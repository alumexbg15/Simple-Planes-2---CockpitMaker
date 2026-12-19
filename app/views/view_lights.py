"""Pestaña Panel de Luces: sincronización configurable entre botones físicos y LEDs WS2812."""

import tkinter as tk
from tkinter import messagebox
import customtkinter as ctk

from app.telemetry_engine import (
    WS_LED_COLORS,
    WS_LED_COLOR_HEX,
    WS_LED_COLOR_ID_TO_LABEL,
    normalize_btn_led_entry,
)
from app.ui_theme import PALETTE, make_card, status_color

ALL_BOARDS_LABEL = "Todas las placas"
UNSYNC_LED_LABEL = "Sin sincronizar (Apagado)"
BTN_CHOICES = [f"Botón {i}" for i in range(1, 31)]
LED_CHOICES = [UNSYNC_LED_LABEL] + [f"LED #{i}" for i in range(1, 31)]
COLOR_CHOICES = list(WS_LED_COLORS.keys())


class LightsPanelView(ctk.CTkFrame):
    """Vista dedicada para asignar qué botón físico controla cada LED de la tira WS2812."""

    def __init__(self, parent, tm, app=None):
        super().__init__(parent, fg_color="transparent")
        self.tm = tm
        self.app = app
        self._board_label_to_port: dict[str, str] = {ALL_BOARDS_LABEL: ""}
        self._port_to_board_label: dict[str, str] = {"": ALL_BOARDS_LABEL}
        self._row_keys: list[str] = []
        self._last_map_snapshot: str = ""
        self._build_ui()
        self.refresh_view()

    def _build_ui(self):
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        # --- 1. Cabecera informativa y estado en vivo ---
        header = make_card(self)
        header.grid(row=0, column=0, sticky="ew", pady=(0, 10))
        header.grid_columnconfigure(0, weight=1)

        title_row = ctk.CTkFrame(header, fg_color="transparent")
        title_row.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 4))
        ctk.CTkLabel(
            title_row,
            text="💡 Sincronización Botón Físico → LED WS2812",
            font=ctk.CTkFont(size=16, weight="bold"),
        ).pack(side="left")

        self.lbl_conn_status = ctk.CTkLabel(
            title_row,
            text="● Placas: comprobando…",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=PALETTE["text_secondary"],
        )
        self.lbl_conn_status.pack(side="right")

        ctk.CTkLabel(
            header,
            text=(
                "Por defecto, ningún LED de la tira está sincronizado con los botones físicos. "
                "Usa los desplegables inferiores para elegir qué Botón enciende cada LED y en qué color; "
                "los cambios se envían en vivo a la placa y se guardan en tu perfil."
            ),
            font=ctk.CTkFont(size=12),
            text_color=PALETTE["text_secondary"],
            justify="left",
            wraplength=980,
        ).grid(row=1, column=0, sticky="w", padx=16, pady=(0, 6))

        live_row = ctk.CTkFrame(header, fg_color=PALETTE["bg_card_alt"], corner_radius=8)
        live_row.grid(row=2, column=0, sticky="ew", padx=16, pady=(0, 12))
        self.lbl_last_btn = ctk.CTkLabel(
            live_row,
            text="Último botón pulsado: ninguno aún (pulsa un botón físico para detectarlo)",
            font=ctk.CTkFont(size=12, weight="bold"),
            text_color=PALETTE["accent"],
        )
        self.lbl_last_btn.pack(side="left", padx=12, pady=8)

        # --- 2. Controles con desplegables ---
        form_card = make_card(self)
        form_card.grid(row=1, column=0, sticky="ew", pady=(0, 10))
        form_card.grid_columnconfigure(1, weight=1)
        form_card.grid_columnconfigure(3, weight=1)

        ctk.CTkLabel(
            form_card,
            text="Configurar enlace Botón → LED",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).grid(row=0, column=0, columnspan=5, sticky="w", padx=16, pady=(12, 8))

        # Fila 1: Placa y Botón
        ctk.CTkLabel(form_card, text="Placa:", font=ctk.CTkFont(size=12, weight="bold")).grid(
            row=1, column=0, sticky="w", padx=(16, 8), pady=6
        )
        self.board_var = ctk.StringVar(value=ALL_BOARDS_LABEL)
        self.board_combo = ctk.CTkOptionMenu(
            form_card,
            variable=self.board_var,
            values=[ALL_BOARDS_LABEL],
            height=34,
            fg_color=PALETTE["bg_card_alt"],
            button_color=PALETTE["accent"],
        )
        self.board_combo.grid(row=1, column=1, sticky="ew", padx=(0, 16), pady=6)

        ctk.CTkLabel(form_card, text="Botón físico:", font=ctk.CTkFont(size=12, weight="bold")).grid(
            row=1, column=2, sticky="w", padx=(8, 8), pady=6
        )
        btn_wrap = ctk.CTkFrame(form_card, fg_color="transparent")
        btn_wrap.grid(row=1, column=3, columnspan=2, sticky="ew", padx=(0, 16), pady=6)
        btn_wrap.grid_columnconfigure(0, weight=1)

        self.btn_var = ctk.StringVar(value="Botón 1")
        self.btn_combo = ctk.CTkOptionMenu(
            btn_wrap,
            variable=self.btn_var,
            values=BTN_CHOICES,
            height=34,
            fg_color=PALETTE["bg_card_alt"],
            button_color=PALETTE["accent"],
        )
        self.btn_combo.grid(row=0, column=0, sticky="ew", padx=(0, 8))

        ctk.CTkButton(
            btn_wrap,
            text="🎯 Usar último pulsado",
            width=155,
            height=34,
            fg_color=PALETTE["bg_card_alt"],
            hover_color=PALETTE["border"],
            command=self._use_last_pressed_button,
        ).grid(row=0, column=1)

        # Fila 2: LED y Color + Swatch
        ctk.CTkLabel(form_card, text="LED a sincronizar:", font=ctk.CTkFont(size=12, weight="bold")).grid(
            row=2, column=0, sticky="w", padx=(16, 8), pady=6
        )
        self.led_var = ctk.StringVar(value="LED #1")
        self.led_combo = ctk.CTkOptionMenu(
            form_card,
            variable=self.led_var,
            values=LED_CHOICES,
            height=34,
            fg_color=PALETTE["bg_card_alt"],
            button_color=PALETTE["accent"],
        )
        self.led_combo.grid(row=2, column=1, sticky="ew", padx=(0, 16), pady=6)

        ctk.CTkLabel(form_card, text="Color LED:", font=ctk.CTkFont(size=12, weight="bold")).grid(
            row=2, column=2, sticky="w", padx=(8, 8), pady=6
        )
        col_wrap = ctk.CTkFrame(form_card, fg_color="transparent")
        col_wrap.grid(row=2, column=3, columnspan=2, sticky="ew", padx=(0, 16), pady=6)
        col_wrap.grid_columnconfigure(0, weight=1)

        self.color_var = ctk.StringVar(value="Verde")
        self.color_combo = ctk.CTkOptionMenu(
            col_wrap,
            variable=self.color_var,
            values=COLOR_CHOICES,
            height=34,
            fg_color=PALETTE["bg_card_alt"],
            button_color=PALETTE["accent"],
            command=lambda _c: self._update_color_swatch(),
        )
        self.color_combo.grid(row=0, column=0, sticky="ew", padx=(0, 10))

        self.color_swatch = ctk.CTkFrame(
            col_wrap,
            width=36,
            height=34,
            corner_radius=8,
            border_width=1,
            border_color=PALETTE["border"],
            fg_color=WS_LED_COLOR_HEX[1],
        )
        self.color_swatch.grid(row=0, column=1)
        self.color_swatch.grid_propagate(False)

        # Fila 3: Invertido + Botones de acción
        self.invert_var = ctk.BooleanVar(value=False)
        ctk.CTkCheckBox(
            form_card,
            text="Invertido (LED encendido al soltar / apagado al pulsar — útil para interruptores fijos)",
            variable=self.invert_var,
            font=ctk.CTkFont(size=12),
        ).grid(row=3, column=0, columnspan=5, sticky="w", padx=16, pady=(6, 10))

        act_row = ctk.CTkFrame(form_card, fg_color="transparent")
        act_row.grid(row=4, column=0, columnspan=5, sticky="ew", padx=16, pady=(0, 14))

        ctk.CTkButton(
            act_row,
            text="✓ Sincronizar Botón → LED",
            height=36,
            fg_color=PALETTE["success"],
            hover_color=PALETTE["success_hover"],
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self._apply_mapping,
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            act_row,
            text="🗑 Quitar seleccionado",
            height=36,
            fg_color=PALETTE["bg_card_alt"],
            hover_color=PALETTE["border"],
            command=self._remove_selected,
        ).pack(side="left", padx=4)

        ctk.CTkButton(
            act_row,
            text="🧹 Desincronizar todos",
            height=36,
            fg_color=PALETTE["danger"],
            hover_color=PALETTE["danger_hover"],
            command=self._clear_all,
        ).pack(side="left", padx=4)

        ctk.CTkButton(
            act_row,
            text="🔄 Reenviar a placas",
            height=36,
            fg_color=PALETTE["accent"],
            hover_color=PALETTE["accent_hover"],
            command=self._resend_to_boards,
        ).pack(side="right")

        # --- 3. Lista de sincronizaciones activas ---
        list_card = make_card(self)
        list_card.grid(row=2, column=0, sticky="nsew")
        list_card.grid_rowconfigure(1, weight=1)
        list_card.grid_columnconfigure(0, weight=1)

        list_hdr = ctk.CTkFrame(list_card, fg_color="transparent")
        list_hdr.grid(row=0, column=0, sticky="ew", padx=16, pady=(12, 6))
        ctk.CTkLabel(
            list_hdr,
            text="Sincronizaciones activas (clic para editar o quitar)",
            font=ctk.CTkFont(size=14, weight="bold"),
        ).pack(side="left")

        self.lbl_count = ctk.CTkLabel(
            list_hdr,
            text="0 enlaces activos",
            font=ctk.CTkFont(size=12),
            text_color=PALETTE["text_secondary"],
        )
        self.lbl_count.pack(side="right")

        lb_wrap = ctk.CTkFrame(list_card, fg_color=PALETTE["bg_root"], corner_radius=8)
        lb_wrap.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 14))
        lb_wrap.grid_rowconfigure(0, weight=1)
        lb_wrap.grid_columnconfigure(0, weight=1)

        self.links_list = tk.Listbox(
            lb_wrap,
            bg=PALETTE["bg_root"],
            fg=PALETTE["text_primary"],
            selectbackground=PALETTE["accent"],
            selectforeground="#FFFFFF",
            highlightthickness=0,
            borderwidth=0,
            activestyle="none",
            font=("Consolas", 12),
        )
        self.links_list.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        self.links_list.bind("<<ListboxSelect>>", self._on_select_row)

        scroll = ctk.CTkScrollbar(lb_wrap, command=self.links_list.yview)
        scroll.grid(row=0, column=1, sticky="ns", pady=8, padx=(0, 6))
        self.links_list.configure(yscrollcommand=scroll.set)

        self._update_color_swatch()

    @staticmethod
    def _parse_int_suffix(text: str, prefix: str) -> int:
        s = str(text or "").strip()
        if s.startswith(prefix):
            tail = s[len(prefix):].strip()
            if tail.isdigit():
                return int(tail)
        return 0

    def _update_color_swatch(self):
        cid = WS_LED_COLORS.get(self.color_var.get(), 1)
        self.color_swatch.configure(fg_color=WS_LED_COLOR_HEX.get(cid, "#00DC00"))

    def _refresh_boards_dropdown(self):
        labels = [ALL_BOARDS_LABEL]
        l2p = {ALL_BOARDS_LABEL: ""}
        p2l = {"": ALL_BOARDS_LABEL}
        for idx, b in enumerate(self.tm.config.get("arduinos", []), start=1):
            port = (b.get("port") or "").strip().upper()
            name = (b.get("name") or f"Placa {idx}").strip()
            lbl = f"{port} — {name}" if port else f"Placa #{idx} — {name}"
            if lbl in l2p:
                lbl = f"{lbl} (#{idx})"
            labels.append(lbl)
            l2p[lbl] = port
            if port and port not in p2l:
                p2l[port] = lbl
        self._board_label_to_port = l2p
        self._port_to_board_label = p2l
        self.board_combo.configure(values=labels)
        if self.board_var.get() not in l2p:
            self.board_var.set(ALL_BOARDS_LABEL)

    def _refresh_links_list(self):
        self.links_list.delete(0, tk.END)
        self._row_keys = []
        raw_map = self.tm.config.get("btn_led_map", {})
        items: list[tuple[str, dict]] = []
        if isinstance(raw_map, dict):
            for k, raw in raw_map.items():
                norm = normalize_btn_led_entry(k, raw)
                if norm:
                    items.append((k, norm))
        items.sort(key=lambda item: (item[1]["port"], item[1]["btn"]))

        self._last_map_snapshot = repr(sorted((k, tuple(sorted(v.items()))) for k, v in items))
        self.lbl_count.configure(text=f"{len(items)} enlace{'s' if len(items) != 1 else ''} activo{'s' if len(items) != 1 else ''}")

        if not items:
            self.links_list.insert(
                tk.END,
                "  (Ningún LED sincronizado — por defecto los LEDs permanecen apagados)",
            )
            return

        for key, entry in items:
            self._row_keys.append(key)
            col_name = WS_LED_COLOR_ID_TO_LABEL.get(entry["color"], "Rojo")
            inv_txt = "Invertido" if entry["invert"] else "Normal   "
            port_txt = entry["port"] if entry["port"] else ALL_BOARDS_LABEL
            row_txt = (
                f"  Botón {entry['btn']:<2}  →  LED #{entry['led']:<2}  |  "
                f"{col_name:<9}  |  {inv_txt}  |  {port_txt}"
            )
            self.links_list.insert(tk.END, row_txt)

    def refresh_view(self):
        self._refresh_boards_dropdown()
        self._refresh_links_list()
        self.refresh_live_status()

    def refresh_live_status(self):
        with self.tm.lock:
            msg = self.tm.last_btn_msg
            raw_map = self.tm.config.get("btn_led_map", {})

        self.lbl_last_btn.configure(text=f"Último botón detectado: {msg}")

        conn_cnt = 0
        ports_on: list[str] = []
        for w in self.tm.workers:
            with w.lock:
                if w.conn is not None:
                    conn_cnt += 1
                    ports_on.append((w.cfg.get("port") or "?").strip())
        tot = len(self.tm.workers)
        if conn_cnt > 0:
            self.lbl_conn_status.configure(
                text=f"● Conectadas {conn_cnt}/{tot} ({', '.join(ports_on)})",
                text_color=status_color("green"),
            )
        elif tot > 0:
            self.lbl_conn_status.configure(
                text=f"● Esperando placa (0/{tot})",
                text_color=status_color("orange"),
            )
        else:
            self.lbl_conn_status.configure(
                text="● Sin placas configuradas",
                text_color=status_color("gray"),
            )

        snap_items = []
        if isinstance(raw_map, dict):
            for k, raw in raw_map.items():
                norm = normalize_btn_led_entry(k, raw)
                if norm:
                    snap_items.append((k, tuple(sorted(norm.items()))))
        snap_items.sort(key=lambda x: x[0])
        if repr(snap_items) != self._last_map_snapshot:
            self._refresh_boards_dropdown()
            self._refresh_links_list()

    def _use_last_pressed_button(self):
        with self.tm.lock:
            bid = self.tm.last_btn_id.strip()
        if not bid.isdigit():
            messagebox.showinfo(
                "Sin botón reciente",
                "Todavía no se ha pulsado ningún botón físico desde que arrancó la aplicación.",
            )
            return
        num = int(bid)
        if 1 <= num <= 30:
            self.btn_var.set(f"Botón {num}")

    def _on_select_row(self, _event=None):
        sel = self.links_list.curselection()
        if not sel:
            return
        idx = int(sel[0])
        if idx < 0 or idx >= len(self._row_keys):
            return
        key = self._row_keys[idx]
        raw_map = self.tm.config.get("btn_led_map", {})
        entry = normalize_btn_led_entry(key, raw_map.get(key))
        if not entry:
            return
        self.board_var.set(self._port_to_board_label.get(entry["port"], ALL_BOARDS_LABEL))
        self.btn_var.set(f"Botón {entry['btn']}")
        self.led_var.set(f"LED #{entry['led']}")
        self.color_var.set(WS_LED_COLOR_ID_TO_LABEL.get(entry["color"], "Rojo"))
        self.invert_var.set(entry["invert"])
        self._update_color_swatch()

    def _apply_mapping(self):
        btn_num = self._parse_int_suffix(self.btn_var.get(), "Botón")
        if not (1 <= btn_num <= 30):
            return
        port = self._board_label_to_port.get(self.board_var.get(), "")
        key = f"{port}:{btn_num}" if port else str(btn_num)
        new_map = dict(self.tm.config.get("btn_led_map", {}))

        led_choice = self.led_var.get()
        if led_choice == UNSYNC_LED_LABEL:
            new_map.pop(key, None)
        else:
            led_num = self._parse_int_suffix(led_choice, "LED #")
            if not (1 <= led_num <= 30):
                return
            col_id = WS_LED_COLORS.get(self.color_var.get(), 1)
            new_map[key] = {
                "btn": btn_num,
                "led": led_num,
                "color": col_id,
                "port": port,
                "invert": bool(self.invert_var.get()),
            }

        self.tm.update_btn_led_map(new_map)
        self._refresh_links_list()

    def _remove_selected(self):
        sel = self.links_list.curselection()
        if not sel:
            return
        idx = int(sel[0])
        if idx < 0 or idx >= len(self._row_keys):
            return
        key = self._row_keys[idx]
        new_map = dict(self.tm.config.get("btn_led_map", {}))
        new_map.pop(key, None)
        self.tm.update_btn_led_map(new_map)
        self._refresh_links_list()

    def _clear_all(self):
        raw_map = self.tm.config.get("btn_led_map", {})
        if raw_map and not messagebox.askyesno(
            "Desincronizar todos",
            "¿Quitar todas las sincronizaciones Botón → LED y apagar esos LEDs?",
        ):
            return
        self.tm.update_btn_led_map({})
        self._refresh_links_list()

    def _resend_to_boards(self):
        self.tm.resend_btn_led_map()
