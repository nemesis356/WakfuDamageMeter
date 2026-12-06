"""Janela de Atualização (Obsidiana & Ouro) para o Wakfu Damage Meter.

Substitui o antigo diálogo nativo, a janela simples de download e a janela
de terminal (CMD) durante a atualização por uma interface unificada,
minimalista e fiel à estética do Dashboard.

100% nativo em Tkinter + Pillow (zero novas dependências).
"""

import tkinter as tk
from PIL import Image, ImageDraw, ImageTk


# ==================== DESIGN TOKENS (OBSIDIANA & OURO) ====================
CHROMA_KEY = "#010101"
CHROMA_RGB = (1, 1, 1)

BG_SHELL = "#0B1018"
BG_SHELL_RGB = (11, 16, 24)
BG_PANEL = "#0E1520"
BG_FOOTER = "#080C12"
BG_FOOTER_RGB = (8, 12, 18)
BG_TRACK = "#141D2C"
BG_BTN_GHOST = "#141B27"
BG_BTN_GHOST_HOVER = "#1C2536"

DIVIDER = "#1D2636"
DIVIDER_RGB = (29, 38, 54)
BORDER_OUTER_RGB = (46, 56, 74)

TXT_PRI = "#F1F5F9"
TXT_SEC = "#94A3B8"
TXT_MUTED = "#64748B"

GOLD = "#E4BA5E"
GOLD_BRIGHT = "#F6D889"
GOLD_DARK = "#CFA03B"
GOLD_TXT_DARK = "#090D14"

GREEN = "#4ADE80"
DANGER = "#F43F5E"
DANGER_SOFT = "#FB7185"
DANGER_TXT = "#FDA4AF"
DANGER_BG = "#23121B"
DANGER_BORDER = "#5A2130"

FONT_TITLE = ("Segoe UI", 10, "bold")
FONT_H2 = ("Segoe UI", 12, "bold")
FONT_BODY = ("Segoe UI", 9)
FONT_BODY_SB = ("Segoe UI", 9, "bold")
FONT_SM = ("Segoe UI", 8)
FONT_SM_SB = ("Segoe UI", 8, "bold")
FONT_BADGE = ("Segoe UI", 8, "bold")

WIN_W = 468
WIN_H = 304
HEADER_H = 52
FOOTER_H = 34
CORNER_RADIUS = 14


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
    """Renderiza o fundo Obsidiana & Ouro com os 4 cantos arredondados via Pillow 4x."""
    body = Image.new("RGBA", (w, h), (*BG_SHELL_RGB, 255))
    d = ImageDraw.Draw(body)

    # Divisória do cabeçalho
    d.line((0, header_h, w, header_h), fill=(*DIVIDER_RGB, 255), width=1)

    # Rodapé institucional
    d.rectangle((0, h - footer_h, w, h), fill=(*BG_FOOTER_RGB, 255))
    d.line((0, h - footer_h, w, h - footer_h), fill=(*DIVIDER_RGB, 255), width=1)

    # Borda externa suave + recorte arredondado 4x
    mask = _rounded_mask_4x(w, h, r)
    s = 4
    border_img = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    ImageDraw.Draw(border_img).rounded_rectangle(
        (s // 2, s // 2, w * s - 1 - s // 2, h * s - 1 - s // 2),
        radius=r * s,
        outline=(*BORDER_OUTER_RGB, 255),
        width=s,
    )
    border_img = border_img.resize((w, h), Image.Resampling.LANCZOS)
    body.alpha_composite(border_img)

    out = Image.new("RGB", (w, h), CHROMA_RGB)
    out.paste(body.convert("RGB"), (0, 0), mask)
    return ImageTk.PhotoImage(out)


def _render_wdm_badge(w: int = 44, h: int = 22, r: int = 6) -> ImageTk.PhotoImage:
    """Placa dourada sólida WDM (mesmo estilo do Dashboard)."""
    s = 4
    img = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    # Gradiente horizontal suave #F6D889 -> #CFA03B
    for x in range(w * s):
        t = x / max(1, w * s - 1)
        cr = int(246 + (207 - 246) * t)
        cg = int(216 + (160 - 216) * t)
        cb = int(137 + (59 - 137) * t)
        d.line((x, 0, x, h * s), fill=(cr, cg, cb, 255))
    mask = Image.new("L", (w * s, h * s), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w * s - 1, h * s - 1), radius=r * s, fill=255)
    out = Image.new("RGBA", (w * s, h * s), (*BG_SHELL_RGB, 255))
    out.paste(img, (0, 0), mask)
    return ImageTk.PhotoImage(out.resize((w, h), Image.Resampling.LANCZOS))


def _render_close_icon(color_rgb: tuple, size: int = 12) -> ImageTk.PhotoImage:
    """Ícone X vetorial 4x supersampled (sem glifo Unicode)."""
    s = 4
    img = Image.new("RGBA", (size * s, size * s), (*BG_SHELL_RGB, 255))
    d = ImageDraw.Draw(img)
    pad = int(2.6 * s)
    w_line = max(2, int(1.6 * s))
    d.line((pad, pad, size * s - pad, size * s - pad), fill=(*color_rgb, 255), width=w_line)
    d.line((size * s - pad, pad, pad, size * s - pad), fill=(*color_rgb, 255), width=w_line)
    return ImageTk.PhotoImage(img.resize((size, size), Image.Resampling.LANCZOS))


def _render_error_emblem(size: int = 40) -> ImageTk.PhotoImage:
    """Emblema circular vermelho vivo sólido 4x supersampled para o estado de erro."""
    s = 4
    dim = size * s
    img = Image.new("RGBA", (dim, dim), (*BG_SHELL_RGB, 255))
    d = ImageDraw.Draw(img)
    pad = int(1.0 * s)
    # Círculo sólido vermelho vivo (#EF4444)
    d.ellipse((pad, pad, dim - pad, dim - pad), fill=(239, 68, 68, 255))
    # Haste branca do ponto de exclamação
    cx = dim // 2
    d.rounded_rectangle(
        (cx - int(1.6 * s), int(11.2 * s), cx + int(1.6 * s), int(22.2 * s)),
        radius=int(1.6 * s),
        fill=(255, 255, 255, 255),
    )
    # Ponto branco inferior
    r_dot = int(1.9 * s)
    cy_dot = int(27.8 * s)
    d.ellipse((cx - r_dot, cy_dot - r_dot, cx + r_dot, cy_dot + r_dot), fill=(255, 255, 255, 255))
    return ImageTk.PhotoImage(img.resize((size, size), Image.Resampling.LANCZOS))


def _format_mb(num_bytes: int) -> str:
    return f"{num_bytes / (1024 * 1024):.1f}".replace(".", ",") + " MB"


def _format_version(v: str) -> str:
    s = str(v or "").strip()
    if not s:
        return ""
    return s if s.lower().startswith("v") else f"v{s}"


class UpdateWindow(tk.Toplevel):
    """Janela unificada de atualização no padrão Obsidiana & Ouro."""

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

        # Centraliza na tela
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = max(0, (sw - WIN_W) // 2)
        y = max(0, (sh - WIN_H) // 2)
        self.geometry(f"{WIN_W}x{WIN_H}+{x}+{y}")

        # Canvas raiz com o shell arredondado
        self._shell_img = _render_shell_image(WIN_W, WIN_H, HEADER_H, FOOTER_H, CORNER_RADIUS)
        self._wdm_img = _render_wdm_badge(44, 22, 6)
        self._close_img_idle = _render_close_icon((100, 116, 139), 12)
        self._close_img_hover = _render_close_icon((241, 245, 249), 12)
        self._error_emblem_img = _render_error_emblem(40)

        self._bg_label = tk.Label(self, image=self._shell_img, bg=CHROMA_KEY, bd=0, highlightthickness=0)
        self._bg_label.place(x=0, y=0, width=WIN_W, height=WIN_H)

        self._build_header()
        self._body = tk.Frame(self, bg=BG_SHELL, bd=0, highlightthickness=0)
        self._body.place(x=20, y=HEADER_H + 14, width=WIN_W - 40, height=WIN_H - HEADER_H - FOOTER_H - 26)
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

        # Placa WDM dourada
        badge_wrap = tk.Canvas(hdr, width=44, height=22, bg=BG_SHELL, bd=0, highlightthickness=0)
        badge_wrap.create_image(0, 0, anchor="nw", image=self._wdm_img)
        badge_wrap.create_text(22, 11, text="WDM", fill=GOLD_TXT_DARK, font=FONT_BADGE)
        badge_wrap.pack(side="left", padx=(4, 9))
        badge_wrap.bind("<ButtonPress-1>", self._start_drag)
        badge_wrap.bind("<B1-Motion>", self._do_drag)

        title = tk.Label(hdr, text="Atualização", bg=BG_SHELL, fg=TXT_PRI, font=FONT_TITLE)
        title.pack(side="left")
        title.bind("<ButtonPress-1>", self._start_drag)
        title.bind("<B1-Motion>", self._do_drag)

        # Botão X (visível apenas em available / error)
        self._close_btn = tk.Label(
            hdr,
            image=self._close_img_idle,
            bg=BG_SHELL,
            cursor="hand2",
            padx=6,
            pady=6,
        )
        self._close_btn.pack(side="right", padx=(6, 2))
        self._close_btn.bind("<Enter>", lambda _e: self._close_btn.configure(image=self._close_img_hover))
        self._close_btn.bind("<Leave>", lambda _e: self._close_btn.configure(image=self._close_img_idle))
        self._close_btn.bind("<Button-1>", lambda _e: self._handle_close())

        # Pílula de versão (vAtual -> vNova)
        ver_pill = tk.Frame(hdr, bg=BG_PANEL, highlightbackground=DIVIDER, highlightthickness=1)
        ver_pill.pack(side="right", padx=(0, 4))
        tk.Label(ver_pill, text=self._current_version, bg=BG_PANEL, fg=TXT_SEC, font=FONT_SM_SB).pack(side="left", padx=(8, 3), pady=2)
        tk.Label(ver_pill, text="→", bg=BG_PANEL, fg=GOLD, font=FONT_SM_SB).pack(side="left", pady=2)
        tk.Label(ver_pill, text=self._latest_version, bg=BG_PANEL, fg=GOLD_BRIGHT, font=FONT_SM_SB).pack(side="left", padx=(3, 8), pady=2)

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

    # ==================== COMPONENTES AUXILIARES ====================
    def _render_stepper(self, parent, active_idx: int, is_error: bool = False):
        row = tk.Frame(parent, bg=BG_SHELL)
        row.pack(fill="x", pady=(0, 14))
        steps = ("Baixar", "Extrair", "Aplicar")
        for idx, label in enumerate(steps):
            done = idx < active_idx
            active = idx == active_idx
            err = is_error and active

            if err:
                dot_bg, dot_fg, txt_fg = DANGER, "#FFFFFF", DANGER_SOFT
            elif done:
                dot_bg, dot_fg, txt_fg = "#2A2416", GOLD_BRIGHT, GOLD
            elif active:
                dot_bg, dot_fg, txt_fg = GOLD, GOLD_TXT_DARK, TXT_PRI
            else:
                dot_bg, dot_fg, txt_fg = BG_TRACK, TXT_MUTED, TXT_MUTED

            c = tk.Canvas(row, width=20, height=20, bg=BG_SHELL, bd=0, highlightthickness=0)
            c.create_oval(1, 1, 19, 19, fill=dot_bg, outline=GOLD if (done or active) and not err else (DANGER if err else DIVIDER))
            if done:
                c.create_line(6, 10, 9, 13, fill=dot_fg, width=2)
                c.create_line(9, 13, 14, 7, fill=dot_fg, width=2)
            else:
                c.create_text(10, 10, text=str(idx + 1), fill=dot_fg, font=("Segoe UI", 8, "bold"))
            c.pack(side="left")

            tk.Label(
                row,
                text=label,
                bg=BG_SHELL,
                fg=txt_fg,
                font=FONT_SM_SB if (active or err) else FONT_SM,
            ).pack(side="left", padx=(5, 8))

            if idx < len(steps) - 1:
                line_col = GOLD if done else DIVIDER
                tk.Frame(row, bg=line_col, height=2).pack(side="left", fill="x", expand=True, padx=(0, 8))

    def _make_button(self, parent, text: str, command, primary: bool = False):
        bg = GOLD if primary else BG_BTN_GHOST
        bg_hover = GOLD_BRIGHT if primary else BG_BTN_GHOST_HOVER
        fg = GOLD_TXT_DARK if primary else TXT_SEC
        fg_hover = GOLD_TXT_DARK if primary else TXT_PRI

        btn = tk.Label(
            parent,
            text=text,
            bg=bg,
            fg=fg,
            font=FONT_BODY_SB if primary else FONT_BODY,
            padx=16,
            pady=7,
            cursor="hand2",
            highlightbackground=GOLD_BRIGHT if primary else DIVIDER,
            highlightthickness=1,
        )
        btn.bind("<Enter>", lambda _e: btn.configure(bg=bg_hover, fg=fg_hover))
        btn.bind("<Leave>", lambda _e: btn.configure(bg=bg, fg=fg))
        btn.bind("<Button-1>", lambda _e: command())
        return btn

    def _draw_progress_bar(self, canvas: tk.Canvas, fraction: float):
        w = max(1, int(canvas.cget("width")))
        h = max(1, int(canvas.cget("height")))
        canvas.delete("all")
        canvas.create_rectangle(0, 0, w, h, fill=BG_TRACK, outline=DIVIDER)
        fill_w = int(max(0.0, min(1.0, fraction)) * (w - 2))
        if fill_w > 0:
            canvas.create_rectangle(1, 1, 1 + fill_w, h - 1, fill=GOLD, outline="")
            if fill_w > 6:
                canvas.create_rectangle(max(1, fill_w - 18), 1, 1 + fill_w, h - 1, fill=GOLD_BRIGHT, outline="")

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
        ).pack(fill="x", pady=(2, 6))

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

        info = tk.Frame(top, bg=BG_PANEL, highlightbackground=DIVIDER, highlightthickness=1)
        info.pack(fill="x", pady=(0, 12))
        dot = tk.Canvas(info, width=10, height=10, bg=BG_PANEL, bd=0, highlightthickness=0)
        dot.create_oval(1, 1, 9, 9, fill=GREEN, outline="")
        dot.pack(side="left", padx=(12, 8), pady=9)
        tk.Label(
            info,
            text="Instalação automática · O aplicativo reabre sozinho ao concluir",
            bg=BG_PANEL,
            fg=TXT_SEC,
            font=FONT_SM,
            anchor="w",
        ).pack(side="left", pady=8)

        actions = tk.Frame(self._body, bg=BG_SHELL)
        actions.pack(fill="x", side="bottom")
        self._make_button(actions, "Atualizar agora", self._trigger_update, primary=True).pack(side="right", padx=(8, 0))
        self._make_button(actions, "Agora não", self._handle_close, primary=False).pack(side="right")

    def _trigger_update(self):
        self.show_downloading(0.0, 0, 0, 0.0)
        if callable(self._on_start_update):
            self._on_start_update(self)

    def show_downloading(self, pct: float = 0.0, downloaded: int = 0, total: int = 0, speed_bps: float = 0.0):
        if self._state != "downloading":
            self._state = "downloading"
            self._set_close_visible(False)
            self._footer_tag.configure(text="Etapa 1 de 3")
            self._clear_body()

            self._render_stepper(self._body, 0)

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

        clamped = max(0.0, min(100.0, float(pct)))
        self._dl_pct_lbl.configure(text=f"{int(round(clamped))}%")
        self._draw_progress_bar(self._dl_bar, clamped / 100.0)
        if total > 0:
            self._dl_size_lbl.configure(text=f"{_format_mb(downloaded)} / {_format_mb(total)}")
        elif downloaded > 0:
            self._dl_size_lbl.configure(text=f"{_format_mb(downloaded)}")
        if speed_bps > 0:
            mb_s = speed_bps / (1024 * 1024)
            self._dl_speed_lbl.configure(text=f"{mb_s:.1f} MB/s".replace(".", ","))

    def show_extracting(self, current: int = 0, total: int = 0):
        if self._state != "extracting":
            self._state = "extracting"
            self._set_close_visible(False)
            self._footer_tag.configure(text="Etapa 2 de 3")
            self._clear_body()

            self._render_stepper(self._body, 1)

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

        if total > 0:
            self._ext_cnt_lbl.configure(text=f"{current} / {total}")
            self._draw_progress_bar(self._ext_bar, current / float(total))
        else:
            self._ext_cnt_lbl.configure(text="")
            self._draw_progress_bar(self._ext_bar, 0.35)

    def show_applying(self):
        if self._state == "applying":
            return
        self._state = "applying"
        self._set_close_visible(False)
        self._footer_tag.configure(text="Etapa 3 de 3")
        self._clear_body()

        self._render_stepper(self._body, 2)

        row = tk.Frame(self._body, bg=BG_SHELL)
        row.pack(fill="x", pady=(0, 8))
        dot = tk.Canvas(row, width=10, height=10, bg=BG_SHELL, bd=0, highlightthickness=0)
        dot.create_oval(1, 1, 9, 9, fill=GOLD, outline="")
        dot.pack(side="left", padx=(0, 7))
        tk.Label(row, text="Finalizando atualização…", bg=BG_SHELL, fg=TXT_PRI, font=("Segoe UI", 10, "bold")).pack(side="left")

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
            w = WIN_W - 40
            h = 10
            self._apply_bar.delete("all")
            self._apply_bar.create_rectangle(0, 0, w, h, fill=GOLD_DARK, outline=DIVIDER)
            band_w = 110
            x0 = int((self._shimmer_pos * (w + band_w)) - band_w)
            self._apply_bar.create_rectangle(max(1, x0), 1, min(w - 1, x0 + band_w), h - 1, fill=GOLD_BRIGHT, outline="")
            self._shimmer_pos = (self._shimmer_pos + 0.045) % 1.0
            self._shimmer_job = self.after(35, self._animate_shimmer)
        except Exception:
            pass

    def show_error(self, friendly_message: str = ""):
        self._state = "error"
        self._set_close_visible(True)
        self._footer_tag.configure(text="Interrompida")
        self._clear_body()

        content = tk.Frame(self._body, bg=BG_SHELL)
        content.pack(fill="both", expand=True, pady=(4, 0))

        icon_lbl = tk.Label(content, image=self._error_emblem_img, bg=BG_SHELL, bd=0, highlightthickness=0)
        icon_lbl.pack(side="left", anchor="n", padx=(0, 14), pady=(2, 0))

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
        tk.Label(
            txt_col,
            text=msg,
            bg=BG_SHELL,
            fg=TXT_SEC,
            font=FONT_BODY,
            anchor="w",
            justify="left",
            wraplength=WIN_W - 102,
        ).pack(fill="x", pady=(0, 8))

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
        self._make_button(actions, "Tentar novamente", self._trigger_update, primary=True).pack(side="right", padx=(8, 0))
        self._make_button(actions, "Fechar", self._handle_close, primary=False).pack(side="right")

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
