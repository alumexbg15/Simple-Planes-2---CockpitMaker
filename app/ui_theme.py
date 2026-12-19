"""Paleta de colores y utilidades de interfaz para SP2_CockpitMaker."""

import os
import tkinter as tk
import customtkinter as ctk
from PIL import Image, ImageDraw

from app.paths import get_resource_path

PALETTE = {
    "bg_root": "#0F141B",
    "bg_sidebar": "#141B24",
    "bg_card": "#1A222E",
    "bg_card_alt": "#212B3A",
    "border": "#2B3748",
    "accent": "#2E86DE",
    "accent_hover": "#216BB5",
    "success": "#27AE60",
    "success_hover": "#1E874B",
    "warning": "#F39C12",
    "danger": "#E74C3C",
    "danger_hover": "#C0392B",
    "text_primary": "#ECF0F5",
    "text_secondary": "#9BA8B8",
    "text_muted": "#6B7888",
}


def make_card(parent, **kwargs) -> ctk.CTkFrame:
    """Crea una tarjeta visual estilizada."""
    opts = {
        "fg_color": PALETTE["bg_card"],
        "corner_radius": 10,
        "border_width": 1,
        "border_color": PALETTE["border"],
    }
    opts.update(kwargs)
    return ctk.CTkFrame(parent, **opts)


def status_color(state_name: str) -> str:
    """Mapea un nombre de estado ('green', 'orange', 'red', 'gray') a hex."""
    return {
        "green": PALETTE["success"],
        "orange": PALETTE["warning"],
        "red": PALETTE["danger"],
        "gray": PALETTE["text_muted"],
    }.get(state_name, PALETTE["text_secondary"])


def apply_window_icon(win) -> None:
    """Aplica el icono de SP2_CockpitMaker a la ventana Tkinter/CustomTkinter."""
    ico_path = get_resource_path("sources", "graphics", "logo_sp2_cockpitmaker.ico")
    if os.path.isfile(ico_path):
        try:
            win.iconbitmap(ico_path)
        except Exception:
            pass
    png_path = get_resource_path("sources", "graphics", "logo_sp2_cockpitmaker.png")
    if os.path.isfile(png_path):
        try:
            photo = tk.PhotoImage(file=png_path)
            win.wm_iconphoto(True, photo)
            win._app_icon_photo = photo
        except Exception:
            pass


def load_logo_ctk_image(size: tuple[int, int] = (44, 44)) -> ctk.CTkImage | None:
    """Carga el logo PNG como CTkImage escalado."""
    png_path = get_resource_path("sources", "graphics", "logo_sp2_cockpitmaker.png")
    if not os.path.isfile(png_path):
        return None
    try:
        img = Image.open(png_path)
        return ctk.CTkImage(light_image=img, dark_image=img, size=size)
    except Exception:
        return None


def _hex_to_rgba(color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    c = (color or "#ECF0F5").lstrip("#")
    if len(c) == 6:
        return (int(c[0:2], 16), int(c[2:4], 16), int(c[4:6], 16), alpha)
    return (236, 240, 245, alpha)


def make_nav_icon(name: str, size: int = 20, color: str = "#ECF0F5") -> ctk.CTkImage:
    """Dibuja un icono vectorial nítido (supersampling 4x) y lo devuelve como CTkImage."""
    scale = 4
    s = size * scale
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    col = _hex_to_rgba(color)
    lw = max(3, int(round(s * 0.085)))

    def p(rx: float, ry: float) -> tuple[int, int]:
        return (int(round(rx * s)), int(round(ry * s)))

    if name == "menu":
        for ry in (0.26, 0.50, 0.74):
            d.line([p(0.16, ry), p(0.84, ry)], fill=col, width=lw)
    elif name == "collapse":
        d.line([p(0.22, 0.22), p(0.22, 0.78)], fill=col, width=lw)
        d.line([p(0.76, 0.24), p(0.42, 0.50), p(0.76, 0.76)], fill=col, width=lw, joint="curve")
    elif name == "expand":
        d.line([p(0.78, 0.22), p(0.78, 0.78)], fill=col, width=lw)
        d.line([p(0.24, 0.24), p(0.58, 0.50), p(0.24, 0.76)], fill=col, width=lw, joint="curve")
    elif name == "home":
        d.line([p(0.12, 0.48), p(0.50, 0.16), p(0.88, 0.48)], fill=col, width=lw, joint="curve")
        d.line([p(0.24, 0.44), p(0.24, 0.84), p(0.76, 0.84), p(0.76, 0.44)], fill=col, width=lw, joint="curve")
        d.line([p(0.44, 0.84), p(0.44, 0.60), p(0.56, 0.60), p(0.56, 0.84)], fill=col, width=lw)
    elif name == "telemetry":
        cx, cy = s * 0.50, s * 0.46
        r_dot = s * 0.08
        d.ellipse([cx - r_dot, cy - r_dot, cx + r_dot, cy + r_dot], fill=col)
        for rad, ang_span in ((0.20, 48), (0.34, 52)):
            rr = s * rad
            box = [cx - rr, cy - rr, cx + rr, cy + rr]
            d.arc(box, 180 - ang_span, 180 + ang_span, fill=col, width=lw)
            d.arc(box, -ang_span, ang_span, fill=col, width=lw)
        d.line([p(0.50, 0.54), p(0.35, 0.86)], fill=col, width=lw)
        d.line([p(0.50, 0.54), p(0.65, 0.86)], fill=col, width=lw)
        d.line([p(0.39, 0.76), p(0.61, 0.76)], fill=col, width=max(2, lw - 1))
    elif name == "lights":
        d.ellipse([p(0.30, 0.24)[0], p(0.30, 0.24)[1], p(0.70, 0.64)[0], p(0.70, 0.64)[1]], outline=col, width=lw)
        d.line([p(0.38, 0.73), p(0.62, 0.73)], fill=col, width=lw)
        d.line([p(0.42, 0.84), p(0.58, 0.84)], fill=col, width=lw)
        rays = [
            ((0.50, 0.08), (0.50, 0.16)),
            ((0.18, 0.22), (0.25, 0.29)),
            ((0.82, 0.22), (0.75, 0.29)),
            ((0.12, 0.44), (0.21, 0.44)),
            ((0.88, 0.44), (0.79, 0.44)),
        ]
        for a, b in rays:
            d.line([p(*a), p(*b)], fill=col, width=max(2, lw - 1))
    elif name == "telemetry_live":
        d.line([p(0.14, 0.82), p(0.86, 0.82)], fill=col, width=lw)
        bar_w = max(4, int(round(s * 0.13)))
        for rx, top_y in ((0.24, 0.54), (0.50, 0.34), (0.76, 0.18)):
            d.line([p(rx, 0.78), p(rx, top_y)], fill=col, width=bar_w)
    elif name == "circuit":
        x0, y0 = p(0.30, 0.30)
        x1, y1 = p(0.70, 0.70)
        d.rectangle([x0, y0, x1, y1], outline=col, width=lw)
        d.rectangle([p(0.42, 0.42)[0], p(0.42, 0.42)[1], p(0.58, 0.58)[0], p(0.58, 0.58)[1]], fill=col)
        for t in (0.40, 0.60):
            d.line([p(t, 0.14), p(t, 0.29)], fill=col, width=max(2, lw - 1))
            d.line([p(t, 0.71), p(t, 0.86)], fill=col, width=max(2, lw - 1))
            d.line([p(0.14, t), p(0.29, t)], fill=col, width=max(2, lw - 1))
            d.line([p(0.71, t), p(0.86, t)], fill=col, width=max(2, lw - 1))
    elif name == "pinout":
        d.line([p(0.39, 0.14), p(0.39, 0.38)], fill=col, width=lw)
        d.line([p(0.61, 0.14), p(0.61, 0.38)], fill=col, width=lw)
        d.rectangle([p(0.28, 0.38)[0], p(0.28, 0.38)[1], p(0.72, 0.62)[0], p(0.62, 0.62)[1]], outline=col, width=lw)
        d.line([p(0.50, 0.62), p(0.50, 0.86)], fill=col, width=lw)
        d.line([p(0.36, 0.86), p(0.64, 0.86)], fill=col, width=max(2, lw - 1))
    elif name == "firmware":
        d.line([p(0.50, 0.14), p(0.50, 0.58)], fill=col, width=lw)
        d.line([p(0.34, 0.42), p(0.50, 0.60), p(0.66, 0.42)], fill=col, width=lw, joint="curve")
        d.line([p(0.18, 0.58), p(0.18, 0.82), p(0.82, 0.82), p(0.82, 0.58)], fill=col, width=lw, joint="curve")
    elif name == "calibration":
        knob_w = max(4, int(round(s * 0.11)))
        for rx, ky in ((0.24, 0.34), (0.50, 0.64), (0.76, 0.44)):
            d.line([p(rx, 0.16), p(rx, 0.84)], fill=col, width=max(2, lw - 2))
            d.line([p(rx - 0.10, ky), p(rx + 0.10, ky)], fill=col, width=knob_w)

    img = img.resize((size, size), Image.Resampling.LANCZOS)
    return ctk.CTkImage(light_image=img, dark_image=img, size=(size, size))


def attach_tooltip(widget, text_or_getter, enabled_fn=None) -> None:
    """Muestra un tooltip flotante compacto al pasar el ratón si enabled_fn() es True."""
    state = {"after_id": None, "tip": None}

    def _hide(_evt=None):
        if state["after_id"] is not None:
            try:
                widget.after_cancel(state["after_id"])
            except Exception:
                pass
            state["after_id"] = None
        if state["tip"] is not None:
            try:
                state["tip"].destroy()
            except Exception:
                pass
            state["tip"] = None

    def _show_now():
        state["after_id"] = None
        if enabled_fn is not None:
            try:
                if not enabled_fn():
                    return
            except Exception:
                return
        try:
            if not widget.winfo_exists():
                return
            txt = text_or_getter() if callable(text_or_getter) else str(text_or_getter)
            if not txt:
                return
            tip = tk.Toplevel(widget)
            tip.overrideredirect(True)
            tip.attributes("-topmost", True)
            tip.configure(bg=PALETTE["border"])
            lbl = tk.Label(
                tip,
                text=txt,
                bg=PALETTE["bg_card_alt"],
                fg=PALETTE["text_primary"],
                padx=9,
                pady=4,
                font=("Segoe UI", 9, "bold"),
            )
            lbl.pack(padx=1, pady=1)
            x = widget.winfo_rootx() + widget.winfo_width() + 8
            y = widget.winfo_rooty() + max(0, (widget.winfo_height() - 26) // 2)
            scr_w = widget.winfo_screenwidth()
            if x + 180 > scr_w:
                x = max(8, widget.winfo_rootx())
                y = widget.winfo_rooty() + widget.winfo_height() + 4
            tip.geometry(f"+{x}+{y}")
            state["tip"] = tip
        except Exception:
            pass

    def _on_enter(_evt=None):
        _hide()
        try:
            state["after_id"] = widget.after(220, _show_now)
        except Exception:
            pass

    widget.bind("<Enter>", _on_enter, add="+")
    widget.bind("<Leave>", _hide, add="+")
    widget.bind("<ButtonPress>", _hide, add="+")
    widget.bind("<Destroy>", _hide, add="+")
