"""Janela de Atualização (Obsidiana & Ouro) para o Wakfu Damage Meter.

Substitui o antigo diálogo nativo, a janela simples de download e a janela
de terminal (CMD) durante a atualização por uma interface unificada,
100% arredondada com destaques brilhantes e fiel à estética do Dashboard.

100% nativo em Tkinter + Pillow (zero novas dependências).
"""

import tkinter as tk
from PIL import Image, ImageDraw, ImageFilter, ImageTk


# ==================== DESIGN TOKENS (OBSIDIANA & OURO) ====================
CHROMA_KEY = "#010101"
CHROMA_RGB = (1, 1, 1)

BG_SHELL = "#0B1018"
BG_SHELL_RGB = (11, 16, 24)
BG_PANEL = "#0E1520"
BG_PANEL_RGB = (14, 21, 32)
BG_FOOTER = "#080C12"
BG_FOOTER_RGB = (8, 12, 18)
BG_TRACK = "#141D2C"
BG_TRACK_RGB = (20, 29, 44)

DIVIDER = "#1D2636"
DIVIDER_RGB = (29, 38, 54)
BORDER_GOLD_RGB = (76, 66, 44)

TXT_PRI = "#F8FAFC"
TXT_SEC = "#94A3B8"
TXT_MUTED = "#64748B"

GOLD = "#E4BA5E"
GOLD_BRIGHT = "#F6D889"
GOLD_GLOW = "#FFF0B8"
GOLD_DARK = "#CFA03B"
GOLD_TXT_DARK = "#090D14"

GREEN = "#4ADE80"
GREEN_BRIGHT = "#86EFAC"
GREEN_DARK = "#22C55E"

DANGER = "#F43F5E"
DANGER_SOFT = "#FB7185"
DANGER_TXT = "#FDA4AF"
DANGER_BG = "#1E0F17"
DANGER_BG_RGB = (30, 15, 23)

FONT_TITLE = ("Segoe UI", 10, "bold")
FONT_H2 = ("Segoe UI", 12, "bold")
FONT_BODY = ("Segoe UI", 9)
FONT_BODY_SB = ("Segoe UI", 9, "bold")
FONT_SM = ("Segoe UI", 8)
FONT_SM_SB = ("Segoe UI", 8, "bold")
FONT_BADGE = ("Segoe UI", 8, "bold")

WIN_W = 468
WIN_H = 312
HEADER_H = 54
FOOTER_H = 34
CORNER_RADIUS = 16


def _rounded_mask_4x(w: int, h: int, r: int) -> Image.Image:
    s = 4
    m = Image.new("L", (w * s, h * s), 0)
    ImageDraw.Draw(m).rounded_rectangle(
        (0, 0, w * s - 1, h * s - 1),
        radius=r * s,
        fill=255,
    )
    return m.resize((w, h), Image.Resampling.LANCZOS)


def _render_shell_image(w: int, h: int, header_h: int, footer_h: int, r: int) -> ImageTk.PhotoImage:
    """Renderiza o fundo Obsidiana & Ouro com cantos arredondados e brilho sutil no topo."""
    body = Image.new("RGBA", (w, h), (*BG_SHELL_RGB, 255))

    # Brilho ambiente dourado suave no topo direito
    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse((int(w * 0.45), -60, int(w * 1.15), 110), fill=(228, 186, 94, 26))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=38))
    body.alpha_composite(glow)

    d = ImageDraw.Draw(body)
    # Divisória do cabeçalho
    d.line((0, header_h, w, header_h), fill=(*DIVIDER_RGB, 255), width=1)

    # Rodapé institucional
    d.rectangle((0, h - footer_h, w, h), fill=(*BG_FOOTER_RGB, 255))
    d.line((0, h - footer_h, w, h - footer_h), fill=(*DIVIDER_RGB, 255), width=1)

    # Borda externa suave com toque dourado + recorte arredondado 4x
    mask = _rounded_mask_4x(w, h, r)
    s = 4
    border_img = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    ImageDraw.Draw(border_img).rounded_rectangle(
        (s // 2, s // 2, w * s - 1 - s // 2, h * s - 1 - s // 2),
        radius=r * s,
        outline=(*BORDER_GOLD_RGB, 255),
        width=s,
    )
    border_img = border_img.resize((w, h), Image.Resampling.LANCZOS)
    body.alpha_composite(border_img)

    out = Image.new("RGB", (w, h), CHROMA_RGB)
    out.paste(body.convert("RGB"), (0, 0), mask)
    return ImageTk.PhotoImage(out)


def _render_wdm_badge(w: int = 46, h: int = 24, r: int = 8) -> ImageTk.PhotoImage:
    """Placa dourada luminosa WDM (mesmo estilo do Dashboard)."""
    s = 4
    img = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    for x in range(w * s):
        t = x / max(1, w * s - 1)
        cr = int(248 + (201 - 248) * t)
        cg = int(223 + (151 - 223) * t)
        cb = int(149 + (50 - 149) * t)
        d.line((x, 0, x, h * s), fill=(cr, cg, cb, 255))
    # Brilho sutil na borda superior
    d.line((0, 0, w * s, 0), fill=(255, 245, 210, 140), width=s)
    mask = Image.new("L", (w * s, h * s), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * s - 1, h * s - 1), radius=r * s, fill=255)
    out = Image.new("RGBA", (w * s, h * s), (*BG_SHELL_RGB, 255))
    out.paste(img, (0, 0), mask)
    return ImageTk.PhotoImage(out.resize((w, h), Image.Resampling.LANCZOS))


def _render_rounded_card(
    w: int,
    h: int,
    r: int,
    fill_rgb: tuple,
    border_rgba: tuple,
    bg_rgb: tuple = BG_SHELL_RGB,
    inner_glow_rgba: tuple | None = None,
) -> ImageTk.PhotoImage:
    """Renderiza um card/pílula 100% arredondado via Pillow 4x anti-serrilhado."""
    s = 4
    W, H = w * s, h * s
    base = Image.new("RGBA", (W, H), (*bg_rgb, 255))
    card = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle((s // 2, s // 2, W - 1 - s // 2, H - 1 - s // 2), radius=r * s, fill=(*fill_rgb, 255))

    if inner_glow_rgba:
        g = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        ImageDraw.Draw(g).rounded_rectangle(
            (s, s, W - 1 - s, H - 1 - s),
            radius=r * s,
            outline=inner_glow_rgba,
            width=s * 3,
        )
        g = g.filter(ImageFilter.GaussianBlur(radius=s * 2))
        mask_in = Image.new("L", (W, H), 0)
        ImageDraw.Draw(mask_in).rounded_rectangle((s, s, W - 1 - s, H - 1 - s), radius=r * s, fill=255)
        card.paste(Image.alpha_composite(card, g), (0, 0), mask_in)

    cd = ImageDraw.Draw(card)
    cd.rounded_rectangle(
        (s // 2, s // 2, W - 1 - s // 2, H - 1 - s // 2),
        radius=r * s,
        outline=border_rgba,
        width=s,
    )
    base.alpha_composite(card)
    return ImageTk.PhotoImage(base.resize((w, h), Image.Resampling.LANCZOS))


def _render_button_image(
    w: int,
    h: int,
    r: int = 10,
    primary: bool = False,
    hover: bool = False,
    pad: int = 5,
) -> ImageTk.PhotoImage:
    """Renderiza botão arredondado com gradiente e brilho externo (glow) em Pillow 4x."""
    tw, th = w + pad * 2, h + pad * 2
    s = 4
    TW, TH = tw * s, th * s
    px, py = pad * s, pad * s
    bw, bh = w * s, h * s

    base = Image.new("RGBA", (TW, TH), (*BG_SHELL_RGB, 255))

    # Brilho externo (glow)
    if primary:
        glow_alpha = 115 if hover else 72
        glow = Image.new("RGBA", (TW, TH), (0, 0, 0, 0))
        ImageDraw.Draw(glow).rounded_rectangle(
            (px, py + s, px + bw - 1, py + bh - 1 + s),
            radius=r * s,
            fill=(246, 216, 137, glow_alpha),
        )
        glow = glow.filter(ImageFilter.GaussianBlur(radius=(4.5 if hover else 3.2) * s))
        base.alpha_composite(glow)
    elif hover:
        glow = Image.new("RGBA", (TW, TH), (0, 0, 0, 0))
        ImageDraw.Draw(glow).rounded_rectangle(
            (px, py, px + bw - 1, py + bh - 1),
            radius=r * s,
            fill=(228, 186, 94, 42),
        )
        glow = glow.filter(ImageFilter.GaussianBlur(radius=3.0 * s))
        base.alpha_composite(glow)

    # Corpo do botão com gradiente
    grad = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
    gd = ImageDraw.Draw(grad)
    if primary:
        top_c = (255, 240, 184) if hover else (248, 223, 149)
        bot_c = (220, 173, 71) if hover else (207, 160, 59)
        border_c = (255, 248, 215, 220) if hover else (255, 240, 185, 165)
    else:
        top_c = (31, 43, 64) if hover else (23, 32, 48)
        bot_c = (23, 33, 50) if hover else (18, 25, 38)
        border_c = (228, 186, 94, 145) if hover else (148, 163, 184, 64)

    for y in range(bh):
        t = y / max(1, bh - 1)
        cr = int(top_c[0] + (bot_c[0] - top_c[0]) * t)
        cg = int(top_c[1] + (bot_c[1] - top_c[1]) * t)
        cb = int(top_c[2] + (bot_c[2] - top_c[2]) * t)
        gd.line((0, y, bw, y), fill=(cr, cg, cb, 255))

    mask = Image.new("L", (bw, bh), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, bw - 1, bh - 1), radius=r * s, fill=255)
    btn_layer = Image.new("RGBA", (TW, TH), (0, 0, 0, 0))
    btn_layer.paste(grad, (px, py), mask)

    bd = ImageDraw.Draw(btn_layer)
    bd.rounded_rectangle(
        (px + s // 2, py + s // 2, px + bw - 1 - s // 2, py + bh - 1 - s // 2),
        radius=r * s,
        outline=border_c,
        width=s,
    )
    base.alpha_composite(btn_layer)
    return ImageTk.PhotoImage(base.resize((tw, th), Image.Resampling.LANCZOS))


def _render_close_btn_img(hover: bool = False, size: int = 26) -> ImageTk.PhotoImage:
    """Botão X arredondado vetorial 4x supersampled."""
    s = 4
    dim = size * s
    img = Image.new("RGBA", (dim, dim), (*BG_SHELL_RGB, 255))
    d = ImageDraw.Draw(img)
    if hover:
        d.rounded_rectangle((s, s, dim - s - 1, dim - s - 1), radius=8 * s, fill=(30, 41, 59, 255))
    color_rgb = (248, 250, 252) if hover else (148, 163, 184)
    pad = int(8.2 * s)
    w_line = max(2, int(1.6 * s))
    d.line((pad, pad, dim - pad, dim - pad), fill=(*color_rgb, 255), width=w_line)
    d.line((dim - pad, pad, pad, dim - pad), fill=(*color_rgb, 255), width=w_line)
    return ImageTk.PhotoImage(img.resize((size, size), Image.Resampling.LANCZOS))


def _render_glowing_dot(color_rgb: tuple, bg_rgb: tuple = BG_PANEL_RGB, size: int = 16) -> ImageTk.PhotoImage:
    """Ponto circular luminoso com halo suave (4x supersampled)."""
    s = 4
    dim = size * s
    base = Image.new("RGBA", (dim, dim), (*bg_rgb, 255))
    glow = Image.new("RGBA", (dim, dim), (0, 0, 0, 0))
    cx = dim // 2
    r_glow = int(3.8 * s)
    ImageDraw.Draw(glow).ellipse((cx - r_glow, cx - r_glow, cx + r_glow, cx + r_glow), fill=(*color_rgb, 200))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=2.2 * s))
    base.alpha_composite(glow)
    r_dot = int(3.2 * s)
    ImageDraw.Draw(base).ellipse((cx - r_dot, cx - r_dot, cx + r_dot, cx + r_dot), fill=(*color_rgb, 255))
    return ImageTk.PhotoImage(base.resize((size, size), Image.Resampling.LANCZOS))


def _render_error_emblem(size: int = 40) -> ImageTk.PhotoImage:
    """Emblema circular vermelho vivo sólido 4x supersampled para o estado de erro."""
    s = 4
    dim = size * s
    img = Image.new("RGBA", (dim, dim), (*BG_SHELL_RGB, 255))
    d = ImageDraw.Draw(img)
    pad = int(1.0 * s)
    d.ellipse((pad, pad, dim - pad, dim - pad), fill=(239, 68, 68, 255))
    cx = dim // 2
    d.rounded_rectangle(
        (cx - int(1.6 * s), int(11.2 * s), cx + int(1.6 * s), int(22.2 * s)),
        radius=int(1.6 * s),
        fill=(255, 255, 255, 255),
    )
    r_dot = int(1.9 * s)
    cy_dot = int(27.8 * s)
    d.ellipse((cx - r_dot, cy_dot - r_dot, cx + r_dot, cy_dot + r_dot), fill=(255, 255, 255, 255))
    return ImageTk.PhotoImage(img.resize((size, size), Image.Resampling.LANCZOS))


def _render_progress_pill(
    w: int,
    h: int,
    fraction: float,
    green_mode: bool = False,
    shimmer_pos: float | None = None,
) -> ImageTk.PhotoImage:
    """Renderiza barra de progresso 100% arredondada com gradiente brilhante."""
    s = 4
    W, H = w * s, h * s
    r = H // 2
    base = Image.new("RGBA", (W, H), (*BG_SHELL_RGB, 255))
    d = ImageDraw.Draw(base)
    d.rounded_rectangle((0, 0, W - 1, H - 1), radius=r, fill=(*BG_TRACK_RGB, 255), outline=(42, 54, 74, 255), width=s)

    frac = max(0.0, min(1.0, float(fraction)))
    fill_w = int(frac * (W - 2 * s))
    if fill_w >= H:
        grad = Image.new("RGBA", (fill_w, H - 2 * s), (0, 0, 0, 0))
        gd = ImageDraw.Draw(grad)
        left_c = (34, 197, 94) if green_mode else (207, 160, 59)
        right_c = (134, 239, 172) if green_mode else (255, 240, 184)
        for x in range(fill_w):
            t = x / max(1, fill_w - 1)
            cr = int(left_c[0] + (right_c[0] - left_c[0]) * t)
            cg = int(left_c[1] + (right_c[1] - left_c[1]) * t)
            cb = int(left_c[2] + (right_c[2] - left_c[2]) * t)
            gd.line((x, 0, x, H - 2 * s), fill=(cr, cg, cb, 255))

        if shimmer_pos is not None:
            band_w = int(95 * s)
            sx0 = int(shimmer_pos * (fill_w + band_w)) - band_w
            sh = Image.new("RGBA", (fill_w, H - 2 * s), (0, 0, 0, 0))
            ImageDraw.Draw(sh).rectangle((sx0, 0, sx0 + band_w, H - 2 * s), fill=(255, 255, 255, 95))
            sh = sh.filter(ImageFilter.GaussianBlur(radius=10 * s))
            grad.alpha_composite(sh)

        mask = Image.new("L", (fill_w, H - 2 * s), 0)
        ImageDraw.Draw(mask).rounded_rectangle(
            (0, 0, fill_w - 1, H - 2 * s - 1),
            radius=(H - 2 * s) // 2,
            fill=255,
        )
        base.paste(grad, (s, s), mask)
    elif fill_w > 0:
        c = (74, 222, 128, 255) if green_mode else (246, 216, 137, 255)
        d.ellipse((s, s, s + max(fill_w, H - 2 * s), H - s - 1), fill=c)

    return ImageTk.PhotoImage(base.resize((w, h), Image.Resampling.LANCZOS))


def _format_mb(num_bytes: int) -> str:
    return f"{num_bytes / (1024 * 1024):.1f}".replace(".", ",") + " MB"


def _format_version(v: str) -> str:
    s = str(v or "").strip()
    if not s:
        return ""
    return s if s.lower().startswith("v") else f"v{s}"


class UpdateWindow(tk.Toplevel):
    """Janela unificada de atualização no padrão Obsidiana & Ouro 100% arredondado."""

    def __init__(
        self,
        parent,
        current_version: str,
        latest_version: str,
        on_start_update,
        on_close=None,
        set_taskbar_fn=None,
    ):
        super().__init__(parent)
        self.withdraw()
        self.overrideredirect(True)
        self.attributes("-topmost", True)
        self.configure(bg=CHROMA_KEY)
        try:
            self.attributes("-transparentcolor", CHROMA_KEY)
        except Exception:
            pass

        self._current_version = _format_version(current_version)
        self._latest_version = _format_version(latest_version)
        self._on_start_update = on_start_update
        self._on_close = on_close
        self._set_taskbar_fn = set_taskbar_fn
        self._state = "available"
        self._shimmer_job = None
        self._shimmer_pos = 0.0
        self._drag_x = 0
        self._drag_y = 0
        self._img_refs = []
        self._stepper_canvas = None
        self._stepper_imgs = []

        # Centraliza na tela
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = max(0, (sw - WIN_W) // 2)
        y = max(0, (sh - WIN_H) // 2)
        self.geometry(f"{WIN_W}x{WIN_H}+{x}+{y}")

        # Assets pré-renderizados em Pillow 4x
        self._shell_img = _render_shell_image(WIN_W, WIN_H, HEADER_H, FOOTER_H, CORNER_RADIUS)
        self._wdm_img = _render_wdm_badge(46, 24, 8)
        self._close_img_idle = _render_close_btn_img(hover=False, size=26)
        self._close_img_hover = _render_close_btn_img(hover=True, size=26)
        self._error_emblem_img = _render_error_emblem(40)
        self._green_dot_img = _render_glowing_dot((74, 222, 128), BG_PANEL_RGB, size=16)
        self._gold_dot_img = _render_glowing_dot((246, 216, 137), BG_SHELL_RGB, size=14)

        self._bg_label = tk.Label(self, image=self._shell_img, bg=CHROMA_KEY, bd=0, highlightthickness=0)
        self._bg_label.place(x=0, y=0, width=WIN_W, height=WIN_H)

        self._build_header()
        self._body = tk.Frame(self, bg=BG_SHELL, bd=0, highlightthickness=0)
        self._body.place(x=20, y=HEADER_H + 14, width=WIN_W - 40, height=WIN_H - HEADER_H - FOOTER_H - 24)
        self._build_footer()

        self.protocol("WM_DELETE_WINDOW", self._handle_close)
        self.show_available()

        self.update_idletasks()
        if callable(self._set_taskbar_fn):
            self._set_taskbar_fn(self, show=False)
        self.deiconify()
        self.update_idletasks()
        if callable(self._set_taskbar_fn):
            self._set_taskbar_fn(self, show=False)
        self.lift()

    # ==================== HEADER & FOOTER ====================
    def _build_header(self):
        hdr = tk.Frame(self, bg=BG_SHELL, bd=0, highlightthickness=0)
        hdr.place(x=16, y=8, width=WIN_W - 32, height=HEADER_H - 12)
        hdr.bind("<ButtonPress-1>", self._start_drag)
        hdr.bind("<B1-Motion>", self._do_drag)

        # Placa WDM dourada arredondada
        badge_wrap = tk.Canvas(hdr, width=46, height=24, bg=BG_SHELL, bd=0, highlightthickness=0)
        badge_wrap.create_image(0, 0, anchor="nw", image=self._wdm_img)
        badge_wrap.create_text(23, 12, text="WDM", fill=GOLD_TXT_DARK, font=FONT_BADGE)
        badge_wrap.pack(side="left", padx=(4, 9))
        badge_wrap.bind("<ButtonPress-1>", self._start_drag)
        badge_wrap.bind("<B1-Motion>", self._do_drag)

        title = tk.Label(hdr, text="Atualização", bg=BG_SHELL, fg=TXT_PRI, font=FONT_TITLE)
        title.pack(side="left")
        title.bind("<ButtonPress-1>", self._start_drag)
        title.bind("<B1-Motion>", self._do_drag)

        # Botão X arredondado (visível apenas em available / error)
        self._close_btn = tk.Label(
            hdr,
            image=self._close_img_idle,
            bg=BG_SHELL,
            cursor="hand2",
            bd=0,
            highlightthickness=0,
        )
        self._close_btn.pack(side="right", padx=(6, 2))
        self._close_btn.bind("<Enter>", lambda _e: self._close_btn.configure(image=self._close_img_hover) if self._state in ("available", "error") else None)
        self._close_btn.bind("<Leave>", lambda _e: self._close_btn.configure(image=self._close_img_idle) if self._state in ("available", "error") else None)
        self._close_btn.bind("<Button-1>", lambda _e: self._handle_close())

        # Pílula de versão 100% arredondada (vAtual → vNova)
        ver_text_len = len(self._current_version) + len(self._latest_version) + 3
        pill_w = max(124, ver_text_len * 7 + 22)
        pill_h = 24
        self._ver_pill_img = _render_rounded_card(
            pill_w,
            pill_h,
            r=pill_h // 2,
            fill_rgb=(18, 26, 39),
            border_rgba=(228, 186, 94, 78),
            bg_rgb=BG_SHELL_RGB,
        )
        ver_canvas = tk.Canvas(hdr, width=pill_w, height=pill_h, bg=BG_SHELL, bd=0, highlightthickness=0)
        ver_canvas.create_image(0, 0, anchor="nw", image=self._ver_pill_img)
        cx = pill_w // 2
        cy = pill_h // 2
        ver_canvas.create_text(cx - 8, cy, text=self._current_version, fill=TXT_SEC, font=FONT_SM_SB, anchor="e")
        ver_canvas.create_text(cx, cy, text="→", fill=GOLD, font=FONT_SM_SB, anchor="center")
        ver_canvas.create_text(cx + 8, cy, text=self._latest_version, fill=GOLD_BRIGHT, font=FONT_SM_SB, anchor="w")
        ver_canvas.pack(side="right", padx=(0, 4))
        ver_canvas.bind("<ButtonPress-1>", self._start_drag)
        ver_canvas.bind("<B1-Motion>", self._do_drag)

    def _build_footer(self):
        ftr = tk.Frame(self, bg=BG_FOOTER, bd=0, highlightthickness=0)
        ftr.place(x=18, y=WIN_H - FOOTER_H + 6, width=WIN_W - 36, height=FOOTER_H - 12)
        tk.Label(
            ftr,
            text="WAKFU é um MMORPG da Ankama. Ferramenta comunitária não oficial.",
            bg=BG_FOOTER,
            fg=TXT_MUTED,
            font=("Segoe UI", 8),
            anchor="w",
        ).pack(side="left")
        self._footer_tag = tk.Label(
            ftr,
            text="",
            bg=BG_FOOTER,
            fg=TXT_MUTED,
            font=("Segoe UI", 8, "bold"),
            anchor="e",
        )
        self._footer_tag.pack(side="right")

    def _start_drag(self, event):
        self._drag_x = event.x_root - self.winfo_x()
        self._drag_y = event.y_root - self.winfo_y()

    def _do_drag(self, event):
        self.geometry(f"+{event.x_root - self._drag_x}+{event.y_root - self._drag_y}")

    def _handle_close(self):
        if self._state not in ("available", "error"):
            return
        self._stop_shimmer()
        try:
            self.destroy()
        except Exception:
            pass
        if callable(self._on_close):
            try:
                self._on_close()
            except Exception:
                pass

    def _clear_body(self):
        self._stop_shimmer()
        self._img_refs.clear()
        self._stepper_canvas = None
        self._stepper_imgs.clear()
        for child in self._body.winfo_children():
            child.destroy()

    def _stop_shimmer(self):
        if self._shimmer_job is not None:
            try:
                self.after_cancel(self._shimmer_job)
            except Exception:
                pass
            self._shimmer_job = None

    def _set_close_visible(self, visible: bool):
        if visible:
            self._close_btn.configure(image=self._close_img_idle, cursor="hand2")
        else:
            self._close_btn.configure(image="", cursor="arrow")

    # ==================== COMPONENTES ARREDONDADOS ====================
    def _build_stepper(self, parent, active_idx: int, step_progress: float = 0.0):
        """Stepper com pílulas arredondadas e barras conectoras (amarelo → verde ao conectar)."""
        w = WIN_W - 40
        h = 30
        c = tk.Canvas(parent, width=w, height=h, bg=BG_SHELL, bd=0, highlightthickness=0)
        c.pack(fill="x", pady=(0, 14))
        self._stepper_canvas = c
        self._draw_stepper(active_idx, step_progress)

    def _draw_stepper(self, active_idx: int, step_progress: float = 0.0):
        c = self._stepper_canvas
        if c is None:
            return
        w = WIN_W - 40
        h = 30
        c.delete("all")
        self._stepper_imgs.clear()

        steps = ("Baixar", "Extrair", "Aplicar")
        pill_w = 80
        pill_h = 24
        y_top = (h - pill_h) // 2
        cy = h // 2

        # Posições X das 3 pílulas distribuídas de ponta a ponta
        xs = [0, (w - pill_w) // 2, w - pill_w]
        gap = 8
        conn_h = 5

        # 1) Barras conectoras entre Baixar ━━━ Extrair ━━━ Aplicar
        for idx in range(2):
            cx0 = xs[idx] + pill_w + gap
            cx1 = xs[idx + 1] - gap
            cw = max(12, cx1 - cx0)
            if idx < active_idx:
                # Etapa concluída conectada à próxima -> verde esmeralda brilhante
                conn_img = _render_progress_pill(cw, conn_h, 1.0, green_mode=True)
            elif idx == active_idx:
                # Etapa atual em andamento -> amarelo/dourado preenchendo progressivamente
                conn_img = _render_progress_pill(cw, conn_h, max(0.0, min(1.0, step_progress)), green_mode=False)
            else:
                conn_img = _render_progress_pill(cw, conn_h, 0.0, green_mode=False)
            self._stepper_imgs.append(conn_img)
            c.create_image(cx0, cy - conn_h // 2, anchor="nw", image=conn_img)

        # 2) Pílulas arredondadas das etapas
        for idx, label in enumerate(steps):
            done = idx < active_idx
            active = idx == active_idx
            if done:
                fill_rgb = (16, 42, 31)
                border_rgba = (74, 222, 128, 120)
                txt_col = GREEN
                prefix = "✓ "
                font = FONT_SM_SB
            elif active:
                fill_rgb = (40, 34, 19)
                border_rgba = (228, 186, 94, 155)
                txt_col = GOLD_BRIGHT
                prefix = "● "
                font = FONT_SM_SB
            else:
                fill_rgb = (18, 25, 38)
                border_rgba = (148, 163, 184, 52)
                txt_col = TXT_MUTED
                prefix = ""
                font = FONT_SM

            pill_img = _render_rounded_card(
                pill_w,
                pill_h,
                r=pill_h // 2,
                fill_rgb=fill_rgb,
                border_rgba=border_rgba,
                bg_rgb=BG_SHELL_RGB,
            )
            self._stepper_imgs.append(pill_img)
            x0 = xs[idx]
            c.create_image(x0, y_top, anchor="nw", image=pill_img)
            c.create_text(x0 + pill_w // 2, cy, text=f"{prefix}{label}", fill=txt_col, font=font)

    def _make_button(self, parent, text: str, command, primary: bool = False, width: int | None = None):
        """Botão 100% arredondado com gradiente e destaque brilhante no hover."""
        btn_w = width or max(116, len(text) * 8 + 34)
        btn_h = 34
        pad = 5
        tw, th = btn_w + pad * 2, btn_h + pad * 2

        img_idle = _render_button_image(btn_w, btn_h, r=10, primary=primary, hover=False, pad=pad)
        img_hover = _render_button_image(btn_w, btn_h, r=10, primary=primary, hover=True, pad=pad)
        self._img_refs.extend([img_idle, img_hover])

        fg_idle = GOLD_TXT_DARK if primary else "#CBD5E1"
        fg_hover = GOLD_TXT_DARK if primary else TXT_PRI
        font = FONT_BODY_SB if primary else ("Segoe UI", 9, "bold")

        c = tk.Canvas(parent, width=tw, height=th, bg=BG_SHELL, bd=0, highlightthickness=0, cursor="hand2")
        bg_id = c.create_image(0, 0, anchor="nw", image=img_idle)
        txt_id = c.create_text(tw // 2, th // 2, text=text, fill=fg_idle, font=font)

        def _on_enter(_e):
            c.itemconfigure(bg_id, image=img_hover)
            c.itemconfigure(txt_id, fill=fg_hover)

        def _on_leave(_e):
            c.itemconfigure(bg_id, image=img_idle)
            c.itemconfigure(txt_id, fill=fg_idle)

        c.bind("<Enter>", _on_enter)
        c.bind("<Leave>", _on_leave)
        c.bind("<Button-1>", lambda _e: command())
        return c

    def _draw_progress_bar(self, canvas: tk.Canvas, fraction: float, green_mode: bool = False, shimmer_pos: float | None = None):
        w = max(1, int(canvas.cget("width")))
        h = max(1, int(canvas.cget("height")))
        img = _render_progress_pill(w, h, fraction, green_mode=green_mode, shimmer_pos=shimmer_pos)
        canvas._bar_img = img
        canvas.delete("all")
        canvas.create_image(0, 0, anchor="nw", image=img)

    # ==================== ESTADOS ====================
    def show_available(self):
        self._state = "available"
        self._set_close_visible(True)
        self._footer_tag.configure(text="")
        self._clear_body()

        top = tk.Frame(self._body, bg=BG_SHELL)
        top.pack(fill="both", expand=True)

        tk.Label(
            top,
            text="Nova versão pronta para instalar",
            bg=BG_SHELL,
            fg=TXT_PRI,
            font=FONT_H2,
            anchor="w",
        ).pack(fill="x", pady=(2, 5))

        tk.Label(
            top,
            text="Suas configurações, recordes e histórico de combates serão preservados.",
            bg=BG_SHELL,
            fg=TXT_SEC,
            font=FONT_BODY,
            anchor="w",
            justify="left",
            wraplength=WIN_W - 44,
        ).pack(fill="x", pady=(0, 14))

        # Card arredondado de instalação automática com halo verde
        card_w = WIN_W - 40
        card_h = 38
        info_img = _render_rounded_card(
            card_w,
            card_h,
            r=12,
            fill_rgb=BG_PANEL_RGB,
            border_rgba=(74, 222, 128, 68),
            bg_rgb=BG_SHELL_RGB,
            inner_glow_rgba=(74, 222, 128, 32),
        )
        self._img_refs.append(info_img)
        info_c = tk.Canvas(top, width=card_w, height=card_h, bg=BG_SHELL, bd=0, highlightthickness=0)
        info_c.create_image(0, 0, anchor="nw", image=info_img)
        info_c.create_image(12, (card_h - 16) // 2, anchor="nw", image=self._green_dot_img)
        info_c.create_text(
            34,
            card_h // 2,
            text="Instalação automática · O aplicativo reabre sozinho ao concluir",
            fill="#CBD5E1",
            font=FONT_SM,
            anchor="w",
        )
        info_c.pack(fill="x", pady=(0, 10))

        actions = tk.Frame(self._body, bg=BG_SHELL)
        actions.pack(fill="x", side="bottom")
        self._make_button(actions, "Atualizar agora", self._trigger_update, primary=True, width=136).pack(side="right", padx=(4, 0))
        self._make_button(actions, "Agora não", self._handle_close, primary=False, width=106).pack(side="right")

    def _trigger_update(self):
        self.show_downloading(0.0, 0, 0, 0.0)
        if callable(self._on_start_update):
            self._on_start_update(self)

    def show_downloading(self, pct: float = 0.0, downloaded: int = 0, total: int = 0, speed_bps: float = 0.0):
        clamped = max(0.0, min(100.0, float(pct)))
        frac = clamped / 100.0

        if self._state != "downloading":
            self._state = "downloading"
            self._set_close_visible(False)
            self._footer_tag.configure(text="Etapa 1 de 3")
            self._clear_body()

            self._build_stepper(self._body, 0, frac)

            row = tk.Frame(self._body, bg=BG_SHELL)
            row.pack(fill="x", pady=(0, 6))
            tk.Label(row, text="Baixando atualização…", bg=BG_SHELL, fg=TXT_PRI, font=("Segoe UI", 10, "bold")).pack(side="left")
            self._dl_pct_lbl = tk.Label(row, text="0%", bg=BG_SHELL, fg=GOLD_BRIGHT, font=("Segoe UI", 10, "bold"))
            self._dl_pct_lbl.pack(side="right")

            self._dl_bar = tk.Canvas(self._body, width=WIN_W - 40, height=10, bg=BG_SHELL, bd=0, highlightthickness=0)
            self._dl_bar.pack(fill="x", pady=(0, 8))

            meta = tk.Frame(self._body, bg=BG_SHELL)
            meta.pack(fill="x")
            self._dl_size_lbl = tk.Label(meta, text="Conectando…", bg=BG_SHELL, fg=TXT_SEC, font=FONT_SM)
            self._dl_size_lbl.pack(side="left")
            self._dl_speed_lbl = tk.Label(meta, text="", bg=BG_SHELL, fg=TXT_SEC, font=FONT_SM)
            self._dl_speed_lbl.pack(side="right")

            tk.Label(
                self._body,
                text="Não feche o aplicativo durante o download.",
                bg=BG_SHELL,
                fg=TXT_MUTED,
                font=FONT_SM,
                anchor="w",
            ).pack(side="bottom", fill="x")
        else:
            self._draw_stepper(0, frac)

        self._dl_pct_lbl.configure(text=f"{int(round(clamped))}%")
        self._draw_progress_bar(self._dl_bar, frac, green_mode=False)
        if total > 0:
            self._dl_size_lbl.configure(text=f"{_format_mb(downloaded)} / {_format_mb(total)}")
        elif downloaded > 0:
            self._dl_size_lbl.configure(text=f"{_format_mb(downloaded)}")
        if speed_bps > 0:
            mb_s = speed_bps / (1024 * 1024)
            self._dl_speed_lbl.configure(text=f"{mb_s:.1f} MB/s".replace(".", ","))

    def show_extracting(self, current: int = 0, total: int = 0):
        frac = (current / float(total)) if total > 0 else 0.35

        if self._state != "extracting":
            self._state = "extracting"
            self._set_close_visible(False)
            self._footer_tag.configure(text="Etapa 2 de 3")
            self._clear_body()

            self._build_stepper(self._body, 1, frac)

            row = tk.Frame(self._body, bg=BG_SHELL)
            row.pack(fill="x", pady=(0, 6))
            tk.Label(row, text="Extraindo arquivos…", bg=BG_SHELL, fg=TXT_PRI, font=("Segoe UI", 10, "bold")).pack(side="left")
            self._ext_cnt_lbl = tk.Label(row, text="", bg=BG_SHELL, fg=GOLD_BRIGHT, font=FONT_BODY_SB)
            self._ext_cnt_lbl.pack(side="right")

            self._ext_bar = tk.Canvas(self._body, width=WIN_W - 40, height=10, bg=BG_SHELL, bd=0, highlightthickness=0)
            self._ext_bar.pack(fill="x", pady=(0, 8))

            tk.Label(
                self._body,
                text="Preparando os arquivos da nova versão…",
                bg=BG_SHELL,
                fg=TXT_SEC,
                font=FONT_SM,
                anchor="w",
            ).pack(fill="x")

            tk.Label(
                self._body,
                text="Aguarde alguns instantes.",
                bg=BG_SHELL,
                fg=TXT_MUTED,
                font=FONT_SM,
                anchor="w",
            ).pack(side="bottom", fill="x")
        else:
            self._draw_stepper(1, frac)

        if total > 0:
            self._ext_cnt_lbl.configure(text=f"{current} / {total}")
            self._draw_progress_bar(self._ext_bar, frac, green_mode=False)
        else:
            self._ext_cnt_lbl.configure(text="")
            self._draw_progress_bar(self._ext_bar, 0.35, green_mode=False)

    def show_applying(self):
        if self._state == "applying":
            return
        self._state = "applying"
        self._set_close_visible(False)
        self._footer_tag.configure(text="Etapa 3 de 3")
        self._clear_body()

        self._build_stepper(self._body, 2, 1.0)

        row = tk.Frame(self._body, bg=BG_SHELL)
        row.pack(fill="x", pady=(0, 8))
        tk.Label(row, image=self._gold_dot_img, bg=BG_SHELL, bd=0, highlightthickness=0).pack(side="left", padx=(0, 5))
        tk.Label(row, text="Aplicando atualização e reiniciando…", bg=BG_SHELL, fg=TXT_PRI, font=("Segoe UI", 10, "bold")).pack(side="left")

        self._apply_bar = tk.Canvas(self._body, width=WIN_W - 40, height=10, bg=BG_SHELL, bd=0, highlightthickness=0)
        self._apply_bar.pack(fill="x", pady=(0, 10))

        tk.Label(
            self._body,
            text="O Wakfu Damage Meter será reaberto automaticamente em poucos segundos.",
            bg=BG_SHELL,
            fg=TXT_SEC,
            font=FONT_SM,
            anchor="w",
            justify="left",
            wraplength=WIN_W - 44,
        ).pack(fill="x")

        tk.Label(
            self._body,
            text="Quase pronto — reabrindo o aplicativo.",
            bg=BG_SHELL,
            fg=GREEN,
            font=FONT_SM,
            anchor="w",
        ).pack(side="bottom", fill="x")

        self._shimmer_pos = 0.0
        self._animate_shimmer()

    def _animate_shimmer(self):
        if self._state != "applying":
            return
        try:
            if not self.winfo_exists():
                return
            self._draw_progress_bar(self._apply_bar, 1.0, green_mode=True, shimmer_pos=self._shimmer_pos)
            self._shimmer_pos = (self._shimmer_pos + 0.045) % 1.0
            self._shimmer_job = self.after(45, self._animate_shimmer)
        except Exception:
            pass

    def show_error(self, friendly_message: str = ""):
        self._state = "error"
        self._set_close_visible(True)
        self._footer_tag.configure(text="Interrompida")
        self._clear_body()

        content = tk.Frame(self._body, bg=BG_SHELL)
        content.pack(fill="both", expand=True, pady=(2, 0))

        icon_lbl = tk.Label(content, image=self._error_emblem_img, bg=BG_SHELL, bd=0, highlightthickness=0)
        icon_lbl.pack(side="left", anchor="n", padx=(0, 12), pady=(2, 0))

        txt_col = tk.Frame(content, bg=BG_SHELL)
        txt_col.pack(side="left", fill="both", expand=True)

        tk.Label(
            txt_col,
            text="Atualização interrompida",
            bg=BG_SHELL,
            fg=TXT_PRI,
            font=FONT_H2,
            anchor="w",
        ).pack(fill="x", pady=(0, 6))

        msg = friendly_message or "Não foi possível concluir o download agora. Verifique sua conexão e tente novamente."
        err_w = WIN_W - 96
        err_h = 56
        err_img = _render_rounded_card(
            err_w,
            err_h,
            r=12,
            fill_rgb=DANGER_BG_RGB,
            border_rgba=(244, 63, 94, 95),
            bg_rgb=BG_SHELL_RGB,
            inner_glow_rgba=(244, 63, 94, 38),
        )
        self._img_refs.append(err_img)
        err_c = tk.Canvas(txt_col, width=err_w, height=err_h, bg=BG_SHELL, bd=0, highlightthickness=0)
        err_c.create_image(0, 0, anchor="nw", image=err_img)
        err_c.create_text(12, err_h // 2, text=msg, fill=DANGER_TXT, font=FONT_SM, anchor="w", width=err_w - 24)
        err_c.pack(fill="x", pady=(0, 6))

        tk.Label(
            txt_col,
            text="Sua versão atual continua funcionando normalmente.",
            bg=BG_SHELL,
            fg=TXT_MUTED,
            font=FONT_SM,
            anchor="w",
        ).pack(fill="x")

        actions = tk.Frame(self._body, bg=BG_SHELL)
        actions.pack(fill="x", side="bottom")
        self._make_button(actions, "Tentar novamente", self._trigger_update, primary=True, width=148).pack(side="right", padx=(4, 0))
        self._make_button(actions, "Fechar", self._handle_close, primary=False, width=96).pack(side="right")

    # ==================== WRAPPERS THREAD-SAFE ====================
    def set_downloading(self, pct: float, downloaded: int, total: int, speed_bps: float):
        try:
            self.after(0, lambda: self.show_downloading(pct, downloaded, total, speed_bps) if self.winfo_exists() else None)
        except Exception:
            pass

    def set_extracting(self, current: int, total: int):
        try:
            self.after(0, lambda: self.show_extracting(current, total) if self.winfo_exists() else None)
        except Exception:
            pass

    def set_applying(self):
        try:
            self.after(0, lambda: self.show_applying() if self.winfo_exists() else None)
        except Exception:
            pass

    def set_error(self, friendly_message: str = ""):
        try:
            self.after(0, lambda: self.show_error(friendly_message) if self.winfo_exists() else None)
        except Exception:
            pass
