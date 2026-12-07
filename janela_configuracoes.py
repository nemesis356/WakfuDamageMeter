"""Janela de Configurações Minimalista Clean para o Wakfu Damage Meter.

Design refinado (sem abas nem menu lateral, 2 colunas com divisória hairline,
controle segmentado conectado, switches modernos, slider dourado customizado,
captura interativa de atalho e os 4 cantos perfeitamente arredondados).

100% nativo em Tkinter + Pillow + Win32 ctypes (zero novas dependências).
"""

import math
import os
import tkinter as tk
from PIL import Image, ImageDraw, ImageTk


# ==================== DESIGN TOKENS (MINIMALISTA CLEAN) ====================
CHROMA_KEY = "#010101"
CHROMA_RGB = (1, 1, 1)

BG_SHELL = "#11141c"
BG_SHELL_RGB = (17, 20, 28)
BG_HEADER = "#141822"
BG_HEADER_RGB = (20, 24, 34)
BG_WELL = "#0d1017"
BG_WELL_RGB = (13, 16, 23)
BG_SURFACE = "#191e2a"
BG_SURFACE_HOVER = "#232a3b"
BG_ROW_HOVER = "#1e2330"

DIVIDER = "#242b3a"
DIVIDER_RGB = (36, 43, 58)
BORDER_OUTER_RGB = (62, 74, 96)
BORDER_INPUT = "#364054"
BORDER_FOCUS = "#e8c95a"

TXT_PRI = "#f2f5fa"
TXT_SEC = "#a4aec0"
TXT_MUTED = "#8892a6"
TXT_DISABLED = "#586274"

GOLD = "#e8c95a"
GOLD_RGB = (232, 201, 90)
GOLD_LIGHT = "#f6e8a8"

GREEN = "#2e986a"
GREEN_HOVER = "#36ab78"
GREEN_DISABLED = "#28313d"
GREEN_TXT = "#80e0b2"
GREEN_CHIP_BG = "#183429"
GREEN_CHIP_BORDER = "#429e72"

CORAL = "#da6c70"
CORAL_MUTED = "#707a8c"
AMBER = "#e0a13d"

# Tipografia — 1 família (Segoe UI), 3 tamanhos no corpo + título da janela
FONT_TITLE = ("Segoe UI", 12, "bold")
FONT_H2 = ("Segoe UI", 11, "bold")
FONT_BODY = ("Segoe UI", 9)
FONT_BODY_SB = ("Segoe UI", 9, "bold")
FONT_SM = ("Segoe UI", 8)
FONT_SM_SB = ("Segoe UI", 8, "bold")

WIN_W = 884
WIN_H = 848
HEADER_H = 54
FOOTER_H = 34
CORNER_RADIUS = 20


# ==================== HELPERS DE DESENHO VETORIAL (PIL) ====================
def _rounded_mask_4x(w: int, h: int, r: int) -> Image.Image:
    s = 4
    m = Image.new("L", (w * s, h * s), 0)
    ImageDraw.Draw(m).rounded_rectangle(
        (0, 0, w * s - 1, h * s - 1),
        radius=r * s,
        fill=255,
    )
    return m.resize((w, h), Image.Resampling.LANCZOS)


def _render_window_shell_image(w: int, h: int, header_h: int, r: int, footer_h: int = FOOTER_H) -> ImageTk.PhotoImage:
    """Renderiza o shell da janela com os 4 cantos perfeitamente arredondados."""
    body = Image.new("RGBA", (w, h), (*BG_SHELL_RGB, 255))
    d = ImageDraw.Draw(body)

    # Cabeçalho superior
    d.rectangle((0, 0, w, header_h), fill=(*BG_HEADER_RGB, 255))
    d.line((0, header_h, w, header_h), fill=(*DIVIDER_RGB, 255), width=1)

    # Rodapé institucional (aviso obrigatório de não-afiliação)
    if footer_h > 0:
        d.rectangle((0, h - footer_h, w, h), fill=(*BG_HEADER_RGB, 255))
        d.line((0, h - footer_h, w, h - footer_h), fill=(*DIVIDER_RGB, 255), width=1)

    # Divisória vertical central entre as 2 colunas
    mid_x = w // 2
    d.line((mid_x, header_h + 20, mid_x, h - footer_h - 18), fill=(*DIVIDER_RGB, 255), width=1)

    # Ícone vetorial da engrenagem dourada no cabeçalho (4x supersampled)
    gear_s = 4
    gs = 24 * gear_s
    gear_img = Image.new("RGBA", (gs, gs), (0, 0, 0, 0))
    gd = ImageDraw.Draw(gear_img)
    cx = cy = gs // 2
    gr = 9.0 * gear_s
    for i in range(8):
        ang = math.radians(i * 45)
        x1 = cx + math.cos(ang) * (gr * 0.48)
        y1 = cy + math.sin(ang) * (gr * 0.48)
        x2 = cx + math.cos(ang) * gr
        y2 = cy + math.sin(ang) * gr
        gd.line((x1, y1, x2, y2), fill=(*GOLD_RGB, 255), width=int(gr * 0.28))
    br, hr = gr * 0.68, gr * 0.30
    gd.ellipse((cx - br, cy - br, cx + br, cy + br), fill=(*GOLD_RGB, 255))
    gd.ellipse((cx - hr, cy - hr, cx + hr, cy + hr), fill=(*BG_HEADER_RGB, 255))
    gear_img = gear_img.resize((24, 24), Image.Resampling.LANCZOS)
    body.alpha_composite(gear_img, (18, (header_h - 24) // 2))

    # Máscara suave dos 4 cantos arredondados
    mask = _rounded_mask_4x(w, h, r)

    # Borda externa 1px anti-aliased em 4x supersampling (nos 4 cantos arredondados)
    s = 4
    b_img = Image.new("RGBA", (w * s, h * s), (0, 0, 0, 0))
    ImageDraw.Draw(b_img).rounded_rectangle(
        (2, 2, w * s - 3, h * s - 3),
        radius=r * s,
        outline=(*BORDER_OUTER_RGB, 240),
        width=4,
    )
    b_img = b_img.resize((w, h), Image.Resampling.LANCZOS)

    # Composição nativa em C (ultrarrápida) para -transparentcolor sem halo claro
    clipped = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    clipped.paste(body, (0, 0), mask=mask)
    clipped = Image.alpha_composite(clipped, b_img)

    dark_base = Image.new("RGBA", (w, h), (10, 12, 18, 255))
    composited = Image.alpha_composite(dark_base, clipped).convert("RGB")
    hard_mask = mask.point(lambda p: 255 if p >= 96 else 0)

    out_rgb = Image.new("RGB", (w, h), CHROMA_RGB)
    out_rgb.paste(composited, (0, 0), mask=hard_mask)
    return ImageTk.PhotoImage(out_rgb)


def _draw_rounded_rect_canvas(canvas: tk.Canvas, x1, y1, x2, y2, r, **kwargs):
    """Desenha um retângulo com 4 cantos circulares geométricos verdadeiros no tk.Canvas."""
    r = max(1.0, min(float(r), (x2 - x1) / 2.0, (y2 - y1) / 2.0))
    steps = 8
    pts = []
    # Top-right, Bottom-right, Bottom-left, Top-left
    corners = [
        (x2 - r, y1 + r, -math.pi / 2, 0.0),
        (x2 - r, y2 - r, 0.0, math.pi / 2),
        (x1 + r, y2 - r, math.pi / 2, math.pi),
        (x1 + r, y1 + r, math.pi, 3 * math.pi / 2),
    ]
    for cx, cy, a0, a1 in corners:
        for i in range(steps + 1):
            ang = a0 + (a1 - a0) * (i / steps)
            pts.append(cx + r * math.cos(ang))
            pts.append(cy + r * math.sin(ang))
    return canvas.create_polygon(pts, smooth=False, **kwargs)


# ==================== COMPONENTES VISUAIS CUSTOMIZADOS ====================
class RoundedButton(tk.Canvas):
    """Botão arredondado vetorial com hover e estado desabilitado."""

    def __init__(
        self,
        parent,
        text="",
        command=None,
        width=84,
        height=32,
        radius=8,
        bg_parent=BG_SHELL,
        fill=GREEN,
        hover_fill=GREEN_HOVER,
        disabled_fill=GREEN_DISABLED,
        fg="#fafcfa",
        disabled_fg=TXT_DISABLED,
        outline="",
        hover_outline="",
        font=FONT_BODY_SB,
        icon=None,  # "chevron" | "close" | None
    ):
        super().__init__(
            parent,
            width=width,
            height=height,
            bg=bg_parent,
            highlightthickness=0,
            bd=0,
            cursor="hand2",
        )
        self._width = width
        self._height = height
        self._r = radius
        self._text = text
        self._command = command
        self._fill = fill
        self._hover_fill = hover_fill
        self._disabled_fill = disabled_fill
        self._fg = fg
        self._disabled_fg = disabled_fg
        self._outline = outline
        self._hover_outline = hover_outline or outline
        self._font = font
        self._icon = icon
        self._hovered = False
        self._enabled = True

        self.bind("<Enter>", self._on_enter)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self._redraw()

    def set_enabled(self, enabled: bool):
        self._enabled = bool(enabled)
        self.config(cursor="hand2" if self._enabled else "arrow")
        if not self._enabled:
            self._hovered = False
        self._redraw()

    def set_text(self, text: str, fg: str = None, outline: str = None):
        self._text = text
        if fg is not None:
            self._fg = fg
        if outline is not None:
            self._outline = outline
            self._hover_outline = outline
        self._redraw()

    def _on_enter(self, _ev=None):
        if self._enabled:
            self._hovered = True
            self._redraw()

    def _on_leave(self, _ev=None):
        self._hovered = False
        self._redraw()

    def _on_click(self, _ev=None):
        if self._enabled and self._command:
            self._command()

    def _redraw(self):
        self.delete("all")
        if not self._enabled:
            bg_c = self._disabled_fill
            fg_c = self._disabled_fg
            out_c = DIVIDER if self._outline else ""
        elif self._hovered:
            bg_c = self._hover_fill
            fg_c = self._fg
            out_c = self._hover_outline
        else:
            bg_c = self._fill
            fg_c = self._fg
            out_c = self._outline

        _draw_rounded_rect_canvas(
            self, 1, 1, self._width - 1, self._height - 1, self._r,
            fill=bg_c, outline=out_c, width=1 if out_c else 0
        )

        cx, cy = self._width / 2, self._height / 2
        if self._icon == "chevron":
            self.create_line(
                cx - 4, cy - 2, cx, cy + 2, cx + 4, cy - 2,
                fill=fg_c, width=1.8, capstyle="round", joinstyle="round"
            )
        elif self._icon == "close":
            r = 4.5
            self.create_line(cx - r, cy - r, cx + r, cy + r, fill=fg_c, width=1.8, capstyle="round")
            self.create_line(cx - r, cy + r, cx + r, cy - r, fill=fg_c, width=1.8, capstyle="round")
        elif self._text:
            self.create_text(cx, cy, text=self._text, fill=fg_c, font=self._font, anchor="center")


class ToggleSwitch(tk.Canvas):
    """Switch pill moderno (38x20) com estado ON esmeralda e OFF neutro."""

    def __init__(self, parent, variable: tk.BooleanVar, command=None, bg_parent=BG_SHELL):
        super().__init__(
            parent, width=40, height=22, bg=bg_parent,
            highlightthickness=0, bd=0, cursor="hand2"
        )
        self._var = variable
        self._command = command
        self._enabled = True
        self._hovered = False

        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<Button-1>", self._toggle)
        self._redraw()

    def set_enabled(self, enabled: bool):
        self._enabled = bool(enabled)
        self.config(cursor="hand2" if self._enabled else "arrow")
        self._redraw()

    def sync(self):
        self._redraw()

    def _set_hover(self, h: bool):
        if self._enabled:
            self._hovered = h
            self._redraw()

    def _toggle(self, _ev=None):
        if not self._enabled:
            return
        self._var.set(not bool(self._var.get()))
        self._redraw()
        if self._command:
            self._command()

    def _redraw(self):
        self.delete("all")
        on = bool(self._var.get())
        if not self._enabled:
            track = "#1d222e"
            knob = "#4b5466"
        elif on:
            track = GREEN_HOVER if self._hovered else GREEN
            knob = "#f8fcfa"
        else:
            track = "#30384c" if self._hovered else "#262c3a"
            knob = "#b2bccf" if self._hovered else "#9aa4b6"

        _draw_rounded_rect_canvas(self, 1, 1, 39, 21, 10, fill=track, outline="")
        if on:
            self.create_oval(21, 4, 35, 18, fill=knob, outline="")
        else:
            self.create_oval(5, 4, 19, 18, fill=knob, outline="")


class GoldenSlider(tk.Canvas):
    """Slider dourado customizado com faixa e passo configuráveis e feedback ao vivo."""

    def __init__(
        self,
        parent,
        variable: tk.IntVar,
        command=None,
        width=392,
        bg_parent=BG_SHELL,
        min_val: int = 10,
        max_val: int = 100,
        step: int = 1,
        default_mark: int = None,
    ):
        super().__init__(
            parent, width=width, height=22, bg=bg_parent,
            highlightthickness=0, bd=0, cursor="hand2"
        )
        self._var = variable
        self._command = command
        self._width = width
        self._min = int(min_val)
        self._max = int(max_val)
        self._step = max(1, int(step))
        self._default_mark = default_mark
        self._enabled = True
        self._dragging = False
        self._pad = 9

        self.bind("<Button-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_drag)
        self.bind("<ButtonRelease-1>", self._on_release)
        self._redraw()

    def set_enabled(self, enabled: bool):
        self._enabled = bool(enabled)
        self.config(cursor="hand2" if self._enabled else "arrow")
        self._redraw()

    def sync(self):
        self._redraw()

    def _val_from_x(self, x: float) -> int:
        usable = max(1.0, self._width - self._pad * 2)
        ratio = max(0.0, min(1.0, (x - self._pad) / usable))
        raw = self._min + ratio * (self._max - self._min)
        snapped = self._min + int(round((raw - self._min) / float(self._step))) * self._step
        return max(self._min, min(self._max, snapped))

    def _on_press(self, ev):
        if not self._enabled:
            return
        self._dragging = True
        self._apply_x(ev.x)

    def _on_drag(self, ev):
        if not self._enabled or not self._dragging:
            return
        self._apply_x(ev.x)

    def _on_release(self, _ev):
        self._dragging = False

    def _apply_x(self, x: float):
        v = self._val_from_x(x)
        if v != int(self._var.get()):
            self._var.set(v)
            self._redraw()
            if self._command:
                self._command(v)

    def _redraw(self):
        self.delete("all")
        val = max(self._min, min(self._max, int(self._var.get())))
        span = max(1.0, float(self._max - self._min))
        ratio = (val - self._min) / span
        usable = max(1.0, self._width - self._pad * 2)
        kx = self._pad + ratio * usable
        cy = 11

        # Trilha de fundo
        _draw_rounded_rect_canvas(self, self._pad, cy - 2.5, self._width - self._pad, cy + 2.5, 2.5, fill="#222836", outline="")

        # Marcação discreta no valor padrão (ex.: 100%)
        if self._default_mark is not None and self._min < self._default_mark < self._max:
            mx = self._pad + ((self._default_mark - self._min) / span) * usable
            self.create_line(mx, cy - 6, mx, cy + 6, fill="#444e64", width=1)

        # Preenchimento ativo
        fill_c = GOLD if self._enabled else "#4b5364"
        if kx > self._pad + 3:
            _draw_rounded_rect_canvas(self, self._pad, cy - 2.5, kx, cy + 2.5, 2.5, fill=fill_c, outline="")

        # Knob circular
        knob_fill = GOLD_LIGHT if self._enabled else "#5a6375"
        knob_out = GOLD if self._enabled else "#3a4252"
        r = 7 if self._dragging else 6.5
        self.create_oval(kx - r, cy - r, kx + r, cy + r, fill=knob_fill, outline=knob_out, width=2)


class SegmentedControl(tk.Canvas):
    """Controle segmentado conectado para escolher Modo Padrão vs Modo Foco."""

    def __init__(self, parent, variable: tk.StringVar, command=None, width=392, mono_available=True):
        super().__init__(
            parent, width=width, height=40, bg=BG_SHELL,
            highlightthickness=0, bd=0, cursor="hand2"
        )
        self._var = variable
        self._command = command
        self._width = width
        self._height = 40
        self._mono_available = bool(mono_available)
        self._hover_idx = -1

        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<Button-1>", self._on_click)
        self._redraw()

    def sync(self):
        self._redraw()

    def _idx_from_x(self, x: float) -> int:
        return 0 if x < self._width / 2 else 1

    def _on_motion(self, ev):
        idx = self._idx_from_x(ev.x)
        if idx == 1 and not self._mono_available:
            idx = -1
        if idx != self._hover_idx:
            self._hover_idx = idx
            self.config(cursor="hand2" if idx != -1 else "arrow")
            self._redraw()

    def _on_leave(self, _ev=None):
        if self._hover_idx != -1:
            self._hover_idx = -1
            self._redraw()

    def _on_click(self, ev):
        idx = self._idx_from_x(ev.x)
        if idx == 1 and not self._mono_available:
            return
        new_val = "classic" if idx == 0 else "monoconta"
        if self._var.get() != new_val:
            self._var.set(new_val)
            self._redraw()
            if self._command:
                self._command()

    def _redraw(self):
        self.delete("all")
        cur = self._var.get()
        half = (self._width - 6) / 2.0

        # Trilha externa conectada
        _draw_rounded_rect_canvas(
            self, 1, 1, self._width - 1, self._height - 1, 10,
            fill=BG_WELL, outline=DIVIDER, width=1
        )

        # Segmento 0: Modo Padrão
        s0_active = (cur != "monoconta")
        x0a, x0b = 3, 3 + half
        if s0_active:
            _draw_rounded_rect_canvas(
                self, x0a, 3, x0b, self._height - 3, 8,
                fill=BG_SURFACE, outline="#b69d46", width=1
            )
            c0, f0 = GOLD, FONT_BODY_SB
        else:
            if self._hover_idx == 0:
                _draw_rounded_rect_canvas(self, x0a, 3, x0b, self._height - 3, 8, fill="#141822", outline="")
            c0, f0 = (TXT_PRI if self._hover_idx == 0 else TXT_SEC), FONT_BODY
        self.create_text((x0a + x0b) / 2, self._height / 2, text="Modo Padrão (Equipe)", fill=c0, font=f0)

        # Segmento 1: Modo Foco
        s1_active = (cur == "monoconta")
        x1a, x1b = 3 + half, self._width - 3
        if s1_active:
            _draw_rounded_rect_canvas(
                self, x1a, 3, x1b, self._height - 3, 8,
                fill=BG_SURFACE, outline="#b69d46", width=1
            )
            c1, f1 = GOLD, FONT_BODY_SB
        else:
            if self._hover_idx == 1 and self._mono_available:
                _draw_rounded_rect_canvas(self, x1a, 3, x1b, self._height - 3, 8, fill="#141822", outline="")
            if not self._mono_available:
                c1 = TXT_DISABLED
            else:
                c1 = TXT_PRI if self._hover_idx == 1 else TXT_SEC
            f1 = FONT_BODY
        self.create_text((x1a + x1b) / 2, self._height / 2, text="Modo Foco (Solo / Heróis)", fill=c1, font=f1)


class RoundedInput(tk.Canvas):
    """Campo de texto escuro arredondado com foco dourado e placeholder opcional."""

    def __init__(
        self,
        parent,
        textvariable: tk.StringVar,
        width=260,
        height=32,
        placeholder="",
        bg_parent=BG_SHELL,
        fg=TXT_PRI,
        font=FONT_BODY,
        on_return=None,
    ):
        super().__init__(
            parent, width=width, height=height, bg=bg_parent,
            highlightthickness=0, bd=0
        )
        self._width = width
        self._height = height
        self._var = textvariable
        self._placeholder = placeholder
        self._fg = fg
        self._focused = False
        self._enabled = True
        self._showing_ph = False

        self.entry = tk.Entry(
            self,
            textvariable=self._var,
            bg=BG_WELL,
            fg=fg,
            insertbackground=GOLD,
            selectbackground="#2c3750",
            selectforeground=TXT_PRI,
            disabledbackground=BG_WELL,
            disabledforeground=TXT_DISABLED,
            bd=0,
            highlightthickness=0,
            font=font,
        )
        self._win_id = self.create_window(10, height // 2, window=self.entry, anchor="w", width=width - 20)

        self.entry.bind("<FocusIn>", self._on_focus_in)
        self.entry.bind("<FocusOut>", self._on_focus_out)
        if on_return:
            self.entry.bind("<Return>", lambda _e: on_return())

        self._ph_label = None
        self._trace_id = None
        if placeholder:
            self._ph_label = tk.Label(
                self, text=placeholder, bg=BG_WELL, fg=TXT_DISABLED,
                font=font, anchor="w", cursor="xterm"
            )
            self._ph_label.bind("<Button-1>", lambda _e: self._focus_entry())
            self._ph_id = self.create_window(10, height // 2, window=self._ph_label, anchor="w")
            self._trace_id = self._var.trace_add("write", lambda *_: self._update_placeholder())
            self.bind("<Destroy>", self._on_destroy)
            self._update_placeholder()

        self._redraw_border()

    def _on_destroy(self, ev=None):
        if ev is not None and ev.widget is not self:
            return
        if self._trace_id is not None:
            try:
                self._var.trace_remove("write", self._trace_id)
            except Exception:
                pass
            self._trace_id = None

    def _focus_entry(self):
        if self._enabled:
            self.entry.focus_set()

    def _update_placeholder(self):
        if not self._ph_label:
            return
        try:
            if not self.winfo_exists():
                return
            empty = (not self._var.get()) and (not self._focused)
            self.itemconfigure(self._ph_id, state="normal" if empty else "hidden")
        except Exception:
            pass

    def _on_focus_in(self, _ev=None):
        self._focused = True
        self._update_placeholder()
        self._redraw_border()

    def _on_focus_out(self, _ev=None):
        self._focused = False
        self._update_placeholder()
        self._redraw_border()

    def set_enabled(self, enabled: bool):
        self._enabled = bool(enabled)
        self.entry.config(state="normal" if self._enabled else "disabled")
        if not self._enabled:
            self._focused = False
        self._update_placeholder()
        self._redraw_border()

    def _redraw_border(self):
        self.delete("border")
        out = BORDER_FOCUS if (self._focused and self._enabled) else (BORDER_INPUT if self._enabled else DIVIDER)
        _draw_rounded_rect_canvas(
            self, 1, 1, self._width - 1, self._height - 1, 8,
            fill=BG_WELL, outline=out, width=1, tags="border"
        )
        self.tag_lower("border")


class CleanScrollList(tk.Frame):
    """Lista recuada escura com linhas hover, checkboxes vetoriais e scrollbar invisível até precisar."""

    def __init__(self, parent, width=392, height=112, bg_parent=BG_SHELL):
        super().__init__(parent, bg=bg_parent, width=width, height=height)
        self.pack_propagate(False)
        self._width = width
        self._height = height

        # Fundo arredondado recuado
        self._bg_canvas = tk.Canvas(self, width=width, height=height, bg=bg_parent, highlightthickness=0, bd=0)
        self._bg_canvas.place(x=0, y=0)
        _draw_rounded_rect_canvas(self._bg_canvas, 0, 0, width, height, 10, fill=BG_WELL, outline="")

        self._scroll_canvas = tk.Canvas(
            self, bg=BG_WELL, highlightthickness=0, bd=0,
            width=width - 14, height=height - 10
        )
        self._scroll_canvas.place(x=5, y=5)

        self._sb_canvas = tk.Canvas(self, width=6, height=height - 12, bg=BG_WELL, highlightthickness=0, bd=0)
        self._sb_canvas.place(x=width - 9, y=6)

        self.inner = tk.Frame(self._scroll_canvas, bg=BG_WELL)
        self._win_id = self._scroll_canvas.create_window((0, 0), window=self.inner, anchor="nw", width=width - 14)

        self.inner.bind("<Configure>", self._on_inner_configure)
        self._scroll_canvas.configure(yscrollcommand=self._update_scrollbar)
        self._scroll_canvas.bind("<MouseWheel>", self._on_wheel)
        self.inner.bind("<MouseWheel>", self._on_wheel)
        self._sb_drag_y = None
        self._sb_canvas.bind("<Button-1>", self._on_sb_click)
        self._sb_canvas.bind("<B1-Motion>", self._on_sb_drag)

    def _on_inner_configure(self, _ev=None):
        self._scroll_canvas.configure(scrollregion=self._scroll_canvas.bbox("all"))
        self._update_scrollbar(*self._scroll_canvas.yview())

    def _update_scrollbar(self, first, last):
        f, l = float(first), float(last)
        self._sb_canvas.delete("all")
        if l - f >= 0.995:
            return
        sh = self._height - 12
        y0 = max(0, int(f * sh))
        y1 = min(sh, max(y0 + 18, int(l * sh)))
        _draw_rounded_rect_canvas(self._sb_canvas, 1, y0, 5, y1, 2, fill="#384256", outline="")

    def _on_sb_click(self, ev):
        self._sb_drag_y = ev.y
        sh = max(1, self._height - 12)
        self._scroll_canvas.yview_moveto(max(0.0, min(1.0, ev.y / sh)))

    def _on_sb_drag(self, ev):
        sh = max(1, self._height - 12)
        self._scroll_canvas.yview_moveto(max(0.0, min(1.0, ev.y / sh)))

    def _on_wheel(self, ev):
        bbox = self._scroll_canvas.bbox("all")
        if not bbox or (bbox[3] - bbox[1]) <= (self._height - 10):
            return "break"
        delta = getattr(ev, "delta", 0)
        if getattr(ev, "num", 0) == 5 or delta < 0:
            self._scroll_canvas.yview_scroll(1, "units")
        elif getattr(ev, "num", 0) == 4 or delta > 0:
            self._scroll_canvas.yview_scroll(-1, "units")
        return "break"

    def clear(self):
        for w in self.inner.winfo_children():
            w.destroy()

    def add_empty(self, text: str):
        lbl = tk.Label(
            self.inner, text=text, bg=BG_WELL, fg=TXT_MUTED,
            font=FONT_SM, anchor="w", padx=10, pady=10
        )
        lbl.pack(fill="x")
        lbl.bind("<MouseWheel>", self._on_wheel)

    def add_row(
        self,
        name: str,
        checked: bool,
        on_toggle,
        on_remove=None,
        enabled: bool = True,
        dimmed: bool = False,
    ):
        row_w = self._width - 16
        row_h = 30
        c = tk.Canvas(
            self.inner, width=row_w, height=row_h, bg=BG_WELL,
            highlightthickness=0, bd=0,
            cursor="hand2" if enabled else "arrow"
        )
        c.pack(fill="x", pady=1)

        state = {"checked": bool(checked), "hover": False, "hover_x": False}

        def redraw():
            c.delete("all")
            if state["hover"] and enabled:
                _draw_rounded_rect_canvas(c, 1, 1, row_w - 1, row_h - 1, 6, fill=BG_ROW_HOVER, outline="")

            # Checkbox vetorial (14x14)
            bx, by = 10, 8
            if state["checked"]:
                box_fill = (GREEN if not dimmed else "#363e4e") if enabled else "#272d3a"
                _draw_rounded_rect_canvas(c, bx, by, bx + 14, by + 14, 4, fill=box_fill, outline="")
                chk_col = "#f8fcfa" if enabled else TXT_DISABLED
                c.create_line(
                    bx + 3, by + 7, bx + 6, by + 10, bx + 11, by + 4,
                    fill=chk_col, width=1.8, capstyle="round", joinstyle="round"
                )
            else:
                out_c = BORDER_INPUT if enabled else DIVIDER
                _draw_rounded_rect_canvas(c, bx, by, bx + 14, by + 14, 4, fill=BG_WELL, outline=out_c, width=1)

            # Texto
            if not enabled:
                fg_c = TXT_DISABLED
            elif dimmed:
                fg_c = TXT_MUTED
            else:
                fg_c = TXT_PRI
            c.create_text(bx + 24, row_h / 2, text=name, fill=fg_c, font=FONT_BODY, anchor="w")

            # Botão remover (neutro em repouso, coral no hover)
            if on_remove is not None:
                rx = row_w - 14
                ry = row_h / 2
                r = 3.5
                if not enabled:
                    xc = "#383f4d"
                elif state["hover_x"] or state["hover"]:
                    xc = CORAL
                else:
                    xc = CORAL_MUTED
                c.create_line(rx - r, ry - r, rx + r, ry + r, fill=xc, width=1.6, capstyle="round")
                c.create_line(rx - r, ry + r, rx + r, ry - r, fill=xc, width=1.6, capstyle="round")

        def on_motion(ev):
            if not enabled:
                return
            hx = (on_remove is not None and ev.x >= row_w - 28)
            if not state["hover"] or hx != state["hover_x"]:
                state["hover"] = True
                state["hover_x"] = hx
                redraw()

        def on_leave(_ev):
            if state["hover"] or state["hover_x"]:
                state["hover"] = False
                state["hover_x"] = False
                redraw()

        def on_click(ev):
            if not enabled:
                return
            if on_remove is not None and ev.x >= row_w - 28:
                on_remove(name)
                return
            state["checked"] = not state["checked"]
            redraw()
            on_toggle(name, state["checked"])

        c.bind("<Motion>", on_motion)
        c.bind("<Leave>", on_leave)
        c.bind("<Button-1>", on_click)
        c.bind("<MouseWheel>", self._on_wheel)
        redraw()


# ==================== NORMALIZADOR DE CAPTURA DE ATALHO ====================
_MOD_KEYSYMS = {
    "Control_L": "ctrl", "Control_R": "ctrl",
    "Alt_L": "alt", "Alt_R": "alt",
    "Shift_L": "shift", "Shift_R": "shift",
    "Super_L": "windows", "Super_R": "windows",
}

_KEY_MAP = {
    "Prior": "page up", "Next": "page down",
    "Return": "enter", "BackSpace": "backspace",
    "Delete": "delete", "Insert": "insert",
    "Home": "home", "End": "end", "Tab": "tab", "space": "space",
    "Up": "up", "Down": "down", "Left": "left", "Right": "right",
    "minus": "-", "equal": "=", "plus": "+",
}


def _format_tk_key_event(ev) -> str | None:
    """Converte um evento KeyPress do Tkinter para o formato aceito por `keyboard`."""
    ks = getattr(ev, "keysym", "") or ""
    if not ks or ks in _MOD_KEYSYMS or ks == "Escape":
        return None
    parts = []
    st = int(getattr(ev, "state", 0))
    if st & 0x0004:
        parts.append("ctrl")
    if st & 0x20000 or st & 0x0008:
        parts.append("alt")
    if st & 0x0001:
        parts.append("shift")

    if ks.startswith("F") and ks[1:].isdigit():
        key_name = ks.lower()
    elif ks in _KEY_MAP:
        key_name = _KEY_MAP[ks]
    elif len(ks) == 1 and ks.isalnum():
        key_name = ks.lower()
    else:
        key_name = ks.lower()

    if key_name not in parts:
        parts.append(key_name)
    return "+".join(parts)


# ==================== CONSTRUTOR PRINCIPAL DA JANELA ====================
def open_settings_window(app, app_version: str, class_map: dict, special_summon_names: set):
    """Abre (ou traz para frente) a janela moderna de Configurações."""
    if hasattr(app, "settings_window") and app.settings_window and app.settings_window.winfo_exists():
        try:
            app.settings_window.deiconify()
            app.settings_window.attributes("-topmost", True)
            app.settings_window.lift()
            app.settings_window.focus_force()
        except Exception:
            pass
        return

    app._last_state_hash = None

    tw = tk.Toplevel(app.root)
    tw.withdraw()
    app.settings_window = tw
    tw.title("Configurações")
    tw.overrideredirect(True)
    tw.configure(bg=CHROMA_KEY)
    try:
        tw.attributes("-transparentcolor", CHROMA_KEY)
    except Exception:
        pass
    tw.attributes("-topmost", True)

    scr_w = app.root.winfo_screenwidth()
    scr_h = app.root.winfo_screenheight()
    win_w = min(WIN_W, max(760, scr_w - 40))
    win_h = min(WIN_H, max(540, scr_h - 60))
    win_x = max(12, (scr_w - win_w) // 2)
    win_y = max(12, (scr_h - win_h) // 2)
    tw.geometry(f"{win_w}x{win_h}+{win_x}+{win_y}")

    # Canvas raiz que carrega o shell com os 4 cantos arredondados + cabeçalho
    shell_canvas = tk.Canvas(tw, width=win_w, height=win_h, bg=CHROMA_KEY, highlightthickness=0, bd=0)
    shell_canvas.pack(fill="both", expand=True)

    shell_img = _render_window_shell_image(win_w, win_h, HEADER_H, CORNER_RADIUS, FOOTER_H)
    tw._shell_img = shell_img  # mantém referência viva contra GC
    shell_canvas.create_image(0, 0, image=shell_img, anchor="nw")

    # Rodapé institucional (aviso obrigatório de não-afiliação Ankama, >= 10px)
    shell_canvas.create_text(
        win_w // 2, win_h - FOOTER_H // 2,
        text='WAKFU é um MMORPG publicado pela Ankama. "Wakfu Damage Meter" é uma ferramenta não oficial sem vínculo com a Ankama.',
        fill=TXT_MUTED, font=FONT_SM, anchor="center"
    )

    # Textos do cabeçalho (limpo, sem cápsula decorativa)
    shell_canvas.create_text(50, HEADER_H // 2, text="Configurações", fill=TXT_PRI, font=FONT_TITLE, anchor="w")
    shell_canvas.create_text(
        180, HEADER_H // 2 + 1,
        text=f"Wakfu Damage Meter · v{app_version}",
        fill=TXT_MUTED, font=FONT_SM, anchor="w"
    )

    # Fechamento limpo
    _log_commit_cb = {"fn": None}

    def _close_settings(_ev=None):
        if callable(_log_commit_cb["fn"]):
            try:
                _log_commit_cb["fn"]()
            except Exception:
                pass
        _close_mono_dropdown()
        try:
            if tw.winfo_exists():
                tw.destroy()
        except Exception:
            pass

    close_btn = RoundedButton(
        tw, icon="close", command=_close_settings,
        width=28, height=28, radius=8,
        bg_parent=BG_HEADER, fill="#1c212d", hover_fill="#342228",
        fg="#ce787c", outline=""
    )
    shell_canvas.create_window(win_w - 30, HEADER_H // 2, window=close_btn, anchor="center")

    # Arraste livre pela barra de título
    drag_state = {"active": False, "ox": 0, "oy": 0}

    def _on_header_press(ev):
        if ev.y <= HEADER_H and ev.x < win_w - 50:
            drag_state["active"] = True
            drag_state["ox"] = ev.x_root - tw.winfo_x()
            drag_state["oy"] = ev.y_root - tw.winfo_y()
            _close_mono_dropdown()

    def _on_header_drag(ev):
        if not drag_state["active"]:
            return
        nx = ev.x_root - drag_state["ox"]
        ny = ev.y_root - drag_state["oy"]
        tw.geometry(f"{win_w}x{win_h}+{nx}+{ny}")

    def _on_header_release(_ev):
        drag_state["active"] = False

    shell_canvas.bind("<Button-1>", _on_header_press)
    shell_canvas.bind("<B1-Motion>", _on_header_drag)
    shell_canvas.bind("<ButtonRelease-1>", _on_header_release)

    # ==================== VARIÁVEIS DE ESTADO ====================
    display_mode_var = tk.StringVar(value=app.display_mode)
    mono_char_var = tk.StringVar(value=app.mono_target_char)
    mono_auto_var = tk.BooleanVar(value=bool(app.mono_auto_switch))
    mono_skills_only_var = tk.BooleanVar(value=bool(getattr(app, "mono_skills_only", False)))
    app._settings_mono_char_var = mono_char_var

    # ==================== GEOMETRIA DAS 2 COLUNAS ====================
    pad_x = 26
    mid_x = win_w // 2
    col_w = mid_x - pad_x - 22
    lx = pad_x
    rx = mid_x + 22

    col_h = win_h - HEADER_H - FOOTER_H - 22
    left_col = tk.Frame(tw, bg=BG_SHELL, width=col_w, height=col_h)
    left_col.pack_propagate(False)
    shell_canvas.create_window(lx, HEADER_H + 16, window=left_col, anchor="nw")

    right_col = tk.Frame(tw, bg=BG_SHELL, width=col_w, height=col_h)
    right_col.pack_propagate(False)
    shell_canvas.create_window(rx, HEADER_H + 16, window=right_col, anchor="nw")

    # ==================== DROPDOWN CUSTOMIZADO DE PERSONAGENS ====================
    def _close_mono_dropdown():
        app._popup_menu_open = False
        dd = getattr(app, "_settings_dropdown_win", None)
        app._settings_dropdown_win = None
        if dd is not None:
            try:
                if dd.winfo_exists():
                    dd.destroy()
            except Exception:
                pass

    def _apply_mono_char(explicit_name=None):
        _close_mono_dropdown()
        if explicit_name is not None:
            mono_char_var.set(explicit_name)
        cleaned = mono_char_var.get().strip()
        app._on_mono_target_char_changed(cleaned)

    def _toggle_mono_dropdown():
        dd_existing = getattr(app, "_settings_dropdown_win", None)
        if dd_existing is not None:
            try:
                if dd_existing.winfo_exists():
                    _close_mono_dropdown()
                    return
            except Exception:
                pass

        combat_chars, other_chars = app._get_mono_selectable_chars()
        app._popup_menu_open = True

        drop = tk.Toplevel(tw)
        drop.withdraw()
        drop.overrideredirect(True)
        drop.config(bg=BORDER_INPUT)
        drop.attributes("-topmost", True)
        app._settings_dropdown_win = drop

        inner_d = tk.Frame(drop, bg=BG_HEADER, padx=4, pady=4)
        inner_d.pack(fill="both", expand=True, padx=1, pady=1)

        total_rows = (
            (1 + len(combat_chars) if combat_chars else 0)
            + (1 + len(other_chars) if other_chars else 0)
        )
        if total_rows > 10:
            d_canvas = tk.Canvas(inner_d, bg=BG_HEADER, height=230, highlightthickness=0, bd=0)
            d_sb = tk.Scrollbar(inner_d, orient="vertical", command=d_canvas.yview)
            list_d = tk.Frame(d_canvas, bg=BG_HEADER)
            list_d.bind("<Configure>", lambda _e: d_canvas.configure(scrollregion=d_canvas.bbox("all")))
            d_wid = d_canvas.create_window((0, 0), window=list_d, anchor="nw")
            d_canvas.bind("<Configure>", lambda e: d_canvas.itemconfig(d_wid, width=e.width))
            d_canvas.configure(yscrollcommand=d_sb.set)
            d_canvas.pack(side="left", fill="both", expand=True)
            d_sb.pack(side="right", fill="y")

            def _d_wheel(ev):
                if getattr(ev, "num", 0) == 5 or getattr(ev, "delta", 0) < 0:
                    d_canvas.yview_scroll(1, "units")
                elif getattr(ev, "num", 0) == 4 or getattr(ev, "delta", 0) > 0:
                    d_canvas.yview_scroll(-1, "units")

            d_canvas.bind("<MouseWheel>", _d_wheel)
            list_d.bind("<MouseWheel>", _d_wheel)
        else:
            list_d = inner_d
            _d_wheel = None

        def _add_d_hdr(txt):
            lbl = tk.Label(
                list_d, text=txt, bg=BG_HEADER, fg=TXT_MUTED,
                font=FONT_SM_SB, anchor="w", padx=8, pady=3
            )
            lbl.pack(fill="x")
            if _d_wheel:
                lbl.bind("<MouseWheel>", _d_wheel)

        def _add_d_char(cname):
            is_sel = (app.mono_target_char == cname)
            fg_c = GOLD if is_sel else TXT_PRI
            prefix = "● " if is_sel else "   "
            lbl = tk.Label(
                list_d, text=f"{prefix}{cname}", bg=BG_HEADER, fg=fg_c,
                font=FONT_BODY_SB if is_sel else FONT_BODY,
                anchor="w", padx=8, pady=5, cursor="hand2"
            )
            lbl.pack(fill="x")
            lbl.bind("<Enter>", lambda _e, w=lbl: w.config(bg=BG_ROW_HOVER, fg=GOLD))
            lbl.bind("<Leave>", lambda _e, w=lbl, f=fg_c: w.config(bg=BG_HEADER, fg=f))
            lbl.bind("<Button-1>", lambda _e, n=cname: _apply_mono_char(n))
            if _d_wheel:
                lbl.bind("<MouseWheel>", _d_wheel)

        if not combat_chars and not other_chars:
            _add_d_hdr("Nenhum personagem detectado ainda")
        else:
            if combat_chars:
                _add_d_hdr("Em combate")
                for cname in combat_chars:
                    _add_d_char(cname)
            if other_chars:
                if combat_chars:
                    tk.Frame(list_d, bg=DIVIDER, height=1).pack(fill="x", padx=6, pady=3)
                _add_d_hdr("Outros conhecidos")
                for cname in other_chars:
                    _add_d_char(cname)

        def _on_drop_focus_out(_ev=None):
            def _chk():
                if app._settings_dropdown_win is not drop:
                    return
                try:
                    foc = app.root.focus_get()
                    if foc is not None and foc.winfo_toplevel() is drop:
                        return
                except Exception:
                    pass
                _close_mono_dropdown()
            tw.after(120, _chk)

        drop.bind("<Escape>", lambda _e: _close_mono_dropdown())
        drop.bind("<FocusOut>", _on_drop_focus_out)

        drop.update_idletasks()
        try:
            rx_d = mono_input_row.winfo_rootx()
            ry_d = mono_input_row.winfo_rooty() + mono_input_row.winfo_height() + 4
            rw_d = max(240, mono_input_row.winfo_width() - 80)
        except Exception:
            rx_d, ry_d, rw_d = win_x + lx, win_y + 220, 260
        dh_d = max(36, drop.winfo_reqheight())
        dx_d = max(4, min(rx_d, scr_w - rw_d - 6))
        dy_d = max(4, min(ry_d, scr_h - dh_d - 8))
        drop.geometry(f"{rw_d}x{dh_d}+{dx_d}+{dy_d}")

        app._set_taskbar_visibility(drop, show=False)
        drop.deiconify()
        drop.attributes("-topmost", True)
        drop.lift()
        drop.focus_force()

    # ==================== COLUNA ESQUERDA — SEÇÃO 1: MODO DE EXIBIÇÃO ====================
    tk.Label(left_col, text="Modo de exibição", bg=BG_SHELL, fg=TXT_PRI, font=FONT_H2, anchor="w").pack(fill="x")
    tk.Label(
        left_col, text="Escolha entre a barra de equipe ou o painel focado por turno.",
        bg=BG_SHELL, fg=TXT_SEC, font=FONT_SM, anchor="w"
    ).pack(fill="x", pady=(1, 10))

    def _on_mode_change():
        app._set_display_mode(display_mode_var.get())
        _update_mono_char_ui()

    mode_seg = SegmentedControl(
        left_col, display_mode_var, command=_on_mode_change,
        width=col_w, mono_available=(app.mono_overlay is not None)
    )
    mode_seg.pack(anchor="w")

    mode_desc_lbl = tk.Label(left_col, text="", bg=BG_SHELL, fg=TXT_MUTED, font=FONT_SM, anchor="w")
    mode_desc_lbl.pack(fill="x", pady=(6, 12))

    # Personagem monitorado
    mono_char_lbl = tk.Label(
        left_col, text="Personagem inicial ou inspeção manual",
        bg=BG_SHELL, fg=TXT_PRI, font=FONT_BODY_SB, anchor="w"
    )
    mono_char_lbl.pack(fill="x", pady=(0, 5))

    mono_input_row = tk.Frame(left_col, bg=BG_SHELL)
    mono_input_row.pack(fill="x")

    mono_input = RoundedInput(
        mono_input_row, mono_char_var, width=col_w - 114, height=32,
        placeholder="Nome do personagem...", on_return=_apply_mono_char
    )
    mono_input.pack(side="left")

    mono_pick_btn = RoundedButton(
        mono_input_row, icon="chevron", command=_toggle_mono_dropdown,
        width=32, height=32, radius=8,
        bg_parent=BG_SHELL, fill=BG_SURFACE, hover_fill=BG_SURFACE_HOVER,
        disabled_fill="#151923", fg=GOLD, outline=BORDER_INPUT, hover_outline=GOLD
    )
    mono_pick_btn.pack(side="left", padx=(6, 0))

    mono_save_btn = RoundedButton(
        mono_input_row, text="Aplicar", command=lambda: _apply_mono_char(),
        width=70, height=32, radius=8,
        bg_parent=BG_SHELL, fill=GREEN, hover_fill=GREEN_HOVER
    )
    mono_save_btn.pack(side="left", padx=(6, 0))

    # Troca automática por turno (Heróis)
    auto_hdr = tk.Frame(left_col, bg=BG_SHELL)
    auto_hdr.pack(fill="x", pady=(14, 4))

    auto_txt_box = tk.Frame(auto_hdr, bg=BG_SHELL)
    auto_txt_box.pack(side="left", fill="x", expand=True)
    auto_title_lbl = tk.Label(
        auto_txt_box, text="Troca automática por turno (Heróis)",
        bg=BG_SHELL, fg=TXT_PRI, font=FONT_BODY_SB, anchor="w"
    )
    auto_title_lbl.pack(fill="x")
    mono_heroes_status_lbl = tk.Label(
        auto_txt_box, text="", bg=BG_SHELL, fg=GREEN_TXT, font=FONT_SM, anchor="w"
    )
    mono_heroes_status_lbl.pack(fill="x")

    def _on_mono_auto_toggle():
        app._on_mono_auto_switch_changed(bool(mono_auto_var.get()))
        _update_mono_char_ui()

    auto_switch = ToggleSwitch(auto_hdr, mono_auto_var, command=_on_mono_auto_toggle)
    auto_switch.pack(side="right", pady=2)

    # Área interativa de chips de Heróis (altura estável para manter simetria)
    heroes_box = tk.Frame(left_col, bg=BG_SHELL, height=64)
    heroes_box.pack(fill="x", pady=(2, 0))
    heroes_box.pack_propagate(False)

    hero_add_open = {"open": False}
    new_hero_var = tk.StringVar()

    def _get_known_hero_candidates():
        combat_c, other_c = app._get_mono_selectable_chars()
        ordered = []
        seen = set()
        for cname in list(combat_c) + sorted(app.mono_hero_chars) + list(other_c):
            cn = str(cname).strip()
            if cn and cn not in seen:
                seen.add(cn)
                ordered.append(cn)
        return ordered

    def _toggle_hero_char(n: str):
        updated = set(app.mono_hero_chars)
        if n in updated:
            updated.discard(n)
        else:
            updated.add(n)
        app._on_mono_hero_chars_changed(updated)
        refresh_hero_list()

    def _add_hero_char():
        name = new_hero_var.get().strip()
        if not name:
            hero_add_open["open"] = False
            refresh_hero_list()
            return
        new_hero_var.set("")
        hero_add_open["open"] = False
        updated = set(app.mono_hero_chars)
        updated.add(name)
        app._on_mono_hero_chars_changed(updated)
        refresh_hero_list()

    def _make_hero_chip(parent_row, text, selected, enabled, on_click, is_add=False):
        pad_l = 22 if selected else 10
        est_w = max(56, len(text) * 7 + pad_l + 10)
        chip = tk.Canvas(
            parent_row, width=est_w, height=25, bg=BG_SHELL,
            highlightthickness=0, bd=0, cursor="hand2" if enabled else "arrow"
        )
        hov = {"on": False}

        def draw():
            chip.delete("all")
            if is_add:
                bg_c = BG_SURFACE_HOVER if (hov["on"] and enabled) else BG_SURFACE
                out_c = GOLD if (hov["on"] and enabled) else (BORDER_INPUT if enabled else DIVIDER)
                fg_c = GOLD if enabled else TXT_DISABLED
            elif selected:
                bg_c = "#1f4234" if (hov["on"] and enabled) else (GREEN_CHIP_BG if enabled else "#171c26")
                out_c = GREEN_TXT if (hov["on"] and enabled) else (GREEN_CHIP_BORDER if enabled else DIVIDER)
                fg_c = GREEN_TXT if enabled else TXT_DISABLED
            else:
                bg_c = BG_SURFACE if (hov["on"] and enabled) else BG_WELL
                out_c = BORDER_INPUT if enabled else DIVIDER
                fg_c = (TXT_PRI if hov["on"] else TXT_SEC) if enabled else TXT_DISABLED

            _draw_rounded_rect_canvas(chip, 1, 1, est_w - 1, 24, 11, fill=bg_c, outline=out_c, width=1)
            if selected:
                chip.create_line(9, 12.5, 12, 15.5, 17, 9.5, fill=fg_c, width=1.8, capstyle="round", joinstyle="round")
                chip.create_text(22, 12.5, text=text, fill=fg_c, font=FONT_SM_SB, anchor="w")
            else:
                chip.create_text(est_w / 2, 12.5, text=text, fill=fg_c, font=FONT_SM_SB, anchor="center")

        if enabled:
            chip.bind("<Enter>", lambda _e: (hov.__setitem__("on", True), draw()))
            chip.bind("<Leave>", lambda _e: (hov.__setitem__("on", False), draw()))
            chip.bind("<Button-1>", lambda _e: on_click())
        draw()
        return chip, est_w

    def refresh_hero_list():
        for w in heroes_box.winfo_children():
            w.destroy()

        is_mono = (display_mode_var.get() == "monoconta" and app.mono_overlay is not None)
        is_auto = bool(mono_auto_var.get())
        active_h = is_mono and is_auto
        n_sel = len(app.mono_hero_chars)

        if not is_mono:
            mono_heroes_status_lbl.config(text="Disponível no Modo Foco", fg=TXT_DISABLED)
        elif not is_auto:
            mono_heroes_status_lbl.config(text="Desativada · monitora apenas o personagem acima", fg=TXT_MUTED)
        elif n_sel > 0:
            mono_heroes_status_lbl.config(
                text=f"Filtro ativo ({n_sel} {'herói' if n_sel == 1 else 'heróis'}) · alterna só entre marcados",
                fg=GREEN_TXT,
            )
        else:
            mono_heroes_status_lbl.config(
                text="Sem filtro · acompanha automaticamente o aliado do turno",
                fg=GREEN_TXT,
            )

        # Inline add input quando usuário clica "+ Adicionar"
        if hero_add_open["open"] and active_h:
            add_r = tk.Frame(heroes_box, bg=BG_SHELL)
            add_r.pack(fill="x", pady=(4, 2))
            hi = RoundedInput(
                add_r, new_hero_var, width=col_w - 134, height=30,
                placeholder="Nome do herói...", on_return=_add_hero_char
            )
            hi.pack(side="left")
            RoundedButton(
                add_r, text="OK", command=_add_hero_char, width=54, height=30, radius=8,
                bg_parent=BG_SHELL, fill=GREEN, hover_fill=GREEN_HOVER
            ).pack(side="left", padx=(6, 0))
            RoundedButton(
                add_r, text="Cancelar",
                command=lambda: (hero_add_open.__setitem__("open", False), refresh_hero_list()),
                width=68, height=30, radius=8,
                bg_parent=BG_SHELL, fill=BG_SURFACE, hover_fill=BG_SURFACE_HOVER,
                fg=TXT_SEC, outline=BORDER_INPUT
            ).pack(side="left", padx=(6, 0))
            hi.entry.focus_set()
            return

        candidates = _get_known_hero_candidates()
        row1 = tk.Frame(heroes_box, bg=BG_SHELL)
        row1.pack(fill="x", pady=(2, 4))
        row2 = tk.Frame(heroes_box, bg=BG_SHELL)
        row2.pack(fill="x")

        cur_row = row1
        used_w = 0
        max_w = col_w
        shown = 0

        for cname in candidates:
            is_sel = (cname in app.mono_hero_chars)
            est_w = max(56, len(cname) * 7 + (22 if is_sel else 10) + 10)
            if used_w + est_w + 6 > max_w:
                if cur_row is row1:
                    cur_row = row2
                    used_w = 0
                else:
                    break
            chip, cw = _make_hero_chip(
                cur_row, cname, selected=is_sel, enabled=active_h,
                on_click=lambda n=cname: _toggle_hero_char(n)
            )
            chip.pack(side="left", padx=(0, 6))
            used_w += cw + 6
            shown += 1

        # Chip "+ Adicionar" sempre acessível
        add_est = 86
        if used_w + add_est > max_w and cur_row is row1:
            cur_row = row2
        add_chip, _ = _make_hero_chip(
            cur_row, "+ Adicionar", selected=False, enabled=active_h,
            on_click=lambda: (hero_add_open.__setitem__("open", True), refresh_hero_list()),
            is_add=True
        )
        add_chip.pack(side="left")

    # Modo Só Skills (oculta contador de dano do topo em combate)
    sk_only_hdr = tk.Frame(left_col, bg=BG_SHELL)
    sk_only_hdr.pack(fill="x", pady=(6, 0))

    sk_only_txt = tk.Frame(sk_only_hdr, bg=BG_SHELL)
    sk_only_txt.pack(side="left", fill="x", expand=True)
    sk_only_title_lbl = tk.Label(
        sk_only_txt, text="Modo Só Skills (ocultar topo)",
        bg=BG_SHELL, fg=TXT_PRI, font=FONT_BODY_SB, anchor="w"
    )
    sk_only_title_lbl.pack(fill="x")
    sk_only_desc_lbl = tk.Label(
        sk_only_txt, text="Exibe apenas os cards de turno em combate.",
        bg=BG_SHELL, fg=TXT_MUTED, font=FONT_SM, anchor="w"
    )
    sk_only_desc_lbl.pack(fill="x")

    def _on_mono_skills_only_toggle():
        cb = getattr(app, "_on_mono_skills_only_changed", None)
        if cb:
            cb(bool(mono_skills_only_var.get()))
        _update_mono_char_ui()

    sk_only_switch = ToggleSwitch(sk_only_hdr, mono_skills_only_var, command=_on_mono_skills_only_toggle)
    sk_only_switch.pack(side="right", pady=2)

    # Divisória horizontal esquerda
    tk.Frame(left_col, bg=DIVIDER, height=1).pack(fill="x", pady=(8, 12))

    # ==================== COLUNA ESQUERDA — SEÇÃO 2: APARÊNCIA E SISTEMA ====================
    tk.Label(left_col, text="Aparência e sistema", bg=BG_SHELL, fg=TXT_PRI, font=FONT_H2, anchor="w").pack(fill="x", pady=(0, 8))

    # Slot adaptativo de sliders (2 sliders ativos por modo, sem controles mortos!)
    sliders_slot = tk.Frame(left_col, bg=BG_SHELL, height=96)
    sliders_slot.pack(fill="x", pady=(0, 6))
    sliders_slot.pack_propagate(False)

    classic_scale_var = getattr(app, "classic_scale_var", None)
    if classic_scale_var is None:
        classic_scale_var = tk.IntVar(value=int(getattr(app, "classic_scale_percent", 100)))
    mono_scale_var = getattr(app, "mono_scale_var", None)
    if mono_scale_var is None:
        mono_scale_var = tk.IntVar(value=int(getattr(app, "mono_scale_percent", 100)))
    rail_scale_var = getattr(app, "mono_party_rail_scale_var", None)
    if rail_scale_var is None:
        rail_scale_var = tk.IntVar(value=int(getattr(app, "mono_party_rail_scale_percent", 100)))

    # --- Sliders do Modo Padrão (Opacidade + Tamanho Modo Padrão) ---
    classic_sliders_frame = tk.Frame(sliders_slot, bg=BG_SHELL)

    op_hdr = tk.Frame(classic_sliders_frame, bg=BG_SHELL)
    op_hdr.pack(fill="x")
    tk.Label(op_hdr, text="Opacidade do fundo (Modo Padrão)", bg=BG_SHELL, fg=TXT_SEC, font=FONT_BODY_SB, anchor="w").pack(side="left")
    opacity_val_lbl = tk.Label(op_hdr, text=f"{int(app.opacity_var.get())}%", bg=BG_SHELL, fg=GOLD, font=FONT_BODY_SB, anchor="e")
    opacity_val_lbl.pack(side="right")

    def _on_opacity_slider(val: int):
        opacity_val_lbl.config(text=f"{int(val)}%")
        app._on_opacity_change(val)

    opacity_slider = GoldenSlider(classic_sliders_frame, app.opacity_var, command=_on_opacity_slider, width=col_w, min_val=10, max_val=100, step=1)
    opacity_slider.pack(anchor="w", pady=(3, 8))

    cs_hdr = tk.Frame(classic_sliders_frame, bg=BG_SHELL)
    cs_hdr.pack(fill="x")
    tk.Label(cs_hdr, text="Tamanho do Modo Padrão (75% a 150%)", bg=BG_SHELL, fg=TXT_SEC, font=FONT_BODY_SB, anchor="w").pack(side="left")
    classic_scale_val_lbl = tk.Label(cs_hdr, text=f"{int(classic_scale_var.get())}%", bg=BG_SHELL, fg=GOLD, font=FONT_BODY_SB, anchor="e")
    classic_scale_val_lbl.pack(side="right")

    def _on_classic_scale_slider(val: int):
        classic_scale_val_lbl.config(text=f"{int(val)}%")
        cb = getattr(app, "_on_classic_scale_changed", None)
        if cb:
            cb(val)

    classic_scale_slider = GoldenSlider(
        classic_sliders_frame, classic_scale_var, command=_on_classic_scale_slider,
        width=col_w, min_val=75, max_val=150, step=5, default_mark=100
    )
    classic_scale_slider.pack(anchor="w", pady=(3, 0))

    # --- Sliders do Modo Foco (Tamanho Modo Foco direita + Tamanho Barra Lateral esquerda) ---
    mono_sliders_frame = tk.Frame(sliders_slot, bg=BG_SHELL)

    ms_hdr = tk.Frame(mono_sliders_frame, bg=BG_SHELL)
    ms_hdr.pack(fill="x")
    tk.Label(ms_hdr, text="Tamanho do Modo Foco · direita (75% a 150%)", bg=BG_SHELL, fg=TXT_SEC, font=FONT_BODY_SB, anchor="w").pack(side="left")
    mono_scale_val_lbl = tk.Label(ms_hdr, text=f"{int(mono_scale_var.get())}%", bg=BG_SHELL, fg=GOLD, font=FONT_BODY_SB, anchor="e")
    mono_scale_val_lbl.pack(side="right")

    def _on_mono_scale_slider(val: int):
        mono_scale_val_lbl.config(text=f"{int(val)}%")
        cb = getattr(app, "_on_mono_scale_changed", None)
        if cb:
            cb(val)

    mono_scale_slider = GoldenSlider(
        mono_sliders_frame, mono_scale_var, command=_on_mono_scale_slider,
        width=col_w, min_val=75, max_val=150, step=5, default_mark=100
    )
    mono_scale_slider.pack(anchor="w", pady=(3, 8))

    rs_hdr = tk.Frame(mono_sliders_frame, bg=BG_SHELL)
    rs_hdr.pack(fill="x")
    tk.Label(rs_hdr, text="Tamanho da Barra Lateral · esquerda (75% a 150%)", bg=BG_SHELL, fg=TXT_SEC, font=FONT_BODY_SB, anchor="w").pack(side="left")
    rail_scale_val_lbl = tk.Label(rs_hdr, text=f"{int(rail_scale_var.get())}%", bg=BG_SHELL, fg=GOLD, font=FONT_BODY_SB, anchor="e")
    rail_scale_val_lbl.pack(side="right")

    def _on_rail_scale_slider(val: int):
        rail_scale_val_lbl.config(text=f"{int(val)}%")
        cb = getattr(app, "_on_mono_party_rail_scale_changed", None)
        if cb:
            cb(val)

    rail_scale_slider = GoldenSlider(
        mono_sliders_frame, rail_scale_var, command=_on_rail_scale_slider,
        width=col_w, min_val=75, max_val=150, step=5, default_mark=100
    )
    rail_scale_slider.pack(anchor="w", pady=(3, 0))

    # Atalho de click-through com captura interativa
    hk_hdr = tk.Frame(left_col, bg=BG_SHELL)
    hk_hdr.pack(fill="x", pady=(0, 2))
    tk.Label(hk_hdr, text="Atalho de click-through", bg=BG_SHELL, fg=TXT_SEC, font=FONT_BODY_SB, anchor="w").pack(side="left")
    hk_feedback_lbl = tk.Label(hk_hdr, text="", bg=BG_SHELL, fg=GREEN_TXT, font=FONT_SM, anchor="e")
    hk_feedback_lbl.pack(side="right")
    tk.Label(
        left_col,
        text="Trava o painel para clicar através dele no jogo.",
        bg=BG_SHELL, fg=TXT_MUTED, font=FONT_SM, anchor="w",
    ).pack(fill="x", pady=(0, 4))

    hk_row = tk.Frame(left_col, bg=BG_SHELL)
    hk_row.pack(fill="x", pady=(0, 10))

    capture_state = {"target": None}  # None | "clickthrough" | "dashboard"

    def _stop_capture():
        capture_state["target"] = None
        try:
            tw.unbind("<KeyPress>")
        except Exception:
            pass
        hk_cap_btn.set_text("Capturar", fg=TXT_PRI, outline=BORDER_INPUT)
        dash_hk_cap_btn.set_text("Capturar", fg=TXT_PRI, outline=BORDER_INPUT)

    def _save_hotkey_manual():
        if capture_state["target"] == "clickthrough":
            _stop_capture()
        app._update_custom_hotkey()
        hk_feedback_lbl.config(text="Atalho salvo", fg=GREEN_TXT)
        tw.after(1800, lambda: tw.winfo_exists() and hk_feedback_lbl.config(text=""))

    hk_input = RoundedInput(
        hk_row, app.hotkey_var, width=col_w - 94, height=30,
        placeholder="Ex.: ctrl+f12", fg=GOLD, font=FONT_BODY_SB, on_return=_save_hotkey_manual
    )
    hk_input.pack(side="left")

    def _on_capture_key(ev):
        target = capture_state["target"]
        if not target:
            return
        fb_lbl = hk_feedback_lbl if target == "clickthrough" else dash_hk_feedback_lbl
        if getattr(ev, "keysym", "") == "Escape":
            _stop_capture()
            fb_lbl.config(text="Captura cancelada", fg=TXT_MUTED)
            tw.after(1400, lambda: tw.winfo_exists() and fb_lbl.config(text=""))
            return "break"
        combo = _format_tk_key_event(ev)
        if not combo:
            return "break"
        _stop_capture()
        if target == "clickthrough":
            app.hotkey_var.set(combo)
            app._update_custom_hotkey()
        else:
            app.dashboard_hotkey_var.set(combo)
            app._update_dashboard_hotkey()
        fb_lbl.config(text=f"Salvo: {combo}", fg=GREEN_TXT)
        tw.after(2000, lambda: tw.winfo_exists() and fb_lbl.config(text=""))
        return "break"

    def _toggle_capture(target="clickthrough"):
        if capture_state["target"] == target:
            _stop_capture()
            return
        if capture_state["target"] is not None:
            _stop_capture()
        capture_state["target"] = target
        btn = hk_cap_btn if target == "clickthrough" else dash_hk_cap_btn
        fb_lbl = hk_feedback_lbl if target == "clickthrough" else dash_hk_feedback_lbl
        btn.set_text("Pressione...", fg=GOLD, outline=GOLD)
        fb_lbl.config(text="Aperte a combinação (Esc cancela)", fg=GOLD)
        tw.focus_force()
        tw.bind("<KeyPress>", _on_capture_key)

    hk_cap_btn = RoundedButton(
        hk_row, text="Capturar", command=lambda: _toggle_capture("clickthrough"),
        width=86, height=30, radius=8,
        bg_parent=BG_SHELL, fill=BG_SURFACE, hover_fill=BG_SURFACE_HOVER,
        fg=TXT_PRI, outline=BORDER_INPUT, hover_outline=GOLD
    )
    hk_cap_btn.pack(side="left", padx=(8, 0))

    # Atalho da Dashboard com captura interativa
    dash_hk_hdr = tk.Frame(left_col, bg=BG_SHELL)
    dash_hk_hdr.pack(fill="x", pady=(0, 4))
    tk.Label(dash_hk_hdr, text="Atalho da Dashboard", bg=BG_SHELL, fg=TXT_SEC, font=FONT_BODY_SB, anchor="w").pack(side="left")
    dash_hk_feedback_lbl = tk.Label(dash_hk_hdr, text="", bg=BG_SHELL, fg=GREEN_TXT, font=FONT_SM, anchor="e")
    dash_hk_feedback_lbl.pack(side="right")

    dash_hk_row = tk.Frame(left_col, bg=BG_SHELL)
    dash_hk_row.pack(fill="x", pady=(0, 10))

    if not hasattr(app, "dashboard_hotkey_var"):
        app.dashboard_hotkey_var = tk.StringVar(value="ctrl+f11")

    def _save_dash_hotkey_manual():
        if capture_state["target"] == "dashboard":
            _stop_capture()
        if hasattr(app, "_update_dashboard_hotkey"):
            app._update_dashboard_hotkey()
        dash_hk_feedback_lbl.config(text="Atalho salvo", fg=GREEN_TXT)
        tw.after(1800, lambda: tw.winfo_exists() and dash_hk_feedback_lbl.config(text=""))

    dash_hk_input = RoundedInput(
        dash_hk_row, app.dashboard_hotkey_var, width=col_w - 94, height=30,
        placeholder="Ex.: ctrl+f11", fg=GOLD, font=FONT_BODY_SB, on_return=_save_dash_hotkey_manual
    )
    dash_hk_input.pack(side="left")

    dash_hk_cap_btn = RoundedButton(
        dash_hk_row, text="Capturar", command=lambda: _toggle_capture("dashboard"),
        width=86, height=30, radius=8,
        bg_parent=BG_SHELL, fill=BG_SURFACE, hover_fill=BG_SURFACE_HOVER,
        fg=TXT_PRI, outline=BORDER_INPUT, hover_outline=GOLD
    )
    dash_hk_cap_btn.pack(side="left", padx=(8, 0))

    # Pasta do log
    log_hdr = tk.Frame(left_col, bg=BG_SHELL)
    log_hdr.pack(fill="x", pady=(0, 5))
    tk.Label(log_hdr, text="Pasta do log (wakfu.log)", bg=BG_SHELL, fg=TXT_SEC, font=FONT_BODY_SB, anchor="w").pack(side="left")
    log_status_lbl = tk.Label(log_hdr, text="", bg=BG_SHELL, fg=TXT_MUTED, font=FONT_SM, anchor="e")
    log_status_lbl.pack(side="right")

    log_row = tk.Frame(left_col, bg=BG_SHELL)
    log_row.pack(fill="x")

    _last_committed_log = {"val": str(app.log_path_var.get() or "").strip()}

    def _check_log_exists(raw_path: str) -> bool:
        p = str(raw_path or "").strip().strip('"').strip("'").strip()
        if not p:
            return False
        p = os.path.normpath(os.path.expandvars(p))
        if os.path.isfile(p):
            return True
        if os.path.isdir(p):
            if os.path.isfile(os.path.join(p, "wakfu.log")):
                return True
            if os.path.isfile(os.path.join(p, "logs", "wakfu.log")):
                return True
        return False

    def _refresh_log_status():
        cur_p = str(app.log_path_var.get() or "").strip()
        if _check_log_exists(cur_p):
            log_status_lbl.config(text="✓ wakfu.log encontrado", fg=GREEN_TXT)
        else:
            log_status_lbl.config(text="✗ wakfu.log não encontrado", fg=CORAL)

    def _commit_log_path(force_reparse: bool = False):
        cleaned = str(app.log_path_var.get() or "").strip().strip('"').strip("'").strip()
        if cleaned != app.log_path_var.get():
            app.log_path_var.set(cleaned)
        changed = (cleaned != _last_committed_log["val"])
        if changed or force_reparse:
            _last_committed_log["val"] = cleaned
            app._save_config()
            if hasattr(app, "tailer") and app.tailer is not None:
                app.tailer.request_reparse()
        _refresh_log_status()

    _log_commit_cb["fn"] = _commit_log_path

    log_input = RoundedInput(
        log_row, app.log_path_var, width=col_w - 44, height=30,
        placeholder="Caminho da pasta gamesLogs\\wakfu...", fg=TXT_SEC, font=FONT_SM,
        on_return=lambda: _commit_log_path(force_reparse=True)
    )
    log_input.pack(side="left")
    log_input.entry.bind("<FocusOut>", lambda _e: _commit_log_path(force_reparse=False), add="+")

    def _choose_log_dir():
        app._choose_path(tw)
        _last_committed_log["val"] = str(app.log_path_var.get() or "").strip()
        _refresh_log_status()

    RoundedButton(
        log_row, text="...", command=_choose_log_dir,
        width=36, height=30, radius=8,
        bg_parent=BG_SHELL, fill=BG_SURFACE, hover_fill=BG_SURFACE_HOVER,
        fg=GOLD, outline=BORDER_INPUT, hover_outline=GOLD
    ).pack(side="left", padx=(8, 0))
    _refresh_log_status()

    # ==================== COLUNA DIREITA — SEÇÃO 3: COMPANHEIROS (IA) ====================
    tk.Label(right_col, text="Companheiros (IA)", bg=BG_SHELL, fg=TXT_PRI, font=FONT_H2, anchor="w").pack(fill="x")
    tk.Label(
        right_col, text="Heróis da conta são detectados automaticamente pelo jogo.",
        bg=BG_SHELL, fg=TXT_SEC, font=FONT_SM, anchor="w"
    ).pack(fill="x", pady=(1, 10))

    comp_add_row = tk.Frame(right_col, bg=BG_SHELL)
    comp_add_row.pack(fill="x", pady=(0, 8))
    new_char_var = tk.StringVar()

    def _add_companion():
        name = new_char_var.get().strip()
        if not name:
            return
        app.included_chars.add(name)
        app.roster.add(name)
        new_char_var.set("")
        app._save_config()
        app._last_state_hash = None
        refresh_comp_list()
        refresh_hero_list()

    RoundedInput(
        comp_add_row, new_char_var, width=col_w - 92, height=32,
        placeholder="Nome do companheiro...", on_return=_add_companion
    ).pack(side="left")

    RoundedButton(
        comp_add_row, text="Adicionar", command=_add_companion,
        width=84, height=32, radius=8,
        bg_parent=BG_SHELL, fill=GREEN, hover_fill=GREEN_HOVER
    ).pack(side="left", padx=(8, 0))

    comp_list_h = max(142, win_h - HEADER_H - FOOTER_H - 382)
    comp_list = CleanScrollList(right_col, width=col_w, height=comp_list_h)
    comp_list.pack(anchor="w")

    def _toggle_companion(n: str, checked: bool):
        if checked:
            app.included_chars.add(n)
        else:
            app.included_chars.discard(n)
        app._save_config()
        app._last_state_hash = None

    def _remove_companion(n: str):
        app.roster.discard(n)
        app.included_chars.discard(n)
        app._save_config()
        app._last_state_hash = None
        refresh_comp_list()
        refresh_hero_list()

    def refresh_comp_list():
        comp_list.clear()
        names = sorted(app.roster)
        if not names:
            comp_list.add_empty("Nenhum companheiro cadastrado ainda.")
            return
        for cname in names:
            comp_list.add_row(
                cname,
                checked=(cname in app.included_chars),
                on_toggle=_toggle_companion,
                on_remove=_remove_companion,
            )

    # Divisória horizontal direita
    tk.Frame(right_col, bg=DIVIDER, height=1).pack(fill="x", pady=(18, 16))

    # ==================== COLUNA DIREITA — SEÇÃO 4: DASHBOARD E HISTÓRICO ====================
    tk.Label(right_col, text="Dashboard e histórico", bg=BG_SHELL, fg=TXT_PRI, font=FONT_H2, anchor="w").pack(fill="x", pady=(0, 6))
    tk.Label(
        right_col,
        text="Todos os combates são salvos automaticamente no histórico local (últimas 100 lutas + fixadas), com elementos em %, origem do dano, telemetria por turno, feitiços, alvos e filtros de monstros ignorados.",
        bg=BG_SHELL, fg=TXT_SEC, font=FONT_SM, anchor="w", justify="left", wraplength=col_w - 6
    ).pack(fill="x", pady=(0, 14))

    def _open_dash_from_settings():
        fn = getattr(app, "_open_dashboard", None)
        if callable(fn):
            fn()

    dash_actions_row = tk.Frame(right_col, bg=BG_SHELL)
    dash_actions_row.pack(fill="x", anchor="w")

    RoundedButton(
        dash_actions_row, text="Abrir Dashboard", command=_open_dash_from_settings,
        width=168, height=34, radius=8,
        bg_parent=BG_SHELL, fill="#242014", hover_fill="#332c19",
        outline=GOLD, hover_outline=GOLD_LIGHT, fg=GOLD_LIGHT
    ).pack(side="left")

    update_checking = {"busy": False}

    def _on_check_updates_click():
        if update_checking["busy"]:
            return
        fn = getattr(app, "_check_for_updates_manual", None)
        if not callable(fn):
            return
        update_checking["busy"] = True
        check_upd_btn.set_enabled(False)
        update_status_lbl.config(text="Verificando atualizações...", fg=TXT_MUTED)

        def _done(status, ver):
            update_checking["busy"] = False
            try:
                if not tw.winfo_exists():
                    return
                check_upd_btn.set_enabled(True)
                if status == "available":
                    update_status_lbl.config(text=f"Nova versão v{str(ver).lstrip('vV')} disponível!", fg=GOLD_LIGHT)
                elif status == "up_to_date":
                    update_status_lbl.config(text=f"Você já está na versão mais recente (v{app_version}).", fg=GREEN_TXT)
                else:
                    update_status_lbl.config(text="Não foi possível verificar agora. Tente novamente.", fg=CORAL)
            except Exception:
                pass

        fn(on_result=_done)

    check_upd_btn = RoundedButton(
        dash_actions_row, text="Verificar atualizações", command=_on_check_updates_click,
        width=172, height=34, radius=8,
        bg_parent=BG_SHELL, fill=BG_SURFACE, hover_fill=BG_SURFACE_HOVER,
        fg=TXT_PRI, outline=BORDER_INPUT, hover_outline=GOLD
    )
    check_upd_btn.pack(side="left", padx=(10, 0))

    update_status_lbl = tk.Label(
        right_col, text="", bg=BG_SHELL, fg=TXT_MUTED, font=FONT_SM, anchor="w"
    )
    update_status_lbl.pack(fill="x", pady=(8, 0))

    # ==================== SINCRONIZAÇÃO DE MODO / HERÓIS / OPACIDADE ====================
    def _update_mono_char_ui():
        is_mono = (display_mode_var.get() == "monoconta" and app.mono_overlay is not None)
        is_auto = bool(mono_auto_var.get())
        mode_seg.sync()
        auto_switch.set_enabled(is_mono)
        auto_switch.sync()
        sk_only_switch.set_enabled(is_mono)
        sk_only_switch.sync()

        if is_mono:
            mode_desc_lbl.config(text="Exibe ícones por turno, recorde pessoal e opacidade automática em luta.")
            mono_char_lbl.config(
                text="Personagem inicial ou inspeção manual" if is_auto else "Personagem monitorado (obrigatório)",
                fg=TXT_PRI
            )
            auto_title_lbl.config(fg=TXT_PRI)
            sk_only_title_lbl.config(fg=TXT_PRI)
            sk_only_desc_lbl.config(
                text="Ativo · exibe só os cards de turno (arraste pelos cards)."
                if bool(mono_skills_only_var.get())
                else "Exibe apenas os cards de turno em combate.",
                fg=GREEN_TXT if bool(mono_skills_only_var.get()) else TXT_MUTED,
            )
        else:
            mode_desc_lbl.config(text="Mostra até 6 aliados em barras de equipe, MVP e aba Detalhes.")
            mono_char_lbl.config(text="Personagem monitorado (exclusivo do Modo Foco)", fg=TXT_DISABLED)
            auto_title_lbl.config(fg=TXT_DISABLED)
            sk_only_title_lbl.config(fg=TXT_DISABLED)
            sk_only_desc_lbl.config(text="Disponível no Modo Foco", fg=TXT_DISABLED)

        mono_input.set_enabled(is_mono)
        mono_pick_btn.set_enabled(is_mono)
        mono_save_btn.set_enabled(is_mono)
        if not (is_mono and is_auto):
            hero_add_open["open"] = False
        refresh_hero_list()

        if is_mono:
            app.opacity_var.set(100)
            if classic_sliders_frame.winfo_ismapped():
                classic_sliders_frame.pack_forget()
            if not mono_sliders_frame.winfo_ismapped():
                mono_sliders_frame.pack(fill="both", expand=True)
            mono_scale_var.set(int(getattr(app, "mono_scale_percent", 100)))
            rail_scale_var.set(int(getattr(app, "mono_party_rail_scale_percent", 100)))
            mono_scale_val_lbl.config(text=f"{int(mono_scale_var.get())}%")
            rail_scale_val_lbl.config(text=f"{int(rail_scale_var.get())}%")
            mono_scale_slider.sync()
            rail_scale_slider.sync()
        else:
            app.opacity_var.set(app.classic_opacity_percent)
            if mono_sliders_frame.winfo_ismapped():
                mono_sliders_frame.pack_forget()
            if not classic_sliders_frame.winfo_ismapped():
                classic_sliders_frame.pack(fill="both", expand=True)
            opacity_val_lbl.config(text=f"{int(app.classic_opacity_percent)}%")
            opacity_slider.sync()
            classic_scale_var.set(int(getattr(app, "classic_scale_percent", 100)))
            classic_scale_val_lbl.config(text=f"{int(classic_scale_var.get())}%")
            classic_scale_slider.sync()

    def _sync_settings_mode_external(new_mode: str):
        if display_mode_var.get() != new_mode:
            display_mode_var.set(new_mode)
        _update_mono_char_ui()

    def _sync_settings_mono_heroes_external():
        if bool(mono_auto_var.get()) != bool(app.mono_auto_switch):
            mono_auto_var.set(bool(app.mono_auto_switch))
        cur_sk = bool(getattr(app, "mono_skills_only", False))
        if bool(mono_skills_only_var.get()) != cur_sk:
            mono_skills_only_var.set(cur_sk)
        _update_mono_char_ui()

    app._settings_sync_mode_fn = _sync_settings_mode_external
    app._settings_sync_mono_heroes_fn = _sync_settings_mono_heroes_external

    def _on_settings_destroy(ev):
        if ev.widget is tw:
            _close_mono_dropdown()
            app._settings_sync_mode_fn = None
            app._settings_sync_mono_heroes_fn = None

    tw.bind("<Destroy>", _on_settings_destroy)
    tw.bind("<Escape>", lambda _e: None if capture_state["listening"] else _close_settings())

    # ==================== RENDER INICIAL E EXIBIÇÃO SEM BARRA DE TAREFAS ====================
    _update_mono_char_ui()
    refresh_comp_list()

    tw.update_idletasks()
    app._set_taskbar_visibility(tw, show=False)
    tw.deiconify()
    tw.update_idletasks()
    app._set_taskbar_visibility(tw, show=False)
    tw.attributes("-topmost", True)
    tw.lift()
    tw.focus_force()
    tw.after(50, lambda: tw.winfo_exists() and (tw.attributes("-topmost", True), tw.lift(), tw.focus_force()))
