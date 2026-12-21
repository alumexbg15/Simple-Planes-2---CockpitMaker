#!/usr/bin/env python3
"""
SP2_CockpitMaker — Aplicación Unificada de Button Box & Telemetría SimplePlanes 2.

Combina en una única suite de escritorio:
  - Asistente de inicio y configuración automática de SimplePlanes 2 (BepInEx 6 + NethTelemetry)
  - Puente Multi-Arduino de Telemetría en tiempo real (UDP 5555 + simulador + mapeo BTN)
  - Monitor completo de 63 variables de telemetría en vivo
  - Diseñador de circuito, plantilla de soldadura (incl. ESP32/S3), programador de firmware y calibración de Button Box
"""

import argparse
import ctypes
import time
import sys
from tkinter import messagebox
import customtkinter as ctk

from app import APP_AUTHOR, APP_NAME, APP_VERSION
from app.paths import seed_initial_user_data
from app.telemetry_engine import TelemetryManager
from app.ui_theme import PALETTE, apply_window_icon, attach_tooltip, load_logo_ctk_image, make_nav_icon, status_color
from app.views.view_buttonbox_design import CircuitDesignView, PinoutView
from app.views.view_buttonbox_live import CalibrationView
from app.views.view_firmware import FirmwareView
from app.views.view_home import HomeView
from app.views.view_lights import LightsPanelView
from app.views.view_telemetry import TelemetryConfigView
from app.views.view_telemetry_live import TelemetryLiveView

ctk.set_appearance_mode("Dark")
ctk.set_default_color_theme("blue")


class SP2CockpitMakerApp(ctk.CTk):
    """Ventana principal de SP2_CockpitMaker (Button Box & Telemetría SimplePlanes 2)."""

    def __init__(self, cli_port: str | None = None):
        super().__init__()
        self.title(f"{APP_NAME} v{APP_VERSION}")
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        min_w = min(840, max(680, sw - 40))
        min_h = min(560, max(480, sh - 60))
        init_w = min(1320, max(min_w, int(sw * 0.90)))
        init_h = min(860, max(min_h, int(sh * 0.88)))
        self.geometry(f"{init_w}x{init_h}")
        self.minsize(min_w, min_h)
        self.configure(fg_color=PALETTE["bg_root"])
        apply_window_icon(self)

        try:
            self.state("zoomed")
        except Exception:
            pass
        self.after(60, self._maximizar_ventana)

        self.bind("<F11>", self.alternar_pantalla_completa)
        self.bind("<Escape>", self.salir_pantalla_completa)

        seed_initial_user_data()
        self.tm = TelemetryManager(cli_port=cli_port)

        self.views: dict[str, ctk.CTkBaseClass] = {}
        self.nav_buttons: dict[str, ctk.CTkButton] = {}
        self._nav_icons: dict[str, ctk.CTkImage] = {}
        self._nav_icons_lg: dict[str, ctk.CTkImage] = {}
        self._nav_labels: dict[str, str] = {}
        self._section_items: list[tuple[ctk.CTkLabel, ctk.CTkFrame]] = []
        self._ui_icons: dict[str, ctk.CTkImage] = {}
        self.active_view_key = ""
        self.sidebar_visible = True
        self.sidebar_collapsed = False
        self._sidebar_manual = False
        self._resize_after_id = None
        self._last_layout_bucket = ""

        self._build_layout()
        self.select_view("home")
        self.bind("<Configure>", self._on_window_configure)
        self.after(140, self._apply_responsive_layout)

        self.protocol("WM_DELETE_WINDOW", self.al_cerrar)
        self._refresh_after_id = self.after(100, self._refresh_loop)

    def _build_layout(self):
        self.grid_columnconfigure(0, weight=0)
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(1, weight=1)

        # --- Sidebar izquierda ---
        self.sidebar = ctk.CTkFrame(self, width=236, corner_radius=0, fg_color=PALETTE["bg_sidebar"])
        self.sidebar.grid(row=0, column=0, rowspan=2, sticky="nsew")
        self.sidebar.grid_propagate(False)
        self.sidebar.pack_propagate(False)
        self.grid_columnconfigure(0, weight=0, minsize=236)

        self.brand_frame = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        self.brand_frame.pack(fill="x", padx=12, pady=(14, 10))
        self._sidebar_logo_big = load_logo_ctk_image((38, 38))
        self._sidebar_logo_small = load_logo_ctk_image((36, 36))
        self.brand_row = ctk.CTkFrame(self.brand_frame, fg_color="transparent")
        self.brand_row.pack(fill="x")
        if self._sidebar_logo_big:
            self.lbl_brand_logo = ctk.CTkLabel(self.brand_row, image=self._sidebar_logo_big, text="")
            self.lbl_brand_logo.pack(side="left", padx=(0, 8))
        self.brand_txt = ctk.CTkFrame(self.brand_row, fg_color="transparent")
        self.brand_txt.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(
            self.brand_txt,
            text="Simple Planes2\nCockpitMaker",
            font=ctk.CTkFont(size=13, weight="bold"),
            justify="left",
            text_color=PALETTE["text_primary"],
        ).pack(anchor="w")
        ctk.CTkLabel(
            self.brand_txt,
            text=f"Suite Unificada v{APP_VERSION}",
            font=ctk.CTkFont(size=10),
            text_color=PALETTE["accent"],
        ).pack(anchor="w", pady=(1, 0))

        self._ui_icons["collapse"] = make_nav_icon("collapse", 16)
        self._ui_icons["expand"] = make_nav_icon("expand", 16)
        self.btn_collapse_sb = ctk.CTkButton(
            self.brand_row,
            text="",
            image=self._ui_icons["collapse"],
            width=28,
            height=28,
            corner_radius=6,
            fg_color=PALETTE["bg_card_alt"],
            hover_color=PALETTE["accent"],
            command=self.toggle_sidebar_compact,
        )
        self.btn_collapse_sb.pack(side="right", padx=(4, 0))
        attach_tooltip(self.btn_collapse_sb, lambda: "Expandir menú lateral" if self.sidebar_collapsed else "Contraer a solo iconos")

        self._add_nav_section(self.sidebar, "SISTEMA")
        self._add_nav_btn(self.sidebar, "home", "Inicio & Setup SP2", "home")

        self._add_nav_section(self.sidebar, "TELEMETRÍA SP2")
        self._add_nav_btn(self.sidebar, "telemetry", "Multi Controlador", "telemetry")
        self._add_nav_btn(self.sidebar, "lights", "Panel de luces", "lights")
        self._add_nav_btn(self.sidebar, "telemetry_live", "Telemetría en Vivo", "telemetry_live")

        self._add_nav_section(self.sidebar, "BUTTON BOX")
        self._add_nav_btn(self.sidebar, "circuit", "Diseñar Circuito", "circuit")
        self._add_nav_btn(self.sidebar, "pinout", "Plantilla Soldadura", "pinout")
        self._add_nav_btn(self.sidebar, "firmware", "Firmware Unificado", "firmware")
        self._add_nav_btn(self.sidebar, "calibration", "Calibración", "calibration")

        self.footer_sb = ctk.CTkFrame(self.sidebar, fg_color="transparent")
        self.footer_sb.pack(side="bottom", fill="x", padx=16, pady=12)
        ctk.CTkLabel(
            self.footer_sb,
            text="F11: Pantalla completa",
            font=ctk.CTkFont(size=11),
            text_color=PALETTE["text_muted"],
        ).pack(anchor="w")
        ctk.CTkLabel(
            self.footer_sb,
            text=f"Creado por {APP_AUTHOR}",
            font=ctk.CTkFont(size=10, slant="italic"),
            text_color=PALETTE["text_muted"],
        ).pack(anchor="w", pady=(2, 0))

        # --- Barra de estado superior ---
        topbar = ctk.CTkFrame(self, height=48, corner_radius=0, fg_color=PALETTE["bg_card"])
        topbar.grid(row=0, column=1, sticky="ew")
        topbar.grid_propagate(False)

        self._ui_icons["menu"] = make_nav_icon("menu", 18)
        self.btn_toggle_sidebar = ctk.CTkButton(
            topbar,
            text="",
            image=self._ui_icons["menu"],
            width=36,
            height=32,
            corner_radius=7,
            fg_color=PALETTE["bg_card_alt"],
            hover_color=PALETTE["accent"],
            command=self.toggle_sidebar_visibility,
        )
        self.btn_toggle_sidebar.pack(side="left", padx=(12, 8), pady=8)
        attach_tooltip(self.btn_toggle_sidebar, lambda: "Ocultar menú lateral" if self.sidebar_visible else "Mostrar menú lateral")

        self.lbl_top_title = ctk.CTkLabel(
            topbar,
            text="Panel Central",
            font=ctk.CTkFont(size=15, weight="bold"),
        )
        self.lbl_top_title.pack(side="left", padx=6)

        pills = ctk.CTkFrame(topbar, fg_color="transparent")
        pills.pack(side="right", padx=12)

        self.pill_udp = ctk.CTkLabel(pills, text="● UDP 5555: Esperando", font=ctk.CTkFont(size=12, weight="bold"), text_color=PALETTE["warning"])
        self.pill_udp.pack(side="left", padx=8)

        self.pill_ard = ctk.CTkLabel(pills, text="● Telemetría: 0/0", font=ctk.CTkFont(size=12, weight="bold"), text_color=PALETTE["text_secondary"])
        self.pill_ard.pack(side="left", padx=8)

        self.pill_bbox = ctk.CTkLabel(pills, text="● Button Box: Offline", font=ctk.CTkFont(size=12, weight="bold"), text_color=PALETTE["warning"])
        self.pill_bbox.pack(side="left", padx=8)

        # --- Contenedor de vistas ---
        self.content = ctk.CTkFrame(self, fg_color="transparent")
        self.content.grid(row=1, column=1, sticky="nsew", padx=12, pady=12)
        self.content.grid_rowconfigure(0, weight=1)
        self.content.grid_columnconfigure(0, weight=1)

        # Instanciar vistas
        self.views["home"] = HomeView(self.content, self)
        self.views["telemetry"] = TelemetryConfigView(self.content, self.tm, self)
        self.views["lights"] = LightsPanelView(self.content, self.tm, self)
        self.views["telemetry_live"] = TelemetryLiveView(self.content, self.tm)
        self.views["circuit"] = CircuitDesignView(self.content, self._on_circuit_changed)
        self.views["pinout"] = PinoutView(self.content, self.views["circuit"])
        self.views["firmware"] = FirmwareView(self.content, self)
        self.views["calibration"] = CalibrationView(self.content, self)

        for v in self.views.values():
            v.grid(row=0, column=0, sticky="nsew")
            v.grid_remove()

    def _add_nav_section(self, parent, title: str):
        wrap = ctk.CTkFrame(parent, fg_color="transparent")
        wrap.pack(fill="x", pady=(8, 2))
        lbl = ctk.CTkLabel(
            wrap,
            text=title,
            font=ctk.CTkFont(size=10, weight="bold"),
            text_color=PALETTE["text_muted"],
        )
        lbl.pack(anchor="w", padx=16, pady=(2, 2))
        sep = ctk.CTkFrame(wrap, height=1, fg_color=PALETTE["border"])
        self._section_items.append((lbl, sep))

    def _add_nav_btn(self, parent, key: str, label: str, icon_key: str):
        ico = make_nav_icon(icon_key, size=20)
        ico_lg = make_nav_icon(icon_key, size=28)
        self._nav_icons[key] = ico
        self._nav_icons_lg[key] = ico_lg
        self._nav_labels[key] = label
        btn = ctk.CTkButton(
            parent,
            text=f"  {label}",
            image=ico,
            compound="left",
            anchor="w",
            height=36,
            corner_radius=8,
            fg_color="transparent",
            hover_color=PALETTE["bg_card_alt"],
            text_color=PALETTE["text_primary"],
            font=ctk.CTkFont(size=13),
            command=lambda k=key: self.select_view(k),
        )
        btn.pack(fill="x", padx=10, pady=2)
        attach_tooltip(btn, label, enabled_fn=lambda: self.sidebar_collapsed)
        self.nav_buttons[key] = btn

    def toggle_sidebar_visibility(self):
        self._sidebar_manual = True
        self.sidebar_visible = not self.sidebar_visible
        self.apply_sidebar_state()
        self._apply_responsive_layout()

    def toggle_sidebar_compact(self):
        self._sidebar_manual = True
        if not self.sidebar_visible:
            self.sidebar_visible = True
            self.sidebar_collapsed = False
        else:
            self.sidebar_collapsed = not self.sidebar_collapsed
        self.apply_sidebar_state()
        self._apply_responsive_layout()

    def apply_sidebar_state(self):
        if not self.sidebar_visible:
            self.sidebar.grid_remove()
            self.grid_columnconfigure(0, weight=0, minsize=0)
            return
        self.sidebar.grid()
        if self.sidebar_collapsed:
            rail_w = 82
            self.sidebar.configure(width=rail_w)
            self.grid_columnconfigure(0, weight=0, minsize=rail_w)
            self.brand_frame.pack_configure(padx=6, pady=(12, 8))
            if getattr(self, "_sidebar_logo_small", None) and hasattr(self, "lbl_brand_logo"):
                self.lbl_brand_logo.configure(image=self._sidebar_logo_small)
                self.lbl_brand_logo.pack_configure(side="top", padx=0, pady=(0, 8))
            self.brand_txt.pack_forget()
            self.btn_collapse_sb.configure(image=self._ui_icons["expand"], width=44, height=30)
            self.btn_collapse_sb.pack_configure(side="top", padx=0)
            self.footer_sb.pack_forget()
            for lbl, sep in self._section_items:
                lbl.pack_forget()
                sep.pack(fill="x", padx=16, pady=6)
            for key, btn in self.nav_buttons.items():
                btn.configure(
                    text="",
                    image=self._nav_icons_lg.get(key, self._nav_icons.get(key)),
                    anchor="center",
                    width=56,
                    height=48,
                    corner_radius=10,
                )
                btn.pack_configure(fill="none", padx=0, pady=5)
        else:
            self.sidebar.configure(width=236)
            self.grid_columnconfigure(0, weight=0, minsize=236)
            self.brand_frame.pack_configure(padx=12, pady=(14, 10))
            if getattr(self, "_sidebar_logo_big", None) and hasattr(self, "lbl_brand_logo"):
                self.lbl_brand_logo.configure(image=self._sidebar_logo_big)
                self.lbl_brand_logo.pack_configure(side="left", padx=(0, 8), pady=0)
            self.brand_txt.pack(side="left", fill="x", expand=True)
            self.btn_collapse_sb.configure(image=self._ui_icons["collapse"], width=28, height=28)
            self.btn_collapse_sb.pack_configure(side="right", padx=(4, 0))
            self.footer_sb.pack(side="bottom", fill="x", padx=16, pady=12)
            for lbl, sep in self._section_items:
                sep.pack_forget()
                lbl.pack(anchor="w", padx=16, pady=(2, 2))
            for key, btn in self.nav_buttons.items():
                btn.configure(
                    text=f"  {self._nav_labels.get(key, '')}",
                    image=self._nav_icons.get(key),
                    anchor="w",
                    width=216,
                    height=36,
                    corner_radius=8,
                )
                btn.pack_configure(fill="x", padx=10, pady=2)

    def _on_window_configure(self, event=None):
        if event is not None and event.widget is not self:
            return
        if self._resize_after_id is not None:
            try:
                self.after_cancel(self._resize_after_id)
            except Exception:
                pass
        self._resize_after_id = self.after(120, self._apply_responsive_layout)

    def _apply_responsive_layout(self):
        self._resize_after_id = None
        try:
            if not self.winfo_exists():
                return
            w = self.winfo_width()
        except Exception:
            return
        if w <= 1:
            return

        if not self._sidebar_manual and self.sidebar_visible:
            if w < 1140 and not self.sidebar_collapsed:
                self.sidebar_collapsed = True
                self.apply_sidebar_state()
            elif w >= 1180 and self.sidebar_collapsed:
                self.sidebar_collapsed = False
                self.apply_sidebar_state()

        bucket = "compact" if w < 1100 else "normal"
        if bucket != self._last_layout_bucket:
            self._last_layout_bucket = bucket
            is_c = bucket == "compact"
            self.lbl_top_title.configure(font=ctk.CTkFont(size=13 if is_c else 15, weight="bold"))
            self.content.grid_configure(padx=6 if is_c else 12, pady=6 if is_c else 12)
            pill_pad = 5 if is_c else 8
            pill_f = ctk.CTkFont(size=11 if is_c else 12, weight="bold")
            for p_lbl in (self.pill_udp, self.pill_ard, self.pill_bbox):
                p_lbl.configure(font=pill_f)
                p_lbl.pack_configure(padx=pill_pad)

        if "telemetry" in self.views and hasattr(self.views["telemetry"], "update_responsive_layout"):
            self.views["telemetry"].update_responsive_layout(w)

    def select_view(self, key: str):
        if key not in self.views:
            return
        for k, v in self.views.items():
            if k == key:
                v.grid()
            else:
                v.grid_remove()

        for k, btn in self.nav_buttons.items():
            if k == key:
                btn.configure(fg_color=PALETTE["accent"], font=ctk.CTkFont(size=13, weight="bold"))
            else:
                btn.configure(fg_color="transparent", font=ctk.CTkFont(size=13))

        titles = {
            "home": "Inicio y Configuración Automática (SimplePlanes 2 + Arduino)",
            "telemetry": "Multi Controlador (Telemetría, Pantallas y Variables)",
            "lights": "Panel de Luces (Sincronización Botón → LED)",
            "telemetry_live": "Monitor de Telemetría en Vivo (63 Variables)",
            "circuit": "Diseñador de Circuito (Button Box)",
            "pinout": "Plantilla de Soldadura y Cableado",
            "firmware": "Programador Unificado de Firmware Arduino",
            "calibration": "Calibración en Tiempo Real (Button Box)",
        }
        self.lbl_top_title.configure(text=titles.get(key, APP_NAME))
        self.active_view_key = key
        if key == "firmware" and "firmware" in self.views:
            self.views["firmware"].refresh_choices()
        elif key == "lights" and "lights" in self.views:
            self.views["lights"].refresh_view()
        elif key == "telemetry" and "telemetry" in self.views:
            self.views["telemetry"]._refresh_upload_profiles()
            self.views["telemetry"]._update_upload_target()

    def _on_circuit_changed(self, _circuit_name: str):
        if "pinout" in self.views:
            self.views["pinout"].actualizar_texto_pinout_dinamico()
        if "calibration" in self.views:
            self.views["calibration"].reconstruir_grid_calibracion()
        if "firmware" in self.views:
            self.views["firmware"].refresh_choices()
        if "telemetry" in self.views:
            self.views["telemetry"]._refresh_upload_profiles()

    def get_circuit_elements(self) -> list:
        circuit_view = self.views.get("circuit")
        return circuit_view.elementos_circuito_ui if circuit_view else []

    def update_monitor_value(self, key: str, text: str):
        # Vista Monitor de Pines eliminada; mantenido por compatibilidad con CalibrationView.
        pass

    def release_port_for_flash(self, port: str, release: bool):
        """Libera o reanuda un puerto COM usado por Telemetría o Calibración al flashear."""
        self.tm.pause_port(port, release)
        if release:
            cal: CalibrationView = self.views.get("calibration")
            if cal and cal.connected_port.upper() == port.upper():
                cal.desconectar_hardware()

    def _get_udp_status(self) -> tuple[str, str]:
        with self.tm.lock:
            err = self.tm.udp_error
            last_t = self.tm.last_packet_time
            pkt = self.tm.packet_count
        if self.tm.sim_enabled:
            return "Simulación activa", "green"
        if err:
            return err, "red"
        if last_t > 0 and (time.time() - last_t) < 2.0:
            return f"Conectado ({pkt} pkts)", "green"
        if last_t > 0:
            return f"Sin señal reciente ({pkt} pkts)", "orange"
        return "Esperando juego (UDP 5555)…", "orange"

    def _refresh_loop(self):
        udp_text, udp_col = self._get_udp_status()
        self.pill_udp.configure(text=f"● UDP: {udp_text}", text_color=status_color(udp_col))

        conn_cnt = 0
        for w in self.tm.workers:
            with w.lock:
                if w.conn is not None:
                    conn_cnt += 1
        total_w = len(self.tm.workers)
        ard_col = "green" if conn_cnt > 0 else ("orange" if total_w > 0 else "gray")
        self.pill_ard.configure(text=f"● Telemetría: {conn_cnt}/{total_w}", text_color=status_color(ard_col))

        cal: CalibrationView = self.views["calibration"]
        bbox_ok = bool(cal.arduino and cal.arduino.is_open)
        self.pill_bbox.configure(
            text=f"● Button Box: {cal.connected_port}" if bbox_ok else "● Button Box: Offline",
            text_color=PALETTE["success"] if bbox_ok else PALETTE["warning"],
        )

        if self.active_view_key == "home":
            self.views["home"].update_live_summary(udp_text, udp_col, self.tm.workers, bbox_ok, cal.connected_port)
        elif self.active_view_key == "telemetry":
            self.views["telemetry"].refresh_data(udp_text, udp_col)
        elif self.active_view_key == "lights":
            self.views["lights"].refresh_live_status()
        elif self.active_view_key == "telemetry_live":
            self.views["telemetry_live"].refresh_data()

        self._refresh_after_id = self.after(100, self._refresh_loop)

    def _maximizar_ventana(self):
        try:
            self.state("zoomed")
        except Exception:
            pass

    def alternar_pantalla_completa(self, _event=None):
        try:
            self.attributes("-fullscreen", not bool(self.attributes("-fullscreen")))
        except Exception:
            pass

    def salir_pantalla_completa(self, _event=None):
        try:
            self.attributes("-fullscreen", False)
        except Exception:
            pass

    def al_cerrar(self):
        if getattr(self, "_refresh_after_id", None):
            try:
                self.after_cancel(self._refresh_after_id)
            except Exception:
                pass
        if getattr(self, "_resize_after_id", None):
            try:
                self.after_cancel(self._resize_after_id)
            except Exception:
                pass
        self.tm.stop()
        if "calibration" in self.views:
            self.views["calibration"].stop()
        self.destroy()


def main():
    mutex = ctypes.windll.kernel32.CreateMutexW(None, False, "SP2_CockpitMaker_SingleInstance")
    if ctypes.windll.kernel32.GetLastError() == 183:
        root = ctk.CTk()
        root.withdraw()
        messagebox.showwarning(APP_NAME, "La aplicación ya está abierta en otra ventana.")
        sys.exit(0)

    parser = argparse.ArgumentParser(description=APP_NAME)
    parser.add_argument("--port", default=None, help="Puerto COM principal de telemetría (ej. COM25)")
    args = parser.parse_args()

    app = SP2CockpitMakerApp(cli_port=args.port)
    app.mainloop()


if __name__ == "__main__":
    main()
