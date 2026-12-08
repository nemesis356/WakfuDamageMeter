"""
Modo Monoconta - Módulo Visual Isolado para o Wakfu Damage Meter
================================================================
- Arquitetura estritamente desacoplada: zero leitura de log ou regras de parsing.
- Consome apenas snapshots estruturados (dano por turno, por magia, por alvo e hits) entregues pelo motor.
- Proporções calibradas diretamente a partir do overlay de referência em 1920x1080 (1080p),
  com escala responsiva automática para a resolução da tela do usuário (720p, 900p, 1080p, 1440p, 4K).
- Renderização RGBA 32-bit com transparência real por pixel (Win32 UpdateLayeredWindow + fallback Canvas):
  * Cantos arredondados com anti-aliasing real, sombras suaves (box-shadow / text-shadow) e efeito
    sutil de blur/fade nos ícones durante a atualização de hits.
  * Mini-card "RECORDE A BATER" discreto no canto superior direito (persistido em JSON por personagem).
  * Cabeçalho limpo em fonte sans-serif: delta flutuante (+dano), total acumulado branco/creme,
    subtítulo "Dano", resumo "Em 1 alvo: X · N alvos", barra de progresso fina e linha com % + Recorde
    (sem alerta de "Recorde em perigo").
  * Máximo de 3 cards visíveis (turno atual no topo + 2 últimos turnos logo abaixo), alinhados à
    direita com largura dinâmica, borda lateral fina na cor do badge (T1 dourado, T2 ciano, T3 roxo,
    T4 verde, T5 coral), cabeçalho com "X dano" + "1 alvo : Y" e linha horizontal única de ícones
    quadrados com moldura dourada fina, selo xN e dano compacto abaixo — SEM quebrar linha.
"""

import ctypes
import json
import math
import os
import sys
import time
import tkinter as tk
import unicodedata
from collections import OrderedDict
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps, ImageTk


# ============================== CONSTANTES BASE (REFERÊNCIA 1080p) ==============================

MONO_CHROMA_KEY = "#000001"
MONO_REF_SCREEN_W = 1920.0
MONO_REF_SCREEN_H = 1080.0
MONO_MIN_SCALE = 0.65
MONO_MAX_SCALE = 2.25
MONO_MAX_VISIBLE_TURNS = 3    # Turno atual + 2 últimos turnos
CLASSIC_MAX_VISIBLE_TURNS = 2 # Modo Padrão: turno atual + turno passado

# Dimensões exatas medidas do vídeo de referência escaladas para 1920x1080 (scale = 1.0)
BASE_WINDOW_WIDTH = 396       # Comporta até 10 magias em 30px + margem de sombra sem corte
BASE_RIGHT_PAD = 10
BASE_SHADOW_PAD = 8
BASE_MAX_HEIGHT = 460

BASE_RECORD_BOX_W = 128
BASE_RECORD_BOX_H = 54
BASE_RECORD_BOX_Y = 6
BASE_HEADER_BASE_Y = 50       # Sem caixa escura de recorde (~28px mais compacto + corredor de 26px para o delta flutuante)
BASE_PROG_W = 284
BASE_PROG_H = 9
BASE_CARDS_START_Y = 140      # Direto abaixo de "% / Recorde" (sem alerta de perigo)
BASE_SKILLS_ONLY_TOP_Y = 28   # Faixa transparente discreta para barra de hover sem deslocar os cards
BASE_IDLE_PILL_H = 30         # Pílula compacta unificada fora de combate (45% opacidade)

BASE_CARD_RADIUS = 7
BASE_CARD_GAP = 8
BASE_CARD_HEADER_H = 31
BASE_CARD_PAD_X = 9
BASE_CARD_PAD_BOTTOM = 4
BASE_CARD_MIN_W = 172
BASE_CARD_MAX_W = BASE_WINDOW_WIDTH - (BASE_RIGHT_PAD * 2)  # 376 px em 1080p

BASE_ICON_SIZE = 30
BASE_ICON_MIN_SIZE = 21
BASE_ICON_GAP = 5
BASE_ICON_LABEL_H = 13

# Aliases de compatibilidade (valores base 1080p)
MONO_WINDOW_WIDTH = BASE_WINDOW_WIDTH
MONO_CARD_MAX_W = BASE_CARD_MAX_W
MONO_CARD_MIN_W = BASE_CARD_MIN_W
MONO_CARD_HEADER_H = BASE_CARD_HEADER_H
MONO_CARD_PAD_X = BASE_CARD_PAD_X
MONO_CARD_PAD_BOTTOM = BASE_CARD_PAD_BOTTOM
MONO_ICON_BASE_SIZE = BASE_ICON_SIZE
MONO_ICON_MIN_SIZE = BASE_ICON_MIN_SIZE
MONO_ICON_GAP = BASE_ICON_GAP
MONO_ICON_LABEL_H = BASE_ICON_LABEL_H

# Paleta Obsidian & Gold de alto contraste (mantém exatamente as proporções e fontes 1080p)
MONO_COLOR_CARD_BG = (11, 14, 21, 238)
MONO_COLOR_CARD_BORDER = (108, 120, 142, 205)
MONO_COLOR_RECORD_BG = (11, 13, 19, 240)
MONO_COLOR_RECORD_BORDER = (150, 130, 74, 232)

MONO_COLOR_TEXT_MAIN = (255, 254, 250)
MONO_COLOR_TEXT_WHITE = (254, 253, 248)
MONO_COLOR_TEXT_GOLD = (244, 214, 118)
MONO_COLOR_TEXT_MUTED = (236, 240, 248)
MONO_COLOR_TEXT_SUB = (250, 248, 242)
MONO_COLOR_ICON_FRAME = (248, 224, 144)

# Cores dos turnos fiéis ao vídeo: (cor_accent_RGB, texto_badge_RGB)
TURN_THEMES = (
    ((236, 206, 112), (26, 22, 14)),   # T1 - Dourado suave
    ((136, 222, 238), (14, 28, 34)),   # T2 - Ciano suave
    ((186, 158, 244), (24, 16, 36)),   # T3 - Violeta suave
    ((118, 222, 172), (14, 30, 22)),   # T4 - Esmeralda suave
    ((242, 144, 154), (36, 16, 18)),   # T5 - Coral suave
)

MONO_ACTIVE_ALPHA = 1.0
MONO_IDLE_FADE_ALPHA = 0.45
MONO_ANIM_INTERVAL_MS = 20  # ~50 FPS suaves enquanto animado; 0% CPU em idle

SKILL_ICONS_DIRNAME = "icones_magias"
SKILL_ICONS_JSON_FILENAME = "skill_icons.json"
VALID_ICON_EXTS = (".png", ".jpg", ".jpeg", ".webp")

DEFAULT_SKILL_ICONS_TEMPLATE = {
    "_comentario": "Mapeie o nome exato da magia/efeito em PT-BR (como aparece no log de lutas) para o arquivo dentro da pasta 'icones_magias/'.",
    "_fallback": "default.png",
    "Laguna": "laguna.png",
    "Hidrólise": "hidrolise.png",
    "Gãodra": "gaodra.png",
    "Aurora": "aurora.png",
    "Drosera": "drosera.png",
    "Istmo": "istmo.png",
    "Lúmen": "lumen.png",
    "Furola": "furola.png",
    "Candela": "candela.png",
    "Chuvarada": "chuvarada.png",
    "Aquilão": "aquilao.png",
    "Pirólise": "pirolise.png",
    "Zéfiro": "zefiro.png",
    "Anima": "anima.png",
    "Sangue Fervente": "sangue_fervente.png",
    "Punição": "punicao.png",
    "Estilhaçar": "estilhacar.png",
    "Flamejante": "flamejante.png",
    "Demência": "demencia.png",
    "Fulgurância": "fulgurancia.png",
    "Punho Tatuado": "punho_tatuado.png",
    "Agressão": "agressao.png",
    "Sangue por Sangue": "sangue_por_sangue.png",
    "Conflagração": "conflagracao.png",
    "Bomba Imolante": "bomba_imolante.png",
    "Glifo Flamejante": "glifo_flamejante.png",
    "Contra-Ataque": "contra_ataque.png"
}

FALLBACK_ICON_THEMES = (
    ((28, 60, 104),  (74, 152, 224)),  # Água
    ((102, 42, 24),  (218, 118, 52)),  # Fogo
    ((32, 78, 52),   (94, 186, 124)),  # Terra
    ((68, 42, 104),  (156, 112, 224)), # Stasis
    ((96, 78, 32),   (220, 186, 86)),  # Luz
    ((28, 76, 88),   (86, 190, 206)),  # Ar
)


# ============================== ESCALA RESPONSIVA E FORMATADORES ==============================

def compute_ui_scale(screen_w: int, screen_h: int) -> float:
    """Calcula fator de escala proporcional à tela do usuário tendo 1920x1080 como 1.0."""
    sw = max(640, int(screen_w or MONO_REF_SCREEN_W))
    sh = max(480, int(screen_h or MONO_REF_SCREEN_H))
    raw = min(sw / MONO_REF_SCREEN_W, sh / MONO_REF_SCREEN_H)
    return max(MONO_MIN_SCALE, min(MONO_MAX_SCALE, round(raw, 4)))


def clamp_scale_percent(val) -> int:
    """Normaliza percentual de escala do usuário para 75%..150% em passos de 5%."""
    try:
        iv = int(round(float(val) / 5.0) * 5)
    except (ValueError, TypeError):
        return 100
    return max(75, min(150, iv))


def format_thousands(val: int) -> str:
    n = int(round(val))
    if n == 0:
        return "0"
    return f"{n:,}".replace(",", " ")


def format_thousands_dot(val: int) -> str:
    n = int(round(val))
    if n == 0:
        return "0"
    return f"{n:,}".replace(",", ".")


def format_compact_damage(val: int) -> str:
    """Formato compacto de alta precisão: 702K, 313K, 11.8K, 10.8K, 3.1K, 1.42M, 906."""
    n = max(0, int(round(val)))
    if n >= 10_000_000:
        s = f"{n / 1_000_000:.1f}".rstrip("0").rstrip(".")
        return f"{s}M"
    if n >= 1_000_000:
        s = f"{n / 1_000_000:.2f}".rstrip("0").rstrip(".")
        return f"{s}M"
    if n >= 100_000:
        return f"{int(round(n / 1_000))}K"
    if n >= 1_000:
        s = f"{n / 1_000:.1f}".rstrip("0").rstrip(".")
        return f"{s}K"
    return str(n)


def format_percent_ptbr(pct: float) -> str:
    return f"{pct:.1f} %".replace(".", ",")


def strip_accents_lower(text: str) -> str:
    if not text:
        return ""
    return "".join(
        c for c in unicodedata.normalize("NFD", str(text))
        if unicodedata.category(c) != "Mn"
    ).strip().lower()


def _skill_monogram(skill_name: str) -> str:
    cleaned = "".join(
        c for c in unicodedata.normalize("NFD", str(skill_name or ""))
        if unicodedata.category(c) != "Mn"
    ).strip()
    words = [w for w in cleaned.replace("-", " ").split() if w]
    if not words:
        return "?"
    if len(words) >= 2:
        return (words[0][0] + words[1][0]).upper()
    return words[0][:3].upper()


def _lerp_rgb(c1, c2, t: float):
    t = max(0.0, min(1.0, float(t)))
    return (
        int(round(c1[0] + (c2[0] - c1[0]) * t)),
        int(round(c1[1] + (c2[1] - c1[1]) * t)),
        int(round(c1[2] + (c2[2] - c1[2]) * t)),
    )


def _fast_blur(img: Image.Image, radius: float) -> Image.Image:
    """Aplica GaussianBlur em meia resolução (½x) para raios >= 1.4 em buffers maiores (~4x menos CPU, visual idêntico)."""
    r = float(radius)
    if r <= 0.15:
        return img
    w, h = img.size
    if r >= 1.4 and w >= 32 and h >= 24:
        hw, hh = max(8, w // 2), max(8, h // 2)
        small = img.resize((hw, hh), Image.Resampling.BILINEAR)
        small = small.filter(ImageFilter.GaussianBlur(radius=r * 0.5))
        return small.resize((w, h), Image.Resampling.BILINEAR)
    return img.filter(ImageFilter.GaussianBlur(radius=r))


def _h_gradient_rgba(width: int, height: int, pixels_rgba: list) -> Image.Image:
    """Cria gradiente horizontal RGBA via tira 1px escalada em C (elimina loops draw.line)."""
    w = max(1, int(width))
    h = max(1, int(height))
    strip = Image.new("RGBA", (w, 1))
    strip.putdata(pixels_rgba[:w])
    return strip.resize((w, h), Image.Resampling.NEAREST)


def _v_gradient_rgba(width: int, height: int, pixels_rgba: list) -> Image.Image:
    """Cria gradiente vertical RGBA via tira 1px escalada em C (elimina loops draw.line)."""
    w = max(1, int(width))
    h = max(1, int(height))
    strip = Image.new("RGBA", (1, h))
    strip.putdata(pixels_rgba[:h])
    return strip.resize((w, h), Image.Resampling.NEAREST)


class _FontCache:
    """Resolve e faz cache de fontes sans-serif limpas (Segoe UI no Windows, Lato/Noto no Linux)."""

    _cache = {}
    _resolved_paths = {}

    _CANDIDATES = {
        "ui_black": (
            "seguibl.ttf", "segoeuib.ttf", "arialbd.ttf",
            r"C:\Windows\Fonts\seguibl.ttf",
            r"C:\Windows\Fonts\segoeuib.ttf",
            r"C:\Windows\Fonts\arialbd.ttf",
            "/usr/share/fonts/truetype/lato/Lato-Black.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Black.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ),
        "ui_bold": (
            "segoeuib.ttf", "segoeuisb.ttf", "arialbd.ttf",
            r"C:\Windows\Fonts\segoeuib.ttf",
            r"C:\Windows\Fonts\segoeuisb.ttf",
            r"C:\Windows\Fonts\arialbd.ttf",
            "/usr/share/fonts/truetype/lato/Lato-Bold.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ),
        "ui_semi": (
            "segoeuisb.ttf", "segoeuib.ttf", "segoeui.ttf",
            r"C:\Windows\Fonts\segoeuisb.ttf",
            r"C:\Windows\Fonts\segoeui.ttf",
            "/usr/share/fonts/truetype/lato/Lato-Semibold.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-SemiBold.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ),
        "ui_reg": (
            "segoeui.ttf", "arial.ttf",
            r"C:\Windows\Fonts\segoeui.ttf",
            r"C:\Windows\Fonts\arial.ttf",
            "/usr/share/fonts/truetype/lato/Lato-Regular.ttf",
            "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ),
    }

    @classmethod
    def get(cls, style: str, size: int):
        sz = max(6, int(round(size)))
        key = (style, sz)
        cached = cls._cache.get(key)
        if cached is not None:
            return cached

        path = cls._resolved_paths.get(style)
        if path is None:
            for cand in cls._CANDIDATES.get(style, cls._CANDIDATES["ui_bold"]):
                try:
                    ImageFont.truetype(cand, sz)
                    path = cand
                    cls._resolved_paths[style] = cand
                    break
                except Exception:
                    continue
            if path is None:
                cls._resolved_paths[style] = ""
                path = ""

        if path:
            try:
                font = ImageFont.truetype(path, sz)
            except Exception:
                font = ImageFont.load_default()
        else:
            font = ImageFont.load_default()

        cls._cache[key] = font
        return font


# ============================== PRESENTER WIN32 PER-PIXEL ALPHA ==============================

if sys.platform == "win32":
    class _POINT(ctypes.Structure):
        _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

    class _SIZE(ctypes.Structure):
        _fields_ = [("cx", ctypes.c_long), ("cy", ctypes.c_long)]

    class _BLENDFUNCTION(ctypes.Structure):
        _fields_ = [
            ("BlendOp", ctypes.c_ubyte),
            ("BlendFlags", ctypes.c_ubyte),
            ("SourceConstantAlpha", ctypes.c_ubyte),
            ("AlphaFormat", ctypes.c_ubyte),
        ]

    class _BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", ctypes.c_uint32),
            ("biWidth", ctypes.c_int32),
            ("biHeight", ctypes.c_int32),
            ("biPlanes", ctypes.c_uint16),
            ("biBitCount", ctypes.c_uint16),
            ("biCompression", ctypes.c_uint32),
            ("biSizeImage", ctypes.c_uint32),
            ("biXPelsPerMeter", ctypes.c_int32),
            ("biYPelsPerMeter", ctypes.c_int32),
            ("biClrUsed", ctypes.c_uint32),
            ("biClrImportant", ctypes.c_uint32),
        ]

    class _BITMAPINFO(ctypes.Structure):
        _fields_ = [
            ("bmiHeader", _BITMAPINFOHEADER),
            ("bmiColors", ctypes.c_uint32 * 3),
        ]


class _Win32LayeredPresenter:
    """
    Apresenta uma PIL.Image RGBA diretamente no HWND do Windows via UpdateLayeredWindow (ULW_ALPHA),
    garantindo bordas arredondadas com anti-aliasing real, sombras suaves e fade nativo sem halo.
    """

    def __init__(self):
        self.available = (sys.platform == "win32")
        self._mem_dc = None
        self._hbmp = None
        self._old_bmp = None
        self._bits_ptr = None
        self._dib_w = 0
        self._dib_h = 0
        self._hwnd_prepared = set()

        if self.available:
            try:
                self._user32 = ctypes.windll.user32
                self._gdi32 = ctypes.windll.gdi32
                self._configure_prototypes()
            except Exception:
                self.available = False

    def _configure_prototypes(self):
        u = self._user32
        g = self._gdi32
        u.GetDC.argtypes = [ctypes.c_void_p]
        u.GetDC.restype = ctypes.c_void_p
        u.ReleaseDC.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        u.ReleaseDC.restype = ctypes.c_int

        g.CreateCompatibleDC.argtypes = [ctypes.c_void_p]
        g.CreateCompatibleDC.restype = ctypes.c_void_p
        g.DeleteDC.argtypes = [ctypes.c_void_p]
        g.DeleteDC.restype = ctypes.c_int
        g.CreateDIBSection.argtypes = [
            ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint,
            ctypes.POINTER(ctypes.c_void_p), ctypes.c_void_p, ctypes.c_uint
        ]
        g.CreateDIBSection.restype = ctypes.c_void_p
        g.SelectObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        g.SelectObject.restype = ctypes.c_void_p
        g.DeleteObject.argtypes = [ctypes.c_void_p]
        g.DeleteObject.restype = ctypes.c_int

        u.UpdateLayeredWindow.argtypes = [
            ctypes.c_void_p,
            ctypes.c_void_p,
            ctypes.POINTER(_POINT),
            ctypes.POINTER(_SIZE),
            ctypes.c_void_p,
            ctypes.POINTER(_POINT),
            ctypes.c_uint32,
            ctypes.POINTER(_BLENDFUNCTION),
            ctypes.c_uint32,
        ]
        u.UpdateLayeredWindow.restype = ctypes.c_int

    def _ensure_layered_style(self, hwnd: int):
        if hwnd in self._hwnd_prepared:
            return
        self._user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self._user32.GetWindowLongW.restype = ctypes.c_long
        self._user32.SetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
        self._user32.SetWindowLongW.restype = ctypes.c_long
        GWL_EXSTYLE = -20
        WS_EX_LAYERED = 0x00080000
        style = self._user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
        if not (style & WS_EX_LAYERED):
            self._user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style | WS_EX_LAYERED)
        self._hwnd_prepared.add(hwnd)

    def _ensure_dib(self, w: int, h: int) -> bool:
        if self._mem_dc and self._hbmp and self._dib_w == w and self._dib_h == h:
            return True
        self.cleanup()
        screen_dc = self._user32.GetDC(0)
        if not screen_dc:
            return False
        try:
            mem_dc = self._gdi32.CreateCompatibleDC(screen_dc)
            if not mem_dc:
                return False
            bmi = _BITMAPINFO()
            bmi.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
            bmi.bmiHeader.biWidth = w
            bmi.bmiHeader.biHeight = -h
            bmi.bmiHeader.biPlanes = 1
            bmi.bmiHeader.biBitCount = 32
            bmi.bmiHeader.biCompression = 0
            bits = ctypes.c_void_p()
            hbmp = self._gdi32.CreateDIBSection(
                mem_dc, ctypes.byref(bmi), 0, ctypes.byref(bits), None, 0
            )
            if not hbmp or not bits.value:
                self._gdi32.DeleteDC(mem_dc)
                return False
            old_bmp = self._gdi32.SelectObject(mem_dc, hbmp)
            self._mem_dc = mem_dc
            self._hbmp = hbmp
            self._old_bmp = old_bmp
            self._bits_ptr = bits.value
            self._dib_w = w
            self._dib_h = h
            return True
        finally:
            self._user32.ReleaseDC(0, screen_dc)

    def present(self, hwnd: int, rgba_img: Image.Image, x: int, y: int, global_alpha: float = 1.0) -> bool:
        if not self.available or not hwnd or rgba_img is None:
            return False
        try:
            w, h = rgba_img.size
            if w <= 0 or h <= 0:
                return False
            self._ensure_layered_style(hwnd)
            if not self._ensure_dib(w, h):
                return False
            premul_bgra = rgba_img.convert("RGBa").tobytes("raw", "BGRa")
            ctypes.memmove(self._bits_ptr, premul_bgra, len(premul_bgra))
            return self.update_alpha_or_pos(hwnd, x, y, global_alpha)
        except Exception:
            return False

    def update_alpha_or_pos(self, hwnd: int, x: int, y: int, global_alpha: float = 1.0) -> bool:
        if not self.available or not hwnd or not self._mem_dc or self._dib_w <= 0:
            return False
        try:
            pt_dst = _POINT(int(x), int(y))
            sz = _SIZE(int(self._dib_w), int(self._dib_h))
            pt_src = _POINT(0, 0)
            alpha_byte = max(0, min(255, int(round(global_alpha * 255))))
            blend = _BLENDFUNCTION(0, 0, alpha_byte, 1)
            ULW_ALPHA = 0x00000002
            ok = self._user32.UpdateLayeredWindow(
                hwnd, 0, ctypes.byref(pt_dst), ctypes.byref(sz),
                self._mem_dc, ctypes.byref(pt_src), 0, ctypes.byref(blend), ULW_ALPHA
            )
            return bool(ok)
        except Exception:
            return False

    def cleanup(self):
        if not self.available:
            return
        try:
            if self._mem_dc and self._old_bmp:
                self._gdi32.SelectObject(self._mem_dc, self._old_bmp)
            if self._hbmp:
                self._gdi32.DeleteObject(self._hbmp)
            if self._mem_dc:
                self._gdi32.DeleteDC(self._mem_dc)
        except Exception:
            pass
        self._mem_dc = None
        self._hbmp = None
        self._old_bmp = None
        self._bits_ptr = None
        self._dib_w = 0
        self._dib_h = 0


# ============================== GERENCIADOR DE ÍCONES LOCAIS ==============================

class SkillIconManager:
    """
    Carrega ícones de magias em PT-BR (skill_icons.json + icones_magias/) com
    moldura dourada fina fiel ao vídeo, sombra discreta e variante com blur/fade para transições.
    """

    ICON_PAD = 3

    def __init__(self, base_dir: str, resource_resolver=None):
        self.base_dir = base_dir
        self.resource_resolver = resource_resolver
        self.icons_dir = os.path.join(base_dir, SKILL_ICONS_DIRNAME)
        self.json_path = os.path.join(base_dir, SKILL_ICONS_JSON_FILENAME)

        self._mapping_mtime = None
        self._exact_map = {}
        self._norm_map = {}
        self._class_exact_map = {}
        self._class_norm_map = {}
        self._fallback_filename = None

        self._dir_mtime = None
        self._dir_exact = {}
        self._dir_norm = {}

        self._pil_cache = OrderedDict()
        self._raw_art_cache = OrderedDict()
        self._frame_template_cache = {}

        self._ensure_storage()
        self._reload_mapping_if_needed()

    def _ensure_storage(self):
        try:
            os.makedirs(self.icons_dir, exist_ok=True)
        except OSError:
            pass
        if not os.path.exists(self.json_path):
            try:
                with open(self.json_path, "w", encoding="utf-8") as f:
                    json.dump(DEFAULT_SKILL_ICONS_TEMPLATE, f, ensure_ascii=False, indent=2)
            except OSError:
                pass

    def _reload_mapping_if_needed(self):
        try:
            mtime = os.stat(self.json_path).st_mtime_ns
        except OSError:
            return
        if mtime == self._mapping_mtime:
            return
        self._mapping_mtime = mtime
        self._exact_map.clear()
        self._norm_map.clear()
        self._class_exact_map.clear()
        self._class_norm_map.clear()
        self._fallback_filename = None
        self._pil_cache.clear()
        try:
            with open(self.json_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if isinstance(data, dict):
                fb = data.get("_fallback")
                if isinstance(fb, str) and fb.strip():
                    self._fallback_filename = fb.strip()
                cls_ov = data.get("_class_overrides")
                if isinstance(cls_ov, dict):
                    for breed_k, sub_map in cls_ov.items():
                        if not isinstance(sub_map, dict):
                            continue
                        bk = str(breed_k).strip()
                        c_ex = {}
                        c_nm = {}
                        for sk, sv in sub_map.items():
                            if isinstance(sk, str) and isinstance(sv, str):
                                sk_c, sv_c = sk.strip(), sv.strip()
                                if sk_c and sv_c:
                                    c_ex[sk_c] = sv_c
                                    c_nm[strip_accents_lower(sk_c)] = sv_c
                        if c_ex:
                            self._class_exact_map[bk] = c_ex
                            self._class_norm_map[bk] = c_nm
                for k, v in data.items():
                    if not isinstance(k, str) or not isinstance(v, str) or k.startswith("_"):
                        continue
                    k_clean = k.strip()
                    v_clean = v.strip()
                    if k_clean and v_clean:
                        self._exact_map[k_clean] = v_clean
                        self._norm_map[strip_accents_lower(k_clean)] = v_clean
        except Exception:
            pass

    def _reload_dir_if_needed(self):
        try:
            mtime = os.stat(self.icons_dir).st_mtime_ns
        except OSError:
            return
        if mtime == self._dir_mtime:
            return
        self._dir_mtime = mtime
        self._dir_exact.clear()
        self._dir_norm.clear()
        self._pil_cache.clear()
        self._raw_art_cache.clear()
        try:
            for fname in os.listdir(self.icons_dir):
                root, ext = os.path.splitext(fname)
                if ext.lower() not in VALID_ICON_EXTS:
                    continue
                full = os.path.join(self.icons_dir, fname)
                if not os.path.isfile(full):
                    continue
                self._dir_exact[fname] = full
                self._dir_exact[fname.lower()] = full
                self._dir_norm.setdefault(strip_accents_lower(root), full)
        except OSError:
            pass

    def _resolve_mapped_path(self, filename_or_path: str):
        if not filename_or_path:
            return None
        if os.path.isabs(filename_or_path) and os.path.isfile(filename_or_path):
            return filename_or_path
        direct = self._dir_exact.get(filename_or_path) or self._dir_exact.get(filename_or_path.lower())
        if direct:
            return direct
        candidate = os.path.join(self.icons_dir, filename_or_path)
        if os.path.isfile(candidate):
            return candidate
        if self.resource_resolver:
            bundled = self.resource_resolver(os.path.join(SKILL_ICONS_DIRNAME, filename_or_path))
            if bundled and os.path.isfile(bundled):
                return bundled
        return None

    def find_icon_path(self, skill_name: str, breed_id=None):
        self._reload_mapping_if_needed()
        self._reload_dir_if_needed()

        if skill_name:
            norm = strip_accents_lower(skill_name)
            if breed_id is not None:
                bk = str(breed_id).strip()
                c_ex = self._class_exact_map.get(bk)
                if c_ex and skill_name in c_ex:
                    resolved = self._resolve_mapped_path(c_ex[skill_name])
                    if resolved:
                        return resolved
                c_nm = self._class_norm_map.get(bk)
                if c_nm and norm in c_nm:
                    resolved = self._resolve_mapped_path(c_nm[norm])
                    if resolved:
                        return resolved

            mapped = self._exact_map.get(skill_name)
            if mapped:
                resolved = self._resolve_mapped_path(mapped)
                if resolved:
                    return resolved

            mapped_norm = self._norm_map.get(norm)
            if mapped_norm:
                resolved = self._resolve_mapped_path(mapped_norm)
                if resolved:
                    return resolved

            direct_norm = self._dir_norm.get(norm)
            if direct_norm:
                return direct_norm

        if self._fallback_filename:
            fb_resolved = self._resolve_mapped_path(self._fallback_filename)
            if fb_resolved:
                return fb_resolved

        return None

    def _build_procedural_art(self, skill_name: str, inner_size: int) -> Image.Image:
        theme_idx = sum(ord(c) for c in str(skill_name)) % len(FALLBACK_ICON_THEMES) if skill_name else 0
        c_deep, c_mid = FALLBACK_ICON_THEMES[theme_idx]
        art = Image.new("RGBA", (inner_size, inner_size), (*c_deep, 255))
        draw = ImageDraw.Draw(art)
        for y in range(inner_size):
            t = 1.0 - (y / max(1, inner_size - 1))
            col = _lerp_rgb(c_deep, c_mid, t * 0.58)
            draw.line((0, y, inner_size, y), fill=(*col, 255))

        cx, cy = inner_size // 2, inner_size // 2
        mono = _skill_monogram(skill_name)
        font = _FontCache.get("ui_bold", max(7, int(round(inner_size * 0.34))))
        draw.text((cx + 1, cy + 1), mono, font=font, fill=(8, 10, 14, 215), anchor="mm")
        draw.text((cx, cy), mono, font=font, fill=(248, 245, 236, 255), anchor="mm")
        return art

    def _get_icon_frame_templates(self, size: int):
        """Pré-renderiza uma única vez por tamanho a aura dourada externa e o contorno fino do tile."""
        cached = self._frame_template_cache.get(size)
        if cached is not None:
            return cached
        pad = self.ICON_PAD
        full_sz = size + pad * 2

        glow_base = Image.new("RGBA", (full_sz, full_sz), (0, 0, 0, 0))
        glow_outer = Image.new("RGBA", (full_sz, full_sz), (0, 0, 0, 0))
        ImageDraw.Draw(glow_outer).rounded_rectangle(
            (pad, pad, pad + size - 1, pad + size - 1),
            radius=3, outline=(255, 220, 112, 235), width=2
        )
        glow_outer = glow_outer.filter(ImageFilter.GaussianBlur(radius=2.5))
        glow_base = Image.alpha_composite(glow_base, glow_outer)

        glow_inner = Image.new("RGBA", (full_sz, full_sz), (0, 0, 0, 0))
        ImageDraw.Draw(glow_inner).rounded_rectangle(
            (pad, pad, pad + size - 1, pad + size - 1),
            radius=3, outline=(255, 244, 188, 175), width=1
        )
        glow_inner = glow_inner.filter(ImageFilter.GaussianBlur(radius=1.1))
        glow_base = Image.alpha_composite(glow_base, glow_inner)

        ImageDraw.Draw(glow_base).rounded_rectangle(
            (pad, pad, pad + size - 1, pad + size - 1),
            radius=3, fill=(14, 17, 24, 248)
        )

        border_overlay = Image.new("RGBA", (size, size), (0, 0, 0, 0))
        bd = ImageDraw.Draw(border_overlay)
        bd.rounded_rectangle(
            (0, 0, size - 1, size - 1),
            radius=3,
            outline=(255, 234, 158, 255),
            width=1
        )
        bd.line((2, 0, size - 3, 0), fill=(255, 252, 226, 235), width=1)

        if len(self._frame_template_cache) > 32:
            self._frame_template_cache.clear()
        res = (glow_base, border_overlay)
        self._frame_template_cache[size] = res
        return res

    def _load_raw_art(self, img_path: str):
        cached = self._raw_art_cache.get(img_path)
        if cached is not None:
            self._raw_art_cache.move_to_end(img_path)
            return cached
        try:
            with Image.open(img_path) as raw:
                im = raw.convert("RGBA")
        except Exception:
            return None
        self._raw_art_cache[img_path] = im
        if len(self._raw_art_cache) > 64:
            self._raw_art_cache.popitem(last=False)
        return im

    def _build_icon_pil(self, skill_name: str, size: int = BASE_ICON_SIZE, blurred: bool = False, breed_id=None) -> Image.Image:
        pad = self.ICON_PAD
        border_px = 1 if size < 34 else 2
        inner_size = max(12, size - border_px * 2)

        img_path = self.find_icon_path(skill_name, breed_id=breed_id)
        art_img = None
        if img_path:
            raw_im = self._load_raw_art(img_path)
            if raw_im is not None:
                try:
                    art_img = ImageOps.fit(
                        raw_im,
                        (inner_size, inner_size),
                        method=Image.Resampling.LANCZOS
                    )
                except Exception:
                    art_img = None

        if art_img is None:
            art_img = self._build_procedural_art(skill_name, inner_size)

        glow_base, border_overlay = self._get_icon_frame_templates(size)
        out = glow_base.copy()
        out.alpha_composite(art_img, (pad + border_px, pad + border_px))
        out.alpha_composite(border_overlay, (pad, pad))

        # Efeito de blur + leve fade durante atualização do turno (fiel ao vídeo)
        if blurred:
            out = out.filter(ImageFilter.GaussianBlur(radius=1.4))
            r, g, b, a = out.split()
            a = a.point(lambda v: int(v * 0.42))
            out = Image.merge("RGBA", (r, g, b, a))

        return out

    def get_icon_pil(self, skill_name: str, size: int = BASE_ICON_SIZE, blurred: bool = False, breed_id=None) -> Image.Image:
        self._reload_mapping_if_needed()
        self._reload_dir_if_needed()
        bk = str(breed_id).strip() if breed_id is not None else ""
        key = (skill_name, int(size), bool(blurred), bk)
        cached = self._pil_cache.get(key)
        if cached is not None:
            self._pil_cache.move_to_end(key)
            return cached
        pil_img = self._build_icon_pil(skill_name, size=size, blurred=blurred, breed_id=breed_id)
        self._pil_cache[key] = pil_img
        if len(self._pil_cache) > 256:
            self._pil_cache.popitem(last=False)
        return pil_img


# ============================== COMPONENTE PRINCIPAL MONOCONTA ==============================

# ==================== BARRA VERTICAL FLUTUANTE DE EQUIPE (MODO FOCO) ====================

_RAIL_FALLBACK_CLASS_NAMES = {
    "1": "Feca", "2": "Osamodas", "3": "Enutrof", "4": "Sram", "5": "Xelor",
    "6": "Ecaflip", "7": "Eniripsa", "8": "Iop", "9": "Cra", "10": "Sadida",
    "11": "Sacrier", "12": "Pandawa", "13": "Ladino", "14": "Zobal",
    "15": "Kilorf", "16": "Steamer", "18": "Eliotrope", "19": "Huppermago",
    "20": "Belefone",
}


class VerticalPartyRailOverlay:
    """
    Aba vertical flutuante de ranking da equipe para o Modo Foco.
    - Fundo com opacidade 0% (RGBA 32-bit via Win32 UpdateLayeredWindow): exibe apenas
      os cards arredondados dos aliados com sombra suave e o dano tabulado abaixo.
    - Ordem decrescente ao vivo (maior dano no topo) com troca simultânea deslizante.
    - Entrada deslizante de cima para baixo ao iniciar o combate / ativar, e recolhe
      suavemente de baixo para cima ao encerrar o combate (0% CPU em repouso).
    """

    def __init__(
        self,
        root,
        base_dir: str,
        ui_scale: float = 1.0,
        resource_resolver=None,
        find_avatar_file=None,
        get_top_hwnd=None,
        set_taskbar_visibility=None,
        on_select_char=None,
        on_right_click=None,
        on_position_changed=None,
        initial_enabled: bool = False,
        initial_x=None,
        initial_y=None,
    ):
        self.root = root
        self.base_dir = base_dir
        self._resource_resolver = resource_resolver
        self._find_avatar_file = find_avatar_file
        self._get_top_hwnd = get_top_hwnd
        self._set_taskbar_visibility = set_taskbar_visibility
        self._on_select_char = on_select_char
        self._on_right_click = on_right_click
        self._on_position_changed = on_position_changed

        self._presenter = _Win32LayeredPresenter()
        self._use_layered = bool(self._presenter.available)

        self.screen_w = self.root.winfo_screenwidth()
        self.screen_h = self.root.winfo_screenheight()
        self.ui_scale = float(ui_scale)
        self._init_metrics()

        self.window = tk.Toplevel(self.root)
        self.window.title("Wakfu Damage Meter - Ranking da Equipe")
        self.window.overrideredirect(True)
        self.window.config(bg=MONO_CHROMA_KEY)
        if not self._use_layered:
            self.window.attributes("-transparentcolor", MONO_CHROMA_KEY)
        self._topmost_enabled = True
        self.window.attributes("-topmost", True)
        self.window.withdraw()

        self.canvas = tk.Canvas(
            self.window,
            width=self.rail_w,
            height=self.rail_h,
            bg=MONO_CHROMA_KEY,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(fill="both", expand=True)

        default_x = self._s(16, 10)
        default_y = max(self._s(64, 36), (self.screen_h - self.rail_h) // 2)
        if isinstance(initial_x, int) and 0 <= initial_x <= max(40, self.screen_w - 40):
            self.pos_x = initial_x
        else:
            self.pos_x = default_x
        if isinstance(initial_y, int) and 0 <= initial_y <= max(40, self.screen_h - 60):
            self.pos_y = initial_y
        else:
            self.pos_y = default_y

        self.parent_visible = False
        self.enabled = bool(initial_enabled)
        self.clickthrough = False
        self._win_mapped = False

        self._is_combat = False
        self._focused_char = None
        # entries: list[(name, dmg, breed_id)] ordenados por (-dmg, name)
        self._entries = []
        self._render_entries = []  # mantido durante o recolhimento suave
        self._last_sig = None

        # Animação: revelação vertical (0.0 -> 1.0) e troca simultânea de posição Y
        self._reveal_progress = 0.0
        self._reveal_target = 0.0
        self._card_cur_y = {}
        self._card_target_y = {}
        self._card_disp_dmg = {}
        self._hovered_char = None

        self._anim_after_id = None
        self._last_anim_ts = time.perf_counter()

        # Caches de avatar arredondado (nunca faz cache de fallback letra inicial!)
        self._tile_cache = {}
        self._fallback_tk_img = None
        self._drag = {"pressed": False, "dragging": False, "sx": 0, "sy": 0, "ox": 0, "oy": 0}

        self._bind_events()
        self._apply_geometry()

    def _s(self, base_px: float, minimum: int = 1) -> int:
        return max(minimum, int(round(base_px * self.ui_scale)))

    def _init_metrics(self):
        self.card_sz = self._s(52, 36)
        self.slot_step = self._s(74, 52)
        self.pad_l = self._s(14, 10)
        self.pad_r = self._s(14, 10)
        self.pad_t = self._s(10, 6)
        self.pad_b = self._s(12, 8)
        self.rail_w = self.pad_l + self.card_sz + self.pad_r
        self.rail_h = self.pad_t + (6 * self.slot_step) + self.pad_b
        self._tile_cache = {}

    def update_scale(self, ui_scale: float, screen_w: int, screen_h: int):
        self.ui_scale = max(0.48, min(3.2, float(ui_scale)))
        self.screen_w = int(screen_w)
        self.screen_h = int(screen_h)
        self._init_metrics()
        self.pos_x = max(0, min(self.pos_x, max(0, self.screen_w - self.rail_w)))
        self.pos_y = max(0, min(self.pos_y, max(0, self.screen_h - self._s(90, 60))))
        for idx, (cname, _dmg, _br) in enumerate(self._render_entries):
            ty = float(self.pad_t + idx * self.slot_step)
            self._card_target_y[cname] = ty
            self._card_cur_y[cname] = ty
        self._apply_geometry()
        if self._win_mapped:
            self._render()

    def _apply_geometry(self):
        try:
            self.window.geometry(f"{self.rail_w}x{self.rail_h}+{self.pos_x}+{self.pos_y}")
            self.canvas.config(width=self.rail_w, height=self.rail_h)
        except Exception:
            pass

    def _bind_events(self):
        for w in (self.window, self.canvas):
            w.bind("<ButtonPress-1>", self._on_press)
            w.bind("<B1-Motion>", self._on_drag)
            w.bind("<ButtonRelease-1>", self._on_release)
            w.bind("<Button-3>", self._on_right_click_ev)
            w.bind("<Motion>", self._on_motion)
            w.bind("<Leave>", self._on_leave)

    def _hit_test_char(self, y: float):
        for cname, _dmg, _br in self._render_entries:
            cy = self._card_cur_y.get(cname)
            if cy is None:
                continue
            if cy - 2 <= y <= cy + self.card_sz + self._s(18, 12):
                return cname
        return None

    def _on_motion(self, ev):
        if self.clickthrough or not self._win_mapped:
            return
        hit = self._hit_test_char(ev.y)
        if hit != self._hovered_char:
            self._hovered_char = hit
            try:
                self.canvas.config(cursor="hand2" if hit else "arrow")
            except Exception:
                pass
            self._render()

    def _on_leave(self, _ev):
        if self._hovered_char is not None:
            self._hovered_char = None
            try:
                self.canvas.config(cursor="arrow")
            except Exception:
                pass
            if self._win_mapped:
                self._render()

    def _on_press(self, ev):
        if self.clickthrough:
            return
        self._drag["pressed"] = True
        self._drag["dragging"] = False
        self._drag["sx"] = ev.x_root
        self._drag["sy"] = ev.y_root
        self._drag["ox"] = ev.x_root - self.pos_x
        self._drag["oy"] = ev.y_root - self.pos_y

    def _on_drag(self, ev):
        if self.clickthrough or not self._drag["pressed"]:
            return
        if not self._drag["dragging"]:
            if abs(ev.x_root - self._drag["sx"]) >= 5 or abs(ev.y_root - self._drag["sy"]) >= 5:
                self._drag["dragging"] = True
        if self._drag["dragging"]:
            nx = max(0, min(self.screen_w - self.rail_w, ev.x_root - self._drag["ox"]))
            ny = max(0, min(self.screen_h - self._s(90, 60), ev.y_root - self._drag["oy"]))
            self.pos_x = nx
            self.pos_y = ny
            self._apply_geometry()
            if self._use_layered and self._win_mapped and self._get_top_hwnd:
                hwnd = self._get_top_hwnd(self.window)
                if hwnd:
                    self._presenter.update_alpha_or_pos(hwnd, self.pos_x, self.pos_y, 1.0)

    def _on_release(self, ev):
        if not self._drag["pressed"]:
            return
        was_dragging = self._drag["dragging"]
        self._drag["pressed"] = False
        self._drag["dragging"] = False
        if was_dragging:
            if self._on_position_changed:
                self._on_position_changed(self.pos_x, self.pos_y)
        else:
            hit = self._hit_test_char(ev.y)
            if hit and self._on_select_char:
                self._on_select_char(hit)

    def _on_right_click_ev(self, ev):
        if self.clickthrough:
            return
        if self._on_right_click:
            self._on_right_click(ev.x_root, ev.y_root)

    def set_parent_visible(self, visible: bool):
        self.parent_visible = bool(visible)
        if not self.parent_visible:
            self._hide_immediately()
        else:
            self._sync_visibility_target()

    def set_enabled(self, enabled: bool):
        flag = bool(enabled)
        if flag == self.enabled:
            return
        self.enabled = flag
        self._sync_visibility_target()

    def reset_position_left(self):
        self.pos_x = self._s(16, 10)
        self.pos_y = max(self._s(64, 36), (self.screen_h - self.rail_h) // 2)
        self._apply_geometry()
        if self._win_mapped:
            self._render()
        if self._on_position_changed:
            self._on_position_changed(self.pos_x, self.pos_y)

    def on_new_fight_start(self):
        self._cancel_anim()
        self._entries = []
        self._render_entries = []
        self._card_cur_y.clear()
        self._card_target_y.clear()
        self._card_disp_dmg.clear()
        self._reveal_progress = 0.0
        self._reveal_target = 0.0
        self._last_sig = None
        if self._win_mapped:
            self._win_mapped = False
            try:
                self.window.withdraw()
            except Exception:
                pass

    def set_clickthrough(self, enabled: bool):
        self.clickthrough = bool(enabled)
        if self.clickthrough and self._hovered_char is not None:
            self._hovered_char = None
        if sys.platform == "win32" and self._get_top_hwnd:
            try:
                hwnd = self._get_top_hwnd(self.window)
                if hwnd:
                    user32 = ctypes.windll.user32
                    user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
                    user32.GetWindowLongW.restype = ctypes.c_long
                    user32.SetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
                    user32.SetWindowLongW.restype = ctypes.c_long
                    user32.SetWindowPos.argtypes = [
                        ctypes.c_void_p, ctypes.c_void_p,
                        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                        ctypes.c_uint,
                    ]
                    user32.SetWindowPos.restype = ctypes.c_int

                    GWL_EXSTYLE = -20
                    WS_EX_LAYERED = 0x00080000
                    WS_EX_TRANSPARENT = 0x00000020
                    SWP_FLAGS = 0x0002 | 0x0001 | 0x0004 | 0x0010 | 0x0020

                    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
                    if self.clickthrough:
                        new_style = style | WS_EX_LAYERED | WS_EX_TRANSPARENT
                    else:
                        new_style = (style | WS_EX_LAYERED) & ~WS_EX_TRANSPARENT
                    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_style)
                    user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_FLAGS)
            except Exception:
                pass

    def set_topmost(self, enabled: bool):
        self._topmost_enabled = bool(enabled)
        if self._win_mapped:
            try:
                self.window.attributes("-topmost", self._topmost_enabled)
                if self._topmost_enabled:
                    self.window.lift()
                else:
                    self.window.lower()
            except Exception:
                pass

    def lift_topmost(self):
        if self._win_mapped and self._topmost_enabled and not self.clickthrough:
            try:
                self.window.attributes("-topmost", True)
                self.window.lift()
            except Exception:
                pass

    def _ensure_mapped(self):
        if self._win_mapped:
            return
        self._win_mapped = True
        self._apply_geometry()
        if self._set_taskbar_visibility:
            self._set_taskbar_visibility(self.window, show=False)
        self.window.deiconify()
        self.window.update_idletasks()
        if self._set_taskbar_visibility:
            self._set_taskbar_visibility(self.window, show=False)
        self.window.attributes("-topmost", self._topmost_enabled)
        if self._topmost_enabled:
            self.window.lift()
        else:
            self.window.lower()
        self.set_clickthrough(self.clickthrough)

    def _hide_immediately(self):
        self._cancel_anim()
        self._reveal_progress = 0.0
        self._reveal_target = 0.0
        if self._win_mapped:
            self._win_mapped = False
            try:
                self.window.withdraw()
            except Exception:
                pass

    def _cancel_anim(self):
        if self._anim_after_id is not None:
            try:
                self.window.after_cancel(self._anim_after_id)
            except Exception:
                pass
            self._anim_after_id = None

    def cleanup(self):
        self._hide_immediately()
        if hasattr(self, "_presenter") and self._presenter:
            try:
                self._presenter.cleanup()
            except Exception:
                pass

    def _sync_visibility_target(self):
        should_show = bool(self.parent_visible and self.enabled and self._is_combat and self._entries)
        new_target = 1.0 if should_show else 0.0
        if new_target > 0.5:
            self._render_entries = list(self._entries)
            self._ensure_mapped()
        if new_target != self._reveal_target:
            self._reveal_target = new_target
            if self._win_mapped:
                self._schedule_anim()
        elif should_show and self._win_mapped:
            self._schedule_anim()

    def update_party(self, entries: list, is_combat: bool, focused_char: str = None):
        """Atualiza o ranking da equipe (lista ordenada decrescente [(name, dmg, breed_id)])."""
        cleaned = [(str(n), max(0, int(d)), b) for n, d, b in (entries or ())[:6]]
        sig = (bool(is_combat), focused_char, tuple(cleaned))
        if sig == self._last_sig:
            return
        self._last_sig = sig

        self._is_combat = bool(is_combat)
        self._focused_char = focused_char
        self._entries = cleaned

        if cleaned:
            self._render_entries = list(cleaned)
            active_names = set()
            for idx, (cname, dmg, _br) in enumerate(cleaned):
                active_names.add(cname)
                ty = float(self.pad_t + idx * self.slot_step)
                self._card_target_y[cname] = ty
                if cname not in self._card_cur_y:
                    # Novo aliado surge suavemente no próprio slot
                    self._card_cur_y[cname] = ty
                if cname not in self._card_disp_dmg:
                    self._card_disp_dmg[cname] = float(dmg)
            for old_name in list(self._card_cur_y.keys()):
                if old_name not in active_names:
                    self._card_cur_y.pop(old_name, None)
                    self._card_target_y.pop(old_name, None)
                    self._card_disp_dmg.pop(old_name, None)

        self._sync_visibility_target()
        if self._win_mapped:
            self._render()

    def _schedule_anim(self):
        if self._anim_after_id is not None or not self._win_mapped:
            return
        self._last_anim_ts = time.perf_counter()
        try:
            self._anim_after_id = self.window.after(MONO_ANIM_INTERVAL_MS, self._anim_tick)
        except Exception:
            self._anim_after_id = None

    def _anim_tick(self):
        self._anim_after_id = None
        if not self._win_mapped or not self.parent_visible:
            return

        now = time.perf_counter()
        dt = max(0.004, min(0.08, now - self._last_anim_ts))
        self._last_anim_ts = now
        needs_more = False

        # 1. Animação de entrada (cima -> baixo) e saída (baixo -> cima)
        if abs(self._reveal_target - self._reveal_progress) > 0.004:
            dur = 0.24 if self._reveal_target > self._reveal_progress else 0.20
            step = dt / dur
            if self._reveal_target > self._reveal_progress:
                self._reveal_progress = min(1.0, self._reveal_progress + step)
            else:
                self._reveal_progress = max(0.0, self._reveal_progress - step)
            if abs(self._reveal_target - self._reveal_progress) > 0.004:
                needs_more = True
        else:
            self._reveal_progress = self._reveal_target

        # 2. Troca simultânea deslizante de posição Y + contagem suave do dano
        k_pos = 1.0 - math.exp(-dt * 15.5)
        k_num = 1.0 - math.exp(-dt * 18.0)
        for cname, dmg, _br in self._render_entries:
            ty = self._card_target_y.get(cname, float(self.pad_t))
            cy = self._card_cur_y.get(cname, ty)
            if abs(ty - cy) > 0.35:
                self._card_cur_y[cname] = cy + (ty - cy) * k_pos
                needs_more = True
            else:
                self._card_cur_y[cname] = ty

            cd = self._card_disp_dmg.get(cname, float(dmg))
            dmg_tol = max(1.0, float(dmg) * 0.0015)
            if abs(float(dmg) - cd) > dmg_tol:
                self._card_disp_dmg[cname] = cd + (float(dmg) - cd) * k_num
                needs_more = True
            else:
                self._card_disp_dmg[cname] = float(dmg)

        # Se recolheu totalmente até 0, oculta a janela e zera CPU
        if self._reveal_target <= 0.0 and self._reveal_progress <= 0.005:
            self._reveal_progress = 0.0
            self._win_mapped = False
            try:
                self.window.withdraw()
            except Exception:
                pass
            return

        self._render()

        if needs_more:
            try:
                self._anim_after_id = self.window.after(MONO_ANIM_INTERVAL_MS, self._anim_tick)
            except Exception:
                self._anim_after_id = None

    def _resolve_avatar_path(self, name: str, breed_id):
        if self._find_avatar_file:
            try:
                p = self._find_avatar_file(name, breed_id)
                if p and os.path.isfile(p):
                    return p
            except Exception:
                pass
        # Fallback local lendo avatares/ diretamente
        av_dir = os.path.join(self.base_dir, "avatares")
        if self._resource_resolver and not os.path.isdir(av_dir):
            av_dir = self._resource_resolver("avatares")
        if not os.path.isdir(av_dir):
            return None
        cands = [str(name)]
        if breed_id is not None:
            b_str = str(breed_id).strip()
            cname = _RAIL_FALLBACK_CLASS_NAMES.get(b_str)
            if cname:
                cands.append(cname)
        for c in cands:
            for ext in (".png", ".jpg", ".jpeg"):
                fp = os.path.join(av_dir, f"{c}{ext}")
                if os.path.isfile(fp):
                    return fp
        return None

    def _get_card_tile_pil(self, name: str, breed_id, is_mvp: bool, is_focused: bool, is_hovered: bool) -> Image.Image:
        sz = self.card_sz
        b_key = str(breed_id).strip() if breed_id is not None else None
        cache_key = (name, b_key, sz, bool(is_mvp), bool(is_focused), bool(is_hovered))
        cached = self._tile_cache.get(cache_key)
        if cached is not None:
            return cached

        av_path = self._resolve_avatar_path(name, b_key)
        is_fallback = False
        inner_sz = max(16, sz - 4)
        rad_in = max(4, self._s(7, 4))
        rad_out = max(5, self._s(9, 5))

        if av_path:
            try:
                with Image.open(av_path) as raw:
                    im = raw.convert("RGBA").resize((inner_sz, inner_sz), Image.Resampling.LANCZOS)
            except Exception:
                im = None
                is_fallback = True
        else:
            im = None
            is_fallback = True

        if im is None:
            im = Image.new("RGBA", (inner_sz, inner_sz), (26, 32, 44, 255))
            d_fb = ImageDraw.Draw(im)
            letter = (name[:1] or "?").upper()
            f_fb = _FontCache.get("ui_bold", max(12, int(inner_sz * 0.45)))
            d_fb.text((inner_sz // 2, inner_sz // 2), letter, font=f_fb, fill=MONO_COLOR_TEXT_GOLD, anchor="mm")

        # Máscara arredondada 4x supersampled para o retrato interno
        m = Image.new("L", (inner_sz * 4, inner_sz * 4), 0)
        ImageDraw.Draw(m).rounded_rectangle(
            (0, 0, inner_sz * 4 - 1, inner_sz * 4 - 1), radius=rad_in * 4, fill=255
        )
        m = m.resize((inner_sz, inner_sz), Image.Resampling.LANCZOS)

        # Tile com sombra suave embutida (margem de sombra = 6px em cada lado)
        sp = self._s(6, 4)
        tw = sz + sp * 2
        th = sz + sp * 2
        tile = Image.new("RGBA", (tw, th), (0, 0, 0, 0))

        shad = Image.new("RGBA", (tw, th), (0, 0, 0, 0))
        ImageDraw.Draw(shad).rounded_rectangle(
            (sp - 1, sp + 2, sp + sz + 1, sp + sz + 3),
            radius=rad_out,
            fill=(0, 0, 0, 195),
        )
        shad = shad.filter(ImageFilter.GaussianBlur(radius=max(2, self._s(4.5, 2))))
        tile = Image.alpha_composite(tile, shad)

        body = Image.new("RGBA", (sz, sz), (0, 0, 0, 0))
        ImageDraw.Draw(body).rounded_rectangle((0, 0, sz - 1, sz - 1), radius=rad_out, fill=(14, 17, 24, 246))
        body.paste(im, (2, 2), mask=m)

        # Borda 4x supersampled (dourada no MVP, grafite refinado nos demais)
        if is_mvp:
            b_col = (218, 190, 104, 252)
            bw = 7
        elif is_hovered or is_focused:
            b_col = (164, 174, 196, 220)
            bw = 6
        else:
            b_col = (86, 96, 114, 185)
            bw = 5
        b_hi = Image.new("RGBA", (sz * 4, sz * 4), (0, 0, 0, 0))
        ImageDraw.Draw(b_hi).rounded_rectangle(
            (2, 2, sz * 4 - 3, sz * 4 - 3), radius=rad_out * 4, outline=b_col, width=bw
        )
        body = Image.alpha_composite(body, b_hi.resize((sz, sz), Image.Resampling.LANCZOS))
        tile.alpha_composite(body, (sp, sp))

        # Regra do projeto: NUNCA fazer cache de avatares fallback (letra inicial)
        if not is_fallback:
            if len(self._tile_cache) > 96:
                self._tile_cache.clear()
            self._tile_cache[cache_key] = tile
        return tile

    @staticmethod
    def _format_rail_dmg(val: int) -> str:
        iv = max(0, int(round(val)))
        if iv >= 1_000_000:
            return f"{iv / 1_000_000:.2f}M".replace(".00M", "M")
        return format_thousands(iv)

    @staticmethod
    def _draw_rail_text(img: Image.Image, x: int, y: int, text: str, font, fill_rgb):
        # Contorno escuro 1px + sombra suave garante leitura nítida sobre qualquer mapa
        sh = Image.new("RGBA", img.size, (0, 0, 0, 0))
        sd = ImageDraw.Draw(sh)
        sd.text((x, y + 2), text, font=font, fill=(4, 6, 10, 235), anchor="mm", stroke_width=2, stroke_fill=(4, 6, 10, 220))
        sh = sh.filter(ImageFilter.GaussianBlur(radius=1.3))
        img.alpha_composite(sh)
        d = ImageDraw.Draw(img)
        d.text((x, y), text, font=font, fill=(*fill_rgb, 255), anchor="mm", stroke_width=1, stroke_fill=(4, 6, 10, 245))

    def compose_frame(self) -> Image.Image:
        """Compõe o frame RGBA 32-bit com fundo 100% transparente (opacidade 0%)."""
        frame = Image.new("RGBA", (self.rail_w, self.rail_h), (0, 0, 0, 0))
        if not self._render_entries or self._reveal_progress <= 0.005:
            return frame

        sp = self._s(6, 4)
        f_dmg = _FontCache.get("ui_bold", self._s(11, 8))
        top_dmg = self._render_entries[0][1] if self._render_entries else 0
        mvp_name = self._render_entries[0][0] if (self._render_entries and top_dmg > 0) else None

        # Z-order inteligente na troca de posição: quem está SUBINDO passa pela frente!
        draw_items = []
        for idx, (cname, dmg, breed_id) in enumerate(self._render_entries):
            ty = self._card_target_y.get(cname, float(self.pad_t + idx * self.slot_step))
            cy = self._card_cur_y.get(cname, ty)
            moving_up = 1 if (cy > ty + 0.5) else 0
            draw_items.append((moving_up, idx, cname, dmg, breed_id, cy))
        draw_items.sort(key=lambda it: (it[0], it[1]))

        p = max(0.0, min(1.0, self._reveal_progress))
        for _moving_up, idx, cname, dmg, breed_id, cy in draw_items:
            # Revelação escalonada de cima para baixo (ease-out cúbico)
            if p >= 0.999:
                e = 1.0
            else:
                stagger = idx * 0.055
                t_i = max(0.0, min(1.0, (p - stagger) / max(0.15, 1.0 - 5 * 0.055)))
                e = 1.0 - ((1.0 - t_i) ** 3)
            if e <= 0.01:
                continue

            # Deslize vertical suave de cima para baixo durante entrada/saída
            slide_off = -self.slot_step * 0.65 * (1.0 - e)
            y_draw = int(round(cy + slide_off))
            x_card = self.pad_l

            is_mvp = (cname == mvp_name)
            is_focused = (cname == self._focused_char)
            is_hovered = (cname == self._hovered_char)

            # Compõe em camada do card quando parcialmente transparente na animação
            if e < 0.995:
                card_layer = Image.new("RGBA", (self.rail_w, self.rail_h), (0, 0, 0, 0))
                target_img = card_layer
            else:
                card_layer = None
                target_img = frame

            # Traço vertical dourado discreto (3px) indicando o aliado focado no Modo Foco
            if is_focused:
                d_tk = ImageDraw.Draw(target_img)
                tk_w = max(2, self._s(3, 2))
                tk_x = max(1, x_card - self._s(7, 5))
                tk_pad = self._s(9, 6)
                d_tk.rounded_rectangle(
                    (tk_x, y_draw + tk_pad, tk_x + tk_w, y_draw + self.card_sz - tk_pad),
                    radius=max(1, tk_w // 2),
                    fill=(224, 194, 106, 245),
                )

            tile = self._get_card_tile_pil(cname, breed_id, is_mvp=is_mvp, is_focused=is_focused, is_hovered=is_hovered)
            target_img.alpha_composite(tile, (x_card - sp, y_draw - sp))

            # Dano tabulado diretamente abaixo do card (sombra suave para legibilidade em opacidade 0%)
            disp_v = self._card_disp_dmg.get(cname, float(dmg))
            dmg_txt = self._format_rail_dmg(disp_v)
            txt_col = (232, 204, 114) if is_mvp else MONO_COLOR_TEXT_WHITE
            tx = x_card + (self.card_sz // 2)
            ty_txt = y_draw + self.card_sz + self._s(11, 8)
            self._draw_rail_text(target_img, tx, ty_txt, dmg_txt, f_dmg, txt_col)

            if card_layer is not None:
                alpha_ch = card_layer.getchannel("A").point(lambda a, sc=e: int(a * sc))
                card_layer.putalpha(alpha_ch)
                frame = Image.alpha_composite(frame, card_layer)

        return frame

    def _render(self):
        if not self._win_mapped:
            return
        frame_rgba = self.compose_frame()

        if self._use_layered and self._get_top_hwnd:
            hwnd = self._get_top_hwnd(self.window)
            if hwnd and self._presenter.present(hwnd, frame_rgba, self.pos_x, self.pos_y, 1.0):
                return
            self._use_layered = False
            self._presenter.cleanup()
            try:
                self.window.attributes("-transparentcolor", MONO_CHROMA_KEY)
            except Exception:
                pass

        bg_chroma = Image.new("RGBA", frame_rgba.size, (0, 0, 1, 255))
        flat = Image.alpha_composite(bg_chroma, frame_rgba).convert("RGB")
        self._fallback_tk_img = ImageTk.PhotoImage(flat)
        self.canvas.delete("rail_dyn")
        self.canvas.create_image(0, 0, image=self._fallback_tk_img, anchor="nw", tags="rail_dyn")


class MonoAccountOverlay:
    """
    Janela de overlay independente para o Modo Monoconta.
    Proporções fiéis ao vídeo em 1080p com escala automática para a tela do usuário,
    bordas arredondadas anti-aliased, sombras suaves, sem alerta de perigo e até 3 turnos.
    """

    def __init__(
        self,
        root,
        base_dir: str,
        resource_resolver=None,
        get_top_hwnd=None,
        set_taskbar_visibility=None,
        on_open_settings=None,
        on_open_dashboard=None,
        on_switch_to_classic=None,
        on_quit=None,
        on_position_changed=None,
        on_record_updated=None,
        get_selectable_chars=None,
        on_target_char_changed=None,
        on_auto_switch_changed=None,
        on_hero_chars_changed=None,
        find_avatar_file=None,
        on_party_rail_changed=None,
        on_party_rail_position_changed=None,
        on_skills_only_changed=None,
        initial_x=None,
        initial_y=None,
        initial_records=None,
        initial_auto_switch=False,
        initial_hero_chars=None,
        initial_party_rail_enabled=None,
        initial_party_rail_x=None,
        initial_party_rail_y=None,
        initial_skills_only=False,
        initial_scale_percent=100,
        initial_header_scale_percent=None,
        initial_cards_scale_percent=None,
        initial_party_rail_scale_percent=100,
    ):
        self.root = root
        self.base_dir = base_dir
        self._get_top_hwnd = get_top_hwnd
        self._set_taskbar_visibility = set_taskbar_visibility
        self._on_open_settings = on_open_settings
        self._on_open_dashboard = on_open_dashboard
        self._on_switch_to_classic = on_switch_to_classic
        self._on_quit = on_quit
        self._on_position_changed = on_position_changed
        self._on_record_updated = on_record_updated
        self._get_selectable_chars = get_selectable_chars
        self._on_target_char_changed = on_target_char_changed
        self._on_auto_switch_changed = on_auto_switch_changed
        self._on_hero_chars_changed = on_hero_chars_changed
        self._on_party_rail_changed = on_party_rail_changed
        self._on_party_rail_position_changed = on_party_rail_position_changed
        self._on_skills_only_changed = on_skills_only_changed
        self.skills_only = bool(initial_skills_only)
        base_fallback_pct = clamp_scale_percent(initial_scale_percent)
        self.header_scale_percent = clamp_scale_percent(
            initial_header_scale_percent if initial_header_scale_percent is not None else base_fallback_pct
        )
        self.cards_scale_percent = clamp_scale_percent(
            initial_cards_scale_percent if initial_cards_scale_percent is not None else base_fallback_pct
        )
        self.user_scale_percent = self.header_scale_percent
        self.party_rail_scale_percent = clamp_scale_percent(initial_party_rail_scale_percent)

        self.icon_manager = SkillIconManager(base_dir, resource_resolver=resource_resolver)
        self._presenter = _Win32LayeredPresenter()
        self._use_layered = bool(self._presenter.available)

        self.screen_w = self.root.winfo_screenwidth()
        self.screen_h = self.root.winfo_screenheight()
        self._init_scaled_metrics(self.screen_w, self.screen_h)

        self.window = tk.Toplevel(self.root)
        self.window.title("Wakfu Damage Meter - Modo Foco")
        self.window.overrideredirect(True)
        self.window.config(bg=MONO_CHROMA_KEY)
        if not self._use_layered:
            self.window.attributes("-transparentcolor", MONO_CHROMA_KEY)
            self.window.attributes("-alpha", MONO_ACTIVE_ALPHA)
        self.window.attributes("-topmost", True)
        self.window.protocol("WM_DELETE_WINDOW", self._handle_wm_delete)
        self.window.withdraw()

        self.canvas = tk.Canvas(
            self.window,
            width=self.win_width,
            height=self.cards_start_y + self._s(92),
            bg=MONO_CHROMA_KEY,
            highlightthickness=0,
            bd=0
        )
        self.canvas.pack(fill="both", expand=True)

        self.visible = False
        self.clickthrough = False
        self._topmost_enabled = True
        self.target_char_pref = ""
        self.auto_switch_enabled = bool(initial_auto_switch)
        self.hero_chars = {str(c).strip() for c in (initial_hero_chars or ()) if str(c).strip()}
        self._auto_active_char = ""
        self._last_seen_turn_actor_seq = 0
        self.active_char = None
        self.active_breed_id = None

        self.records_by_char = {}
        if isinstance(initial_records, dict):
            for k, v in initial_records.items():
                try:
                    iv = int(v)
                    if iv > 0:
                        self.records_by_char[str(k)] = iv
                except (ValueError, TypeError):
                    pass
        self._fight_baseline_record = 0
        self._fight_baseline_records = {}
        self._last_combat_totals_by_char = {}

        default_x = max(4, self.screen_w - self.win_width - self._s(6))
        default_y = self._s(6)
        if isinstance(initial_x, int) and (-self.win_width // 2) <= initial_x <= (self.screen_w - 40):
            self.pos_x = initial_x
        else:
            self.pos_x = default_x
        if isinstance(initial_y, int) and 0 <= initial_y <= (self.screen_h - 60):
            self.pos_y = initial_y
        else:
            self.pos_y = default_y
        self.cur_height = self.idle_pill_h + (self.shadow_pad * 2)

        # Estado de dados
        self._last_data_sig = None
        self._header_hovered = False
        self._is_combat_active = False

        self._target_total = 0
        self._disp_total = 0.0
        self._combat_best_single_target = 0
        self._combat_targets_count = 0

        # turns_data: {turn_idx: {"total": int, "single_max": int, "skills": [(name, dmg, hits), ...]}}
        self._turns_data = {}
        self._turn_order = []  # até 3 turnos: [atual, anterior1, anterior2]

        # Estados de animação
        self._turn_disp_total = {}
        self._turn_disp_single = {}
        self._turn_hit_pulse = {}
        self._turn_cur_y = {}
        self._turn_target_y = {}
        self._turn_widths = {}
        self._turn_heights = {}
        self._turn_icon_sizes = {}
        self._turn_blur_ttl = {}
        self._icon_cur_x = {}
        self._icon_target_x = {}
        self._skill_disp_dmg = {}
        self._skill_hit_pulse = {}
        self._total_hit_pulse = 0.0

        self._floating_delta_val = 0
        self._floating_delta_age = 99.0
        self._floating_delta_dur = 0.72

        self._disp_progress = 0.0
        self._target_progress = 0.0

        self._cur_alpha = MONO_ACTIVE_ALPHA
        self._target_alpha = MONO_ACTIVE_ALPHA
        self._anim_after_id = None
        self._last_anim_ts = time.perf_counter()

        # Caches de camadas pré-renderizadas
        self._record_box_pil = None
        self._hover_controls_pil = None
        self._auto_badge_pil = None
        if hasattr(self, "party_rail") and self.party_rail is not None:
            self.party_rail.update_scale(self.ui_scale, self.screen_w, self.screen_h)
        self._card_bg_cache = {}
        self._prog_bar_cache = {}
        self._idle_pill_bg_cache = {}
        self._text_sprite_cache = OrderedDict()
        self._delta_sprite_cache = OrderedDict()
        self._fallback_tk_img = None

        self._drag_data = {"x": 0, "y": 0, "dragging": False}
        self._popup_win = None
        self._sub_popup_win = None
        self._sub_popup_kind = None
        self._popup_close_after = None
        self._popup_char_rows = []
        self._auto_badge_pil = None
        self.party_rail_enabled = (
            bool(initial_party_rail_enabled)
            if initial_party_rail_enabled is not None
            else bool(self.auto_switch_enabled)
        )
        self.party_rail = VerticalPartyRailOverlay(
            root=self.root,
            base_dir=self.base_dir,
            ui_scale=self.base_ui_scale * (self.party_rail_scale_percent / 100.0),
            resource_resolver=resource_resolver,
            find_avatar_file=find_avatar_file,
            get_top_hwnd=self._get_top_hwnd,
            set_taskbar_visibility=self._set_taskbar_visibility,
            on_select_char=self._select_char_from_menu,
            on_right_click=self._show_context_popup,
            on_position_changed=self._on_party_rail_position_changed,
            initial_enabled=self.party_rail_enabled,
            initial_x=initial_party_rail_x,
            initial_y=initial_party_rail_y,
        )
        self._bind_events()
        self._apply_geometry()

    def _sh(self, base_px: float, minimum: int = 1) -> int:
        """Escala dimensões do Topo (contador de dano, pílula fora de combate e barra de hover)."""
        return max(minimum, int(round(base_px * self.header_scale)))

    def _sc(self, base_px: float, minimum: int = 1) -> int:
        """Escala dimensões dos Cards de Turno / Skills."""
        return max(minimum, int(round(base_px * self.cards_scale)))

    def _s(self, base_px: float, minimum: int = 1) -> int:
        return self._sh(base_px, minimum)

    def _init_scaled_metrics(self, screen_w: int, screen_h: int):
        """Calcula dimensões proporcionais independentes para Topo (header_scale) e Cards (cards_scale)."""
        self.screen_w = int(screen_w)
        self.screen_h = int(screen_h)
        self.base_ui_scale = compute_ui_scale(self.screen_w, self.screen_h)
        h_pct = getattr(self, "header_scale_percent", getattr(self, "user_scale_percent", 100))
        c_pct = getattr(self, "cards_scale_percent", getattr(self, "user_scale_percent", 100))
        self.header_scale = max(0.48, min(3.2, self.base_ui_scale * (h_pct / 100.0)))
        self.cards_scale = max(0.48, min(3.2, self.base_ui_scale * (c_pct / 100.0)))
        self.ui_scale = self.header_scale

        self.header_win_w = self._sh(BASE_WINDOW_WIDTH, 200)
        self.cards_win_w = self._sc(BASE_WINDOW_WIDTH, 200)
        self.right_pad = max(self._sh(BASE_RIGHT_PAD, 6), self._sc(BASE_RIGHT_PAD, 6))
        self.shadow_pad = self._sc(BASE_SHADOW_PAD, 5)
        self.header_shadow_pad = self._sh(BASE_SHADOW_PAD, 5)
        self.win_width = max(self.header_win_w, self.cards_win_w)

        self.record_box_w = self._sh(BASE_RECORD_BOX_W, 74)
        self.record_box_h = self._sh(BASE_RECORD_BOX_H, 32)
        self.record_box_y = self._sh(BASE_RECORD_BOX_Y, 4)
        self.header_base_y = self._sh(BASE_HEADER_BASE_Y, 32)
        self.prog_w = self._sh(BASE_PROG_W, 150)
        self.prog_h = self._sh(BASE_PROG_H, 5)
        self.cards_start_y = self._sh(BASE_CARDS_START_Y, 86)
        self.skills_only_top_y = self._sh(BASE_SKILLS_ONLY_TOP_Y, 20)
        self.idle_pill_h = self._sh(BASE_IDLE_PILL_H, 22)

        self.card_radius = self._sc(BASE_CARD_RADIUS, 4)
        self.card_gap = self._sc(BASE_CARD_GAP, 4)
        self.card_header_h = self._sc(BASE_CARD_HEADER_H, 18)
        self.card_pad_x = self._sc(BASE_CARD_PAD_X, 5)
        self.card_pad_bottom = self._sc(BASE_CARD_PAD_BOTTOM, 3)
        self.card_min_w = self._sc(BASE_CARD_MIN_W, 100)
        self.card_max_w = max(self.card_min_w, self.cards_win_w - (self.right_pad * 2))

        self.icon_base_size = self._sc(BASE_ICON_SIZE, 18)
        self.icon_min_size = self._sc(BASE_ICON_MIN_SIZE, 13)
        self.icon_gap = self._sc(BASE_ICON_GAP, 3)
        self.icon_label_h = self._sc(BASE_ICON_LABEL_H, 8)

        est_card_h = self.card_header_h + self.icon_base_size + self.icon_label_h + self.card_pad_bottom
        dyn_max_h = (
            self.cards_start_y
            + (MONO_MAX_VISIBLE_TURNS * (est_card_h + self.card_gap))
            + (self.shadow_pad * 2)
            + self._sc(12, 8)
        )
        self.max_height = max(self._sh(BASE_MAX_HEIGHT, 240), dyn_max_h)

        self._record_box_pil = None
        self._hover_controls_pil = None
        self._auto_badge_pil = None
        if hasattr(self, "_card_bg_cache"):
            self._card_bg_cache.clear()
        if hasattr(self, "_prog_bar_cache"):
            self._prog_bar_cache.clear()
        if hasattr(self, "_idle_pill_bg_cache"):
            self._idle_pill_bg_cache.clear()
        if hasattr(self, "_text_sprite_cache"):
            self._text_sprite_cache.clear()
        if hasattr(self, "_delta_sprite_cache"):
            self._delta_sprite_cache.clear()
        if hasattr(self, "party_rail") and self.party_rail is not None:
            r_pct = getattr(self, "party_rail_scale_percent", 100)
            self.party_rail.update_scale(self.base_ui_scale * (r_pct / 100.0), self.screen_w, self.screen_h)

    def _relayout_visible_turns(self):
        """Recalcula posições e tamanhos dos cards de turno já visíveis (ex.: ao mudar escala ao vivo)."""
        cursor_y = 0.0
        for t_idx in self._turn_order:
            t_info = self._turns_data.get(t_idx)
            if not t_info:
                continue
            skills = t_info.get("skills") or []
            card_w, card_h, icon_sz, icon_gap = self._compute_single_row_metrics(len(skills))
            self._turn_widths[t_idx] = card_w
            self._turn_heights[t_idx] = card_h
            self._turn_icon_sizes[t_idx] = icon_sz
            self._turn_target_y[t_idx] = cursor_y
            self._turn_cur_y[t_idx] = cursor_y
            for slot_idx, (sk_name, _sk_dmg, _sk_hits) in enumerate(skills):
                tx = float(self.card_pad_x + slot_idx * (icon_sz + icon_gap))
                key = (t_idx, sk_name)
                self._icon_target_x[key] = tx
                self._icon_cur_x[key] = tx
            cursor_y += card_h + self.card_gap
        if self._is_idle_pill_mode():
            self.cur_height = self.idle_pill_h + (self.shadow_pad * 2)
        else:
            origin_y = self.skills_only_top_y if self.skills_only else self.cards_start_y
            if self._turn_order:
                content_h = int(cursor_y)
            elif not self.active_char:
                content_h = self._s(48, 32)
            else:
                content_h = 0
            min_h = (self.skills_only_top_y + self.idle_pill_h + self.shadow_pad) if self.skills_only else (self.cards_start_y + self.shadow_pad)
            self.cur_height = max(min_h, min(origin_y + content_h + self.shadow_pad, self.max_height))

    def _is_idle_pill_mode(self) -> bool:
        """Retorna True fora de combate (sem cards ativos), exibindo a pílula compacta unificada."""
        return (not bool(getattr(self, "_is_combat_active", False))) and (not bool(getattr(self, "_turn_order", [])))

    def set_skills_only(self, enabled: bool):
        """Ativa/desativa o Modo Só Skills (oculta o contador de dano do topo em combate)."""
        flag = bool(enabled)
        if flag == self.skills_only:
            return
        self.skills_only = flag
        self._last_data_sig = None
        self._relayout_visible_turns()
        self._apply_geometry()
        if self.visible:
            self._render()

    def _toggle_skills_only_from_menu(self):
        new_state = not bool(self.skills_only)
        self.set_skills_only(new_state)
        if self._on_skills_only_changed:
            self._on_skills_only_changed(new_state)
        elif self.visible:
            self._render()

    def _apply_scale_change_preserving_right_edge(self):
        old_w = self.win_width
        right_anchor = self.pos_x + old_w
        self._init_scaled_metrics(self.screen_w, self.screen_h)
        self.pos_x = max(4, min(self.screen_w - self.win_width - 4, right_anchor - self.win_width))
        self.pos_y = max(0, min(self.pos_y, max(0, self.screen_h - 60)))
        self._relayout_visible_turns()
        self._last_data_sig = None
        self._apply_geometry()
        if self.visible:
            self._render()

    def set_header_scale_percent(self, percent: int):
        """Altera a escala do Topo (contador de dano + pílula) ao vivo (75%..150%, passo 5%)."""
        pct = clamp_scale_percent(percent)
        if pct == self.header_scale_percent:
            return
        self.header_scale_percent = pct
        self.user_scale_percent = pct
        self._apply_scale_change_preserving_right_edge()

    def set_cards_scale_percent(self, percent: int):
        """Altera a escala dos Cards de Skills/Turnos ao vivo (75%..150%, passo 5%)."""
        pct = clamp_scale_percent(percent)
        if pct == self.cards_scale_percent:
            return
        self.cards_scale_percent = pct
        self._apply_scale_change_preserving_right_edge()

    def set_scale_percent(self, percent: int):
        """Altera ambas as escalas do Modo Foco (compatibilidade legada, 75%..150%, passo 5%)."""
        pct = clamp_scale_percent(percent)
        if pct == self.header_scale_percent and pct == self.cards_scale_percent:
            return
        self.header_scale_percent = pct
        self.cards_scale_percent = pct
        self.user_scale_percent = pct
        self._apply_scale_change_preserving_right_edge()

    def set_party_rail_scale_percent(self, percent: int):
        """Altera a escala da Barra Lateral de Equipe (esquerda) ao vivo (75%..150%, passo 5%)."""
        pct = clamp_scale_percent(percent)
        if pct == self.party_rail_scale_percent:
            return
        self.party_rail_scale_percent = pct
        if hasattr(self, "party_rail") and self.party_rail is not None:
            self.party_rail.update_scale(self.base_ui_scale * (pct / 100.0), self.screen_w, self.screen_h)

    # ============================== CONTROLE DE JANELA ==============================

    def is_popup_open(self) -> bool:
        for w in (getattr(self, "_popup_win", None), getattr(self, "_sub_popup_win", None)):
            if w is not None:
                try:
                    if w.winfo_exists():
                        return True
                except Exception:
                    pass
        return False

    def _cancel_popup_close(self):
        aid = getattr(self, "_popup_close_after", None)
        if aid is not None:
            try:
                self.root.after_cancel(aid)
            except Exception:
                pass
            self._popup_close_after = None

    def _close_sub_popup(self):
        sub = getattr(self, "_sub_popup_win", None)
        self._sub_popup_win = None
        self._sub_popup_kind = None
        self._popup_char_rows = []
        if sub is not None:
            try:
                if sub.winfo_exists():
                    sub.destroy()
            except Exception:
                pass

    def _close_context_popup(self):
        self._cancel_popup_close()
        self._close_sub_popup()
        pop = getattr(self, "_popup_win", None)
        self._popup_win = None
        if pop is not None:
            try:
                if pop.winfo_exists():
                    pop.destroy()
            except Exception:
                pass

    def _schedule_popup_focus_check(self):
        self._cancel_popup_close()
        def _check():
            self._popup_close_after = None
            if not self.is_popup_open():
                return
            try:
                focused = self.root.focus_get()
            except Exception:
                focused = None
            if focused is not None:
                try:
                    top = focused.winfo_toplevel()
                    if top in (self._popup_win, self._sub_popup_win):
                        return
                except Exception:
                    pass
            self._close_context_popup()
        try:
            self._popup_close_after = self.root.after(140, _check)
        except Exception:
            pass

    def _get_clean_char_lists(self):
        combat_chars = []
        other_chars = []
        if self._get_selectable_chars:
            try:
                res = self._get_selectable_chars()
                if isinstance(res, tuple) and len(res) == 2:
                    combat_chars, other_chars = list(res[0] or []), list(res[1] or [])
            except Exception:
                pass
        elif self.active_char:
            combat_chars = [self.active_char]

        seen = set()
        clean_combat = []
        for c in combat_chars:
            cn = str(c).strip()
            if cn and cn not in seen:
                seen.add(cn)
                clean_combat.append(cn)

        clean_other = []
        for c in other_chars:
            cn = str(c).strip()
            if cn and cn not in seen:
                seen.add(cn)
                clean_other.append(cn)

        if self.target_char_pref and self.target_char_pref not in seen:
            seen.add(self.target_char_pref)
            clean_other.insert(0, self.target_char_pref)

        for hc in sorted(self.hero_chars):
            if hc and hc not in seen:
                seen.add(hc)
                clean_other.append(hc)

        return clean_combat, clean_other

    def _select_char_from_menu(self, char_name: str):
        cleaned = (char_name or "").strip()
        self._close_context_popup()
        if not cleaned:
            return
        self.set_target_char(cleaned)
        if self._on_target_char_changed:
            self._on_target_char_changed(cleaned)

    def _toggle_auto_switch_from_menu(self):
        new_state = not bool(self.auto_switch_enabled)
        self.set_auto_switch(new_state)
        if self._on_auto_switch_changed:
            self._on_auto_switch_changed(new_state)
        elif self.visible:
            self._render()

    def _toggle_hero_char_from_menu(self, char_name: str):
        cleaned = (char_name or "").strip()
        if not cleaned:
            return False
        updated = set(self.hero_chars)
        if cleaned in updated:
            updated.discard(cleaned)
            is_checked = False
        else:
            updated.add(cleaned)
            is_checked = True
        self.set_hero_chars(updated)
        if self._on_hero_chars_changed:
            self._on_hero_chars_changed(set(updated))
        elif self.visible:
            self._render()
        return is_checked

    def _open_char_sub_popup(self, anchor_x: int, anchor_y: int, parent_w: int):
        self._cancel_popup_close()
        if self._sub_popup_kind == "char" and self._sub_popup_win is not None:
            try:
                if self._sub_popup_win.winfo_exists():
                    return
            except Exception:
                pass
        self._close_sub_popup()

        clean_combat, clean_other = self._get_clean_char_lists()

        sub = tk.Toplevel(self.root)
        sub.withdraw()
        sub.overrideredirect(True)
        sub.config(bg="#3a3a4a")
        sub.attributes("-topmost", True)
        self._sub_popup_win = sub
        self._sub_popup_kind = "char"

        inner = tk.Frame(sub, bg="#1a1a20", padx=2, pady=3)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        total_rows = (
            (1 + len(clean_combat) if clean_combat else 0)
            + (1 + len(clean_other) if clean_other else 0)
        )
        use_scroll = (total_rows > 11)
        if use_scroll:
            canvas = tk.Canvas(inner, bg="#1a1a20", width=190, height=250, highlightthickness=0, bd=0)
            sb = tk.Scrollbar(inner, orient="vertical", command=canvas.yview)
            list_box = tk.Frame(canvas, bg="#1a1a20")
            list_box.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
            wid = canvas.create_window((0, 0), window=list_box, anchor="nw")
            canvas.bind("<Configure>", lambda e: canvas.itemconfig(wid, width=e.width))
            canvas.configure(yscrollcommand=sb.set)
            canvas.pack(side="left", fill="both", expand=True)
            sb.pack(side="right", fill="y")
            def _on_wheel(ev):
                if ev.num == 5 or getattr(ev, "delta", 0) < 0:
                    canvas.yview_scroll(1, "units")
                elif ev.num == 4 or getattr(ev, "delta", 0) > 0:
                    canvas.yview_scroll(-1, "units")
            canvas.bind("<MouseWheel>", _on_wheel)
            list_box.bind("<MouseWheel>", _on_wheel)
        else:
            list_box = inner
            _on_wheel = None

        self._popup_char_rows = []

        def _add_header(txt):
            lbl = tk.Label(
                list_box, text=txt, bg="#1a1a20", fg="#8a8f9c",
                font=("Segoe UI", 8, "bold"), anchor="w", padx=10, pady=2
            )
            lbl.pack(fill="x")
            if _on_wheel:
                lbl.bind("<MouseWheel>", _on_wheel)

        def _add_char_item(cname):
            current_disp = self.active_char if self.auto_switch_enabled else self.target_char_pref
            is_sel = (current_disp == cname)
            prefix = "✓ " if is_sel else "   "
            fg_norm = "#e8c95a" if is_sel else "#ffffff"
            lbl = tk.Label(
                list_box,
                text=f"{prefix}{cname}",
                bg="#1a1a20",
                fg=fg_norm,
                font=("Segoe UI", 9, "bold" if is_sel else "normal"),
                anchor="w",
                padx=10,
                pady=4,
                cursor="hand2"
            )
            lbl.pack(fill="x")
            lbl.bind("<Enter>", lambda e, w=lbl: (self._cancel_popup_close(), w.config(bg="#2d2d38", fg="#e8c95a")))
            lbl.bind("<Leave>", lambda e, w=lbl, f=fg_norm: w.config(bg="#1a1a20", fg=f))
            lbl.bind("<Button-1>", lambda e, n=cname: self._select_char_from_menu(n))
            if _on_wheel:
                lbl.bind("<MouseWheel>", _on_wheel)
            self._popup_char_rows.append((cname, lbl))

        if not clean_combat and not clean_other:
            _add_header("Nenhum personagem detectado")
        else:
            if clean_combat:
                _add_header("— Em Combate —")
                for cname in clean_combat:
                    _add_char_item(cname)
            if clean_other:
                if clean_combat:
                    tk.Frame(list_box, bg="#2c2c38", height=1).pack(fill="x", padx=6, pady=3)
                _add_header("— Outros Conhecidos —")
                for cname in clean_other:
                    _add_char_item(cname)

        sub.bind("<Escape>", lambda e: self._close_context_popup())
        sub.bind("<FocusOut>", lambda e: self._schedule_popup_focus_check())
        sub.bind("<Enter>", lambda e: self._cancel_popup_close())

        sub.update_idletasks()
        sw = max(175, sub.winfo_reqwidth() if hasattr(sub, "winfo_reqwidth") else 190)
        sh = max(36, sub.winfo_reqheight() if hasattr(sub, "winfo_reqheight") else 120)
        scr_w = self.root.winfo_screenwidth()
        scr_h = self.root.winfo_screenheight()

        # Abre à esquerda se não couber à direita do menu principal
        if anchor_x + parent_w + sw + 6 <= scr_w:
            sx = anchor_x + parent_w - 2
        else:
            sx = max(4, anchor_x - sw + 2)
        sy = max(4, min(anchor_y, scr_h - sh - 8))
        sub.geometry(f"{sw}x{sh}+{sx}+{sy}")

        if self._set_taskbar_visibility:
            self._set_taskbar_visibility(sub, show=False)
        sub.deiconify()
        sub.attributes("-topmost", True)
        sub.lift()

    def _open_heroes_sub_popup(self, anchor_x: int, anchor_y: int, parent_w: int, on_count_changed=None):
        self._cancel_popup_close()
        if self._sub_popup_kind == "heroes" and self._sub_popup_win is not None:
            try:
                if self._sub_popup_win.winfo_exists():
                    return
            except Exception:
                pass
        self._close_sub_popup()

        clean_combat, clean_other = self._get_clean_char_lists()

        sub = tk.Toplevel(self.root)
        sub.withdraw()
        sub.overrideredirect(True)
        sub.config(bg="#3a3a4a")
        sub.attributes("-topmost", True)
        self._sub_popup_win = sub
        self._sub_popup_kind = "heroes"

        inner = tk.Frame(sub, bg="#1a1a20", padx=2, pady=3)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        total_rows = (
            (1 + len(clean_combat) if clean_combat else 0)
            + (1 + len(clean_other) if clean_other else 0)
        )
        use_scroll = (total_rows > 11)
        if use_scroll:
            canvas = tk.Canvas(inner, bg="#1a1a20", width=195, height=250, highlightthickness=0, bd=0)
            sb = tk.Scrollbar(inner, orient="vertical", command=canvas.yview)
            list_box = tk.Frame(canvas, bg="#1a1a20")
            list_box.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
            wid = canvas.create_window((0, 0), window=list_box, anchor="nw")
            canvas.bind("<Configure>", lambda e: canvas.itemconfig(wid, width=e.width))
            canvas.configure(yscrollcommand=sb.set)
            canvas.pack(side="left", fill="both", expand=True)
            sb.pack(side="right", fill="y")
            def _on_wheel(ev):
                if ev.num == 5 or getattr(ev, "delta", 0) < 0:
                    canvas.yview_scroll(1, "units")
                elif ev.num == 4 or getattr(ev, "delta", 0) > 0:
                    canvas.yview_scroll(-1, "units")
            canvas.bind("<MouseWheel>", _on_wheel)
            list_box.bind("<MouseWheel>", _on_wheel)
        else:
            list_box = inner
            _on_wheel = None

        def _add_header(txt):
            lbl = tk.Label(
                list_box, text=txt, bg="#1a1a20", fg="#8a8f9c",
                font=("Segoe UI", 8, "bold"), anchor="w", padx=10, pady=2
            )
            lbl.pack(fill="x")
            if _on_wheel:
                lbl.bind("<MouseWheel>", _on_wheel)

        def _add_hero_item(cname):
            state_box = {"checked": (cname in self.hero_chars)}

            def _style_lbl(lbl_w, hovered=False):
                chk = state_box["checked"]
                mark = "☑ " if chk else "☐ "
                if hovered:
                    bg = "#2d2d38"
                    fg = "#6ee0a4" if chk else "#e8c95a"
                else:
                    bg = "#1a1a20"
                    fg = "#4caf7d" if chk else "#ffffff"
                lbl_w.config(
                    text=f"{mark}{cname}",
                    bg=bg, fg=fg,
                    font=("Segoe UI", 9, "bold" if chk else "normal")
                )

            lbl = tk.Label(
                list_box, text="", bg="#1a1a20", fg="#ffffff",
                font=("Segoe UI", 9), anchor="w", padx=10, pady=4, cursor="hand2"
            )
            _style_lbl(lbl, hovered=False)
            lbl.pack(fill="x")

            def _on_click(ev, n=cname, w=lbl):
                self._cancel_popup_close()
                state_box["checked"] = self._toggle_hero_char_from_menu(n)
                _style_lbl(w, hovered=True)
                if on_count_changed:
                    try:
                        on_count_changed(len(self.hero_chars))
                    except Exception:
                        pass

            lbl.bind("<Enter>", lambda e, w=lbl: (self._cancel_popup_close(), _style_lbl(w, hovered=True)))
            lbl.bind("<Leave>", lambda e, w=lbl: _style_lbl(w, hovered=False))
            lbl.bind("<Button-1>", _on_click)
            if _on_wheel:
                lbl.bind("<MouseWheel>", _on_wheel)

        if not clean_combat and not clean_other:
            _add_header("Nenhum personagem detectado")
        else:
            if clean_combat:
                _add_header("— Em Combate —")
                for cname in clean_combat:
                    _add_hero_item(cname)
            if clean_other:
                if clean_combat:
                    tk.Frame(list_box, bg="#2c2c38", height=1).pack(fill="x", padx=6, pady=3)
                _add_header("— Outros Conhecidos —")
                for cname in clean_other:
                    _add_hero_item(cname)

        sub.bind("<Escape>", lambda e: self._close_context_popup())
        sub.bind("<FocusOut>", lambda e: self._schedule_popup_focus_check())
        sub.bind("<Enter>", lambda e: self._cancel_popup_close())

        sub.update_idletasks()
        sw = max(185, sub.winfo_reqwidth() if hasattr(sub, "winfo_reqwidth") else 195)
        sh = max(36, sub.winfo_reqheight() if hasattr(sub, "winfo_reqheight") else 120)
        scr_w = self.root.winfo_screenwidth()
        scr_h = self.root.winfo_screenheight()

        if anchor_x + parent_w + sw + 6 <= scr_w:
            sx = anchor_x + parent_w - 2
        else:
            sx = max(4, anchor_x - sw + 2)
        sy = max(4, min(anchor_y, scr_h - sh - 8))
        sub.geometry(f"{sw}x{sh}+{sx}+{sy}")

        if self._set_taskbar_visibility:
            self._set_taskbar_visibility(sub, show=False)
        sub.deiconify()
        sub.attributes("-topmost", True)
        sub.lift()

    def _show_context_popup(self, x_root: int, y_root: int):
        self._close_context_popup()

        pop = tk.Toplevel(self.root)
        pop.withdraw()
        pop.overrideredirect(True)
        pop.config(bg="#3a3a4a")
        pop.attributes("-topmost", True)
        pop._menu_imgs = []
        self._popup_win = pop

        inner = tk.Frame(pop, bg="#1a1a20", padx=2, pady=3)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        if not hasattr(self, "_ctx_icon_cache"):
            self._ctx_icon_cache = {}

        def _get_ctx_icon(kind: str, color_hex: str, size: int = 15):
            key = (kind, color_hex, size)
            cached = self._ctx_icon_cache.get(key)
            if cached is not None:
                return cached
            hx = color_hex.lstrip("#")
            rgb = (int(hx[0:2], 16), int(hx[2:4], 16), int(hx[4:6], 16), 255)
            s = size * 4
            im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
            d = ImageDraw.Draw(im)
            w_ln = max(4, s // 10)
            if kind == "user":
                d.ellipse((s * 0.32, s * 0.14, s * 0.68, s * 0.50), fill=rgb)
                d.pieslice((s * 0.14, s * 0.52, s * 0.86, s * 1.18), start=180, end=360, fill=rgb)
            elif kind == "swap":
                y1, y2 = s * 0.34, s * 0.66
                d.line((s * 0.16, y1, s * 0.80, y1), fill=rgb, width=w_ln)
                d.polygon([(s * 0.86, y1), (s * 0.66, y1 - s * 0.16), (s * 0.66, y1 + s * 0.16)], fill=rgb)
                d.line((s * 0.84, y2, s * 0.20, y2), fill=rgb, width=w_ln)
                d.polygon([(s * 0.14, y2), (s * 0.34, y2 - s * 0.16), (s * 0.34, y2 + s * 0.16)], fill=rgb)
            elif kind == "star":
                pts = []
                cx, cy = s * 0.5, s * 0.52
                r_out, r_in = s * 0.38, s * 0.17
                for i in range(10):
                    ang = math.radians(-90 + i * 36)
                    r = r_out if i % 2 == 0 else r_in
                    pts.append((cx + math.cos(ang) * r, cy + math.sin(ang) * r))
                d.polygon(pts, fill=rgb)
            elif kind == "rail":
                for ry in (0.24, 0.50, 0.76):
                    d.rounded_rectangle((s * 0.16, s * (ry - 0.07), s * 0.84, s * (ry + 0.07)), radius=s * 0.06, fill=rgb)
            elif kind == "cards":
                d.rounded_rectangle((s * 0.16, s * 0.18, s * 0.84, s * 0.46), radius=s * 0.08, outline=rgb, width=w_ln)
                d.rounded_rectangle((s * 0.26, s * 0.54, s * 0.84, s * 0.82), radius=s * 0.08, outline=rgb, width=w_ln)
            elif kind == "bars":
                d.rounded_rectangle((s * 0.14, s * 0.56, s * 0.32, s * 0.86), radius=s * 0.05, fill=rgb)
                d.rounded_rectangle((s * 0.41, s * 0.36, s * 0.59, s * 0.86), radius=s * 0.05, fill=rgb)
                d.rounded_rectangle((s * 0.68, s * 0.16, s * 0.86, s * 0.86), radius=s * 0.05, fill=rgb)
            elif kind == "gear":
                cx, cy = s * 0.5, s * 0.5
                for i in range(8):
                    ang = math.radians(i * 45)
                    tx = cx + math.cos(ang) * (s * 0.33)
                    ty = cy + math.sin(ang) * (s * 0.33)
                    d.ellipse((tx - s * 0.09, ty - s * 0.09, tx + s * 0.09, ty + s * 0.09), fill=rgb)
                d.ellipse((cx - s * 0.29, cy - s * 0.29, cx + s * 0.29, cy + s * 0.29), fill=rgb)
                d.ellipse((cx - s * 0.13, cy - s * 0.13, cx + s * 0.13, cy + s * 0.13), fill=(0, 0, 0, 0))
            elif kind == "reset_pos":
                d.arc((s * 0.18, s * 0.18, s * 0.82, s * 0.82), start=45, end=325, fill=rgb, width=w_ln)
                d.polygon([(s * 0.22, s * 0.26), (s * 0.44, s * 0.16), (s * 0.38, s * 0.40)], fill=rgb)
            elif kind == "trophy":
                d.rounded_rectangle((s * 0.26, s * 0.16, s * 0.74, s * 0.54), radius=s * 0.14, fill=rgb)
                d.arc((s * 0.14, s * 0.22, s * 0.36, s * 0.46), start=90, end=270, fill=rgb, width=w_ln)
                d.arc((s * 0.64, s * 0.22, s * 0.86, s * 0.46), start=270, end=90, fill=rgb, width=w_ln)
                d.rectangle((s * 0.44, s * 0.52, s * 0.56, s * 0.72), fill=rgb)
                d.rounded_rectangle((s * 0.28, s * 0.72, s * 0.72, s * 0.84), radius=s * 0.05, fill=rgb)
            elif kind == "close":
                p0, p1 = s * 0.22, s * 0.78
                d.line((p0, p0, p1, p1), fill=rgb, width=w_ln)
                d.line((p1, p0, p0, p1), fill=rgb, width=w_ln)
            out = ImageTk.PhotoImage(im.resize((size, size), Image.Resampling.LANCZOS))
            self._ctx_icon_cache[key] = out
            return out

        def _run_action(cb):
            self._close_context_popup()
            if cb:
                self.root.after(10, cb)

        # Item de submenu: Personagem
        char_ic_n = _get_ctx_icon("user", "#ffffff")
        char_ic_h = _get_ctx_icon("user", "#e8c95a")
        pop._menu_imgs.extend((char_ic_n, char_ic_h))
        char_row = tk.Frame(inner, bg="#1a1a20", cursor="hand2")
        char_row.pack(fill="x")
        char_lbl_l = tk.Label(
            char_row, text=" Personagem", image=char_ic_n, compound="left", bg="#1a1a20", fg="#ffffff",
            font=("Segoe UI", 9), anchor="w", padx=10, pady=5, cursor="hand2"
        )
        char_lbl_l.pack(side="left", fill="x", expand=True)
        char_lbl_r = tk.Label(
            char_row, text="▸", bg="#1a1a20", fg="#e8c95a",
            font=("Segoe UI", 9), anchor="e", padx=8, pady=5, cursor="hand2"
        )
        char_lbl_r.pack(side="right")

        def _open_sub_here(ev=None):
            self._cancel_popup_close()
            try:
                px = pop.winfo_rootx()
                py = pop.winfo_rooty()
                pw = pop.winfo_width() or 215
            except Exception:
                px, py, pw = x_root, y_root, 215
            self._open_char_sub_popup(px, py, pw)

        def _hl_char_row(on: bool):
            bg = "#2d2d38" if on else "#1a1a20"
            fg = "#e8c95a" if on else "#ffffff"
            char_row.config(bg=bg)
            char_lbl_l.config(bg=bg, fg=fg, image=char_ic_h if on else char_ic_n)
            char_lbl_r.config(bg=bg)
            if on:
                _open_sub_here()

        for w_c in (char_row, char_lbl_l, char_lbl_r):
            w_c.bind("<Enter>", lambda e: _hl_char_row(True))
            w_c.bind("<Leave>", lambda e: _hl_char_row(False))
            w_c.bind("<Button-1>", _open_sub_here)

        # Toggle rápido: Troca Automática (Heróis)
        auto_is_on = bool(self.auto_switch_enabled)
        auto_txt = " Troca Automática (Heróis): ON" if auto_is_on else " Troca Automática (Heróis): OFF"
        auto_fg = "#4caf7d" if auto_is_on else "#cccccc"
        auto_ic_n = _get_ctx_icon("swap", auto_fg)
        auto_ic_h = _get_ctx_icon("swap", "#e8c95a")
        pop._menu_imgs.extend((auto_ic_n, auto_ic_h))
        auto_lbl = tk.Label(
            inner, text=auto_txt, image=auto_ic_n, compound="left", bg="#1a1a20", fg=auto_fg,
            font=("Segoe UI", 9, "bold" if auto_is_on else "normal"),
            anchor="w", padx=10, pady=5, cursor="hand2"
        )
        auto_lbl.pack(fill="x")
        auto_lbl.bind("<Enter>", lambda e, w=auto_lbl, ih=auto_ic_h: (self._cancel_popup_close(), self._close_sub_popup(), w.config(bg="#2d2d38", fg="#e8c95a", image=ih)))
        auto_lbl.bind("<Leave>", lambda e, w=auto_lbl, f=auto_fg, in_=auto_ic_n: w.config(bg="#1a1a20", fg=f, image=in_))
        auto_lbl.bind("<Button-1>", lambda e: _run_action(self._toggle_auto_switch_from_menu))

        # Submenu: Heróis Monitorados (N) ▸
        heroes_ic_n = _get_ctx_icon("star", "#ffffff")
        heroes_ic_h = _get_ctx_icon("star", "#e8c95a")
        pop._menu_imgs.extend((heroes_ic_n, heroes_ic_h))
        heroes_row = tk.Frame(inner, bg="#1a1a20", cursor="hand2")
        heroes_row.pack(fill="x")
        heroes_lbl_l = tk.Label(
            heroes_row, text=f" Heróis Monitorados ({len(self.hero_chars)})", image=heroes_ic_n, compound="left", bg="#1a1a20", fg="#ffffff",
            font=("Segoe UI", 9), anchor="w", padx=10, pady=5, cursor="hand2"
        )
        heroes_lbl_l.pack(side="left", fill="x", expand=True)
        heroes_lbl_r = tk.Label(
            heroes_row, text="▸", bg="#1a1a20", fg="#e8c95a",
            font=("Segoe UI", 9), anchor="e", padx=8, pady=5, cursor="hand2"
        )
        heroes_lbl_r.pack(side="right")

        def _update_heroes_count_lbl(new_count: int):
            try:
                if heroes_lbl_l.winfo_exists():
                    heroes_lbl_l.config(text=f" Heróis Monitorados ({new_count})")
            except Exception:
                pass

        def _open_heroes_sub_here(ev=None):
            self._cancel_popup_close()
            try:
                px = pop.winfo_rootx()
                py = heroes_row.winfo_rooty()
                pw = pop.winfo_width() or 230
            except Exception:
                px, py, pw = x_root, y_root + 52, 230
            self._open_heroes_sub_popup(px, py, pw, on_count_changed=_update_heroes_count_lbl)

        def _hl_heroes_row(on: bool):
            bg = "#2d2d38" if on else "#1a1a20"
            fg = "#e8c95a" if on else "#ffffff"
            heroes_row.config(bg=bg)
            heroes_lbl_l.config(bg=bg, fg=fg, image=heroes_ic_h if on else heroes_ic_n)
            heroes_lbl_r.config(bg=bg)
            if on:
                _open_heroes_sub_here()

        for w_h in (heroes_row, heroes_lbl_l, heroes_lbl_r):
            w_h.bind("<Enter>", lambda e: _hl_heroes_row(True))
            w_h.bind("<Leave>", lambda e: _hl_heroes_row(False))
            w_h.bind("<Button-1>", _open_heroes_sub_here)

        # Toggle discreto: Ranking Vertical (Equipe)
        rail_is_on = bool(self.party_rail_enabled)
        rail_txt = " Ranking Vertical (Equipe): ON" if rail_is_on else " Ranking Vertical (Equipe): OFF"
        rail_fg = "#4caf7d" if rail_is_on else "#cccccc"
        rail_ic_n = _get_ctx_icon("rail", rail_fg)
        rail_ic_h = _get_ctx_icon("rail", "#e8c95a")
        pop._menu_imgs.extend((rail_ic_n, rail_ic_h))
        rail_lbl = tk.Label(
            inner, text=rail_txt, image=rail_ic_n, compound="left", bg="#1a1a20", fg=rail_fg,
            font=("Segoe UI", 9, "bold" if rail_is_on else "normal"),
            anchor="w", padx=10, pady=5, cursor="hand2"
        )
        rail_lbl.pack(fill="x")
        rail_lbl.bind("<Enter>", lambda e, w=rail_lbl, ih=rail_ic_h: (self._cancel_popup_close(), self._close_sub_popup(), w.config(bg="#2d2d38", fg="#e8c95a", image=ih)))
        rail_lbl.bind("<Leave>", lambda e, w=rail_lbl, f=rail_fg, in_=rail_ic_n: w.config(bg="#1a1a20", fg=f, image=in_))
        rail_lbl.bind("<Button-1>", lambda e: _run_action(self._toggle_party_rail_from_menu))

        # Toggle discreto: Modo Só Skills (ocultar topo de dano em combate)
        sk_only_on = bool(self.skills_only)
        sk_only_txt = " Modo Só Skills (sem topo): ON" if sk_only_on else " Modo Só Skills (sem topo): OFF"
        sk_only_fg = "#4caf7d" if sk_only_on else "#cccccc"
        sk_ic_n = _get_ctx_icon("cards", sk_only_fg)
        sk_ic_h = _get_ctx_icon("cards", "#e8c95a")
        pop._menu_imgs.extend((sk_ic_n, sk_ic_h))
        sk_only_lbl = tk.Label(
            inner, text=sk_only_txt, image=sk_ic_n, compound="left", bg="#1a1a20", fg=sk_only_fg,
            font=("Segoe UI", 9, "bold" if sk_only_on else "normal"),
            anchor="w", padx=10, pady=5, cursor="hand2"
        )
        sk_only_lbl.pack(fill="x")
        sk_only_lbl.bind("<Enter>", lambda e, w=sk_only_lbl, ih=sk_ic_h: (self._cancel_popup_close(), self._close_sub_popup(), w.config(bg="#2d2d38", fg="#e8c95a", image=ih)))
        sk_only_lbl.bind("<Leave>", lambda e, w=sk_only_lbl, f=sk_only_fg, in_=sk_ic_n: w.config(bg="#1a1a20", fg=f, image=in_))
        sk_only_lbl.bind("<Button-1>", lambda e: _run_action(self._toggle_skills_only_from_menu))

        tk.Frame(inner, bg="#2c2c38", height=1).pack(fill="x", padx=6, pady=3)

        def _add_item(label_txt, callback, fg_color="#ffffff", icon_kind=None):
            ic_n = _get_ctx_icon(icon_kind, fg_color) if icon_kind else None
            ic_h = _get_ctx_icon(icon_kind, "#e8c95a") if icon_kind else None
            if ic_n:
                pop._menu_imgs.extend((ic_n, ic_h))
            lbl = tk.Label(
                inner,
                text=f" {label_txt}" if ic_n else label_txt,
                image=ic_n if ic_n else "",
                compound="left" if ic_n else "none",
                bg="#1a1a20", fg=fg_color,
                font=("Segoe UI", 9), anchor="w", padx=10, pady=5, cursor="hand2"
            )
            lbl.pack(fill="x")
            if ic_n:
                lbl.bind("<Enter>", lambda e, w=lbl, ih=ic_h: (self._cancel_popup_close(), self._close_sub_popup(), w.config(bg="#2d2d38", fg="#e8c95a", image=ih)))
                lbl.bind("<Leave>", lambda e, w=lbl, f=fg_color, in_=ic_n: w.config(bg="#1a1a20", fg=f, image=in_))
            else:
                lbl.bind("<Enter>", lambda e, w=lbl: (self._cancel_popup_close(), self._close_sub_popup(), w.config(bg="#2d2d38", fg="#e8c95a")))
                lbl.bind("<Leave>", lambda e, w=lbl, f=fg_color: w.config(bg="#1a1a20", fg=f))
            lbl.bind("<Button-1>", lambda e, fn=callback: _run_action(fn))
            return lbl

        if self._on_open_dashboard:
            _add_item("Dashboard", self._on_open_dashboard, fg_color="#ffe066", icon_kind="bars")
            tk.Frame(inner, bg="#2c2c38", height=1).pack(fill="x", padx=6, pady=3)
        _add_item("Configurações", self._on_open_settings, icon_kind="gear")
        _add_item("Alternar para Modo Padrão", self._on_switch_to_classic, icon_kind="swap")
        _add_item("Canto Superior Direito", self.reset_position_top_right, icon_kind="reset_pos")
        _add_item("Zerar Recorde deste Personagem", self.reset_current_record, icon_kind="trophy")
        tk.Frame(inner, bg="#2c2c38", height=1).pack(fill="x", padx=6, pady=3)
        _add_item("Fechar", self._on_quit, fg_color="#f08080", icon_kind="close")

        pop.bind("<Escape>", lambda e: self._close_context_popup())
        pop.bind("<FocusOut>", lambda e: self._schedule_popup_focus_check())

        pop.update_idletasks()
        mw = max(215, pop.winfo_reqwidth() if hasattr(pop, "winfo_reqwidth") else 215)
        mh = max(160, pop.winfo_reqheight() if hasattr(pop, "winfo_reqheight") else 190)
        scr_w = self.root.winfo_screenwidth()
        scr_h = self.root.winfo_screenheight()
        mx = max(4, min(int(x_root), scr_w - mw - 6))
        my = max(4, min(int(y_root), scr_h - mh - 8))
        pop.geometry(f"{mw}x{mh}+{mx}+{my}")

        if self._set_taskbar_visibility:
            self._set_taskbar_visibility(pop, show=False)
        pop.deiconify()
        pop.attributes("-topmost", True)
        pop.lift()
        pop.focus_force()

    def _bind_events(self):
        for widget in (self.window, self.canvas):
            widget.bind("<ButtonPress-1>", self._on_left_press)
            widget.bind("<B1-Motion>", self._on_drag)
            widget.bind("<ButtonRelease-1>", self._on_left_release)
            widget.bind("<Button-3>", self._on_right_click)
            widget.bind("<Motion>", self._on_motion)
            widget.bind("<Leave>", self._on_leave)

    def _get_hover_pill_rect(self):
        """Retorna (pill_x0, pill_y0, pill_w, pill_h, dash_w, gear_w) alinhado com compose_frame."""
        pill_w, pill_h, dash_w, gear_w = self._get_hover_controls_geometry()
        right_edge = self.win_width - self.right_pad
        gap = self._s(6, 4)

        if self._is_idle_pill_mode():
            idle_x0 = getattr(self, "_last_idle_pill_x0", max(pill_w + gap + 4, right_edge - self._s(180, 120)))
            pill_x0 = max(2, idle_x0 - pill_w - gap)
            pill_y0 = self.shadow_pad + max(0, (self.idle_pill_h - pill_h) // 2)
            return pill_x0, pill_y0, pill_w, pill_h, dash_w, gear_w

        if self.skills_only:
            micro_x0 = getattr(self, "_last_micro_pill_x0", max(pill_w + gap + 4, right_edge - self._s(88, 64)))
            pill_x0 = max(2, micro_x0 - pill_w - gap)
            pill_y0 = max(2, (self.skills_only_top_y - pill_h) // 2)
            return pill_x0, pill_y0, pill_w, pill_h, dash_w, gear_w

        # Modo Foco padrão em combate (sem caixa escura de recorde): controles à esquerda da linha AUTO · NOME
        top_row_x0 = getattr(self, "_last_top_row_x0", right_edge - self.prog_w)
        pill_x0 = max(2, top_row_x0 - pill_w - gap)
        pill_y0 = max(2, self._s(13, 9) - (pill_h // 2))
        return pill_x0, pill_y0, pill_w, pill_h, dash_w, gear_w

    def _on_motion(self, event):
        if self.clickthrough:
            in_hover = False
        elif self._is_idle_pill_mode() or self.skills_only:
            in_hover = (0 <= event.y <= self.cur_height)
        else:
            in_hover = (event.y <= self.cards_start_y)
        if in_hover != self._header_hovered:
            self._header_hovered = in_hover
            if self._is_idle_pill_mode() and self.active_char:
                self._target_alpha = 0.95 if in_hover else MONO_IDLE_FADE_ALPHA
                self._schedule_anim()
            self._render()

    def _on_leave(self, event):
        if self._header_hovered:
            self._header_hovered = False
            if self._is_idle_pill_mode() and self.active_char:
                self._target_alpha = MONO_IDLE_FADE_ALPHA
                self._schedule_anim()
            self._render()

    def _on_left_press(self, event):
        if self.is_popup_open():
            self._close_context_popup()
        if self.clickthrough:
            return

        is_idle = self._is_idle_pill_mode()
        can_drag = is_idle or self.skills_only or (event.y <= self.cards_start_y)
        if can_drag:
            if self._header_hovered:
                pill_x0, pill_y0, pill_w, pill_h, dash_w, gear_w = self._get_hover_pill_rect()
                if pill_y0 - 2 <= event.y <= pill_y0 + pill_h + 2 and pill_x0 <= event.x <= pill_x0 + pill_w:
                    rel_x = event.x - pill_x0
                    if rel_x < dash_w:
                        if self._on_open_dashboard:
                            self.window.after(10, self._on_open_dashboard)
                    elif rel_x < dash_w + gear_w:
                        if self._on_open_settings:
                            self.window.after(10, self._on_open_settings)
                    else:
                        if self._on_quit:
                            self._on_quit()
                    return
            self._drag_data["x"] = event.x_root - self.pos_x
            self._drag_data["y"] = event.y_root - self.pos_y
            self._drag_data["dragging"] = True
        else:
            self._drag_data["dragging"] = False

    def _on_drag(self, event):
        if self._drag_data.get("dragging"):
            self.pos_x = event.x_root - self._drag_data["x"]
            self.pos_y = event.y_root - self._drag_data["y"]
            self._apply_geometry()
            if self._use_layered and self.visible and self._get_top_hwnd:
                hwnd = self._get_top_hwnd(self.window)
                if hwnd:
                    self._presenter.update_alpha_or_pos(hwnd, self.pos_x, self.pos_y, self._cur_alpha)

    def _on_left_release(self, event):
        if self._drag_data.get("dragging"):
            self._drag_data["dragging"] = False
            if self._on_position_changed:
                self._on_position_changed(self.pos_x, self.pos_y)

    def _on_right_click(self, event):
        if self.clickthrough:
            return
        self._show_context_popup(event.x_root, event.y_root)

    def reset_position_top_right(self):
        self.screen_w = self.root.winfo_screenwidth()
        self.pos_x = max(4, self.screen_w - self.win_width - self._s(6))
        self.pos_y = self._s(6)
        self._apply_geometry()
        self._render()
        if self._on_position_changed:
            self._on_position_changed(self.pos_x, self.pos_y)

    def reset_current_record(self):
        if self.active_char and self.active_char in self.records_by_char:
            self.records_by_char.pop(self.active_char, None)
            self._fight_baseline_records[self.active_char] = 0
            self._fight_baseline_record = 0
            self._last_data_sig = None
            if self._on_record_updated:
                self._on_record_updated(dict(self.records_by_char))
            self._render()

    def _apply_geometry(self):
        if self._is_idle_pill_mode():
            min_h = self.idle_pill_h + (self.shadow_pad * 2)
        elif self.skills_only:
            min_h = self.skills_only_top_y + self.idle_pill_h + self.shadow_pad
        else:
            min_h = self.cards_start_y + self.shadow_pad
        h = max(min_h, min(int(self.cur_height), self.max_height))
        self.cur_height = h
        self.window.geometry(f"{self.win_width}x{h}+{self.pos_x}+{self.pos_y}")
        self.canvas.config(width=self.win_width, height=h)

    def show(self):
        if self.visible:
            return
        self.visible = True
        self._apply_geometry()
        if self._set_taskbar_visibility:
            self._set_taskbar_visibility(self.window, show=False)
        self.window.deiconify()
        self.window.update_idletasks()
        if self._set_taskbar_visibility:
            self._set_taskbar_visibility(self.window, show=False)
        self.window.attributes("-topmost", self._topmost_enabled)
        if self._topmost_enabled:
            self.window.lift()
        else:
            self.window.lower()
        self.set_clickthrough(self.clickthrough)
        if self.party_rail is not None:
            self.party_rail.set_parent_visible(True)
        self._render()
        self._schedule_anim()

    def _handle_wm_delete(self):
        """Garante que fechar pela barra de tarefas ou Alt+F4 encerre todo o aplicativo."""
        if self._on_quit:
            self._on_quit()
        else:
            self.cleanup()

    def cleanup(self):
        """Libera recursos visuais, popups, timers e handles Win32 ao encerrar o app."""
        self._close_context_popup()
        self.visible = False
        if self._anim_after_id is not None:
            try:
                self.window.after_cancel(self._anim_after_id)
            except Exception:
                pass
            self._anim_after_id = None
        if hasattr(self, "party_rail") and self.party_rail is not None:
            try:
                self.party_rail.cleanup()
            except Exception:
                pass
        if hasattr(self, "_presenter") and self._presenter:
            try:
                self._presenter.cleanup()
            except Exception:
                pass

    def hide(self):
        self._close_context_popup()
        if hasattr(self, "party_rail") and self.party_rail is not None:
            self.party_rail.set_parent_visible(False)
        if not self.visible:
            return
        self.visible = False
        if self._anim_after_id is not None:
            try:
                self.window.after_cancel(self._anim_after_id)
            except Exception:
                pass
            self._anim_after_id = None
        if self._set_taskbar_visibility:
            self._set_taskbar_visibility(self.window, show=False)
        self.window.withdraw()

    def set_topmost(self, enabled: bool):
        self._topmost_enabled = bool(enabled)
        if self.visible:
            try:
                self.window.attributes("-topmost", self._topmost_enabled)
                if self._topmost_enabled:
                    self.window.lift()
                else:
                    self.window.lower()
            except Exception:
                pass
        if hasattr(self, "party_rail") and self.party_rail is not None:
            self.party_rail.set_topmost(self._topmost_enabled)

    def lift_topmost(self):
        if self.visible and self._topmost_enabled and not self.clickthrough and not self.is_popup_open():
            try:
                self.window.attributes("-topmost", True)
                self.window.lift()
            except Exception:
                pass
            if hasattr(self, "party_rail") and self.party_rail is not None:
                self.party_rail.lift_topmost()

    def set_clickthrough(self, enabled: bool):
        changed = (bool(enabled) != self.clickthrough)
        self.clickthrough = bool(enabled)
        if self.clickthrough and self._header_hovered:
            self._header_hovered = False
        if sys.platform == "win32" and self._get_top_hwnd:
            try:
                hwnd = self._get_top_hwnd(self.window)
                if hwnd:
                    user32 = ctypes.windll.user32
                    user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
                    user32.GetWindowLongW.restype = ctypes.c_long
                    user32.SetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
                    user32.SetWindowLongW.restype = ctypes.c_long
                    user32.SetWindowPos.argtypes = [
                        ctypes.c_void_p, ctypes.c_void_p,
                        ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                        ctypes.c_uint
                    ]
                    user32.SetWindowPos.restype = ctypes.c_int

                    GWL_EXSTYLE = -20
                    WS_EX_LAYERED = 0x00080000
                    WS_EX_TRANSPARENT = 0x00000020
                    SWP_NOMOVE = 0x0002
                    SWP_NOSIZE = 0x0001
                    SWP_NOZORDER = 0x0004
                    SWP_NOACTIVATE = 0x0010
                    SWP_FRAMECHANGED = 0x0020

                    style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
                    if self.clickthrough:
                        new_style = style | WS_EX_LAYERED | WS_EX_TRANSPARENT
                    else:
                        new_style = (style | WS_EX_LAYERED) & ~WS_EX_TRANSPARENT
                    user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_style)
                    user32.SetWindowPos(
                        hwnd, 0, 0, 0, 0, 0,
                        SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED
                    )
            except Exception:
                pass
        if hasattr(self, "party_rail") and self.party_rail is not None:
            self.party_rail.set_clickthrough(self.clickthrough)
        if self.visible and changed:
            self._render()

    def set_target_char(self, char_name: str):
        cleaned = (char_name or "").strip()
        changed = False
        if cleaned != self.target_char_pref:
            self.target_char_pref = cleaned
            changed = True
        if self.auto_switch_enabled and cleaned and cleaned != self._auto_active_char:
            self._auto_active_char = cleaned
            changed = True
        if changed:
            self._last_data_sig = None

    def set_auto_switch(self, enabled: bool):
        flag = bool(enabled)
        if flag != self.auto_switch_enabled:
            self.auto_switch_enabled = flag
            if flag:
                self._last_seen_turn_actor_seq = 0
                if not self.hero_chars:
                    self._auto_active_char = ""
                elif not self._auto_active_char and self.target_char_pref in self.hero_chars:
                    self._auto_active_char = self.target_char_pref
            self.set_party_rail_enabled(flag)
            self._last_data_sig = None

    def set_hero_chars(self, hero_chars):
        cleaned = {str(c).strip() for c in (hero_chars or ()) if str(c).strip()}
        if cleaned != self.hero_chars:
            self.hero_chars = cleaned
            if self.auto_switch_enabled:
                if not self.hero_chars:
                    self._auto_active_char = ""
                    self._last_seen_turn_actor_seq = 0
                elif self._auto_active_char and self._auto_active_char not in self.hero_chars:
                    self._auto_active_char = ""
            self._last_data_sig = None

    def set_party_rail_enabled(self, enabled: bool):
        flag = bool(enabled)
        if flag != self.party_rail_enabled:
            self.party_rail_enabled = flag
            self._last_data_sig = None
        if hasattr(self, "party_rail") and self.party_rail is not None:
            self.party_rail.set_enabled(flag)

    def _toggle_party_rail_from_menu(self):
        new_val = not bool(self.party_rail_enabled)
        self.set_party_rail_enabled(new_val)
        if self._on_party_rail_changed:
            self._on_party_rail_changed(new_val)

    def _get_fight_baseline(self, char_name: str) -> int:
        if not char_name:
            return 0
        if char_name not in self._fight_baseline_records:
            self._fight_baseline_records[char_name] = self.records_by_char.get(char_name, 0)
        return self._fight_baseline_records[char_name]

    def _commit_record_if_higher(self, char_name: str, total_dmg: int):
        if not char_name or total_dmg <= 0:
            return
        prev = self.records_by_char.get(char_name, 0)
        if total_dmg > prev:
            self.records_by_char[char_name] = int(total_dmg)
            if self._on_record_updated:
                self._on_record_updated(dict(self.records_by_char))

    def on_new_fight_start(self):
        """Zera histórico visual, fixa recordes anteriores como meta por personagem e restaura opacidade."""
        if self.active_char and self._target_total > 0:
            self._commit_record_if_higher(self.active_char, self._target_total)
        for cname, c_total in list(self._last_combat_totals_by_char.items()):
            if cname and c_total > 0:
                self._commit_record_if_higher(cname, c_total)

        self._fight_baseline_records.clear()
        self._last_combat_totals_by_char.clear()
        if self.auto_switch_enabled:
            if self.hero_chars:
                if self._auto_active_char and self._auto_active_char not in self.hero_chars:
                    self._auto_active_char = ""
                    if self.active_char not in self.hero_chars:
                        self.active_char = None
            else:
                self._auto_active_char = ""
        self._fight_baseline_record = self._get_fight_baseline(self.active_char) if self.active_char else 0
        self._turns_data.clear()
        self._turn_order.clear()
        self._turn_disp_total.clear()
        self._turn_cur_y.clear()
        self._turn_target_y.clear()
        self._turn_widths.clear()
        self._turn_heights.clear()
        self._turn_icon_sizes.clear()
        self._turn_blur_ttl.clear()
        self._icon_cur_x.clear()
        self._icon_target_x.clear()
        self._target_total = 0
        self._disp_total = 0.0
        self._combat_best_single_target = 0
        self._combat_targets_count = 0
        self._disp_progress = 0.0
        self._target_progress = 0.0
        self._floating_delta_val = 0
        self._floating_delta_age = 99.0
        self._is_combat_active = True
        self._last_data_sig = None
        self._target_alpha = MONO_ACTIVE_ALPHA
        if hasattr(self, "party_rail") and self.party_rail is not None:
            self.party_rail.on_new_fight_start()
        content_h = 0 if self.active_char else self._s(48, 32)
        self.cur_height = min(self.cards_start_y + content_h + self.shadow_pad, self.max_height)
        if self.visible:
            self._apply_geometry()
            self._schedule_anim()
            self._render()

    # ============================== CÁLCULO DE LAYOUT (LINHA ÚNICA) ==============================

    def _pick_monitored_char(self, data_ctx: dict, active_roster: set, snap: dict = None):
        # Modo manual estrito quando Troca Automática (Heróis) está desligada
        if not self.auto_switch_enabled:
            if self.target_char_pref:
                return self.target_char_pref
            return None

        # Modo AUTO:
        # - Com Heróis Monitorados marcados: atua como filtro estrito (só alterna entre os marcados).
        # - Com lista vazia: acompanha automaticamente qualquer aliado jogador do combate.
        snap_ref = snap if isinstance(snap, dict) else data_ctx
        is_active = bool(snap_ref.get("is_combat_active")) and not bool(snap_ref.get("fight_ended"))
        actor = str(snap_ref.get("active_turn_actor") or "").strip()
        try:
            seq = int(snap_ref.get("active_turn_actor_seq", 0) or 0)
        except (ValueError, TypeError):
            seq = 0

        roster_set = set(active_roster or ())
        ai_map = snap_ref.get("is_ai_controlled") or data_ctx.get("is_ai_controlled") or {}
        has_filter = bool(self.hero_chars)

        def _is_eligible_auto_ally(cname: str) -> bool:
            if not cname:
                return False
            if has_filter:
                return cname in self.hero_chars
            return (cname in roster_set) or (ai_map.get(cname) is False)

        if seq > self._last_seen_turn_actor_seq:
            self._last_seen_turn_actor_seq = seq
            if is_active and actor and _is_eligible_auto_ally(actor):
                self._auto_active_char = actor

        if not has_filter:
            if self._auto_active_char and (not is_active or not roster_set or self._auto_active_char in roster_set):
                return self._auto_active_char
            if is_active and actor and _is_eligible_auto_ally(actor):
                self._auto_active_char = actor
                return self._auto_active_char
            if self.target_char_pref and (not roster_set or self.target_char_pref in roster_set):
                self._auto_active_char = self.target_char_pref
                return self._auto_active_char
            if roster_set:
                dmg_map = data_ctx.get("damage") or {}
                best = sorted(
                    roster_set,
                    key=lambda c: (-sum(int(v) for v in (dmg_map.get(c) or {}).values() if int(v) > 0), c.lower()),
                )[0]
                self._auto_active_char = best
                return self._auto_active_char
            return self._auto_active_char or None

        if self._auto_active_char:
            return self._auto_active_char

        if self.target_char_pref and self.target_char_pref in self.hero_chars:
            self._auto_active_char = self.target_char_pref
            return self._auto_active_char

        in_fight = sorted(self.hero_chars & roster_set)
        self._auto_active_char = in_fight[0] if in_fight else sorted(self.hero_chars)[0]
        return self._auto_active_char

    def _compute_single_row_metrics(self, num_skills: int):
        """
        Mantém SEMPRE todos os ícones do turno em UMA ÚNICA LINHA HORIZONTAL (sem quebrar linha),
        usando as proporções escaladas da tela do usuário.
        """
        n = max(1, int(num_skills))
        max_inner = self.card_max_w - (self.card_pad_x * 2)
        icon_size = self.icon_base_size
        icon_gap = self.icon_gap

        needed_inner = n * icon_size + max(0, n - 1) * icon_gap
        if needed_inner > max_inner:
            icon_gap = max(2, int(round((4 if n <= 12 else 3) * self.cards_scale)))
            avail = max_inner - max(0, n - 1) * icon_gap
            icon_size = max(self.icon_min_size, avail // n)
            needed_inner = n * icon_size + max(0, n - 1) * icon_gap

        card_w = max(self.card_min_w, min(self.card_max_w, needed_inner + (self.card_pad_x * 2)))
        card_h = self.card_header_h + icon_size + self.icon_label_h + self.card_pad_bottom
        return int(card_w), int(card_h), int(icon_size), int(icon_gap)

    def _extract_view_model(self, snap: dict, active_roster_fn):
        is_active = bool(snap.get("is_combat_active")) and not bool(snap.get("fight_ended"))
        cur_damage = snap.get("damage") or {}
        cur_has_dmg = any(sum(t.values()) > 0 for t in cur_damage.values())

        if is_active or cur_has_dmg:
            data_ctx = snap
        elif snap.get("last_fight_data"):
            data_ctx = snap["last_fight_data"]
        else:
            data_ctx = snap

        active_roster = (
            active_roster_fn(data_ctx, full_snap=snap)
            if active_roster_fn
            else set(data_ctx.get("current_combatants") or ())
        )
        char_name = self._pick_monitored_char(data_ctx, active_roster, snap=snap)

        damage_by_turn = (data_ctx.get("damage") or {}).get(char_name) or {} if char_name else {}
        skills_by_turn = (data_ctx.get("skill_damage") or {}).get(char_name) or {} if char_name else {}
        hits_by_turn = (data_ctx.get("skill_hits") or {}).get(char_name) or {} if char_name else {}
        targets_by_turn = (data_ctx.get("target_damage") or {}).get(char_name) or {} if char_name else {}

        all_turns_model = {}
        turn_indices = sorted(set(damage_by_turn.keys()) | set(skills_by_turn.keys()), reverse=True)
        total_combat = 0
        combat_target_totals = {}

        for t_idx in turn_indices:
            t_skills_dict = skills_by_turn.get(t_idx) or {}
            t_hits_dict = hits_by_turn.get(t_idx) or {}
            t_targets_dict = targets_by_turn.get(t_idx) or {}

            t_total = int(damage_by_turn.get(t_idx, 0))
            if t_total <= 0 and t_skills_dict:
                t_total = sum(int(v) for v in t_skills_dict.values())
            if t_total <= 0:
                continue

            for tgt, dmg_v in t_targets_dict.items():
                combat_target_totals[tgt] = combat_target_totals.get(tgt, 0) + int(dmg_v)
            turn_single_max = max((int(v) for v in t_targets_dict.values()), default=t_total)

            if t_skills_dict:
                ranked_skills = sorted(
                    (
                        (sk, int(val), max(1, int(t_hits_dict.get(sk, 1))))
                        for sk, val in t_skills_dict.items()
                        if int(val) > 0
                    ),
                    key=lambda item: (-item[1], item[0])
                )
            else:
                ranked_skills = [("Dano", t_total, 1)]

            all_turns_model[t_idx] = {
                "total": t_total,
                "single_max": turn_single_max,
                "skills": ranked_skills
            }
            total_combat += t_total

        valid_order = [t for t in turn_indices if t in all_turns_model]
        visible_order = valid_order[:MONO_MAX_VISIBLE_TURNS]
        visible_turns = {t: all_turns_model[t] for t in visible_order}

        best_single = max(combat_target_totals.values(), default=total_combat) if combat_target_totals else total_combat
        targets_count = len(combat_target_totals)

        char_class_map = {**(snap.get("character_class") or {}), **(data_ctx.get("character_class") or {})}
        char_breed = char_class_map.get(char_name) if char_name else None

        tracked_totals = {}
        dmg_map = data_ctx.get("damage") or {}
        tracked_names = set()
        if char_name:
            tracked_names.add(char_name)
        if self.auto_switch_enabled:
            if self.hero_chars:
                tracked_names.update(self.hero_chars)
            elif active_roster:
                tracked_names.update(active_roster)
        for cname in tracked_names:
            c_turns = dmg_map.get(cname) or {}
            c_sum = sum(int(v) for v in c_turns.values() if int(v) > 0)
            if c_sum > 0:
                tracked_totals[cname] = c_sum

        # Ranking ao vivo da equipe aliada (até 6 aliados em ordem decrescente de dano)
        party_ranking = []
        if is_active and active_roster:
            for cname in active_roster:
                c_turns = dmg_map.get(cname) or {}
                c_dmg = sum(int(v) for v in c_turns.values() if int(v) > 0)
                party_ranking.append((cname, c_dmg, char_class_map.get(cname)))
            party_ranking.sort(key=lambda item: (-item[1], item[0].lower()))
            party_ranking = party_ranking[:6]

        return {
            "is_active": is_active,
            "char_name": char_name,
            "char_breed": char_breed,
            "total_combat": total_combat,
            "best_single": best_single,
            "targets_count": targets_count,
            "all_turn_count": len(valid_order),
            "turn_order": visible_order,
            "turns": visible_turns,
            "tracked_totals": tracked_totals,
            "party_ranking": party_ranking,
        }

    def update_from_snapshot(self, snap: dict, active_roster_fn=None):
        """Atualiza o estado visual do Modo Foco a partir de um snapshot do motor."""
        vm = self._extract_view_model(snap, active_roster_fn)

        is_combat = bool(vm["is_active"])
        visible_turn_order = vm["turn_order"] if is_combat else []
        visible_turns = vm["turns"] if is_combat else {}
        tracked_totals = vm.get("tracked_totals") or {}

        # Atualiza sempre a barra vertical de equipe antes do early-return (ex.: quando #2 passa #1)
        if hasattr(self, "party_rail") and self.party_rail is not None:
            self.party_rail.update_party(
                vm.get("party_ranking") or [],
                is_combat=is_combat,
                focused_char=vm["char_name"],
            )

        # Captura baselines pré-luta e persiste recordes de todos os Heróis monitorados
        for cname, c_total in tracked_totals.items():
            baseline = self._get_fight_baseline(cname)
            if is_combat:
                self._last_combat_totals_by_char[cname] = c_total
            if c_total > 0 and ((not is_combat) or (baseline > 0 and c_total > baseline)):
                self._commit_record_if_higher(cname, c_total)

        if is_combat or not vm["char_name"]:
            new_target_alpha = MONO_ACTIVE_ALPHA
        elif self._header_hovered and not self.clickthrough:
            new_target_alpha = 0.95
        else:
            new_target_alpha = MONO_IDLE_FADE_ALPHA

        data_sig = (
            is_combat,
            bool(self.auto_switch_enabled),
            bool(self.hero_chars),
            bool(self.skills_only),
            vm["char_name"],
            vm.get("char_breed"),
            vm["total_combat"],
            vm["best_single"],
            vm["targets_count"],
            tuple(
                (t, visible_turns[t]["total"], visible_turns[t]["single_max"], tuple(visible_turns[t]["skills"]))
                for t in visible_turn_order
            ),
            new_target_alpha
        )
        if data_sig == self._last_data_sig:
            return
        self._last_data_sig = data_sig

        char_changed = (vm["char_name"] != self.active_char)
        turns_reset = (
            vm["total_combat"] < self._target_total
            or (vm["total_combat"] == 0 and self._target_total > 0)
        )

        prev_total = self._target_total
        prev_turns_data = self._turns_data

        self.active_char = vm["char_name"]
        self.active_breed_id = vm.get("char_breed")
        if turns_reset and vm["total_combat"] == 0 and not char_changed:
            if self.active_char:
                self._fight_baseline_records[self.active_char] = self.records_by_char.get(self.active_char, 0)
        self._fight_baseline_record = self._get_fight_baseline(self.active_char) if self.active_char else 0

        if self.active_char and vm["total_combat"] > 0:
            if not vm["is_active"] or (self._fight_baseline_record > 0 and vm["total_combat"] > self._fight_baseline_record):
                self._commit_record_if_higher(self.active_char, vm["total_combat"])

        delta_gain = vm["total_combat"] - prev_total
        if not char_changed and not turns_reset and delta_gain > 0 and vm["is_active"]:
            self._floating_delta_val = delta_gain
            self._floating_delta_age = 0.0
            self._total_hit_pulse = 1.0

        self._target_alpha = new_target_alpha
        self._target_total = vm["total_combat"]
        self._combat_best_single_target = vm["best_single"]
        self._combat_targets_count = vm["targets_count"]

        ref_record = self._fight_baseline_record or self.records_by_char.get(self.active_char, 0)
        if ref_record > 0:
            self._target_progress = min(1.0, max(0.0, vm["total_combat"] / ref_record))
        else:
            self._target_progress = 1.0 if vm["total_combat"] > 0 else 0.0

        if char_changed or turns_reset:
            self._disp_total = float(vm["total_combat"])
            self._disp_progress = self._target_progress
            self._total_hit_pulse = 0.0
            self._turn_disp_total.clear()
            self._turn_disp_single.clear()
            self._turn_hit_pulse.clear()
            self._turn_cur_y.clear()
            self._turn_blur_ttl.clear()
            self._icon_cur_x.clear()
            self._skill_disp_dmg.clear()
            self._skill_hit_pulse.clear()

        self._is_combat_active = is_combat
        self._turns_data = visible_turns
        self._turn_order = visible_turn_order

        cursor_y = 0.0
        new_widths = {}
        new_heights = {}
        new_icon_sizes = {}
        new_target_y = {}
        new_icon_target_x = {}

        for t_idx in self._turn_order:
            t_info = self._turns_data[t_idx]
            skills = t_info["skills"]
            card_w, card_h, icon_sz, icon_gap = self._compute_single_row_metrics(len(skills))
            new_widths[t_idx] = card_w
            new_heights[t_idx] = card_h
            new_icon_sizes[t_idx] = icon_sz
            new_target_y[t_idx] = cursor_y

            if t_idx not in self._turn_cur_y:
                if not char_changed and not turns_reset and len(self._turn_order) > 1 and cursor_y == 0.0:
                    self._turn_cur_y[t_idx] = -float(card_h) * 0.42
                else:
                    self._turn_cur_y[t_idx] = cursor_y

            if t_idx not in self._turn_disp_total:
                self._turn_disp_total[t_idx] = float(t_info["total"]) if (char_changed or turns_reset) else 0.0
            if t_idx not in self._turn_disp_single:
                self._turn_disp_single[t_idx] = float(t_info["single_max"]) if (char_changed or turns_reset) else 0.0

            prev_info = prev_turns_data.get(t_idx)
            prev_skills_map = {}
            if prev_info:
                for p_name, p_dmg, p_hits in (prev_info.get("skills") or ()):
                    prev_skills_map[p_name] = (p_dmg, p_hits)

            if not char_changed and not turns_reset and vm["is_active"]:
                if prev_info is None or t_info["total"] > prev_info["total"]:
                    self._turn_hit_pulse[t_idx] = 1.0

            for slot_idx, (sk_name, sk_dmg, sk_hits) in enumerate(skills):
                tx = float(self.card_pad_x + slot_idx * (icon_sz + icon_gap))
                key = (t_idx, sk_name)
                new_icon_target_x[key] = tx
                if key not in self._icon_cur_x:
                    self._icon_cur_x[key] = tx
                if key not in self._skill_disp_dmg:
                    self._skill_disp_dmg[key] = float(sk_dmg) if (char_changed or turns_reset) else 0.0
                if not char_changed and not turns_reset and vm["is_active"]:
                    prev_sk = prev_skills_map.get(sk_name)
                    if prev_sk is None or sk_dmg > prev_sk[0] or sk_hits > prev_sk[1]:
                        self._skill_hit_pulse[key] = 1.0

            cursor_y += card_h + self.card_gap

        self._turn_widths = new_widths
        self._turn_heights = new_heights
        self._turn_icon_sizes = new_icon_sizes
        self._turn_target_y = new_target_y
        self._icon_target_x = new_icon_target_x

        active_turns_set = set(self._turn_order)
        for k in list(self._turn_cur_y.keys()):
            if k not in active_turns_set:
                self._turn_cur_y.pop(k, None)
                self._turn_disp_total.pop(k, None)
                self._turn_disp_single.pop(k, None)
                self._turn_hit_pulse.pop(k, None)
                self._turn_blur_ttl.pop(k, None)
        for k in list(self._icon_cur_x.keys()):
            if k not in new_icon_target_x:
                self._icon_cur_x.pop(k, None)
                self._skill_disp_dmg.pop(k, None)
                self._skill_hit_pulse.pop(k, None)

        if self._is_idle_pill_mode():
            self.cur_height = self.idle_pill_h + (self.shadow_pad * 2)
        else:
            origin_y = self.skills_only_top_y if self.skills_only else self.cards_start_y
            if self._turn_order:
                content_h = int(cursor_y)
            elif not self.active_char:
                content_h = self._s(48, 32)
            else:
                content_h = 0
            min_h = (self.skills_only_top_y + self.idle_pill_h + self.shadow_pad) if self.skills_only else (self.cards_start_y + self.shadow_pad)
            self.cur_height = max(min_h, min(origin_y + content_h + self.shadow_pad, self.max_height))

        if self.visible:
            self._apply_geometry()
            self._render()
            self._schedule_anim()

    # ============================== MOTOR DE ANIMAÇÃO SOB DEMANDA ==============================

    def _schedule_anim(self):
        if self._anim_after_id is None and self.visible:
            self._last_anim_ts = time.perf_counter()
            self._anim_after_id = self.window.after(MONO_ANIM_INTERVAL_MS, self._anim_step)

    def _step_animations_dt(self, dt: float):
        """Avança interpolações por dt segundos; retorna (still_animating, needs_recompose)."""
        dt = max(0.004, min(0.05, float(dt)))
        pos_factor = 1.0 - pow(1e-7, dt)
        num_factor = 1.0 - pow(1e-8, dt)
        fade_factor = 1.0 - pow(0.001, dt)

        still_animating = False
        needs_recompose = False

        if self._floating_delta_age < self._floating_delta_dur:
            self._floating_delta_age += dt
            needs_recompose = True
            if self._floating_delta_age < self._floating_delta_dur:
                still_animating = True

        diff_tot = self._target_total - self._disp_total
        tot_eps = max(1.0, abs(self._target_total) * 0.0015)
        if abs(diff_tot) > tot_eps:
            self._disp_total += diff_tot * num_factor
            still_animating = True
            needs_recompose = True
        elif self._disp_total != float(self._target_total):
            self._disp_total = float(self._target_total)
            needs_recompose = True

        dp = self._target_progress - self._disp_progress
        if abs(dp) > 0.0015:
            self._disp_progress += dp * pos_factor
            still_animating = True
            needs_recompose = True
        elif self._disp_progress != self._target_progress:
            self._disp_progress = self._target_progress
            needs_recompose = True

        if self._floating_delta_age < self._floating_delta_dur:
            self._floating_delta_age += dt
            needs_recompose = True
            if self._floating_delta_age < self._floating_delta_dur:
                still_animating = True

        if self._total_hit_pulse > 0.0:
            self._total_hit_pulse = max(0.0, self._total_hit_pulse - (dt / 0.25))
            needs_recompose = True
            if self._total_hit_pulse > 0.004:
                still_animating = True
            else:
                self._total_hit_pulse = 0.0

        for t_idx in self._turn_order:
            target_y = self._turn_target_y.get(t_idx, 0.0)
            cur_y = self._turn_cur_y.get(t_idx, target_y)
            dy = target_y - cur_y
            if abs(dy) > 0.4:
                self._turn_cur_y[t_idx] = cur_y + dy * pos_factor
                still_animating = True
                needs_recompose = True
            elif cur_y != target_y:
                self._turn_cur_y[t_idx] = target_y
                needs_recompose = True

            target_t = self._turns_data[t_idx]["total"]
            cur_t = self._turn_disp_total.get(t_idx, float(target_t))
            dt_val = target_t - cur_t
            turn_eps = max(1.0, abs(target_t) * 0.0015)
            if abs(dt_val) > turn_eps:
                self._turn_disp_total[t_idx] = cur_t + dt_val * num_factor
                still_animating = True
                needs_recompose = True
            elif cur_t != float(target_t):
                self._turn_disp_total[t_idx] = float(target_t)
                needs_recompose = True

            target_s = self._turns_data[t_idx]["single_max"]
            cur_s = self._turn_disp_single.get(t_idx, float(target_s))
            ds_val = target_s - cur_s
            single_eps = max(1.0, abs(target_s) * 0.0015)
            if abs(ds_val) > single_eps:
                self._turn_disp_single[t_idx] = cur_s + ds_val * num_factor
                still_animating = True
                needs_recompose = True
            elif cur_s != float(target_s):
                self._turn_disp_single[t_idx] = float(target_s)
                needs_recompose = True

            for sk_name, sk_dmg, _sk_hits in self._turns_data[t_idx]["skills"]:
                skey = (t_idx, sk_name)
                cur_sk = self._skill_disp_dmg.get(skey, float(sk_dmg))
                dsk = sk_dmg - cur_sk
                sk_eps = max(1.0, abs(sk_dmg) * 0.002)
                if abs(dsk) > sk_eps:
                    self._skill_disp_dmg[skey] = cur_sk + dsk * num_factor
                    still_animating = True
                    needs_recompose = True
                elif cur_sk != float(sk_dmg):
                    self._skill_disp_dmg[skey] = float(sk_dmg)
                    needs_recompose = True

        for t_idx in list(self._turn_hit_pulse.keys()):
            rem = self._turn_hit_pulse[t_idx] - (dt / 0.22)
            needs_recompose = True
            if rem > 0.004:
                self._turn_hit_pulse[t_idx] = rem
                still_animating = True
            else:
                self._turn_hit_pulse.pop(t_idx, None)

        for skey in list(self._skill_hit_pulse.keys()):
            rem = self._skill_hit_pulse[skey] - (dt / 0.25)
            needs_recompose = True
            if rem > 0.004:
                self._skill_hit_pulse[skey] = rem
                still_animating = True
            else:
                self._skill_hit_pulse.pop(skey, None)

        for t_idx in list(self._turn_blur_ttl.keys()):
            rem = self._turn_blur_ttl[t_idx] - dt
            if rem > 0:
                self._turn_blur_ttl[t_idx] = rem
                still_animating = True
            else:
                self._turn_blur_ttl.pop(t_idx, None)
                needs_recompose = True

        for key, tx in self._icon_target_x.items():
            cx = self._icon_cur_x.get(key)
            if cx is None:
                self._icon_cur_x[key] = tx
                needs_recompose = True
                continue
            dx = tx - cx
            if abs(dx) > 0.4:
                self._icon_cur_x[key] = cx + dx * pos_factor
                still_animating = True
                needs_recompose = True
            elif cx != tx:
                self._icon_cur_x[key] = tx
                needs_recompose = True

        da = self._target_alpha - self._cur_alpha
        if abs(da) > 0.008:
            self._cur_alpha += da * fade_factor
            still_animating = True
        else:
            self._cur_alpha = self._target_alpha

        return still_animating, needs_recompose

    def _anim_step(self):
        self._anim_after_id = None
        if not self.visible:
            return

        now = time.perf_counter()
        dt = now - self._last_anim_ts
        self._last_anim_ts = now

        still_animating, needs_recompose = self._step_animations_dt(dt)

        if needs_recompose:
            self._render()
        else:
            if self._use_layered and self._get_top_hwnd:
                hwnd = self._get_top_hwnd(self.window)
                if hwnd:
                    self._presenter.update_alpha_or_pos(hwnd, self.pos_x, self.pos_y, self._cur_alpha)
            else:
                try:
                    self.window.attributes("-alpha", max(0.20, min(1.0, self._cur_alpha)))
                except Exception:
                    pass

        if still_animating:
            self._anim_after_id = self.window.after(MONO_ANIM_INTERVAL_MS, self._anim_step)

    # ============================== CAMADAS FIÉIS AO VÍDEO (PIL RGBA) ==============================

    def _get_turn_theme(self, turn_idx: int):
        idx = max(0, int(turn_idx) - 1) % len(TURN_THEMES)
        return TURN_THEMES[idx]

    def _get_record_box_pil(self) -> Image.Image:
        if self._record_box_pil is not None:
            return self._record_box_pil

        pad = self._s(5, 4)
        w, h = self.record_box_w, self.record_box_h
        fw, fh = w + pad * 2, h + pad * 2
        rad = self._s(4, 3)
        out = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))

        shad = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
        ImageDraw.Draw(shad).rounded_rectangle(
            (pad, pad + 2, pad + w - 1, pad + h + 1), radius=rad, fill=(0, 0, 0, 140)
        )
        shad = shad.filter(ImageFilter.GaussianBlur(radius=max(1.5, 2.6 * self.ui_scale)))
        out = Image.alpha_composite(out, shad)

        body = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        ImageDraw.Draw(body).rounded_rectangle(
            (0, 0, w - 1, h - 1),
            radius=rad,
            fill=MONO_COLOR_RECORD_BG,
            outline=MONO_COLOR_RECORD_BORDER,
            width=1
        )
        out.alpha_composite(body, (pad, pad))
        self._record_box_pil = (out, pad)
        return self._record_box_pil

    def _get_hover_controls_geometry(self) -> tuple[int, int, int, int]:
        """Retorna (pill_w, pill_h, dash_w, gear_w) garantindo alinhamento exato entre render e clique."""
        dash_w = self._s(26, 19)
        gear_w = self._s(24, 18)
        close_w = self._s(26, 19)
        pill_w = dash_w + gear_w + close_w
        pill_h = self._s(22, 16)
        return pill_w, pill_h, dash_w, gear_w

    def _get_hover_controls_pil(self) -> Image.Image:
        """Renderiza a pílula 100% arredondada de controles vetoriais 4x (Dashboard barras douradas + Engrenagem + X)."""
        pill_w, pill_h, dash_w, gear_w = self._get_hover_controls_geometry()
        key = (pill_w, pill_h, dash_w, gear_w, self.ui_scale)
        cached = getattr(self, "_hover_controls_pil", None)
        if cached is not None and cached[0] == key:
            return cached[1]

        ss = 4
        sw, sh = pill_w * ss, pill_h * ss
        rad = sh // 2
        img_hi = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        d = ImageDraw.Draw(img_hi)

        # Pílula 100% arredondada Obsidiana & Ouro com 2 divisórias sutis
        d.rounded_rectangle(
            (0, 0, sw - 1, sh - 1),
            radius=rad,
            fill=(11, 14, 21, 240),
            outline=(150, 130, 74, 215),
            width=ss
        )
        div1_x = dash_w * ss
        div2_x = (dash_w + gear_w) * ss
        div_w = max(2, ss // 2)
        div_pad = int(round(sh * 0.24))
        d.line((div1_x, div_pad, div1_x, sh - div_pad), fill=(86, 96, 114, 115), width=div_w)
        d.line((div2_x, div_pad, div2_x, sh - div_pad), fill=(86, 96, 114, 115), width=div_w)

        cy = sh / 2.0

        # ---- Ícone 1 (Esquerda): Gráfico de Barras crescente dourado (Dashboard) ----
        dx = (div1_x * 0.5) + (1.2 * ss)
        bar_col = (244, 214, 118, 255)
        bar_col_hi = (255, 236, 164, 255)
        icon_h = sh * 0.50
        base_y = cy + (icon_h * 0.5)
        bw = max(4, int(round(2.3 * ss)))
        bgap = max(3, int(round(1.4 * ss)))
        total_bw = bw * 3 + bgap * 2
        bx0 = dx - (total_bw / 2.0)
        heights = (icon_h * 0.48, icon_h * 0.74, icon_h * 1.0)
        br = max(2, bw // 3)
        for idx, bh in enumerate(heights):
            x0 = bx0 + idx * (bw + bgap)
            y0 = base_y - bh
            col = bar_col_hi if idx == 2 else bar_col
            d.rounded_rectangle((x0, y0, x0 + bw, base_y), radius=br, fill=col)

        # ---- Ícone 2 (Centro): Engrenagem vetorial harmonizada (Configurações) ----
        icon_slot_w = gear_w * ss
        gx = div1_x + (icon_slot_w * 0.5)
        gear_col = (224, 230, 240, 255)
        outer_r = sh * 0.27
        body_r = outer_r * 0.72
        hole_r = outer_r * 0.34
        tooth_w = max(4, int(round(outer_r * 0.36)))

        for i in range(8):
            ang = i * (math.pi / 4.0)
            x1 = gx + math.cos(ang) * (body_r * 0.65)
            y1 = cy + math.sin(ang) * (body_r * 0.65)
            x2 = gx + math.cos(ang) * outer_r
            y2 = cy + math.sin(ang) * outer_r
            d.line((x1, y1, x2, y2), fill=gear_col, width=tooth_w)
            cap_r = tooth_w * 0.38
            d.ellipse((x2 - cap_r, y2 - cap_r, x2 + cap_r, y2 + cap_r), fill=gear_col)

        d.ellipse((gx - body_r, cy - body_r, gx + body_r, cy + body_r), fill=gear_col)
        d.ellipse((gx - hole_r, cy - hole_r, gx + hole_r, cy + hole_r), fill=(11, 14, 21, 255))

        # ---- Ícone 3 (Direita): Cruz "X" vetorial (Fechar) ----
        close_slot_w = sw - div2_x
        xx = div2_x + (close_slot_w * 0.5) - (1.0 * ss)
        x_col = (242, 130, 130, 255)
        xr = sh * 0.21
        lw = max(4, int(round(ss * 1.45)))
        cap_xr = lw * 0.48
        pts = [
            (xx - xr, cy - xr),
            (xx + xr, cy + xr),
            (xx - xr, cy + xr),
            (xx + xr, cy - xr),
        ]
        d.line((pts[0], pts[1]), fill=x_col, width=lw)
        d.line((pts[2], pts[3]), fill=x_col, width=lw)
        for px, py in pts:
            d.ellipse((px - cap_xr, py - cap_xr, px + cap_xr, py + cap_xr), fill=x_col)

        out = img_hi.resize((pill_w, pill_h), Image.Resampling.LANCZOS)
        self._hover_controls_pil = (key, out)
        return out

    def _get_auto_badge_pil(self) -> Image.Image:
        """Gera o selo discreto 'AUTO' (Modo Heróis) para o canto superior esquerdo do card de recorde."""
        bw = self._s(29, 21)
        bh = self._s(12, 9)
        key = (bw, bh, self.ui_scale)
        if self._auto_badge_pil is not None and self._auto_badge_pil[0] == key:
            return self._auto_badge_pil[1]

        ss = 2
        sw, sh = bw * ss, bh * ss
        rad = max(2, self._s(3, 2) * ss)
        hi = Image.new("RGBA", (sw, sh), (0, 0, 0, 0))
        d = ImageDraw.Draw(hi)
        d.rounded_rectangle(
            (0, 0, sw - 1, sh - 1),
            radius=rad,
            fill=(16, 30, 28, 240),
            outline=(92, 206, 158, 230),
            width=max(2, ss)
        )
        out = hi.resize((bw, bh), Image.Resampling.LANCZOS)
        f_auto = _FontCache.get("ui_bold", self._s(7, 5))
        ImageDraw.Draw(out).text(
            (bw // 2, bh // 2),
            "AUTO",
            font=f_auto,
            fill=(136, 236, 188, 255),
            anchor="mm"
        )
        self._auto_badge_pil = (key, out)
        return out

    def _get_progress_bar_pil(self, pct: float, exceeded: bool):
        bucket = int(round(max(0.0, min(1.0, pct)) * 100))
        key = (bucket, bool(exceeded), self.prog_w, self.prog_h)
        cached = self._prog_bar_cache.get(key)
        if cached is not None:
            return cached

        w, h = self.prog_w, self.prog_h
        pad = 4
        fw, fh = w + pad * 2, h + pad * 2
        rad = max(2, h // 3)
        out = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))

        shad = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
        ImageDraw.Draw(shad).rounded_rectangle(
            (pad, pad + 1, pad + w - 1, pad + h), radius=rad, fill=(0, 0, 0, 130)
        )
        shad = shad.filter(ImageFilter.GaussianBlur(radius=1.5))
        out = Image.alpha_composite(out, shad)

        track = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        td = ImageDraw.Draw(track)
        td.rounded_rectangle((0, 0, w - 1, h - 1), radius=rad, fill=(18, 20, 26, 205))

        inner_w = max(2, w - 2)
        inner_h = max(2, h - 2)
        fill_w = int(round(inner_w * (bucket / 100.0)))
        if fill_w > 1:
            strip_px = []
            denom = max(1, fill_w - 1)
            for x in range(fill_w):
                t = x / denom
                if exceeded:
                    if t < 0.20:
                        c = _lerp_rgb((255, 250, 242), (242, 132, 72), t / 0.20)
                    elif t < 0.65:
                        c = _lerp_rgb((242, 132, 72), (240, 178, 76), (t - 0.20) / 0.45)
                    else:
                        c = _lerp_rgb((240, 178, 76), (252, 232, 132), (t - 0.65) / 0.35)
                elif bucket >= 75:
                    c = _lerp_rgb((228, 102, 52), (246, 214, 104), t)
                else:
                    c = _lerp_rgb((178, 146, 72), (236, 208, 118), t)
                strip_px.append((*c, 255))
            grad_fill = _h_gradient_rgba(fill_w, inner_h, strip_px)
            strip = Image.new("RGBA", (inner_w, inner_h), (0, 0, 0, 0))
            strip.paste(grad_fill, (0, 0))

            s2w, s2h = inner_w * 2, inner_h * 2
            big_m = Image.new("L", (s2w, s2h), 0)
            ImageDraw.Draw(big_m).rounded_rectangle(
                (0, 0, max(s2h, fill_w * 2) - 1, s2h - 1), radius=max(2, rad * 2 - 2), fill=255
            )
            fmask = big_m.resize((inner_w, inner_h), Image.Resampling.LANCZOS)
            track.paste(strip, (1, 1), mask=fmask)

        td.rounded_rectangle((0, 0, w - 1, h - 1), radius=rad, outline=(76, 70, 56, 200), width=1)
        out.alpha_composite(track, (pad, pad))

        if len(self._prog_bar_cache) > 120:
            self._prog_bar_cache.clear()
        res = (out, pad)
        self._prog_bar_cache[key] = res
        return res

    def _get_turn_card_pil(self, width: int, height: int, turn_idx: int) -> Image.Image:
        key = (width, height, turn_idx, self.cards_scale)
        cached = self._card_bg_cache.get(key)
        if cached is not None:
            return cached

        accent, badge_fg = self._get_turn_theme(turn_idx)
        pad = self.shadow_pad
        fw, fh = width + pad * 2, height + pad * 2
        rad = self.card_radius

        out = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))

        # 1. Sombra externa suave (box-shadow em ½x blur para desempenho em 150%)
        shad = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
        ImageDraw.Draw(shad).rounded_rectangle(
            (pad, pad + self._sc(2, 1), pad + width - 1, pad + height + self._sc(1, 1)),
            radius=rad,
            fill=(0, 0, 0, 155)
        )
        shad = _fast_blur(shad, max(2.0, 3.8 * self.cards_scale))
        out = Image.alpha_composite(out, shad)

        # 2. Corpo escuro translúcido limpo com máscara arredondada anti-aliased (2x supersampling)
        s2w, s2h = width * 2, height * 2
        big_m = Image.new("L", (s2w, s2h), 0)
        ImageDraw.Draw(big_m).rounded_rectangle((0, 0, s2w - 1, s2h - 1), radius=rad * 2, fill=255)
        card_mask = big_m.resize((width, height), Image.Resampling.LANCZOS)

        body = Image.new("RGBA", (width, height), MONO_COLOR_CARD_BG)
        card_clipped = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        card_clipped.paste(body, (0, 0), mask=card_mask)

        # 3. Faixa vertical esquerda na cor do turno dentro do contorno arredondado
        strip_w = max(2, self._sc(3, 2))
        left_strip = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        ImageDraw.Draw(left_strip).rectangle((0, 0, strip_w - 1, height), fill=(*accent, 248))
        strip_clipped = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        strip_clipped.paste(left_strip, (0, 0), mask=card_mask)
        card_clipped = Image.alpha_composite(card_clipped, strip_clipped)

        # 4. Contorno fino arredondado de 1px (gradiente horizontal em C sem loop draw.line)
        denom = max(1, width - 1)
        border_px = []
        for x in range(width):
            t = min(1.0, (x / denom) * 2.2)
            col = _lerp_rgb(accent, MONO_COLOR_CARD_BORDER[:3], t)
            a = int(235 - t * 60)
            border_px.append((*col, a))
        border_img = _h_gradient_rgba(width, height, border_px)

        s2iw, s2ih = (width - 2) * 2, (height - 2) * 2
        big_in = Image.new("L", (s2iw, s2ih), 0)
        ImageDraw.Draw(big_in).rounded_rectangle((0, 0, s2iw - 1, s2ih - 1), radius=max(2, (rad - 1) * 2), fill=255)
        in_mask = big_in.resize((width - 2, height - 2), Image.Resampling.LANCZOS)
        ring = card_mask.copy()
        ring.paste(0, (1, 1), mask=in_mask)
        border_clipped = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        border_clipped.paste(border_img, (0, 0), mask=ring)
        card_clipped = Image.alpha_composite(card_clipped, border_clipped)

        out.alpha_composite(card_clipped, (pad, pad))

        # 5. Badge compacto (T1..T9 em 18x13, T10+ em 22x13) escalado por cards_scale
        bw = self._sc(18 if int(turn_idx) < 10 else 22, 14)
        bh = self._sc(13, 10)
        bx = pad + self._sc(7, 5)
        by = pad + self._sc(7, 5)
        badge_img = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        ImageDraw.Draw(badge_img).rounded_rectangle(
            (0, 0, bw - 1, bh - 1), radius=self._sc(3, 2), fill=(*accent, 255)
        )
        b_font = _FontCache.get("ui_bold", self._sc(9, 7))
        ImageDraw.Draw(badge_img).text((bw // 2, bh // 2), f"T{turn_idx}", font=b_font, fill=(*badge_fg, 255), anchor="mm")
        out.alpha_composite(badge_img, (bx, by))

        if len(self._card_bg_cache) > 64:
            self._card_bg_cache.clear()
        self._card_bg_cache[key] = out
        return out

    def _draw_shadow_text(
        self,
        canvas_img: Image.Image,
        x: float,
        y: float,
        text: str,
        font,
        fill_rgb,
        anchor: str = "mm",
        blur_shadow: float = 1.4,
        shadow_alpha: int = 205,
        stroke_width: int = 0,
        stroke_rgb=(4, 6, 10),
        glow_mode: str = "",
        scale: float = 1.0,
        ui_scale_override: float = None
    ):
        ix, iy = int(round(x)), int(round(y))
        eff_scale = self.header_scale if ui_scale_override is None else float(ui_scale_override)
        scaled_blur = round(blur_shadow * eff_scale, 1)
        sw = max(0, int(stroke_width))
        key = (text, id(font), tuple(fill_rgb), scaled_blur, int(shadow_alpha), anchor, sw, tuple(stroke_rgb) if sw else None, glow_mode, round(eff_scale, 3))
        cached = self._text_sprite_cache.get(key)
        if cached is not None:
            self._text_sprite_cache.move_to_end(key)
        else:
            tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4), (0, 0, 0, 0)))
            bb = tmp.textbbox((0, 0), text, font=font, anchor=anchor, stroke_width=sw)
            glow_pad = max(10, int(round(16 * eff_scale))) if glow_mode == "total" else (max(5, int(round(7 * eff_scale))) if glow_mode == "icon_dmg" else 0)
            pad = int(math.ceil(scaled_blur * 2.5)) + sw + glow_pad + 3
            pw = max(4, (bb[2] - bb[0]) + pad * 2)
            ph = max(4, (bb[3] - bb[1]) + pad * 2)
            ox = pad - bb[0]
            oy = pad - bb[1]
            sprite = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))

            if glow_mode == "total":
                # 1. Sombra profunda projetada (½x blur para desempenho em 150%)
                deep_sh = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
                sh_dy = max(2, int(round(3 * eff_scale)))
                ImageDraw.Draw(deep_sh).text(
                    (ox, oy + sh_dy), text, font=font, fill=(2, 3, 6, 242), anchor=anchor,
                    stroke_width=max(2, int(round(2 * eff_scale))), stroke_fill=(2, 3, 6, 235)
                )
                deep_sh = _fast_blur(deep_sh, max(2.4, 3.6 * eff_scale))
                sprite = Image.alpha_composite(sprite, deep_sh)

                # 2. Aura externa dourada suave (½x blur)
                outer_glow = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
                ImageDraw.Draw(outer_glow).text(
                    (ox, oy), text, font=font, fill=(252, 218, 118, 185), anchor=anchor,
                    stroke_width=max(2, int(round(2 * eff_scale))), stroke_fill=(248, 206, 98, 155)
                )
                outer_glow = _fast_blur(outer_glow, max(3.0, 5.0 * eff_scale))
                sprite = Image.alpha_composite(sprite, outer_glow)

                # 3. Halo interno champagne luminoso (½x blur)
                inner_glow = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
                ImageDraw.Draw(inner_glow).text(
                    (ox, oy), text, font=font, fill=(255, 246, 208, 165), anchor=anchor,
                    stroke_width=max(1, int(round(1 * eff_scale))), stroke_fill=(255, 236, 168, 145)
                )
                inner_glow = _fast_blur(inner_glow, max(1.2, 2.0 * eff_scale))
                sprite = Image.alpha_composite(sprite, inner_glow)

                # 4. Sombra de contato curta logo abaixo dos dígitos
                contact_sh = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
                ImageDraw.Draw(contact_sh).text(
                    (ox, oy + max(1, int(round(2 * eff_scale)))), text, font=font, fill=(4, 5, 10, 235), anchor=anchor,
                    stroke_width=sw, stroke_fill=(4, 5, 10, 235)
                )
                contact_sh = _fast_blur(contact_sh, max(0.8, 1.1 * eff_scale))
                sprite = Image.alpha_composite(sprite, contact_sh)

                # 5. Contorno escuro fino + núcleo marfim luminoso com sheen dourado em C
                ImageDraw.Draw(sprite).text(
                    (ox, oy), text, font=font, fill=(255, 254, 248, 255), anchor=anchor,
                    stroke_width=sw, stroke_fill=(8, 10, 16, 242)
                )
                glyph_mask = Image.new("L", (pw, ph), 0)
                ImageDraw.Draw(glyph_mask).text((ox, oy), text, font=font, fill=255, anchor=anchor)
                y0_g = oy + bb[1]
                y1_g = max(y0_g + 1, oy + bb[3])
                span_g = max(1, y1_g - y0_g)
                v_px = []
                for yy in range(ph):
                    t = max(0.0, min(1.0, (yy - y0_g) / span_g))
                    col = _lerp_rgb((255, 255, 252), (255, 236, 174), t * 0.72)
                    v_px.append((*col, 255))
                grad = _v_gradient_rgba(pw, ph, v_px)
                grad_clipped = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
                grad_clipped.paste(grad, (0, 0), mask=glyph_mask)
                sprite = Image.alpha_composite(sprite, grad_clipped)
            elif glow_mode == "icon_dmg":
                # Brilho dourado moderado (+30%) nos números abaixo das skills mantendo máxima nitidez
                g_out = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
                ImageDraw.Draw(g_out).text(
                    (ox, oy), text, font=font, fill=(255, 222, 118, 165), anchor=anchor
                )
                g_out = _fast_blur(g_out, max(1.2, 1.65 * eff_scale))
                sprite = Image.alpha_composite(sprite, g_out)

                g_in = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
                ImageDraw.Draw(g_in).text(
                    (ox, oy), text, font=font, fill=(255, 246, 200, 125), anchor=anchor
                )
                g_in = _fast_blur(g_in, max(0.6, 0.85 * eff_scale))
                sprite = Image.alpha_composite(sprite, g_in)

                sh_layer = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
                ImageDraw.Draw(sh_layer).text((ox, oy + 1), text, font=font, fill=(4, 5, 8, 225), anchor=anchor)
                sprite = Image.alpha_composite(sprite, sh_layer)

                ImageDraw.Draw(sprite).text((ox, oy), text, font=font, fill=(255, 253, 238, 255), anchor=anchor)
            else:
                if shadow_alpha > 0:
                    sh_off = max(1, int(round(1 * eff_scale)))
                    ImageDraw.Draw(sprite).text(
                        (ox + sh_off, oy + sh_off), text, font=font,
                        fill=(4, 5, 8, shadow_alpha), anchor=anchor,
                        stroke_width=sw, stroke_fill=(4, 5, 8, shadow_alpha) if sw else None
                    )
                    if scaled_blur > 0.2:
                        sprite = _fast_blur(sprite, scaled_blur)
                if sw > 0:
                    ImageDraw.Draw(sprite).text(
                        (ox, oy), text, font=font, fill=(*fill_rgb, 255), anchor=anchor,
                        stroke_width=sw, stroke_fill=(*stroke_rgb, 245)
                    )
                else:
                    ImageDraw.Draw(sprite).text((ox, oy), text, font=font, fill=(*fill_rgb, 255), anchor=anchor)
            cached = (sprite, ox, oy)
            self._text_sprite_cache[key] = cached
            if len(self._text_sprite_cache) > 384:
                self._text_sprite_cache.popitem(last=False)

        sp_img, ox, oy = cached
        if abs(scale - 1.0) > 0.008:
            sc = max(0.65, min(1.35, float(scale)))
            nw = max(4, int(round(sp_img.width * sc)))
            nh = max(4, int(round(sp_img.height * sc)))
            sp_img = sp_img.resize((nw, nh), Image.Resampling.BILINEAR)
            ox = int(round(ox * sc))
            oy = int(round(oy * sc))
        dx0 = ix - ox
        dy0 = iy - oy
        sx0 = max(0, -dx0)
        sy0 = max(0, -dy0)
        sx1 = min(sp_img.width, canvas_img.width - dx0)
        sy1 = min(sp_img.height, canvas_img.height - dy0)
        if sx1 > sx0 and sy1 > sy0:
            canvas_img.alpha_composite(sp_img, dest=(max(0, dx0), max(0, dy0)), source=(sx0, sy0, sx1, sy1))

    def _draw_floating_delta(self, canvas_img: Image.Image, x: float, y: float, delta_val: int, font, stroke_w: int, prog_f: float, scale: float):
        """Desenha +delta usando 1 único sprite cacheado por valor (evita 36 blurs por hit)."""
        key = (int(delta_val), id(font), int(stroke_w), round(self.header_scale, 3))
        cached = self._delta_sprite_cache.get(key)
        if cached is not None:
            self._delta_sprite_cache.move_to_end(key)
        else:
            txt = f"+{format_thousands_dot(delta_val)}"
            tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4), (0, 0, 0, 0)))
            bb = tmp.textbbox((0, 0), txt, font=font, anchor="mm", stroke_width=stroke_w)
            blur_r = round(1.0 * self.header_scale, 1)
            pad = int(math.ceil(blur_r * 2.5)) + stroke_w + 4
            pw = max(4, (bb[2] - bb[0]) + pad * 2)
            ph = max(4, (bb[3] - bb[1]) + pad * 2)
            ox = pad - bb[0]
            oy = pad - bb[1]
            sp = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
            sh_off = max(1, self._sh(1, 1))
            ImageDraw.Draw(sp).text(
                (ox + sh_off, oy + sh_off), txt, font=font,
                fill=(4, 5, 8, 195), anchor="mm",
                stroke_width=stroke_w, stroke_fill=(4, 5, 8, 195) if stroke_w else None
            )
            if blur_r > 0.2:
                sp = _fast_blur(sp, blur_r)
            ImageDraw.Draw(sp).text(
                (ox, oy), txt, font=font, fill=(255, 234, 158, 255), anchor="mm",
                stroke_width=stroke_w, stroke_fill=(4, 6, 10, 245) if stroke_w else None
            )
            cached = (sp, ox, oy)
            self._delta_sprite_cache[key] = cached
            if len(self._delta_sprite_cache) > 32:
                self._delta_sprite_cache.popitem(last=False)

        sp_img, ox, oy = cached
        alpha_mul = max(0.05, min(1.0, 1.0 - (prog_f * 0.72)))
        if alpha_mul < 0.98:
            r, g, b, a = sp_img.split()
            a = a.point(lambda v, m=alpha_mul: int(v * m))
            sp_img = Image.merge("RGBA", (r, g, b, a))
        if abs(scale - 1.0) > 0.008:
            sc = max(0.65, min(1.35, float(scale)))
            nw = max(4, int(round(sp_img.width * sc)))
            nh = max(4, int(round(sp_img.height * sc)))
            sp_img = sp_img.resize((nw, nh), Image.Resampling.BILINEAR)
            ox = int(round(ox * sc))
            oy = int(round(oy * sc))
        dx0 = int(round(x)) - ox
        dy0 = int(round(y)) - oy
        sx0 = max(0, -dx0)
        sy0 = max(0, -dy0)
        sx1 = min(sp_img.width, canvas_img.width - dx0)
        sy1 = min(sp_img.height, canvas_img.height - dy0)
        if sx1 > sx0 and sy1 > sy0:
            canvas_img.alpha_composite(sp_img, dest=(max(0, dx0), max(0, dy0)), source=(sx0, sy0, sx1, sy1))

    def _draw_lock_icon(self, img: Image.Image, cx: int, cy: int):
        """Desenha um pequeno cadeado vetorial dourado indicando click-through ativo."""
        ld = ImageDraw.Draw(img)
        bw_l = self._s(8, 6)
        bh_l = self._s(6, 4)
        arc_r = max(2, bw_l // 2 - 1)
        ld.arc(
            (cx - arc_r, cy - bh_l // 2 - arc_r - 1, cx + arc_r, cy - bh_l // 2 + arc_r - 1),
            180, 360, fill=(236, 206, 112, 235), width=max(1, self._s(1, 1))
        )
        ld.rounded_rectangle(
            (cx - bw_l // 2, cy - bh_l // 2, cx + bw_l // 2, cy + bh_l // 2),
            radius=1, fill=(236, 206, 112, 235)
        )

    def _draw_drag_dots(self, img: Image.Image, x0: int, cy: int):
        """Desenha 6 pontinhos sutis de alça de arraste (2x3)."""
        d = ImageDraw.Draw(img)
        r = max(1, self._s(1, 1))
        step = self._s(4, 3)
        for col in range(2):
            for row in (-1, 0, 1):
                px = x0 + col * step
                py = cy + row * step
                d.ellipse((px - r, py - r, px + r, py + r), fill=(164, 174, 192, 175))

    def _compose_idle_pill_frame(self, w: int, h: int) -> Image.Image:
        """Compõe a pílula compacta unificada fora de combate (45% opacidade): [AUTO] · NOME · Recorde: 245K."""
        frame = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        right_edge = w - self.right_pad
        pill_h = self.idle_pill_h
        pill_y = self.shadow_pad

        shown_record = self._fight_baseline_record or self.records_by_char.get(self.active_char, 0)
        empty_lbl = "AGUARDANDO" if (self.auto_switch_enabled and not self.hero_chars) else "SELECIONE"
        name_txt = (self.active_char or empty_lbl).upper()[:16]
        has_rec = bool(self.active_char and shown_record > 0)
        rec_lbl_txt = "·  Recorde:" if has_rec else ""
        rec_val_txt = format_compact_damage(shown_record) if has_rec else ""

        f_name = _FontCache.get("ui_bold", self._s(10, 7))
        f_sub = _FontCache.get("ui_semi", self._s(9, 7))
        f_val = _FontCache.get("ui_bold", self._s(9, 7))

        tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4), (0, 0, 0, 0)))
        name_bb = tmp.textbbox((0, 0), name_txt, font=f_name)
        name_w = name_bb[2] - name_bb[0]
        rec_lbl_w = 0
        rec_val_w = 0
        val_gap = self._s(4, 3)
        if has_rec:
            rl_bb = tmp.textbbox((0, 0), rec_lbl_txt, font=f_sub)
            rec_lbl_w = rl_bb[2] - rl_bb[0]
            rv_bb = tmp.textbbox((0, 0), rec_val_txt, font=f_val)
            rec_val_w = rv_bb[2] - rv_bb[0]

        pad_l = self._s(11, 8)
        pad_r = self._s(12, 8)
        gap = self._s(6, 4)
        dots_w = self._s(8, 6)
        auto_pil = self._get_auto_badge_pil() if self.auto_switch_enabled else None
        lock_w = self._s(11, 8) if self.clickthrough else 0

        inner_w = dots_w + gap + name_w
        if auto_pil is not None:
            inner_w += auto_pil.width + gap
        if has_rec:
            inner_w += gap + rec_lbl_w + val_gap + rec_val_w
        if lock_w > 0:
            inner_w += gap + lock_w

        pill_w = min(w - self.right_pad * 2, pad_l + inner_w + pad_r)
        pill_x = max(self.right_pad, right_edge - pill_w)
        self._last_idle_pill_x0 = pill_x

        # Sombra externa suave + cápsula 100% arredondada Obsidiana & Ouro (cacheada por dimensão)
        rad = pill_h // 2
        spad = self.shadow_pad
        bg_key = (pill_w, pill_h, spad, round(self.header_scale, 3))
        pill_bg = self._idle_pill_bg_cache.get(bg_key)
        if pill_bg is None:
            bw_p = pill_w + spad * 2
            bh_p = pill_h + spad * 2
            pill_bg = Image.new("RGBA", (bw_p, bh_p), (0, 0, 0, 0))
            shad = Image.new("RGBA", (bw_p, bh_p), (0, 0, 0, 0))
            ImageDraw.Draw(shad).rounded_rectangle(
                (spad, spad + self._sh(2, 1), spad + pill_w - 1, spad + pill_h + self._sh(1, 1)),
                radius=rad, fill=(0, 0, 0, 155)
            )
            shad = _fast_blur(shad, max(1.5, 2.6 * self.header_scale))
            pill_bg = Image.alpha_composite(pill_bg, shad)
            ImageDraw.Draw(pill_bg).rounded_rectangle(
                (spad, spad, spad + pill_w - 1, spad + pill_h - 1),
                radius=rad,
                fill=(11, 14, 21, 240),
                outline=(150, 130, 74, 215),
                width=1,
            )
            if len(self._idle_pill_bg_cache) > 16:
                self._idle_pill_bg_cache.clear()
            self._idle_pill_bg_cache[bg_key] = pill_bg

        dx_p = pill_x - spad
        dy_p = pill_y - spad
        psx0 = max(0, -dx_p)
        psy0 = max(0, -dy_p)
        psx1 = min(pill_bg.width, w - dx_p)
        psy1 = min(pill_bg.height, h - dy_p)
        if psx1 > psx0 and psy1 > psy0:
            frame.alpha_composite(pill_bg, dest=(max(0, dx_p), max(0, dy_p)), source=(psx0, psy0, psx1, psy1))

        cy = pill_y + pill_h // 2
        cx = pill_x + pad_l
        self._draw_drag_dots(frame, cx + self._s(1, 1), cy)
        cx += dots_w + gap

        if auto_pil is not None:
            frame.alpha_composite(auto_pil, (cx, cy - auto_pil.height // 2))
            cx += auto_pil.width + gap

        self._draw_shadow_text(
            frame, cx, cy, name_txt, f_name, MONO_COLOR_TEXT_GOLD,
            anchor="lm", blur_shadow=0.4, shadow_alpha=170
        )
        cx += name_w

        if has_rec:
            cx += gap
            self._draw_shadow_text(
                frame, cx, cy, rec_lbl_txt, f_sub, (164, 174, 192),
                anchor="lm", blur_shadow=0.35, shadow_alpha=155
            )
            cx += rec_lbl_w + val_gap
            self._draw_shadow_text(
                frame, cx, cy, rec_val_txt, f_val, MONO_COLOR_TEXT_MAIN,
                anchor="lm", blur_shadow=0.35, shadow_alpha=170
            )
            cx += rec_val_w

        if self.clickthrough:
            cx += gap + self._s(4, 3)
            self._draw_lock_icon(frame, cx, cy + self._s(1, 1))
        elif self._header_hovered:
            pill_ctrl = self._get_hover_controls_pil()
            hx0, hy0, _pw, _ph, _dw, _gw = self._get_hover_pill_rect()
            frame.alpha_composite(pill_ctrl, (hx0, hy0))

        return frame

    def _draw_micro_pill(self, frame: Image.Image, right_edge: int, y_top: int, text: str, locked: bool = False):
        """Desenha micro-pílula discreta (nome ou Travado) no topo do modo Só Skills."""
        f_micro = _FontCache.get("ui_bold", self._s(9, 7))
        tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4), (0, 0, 0, 0)))
        bb = tmp.textbbox((0, 0), text, font=f_micro)
        tw = bb[2] - bb[0]
        ph = self._s(20, 15)
        pad_x = self._s(8, 6)
        gap = self._s(5, 4)
        extra_w = self._s(10, 7) if locked else self._s(8, 6)
        pw = pad_x * 2 + extra_w + gap + tw
        px = max(2, right_edge - pw)
        self._last_micro_pill_x0 = px

        rad = ph // 2
        outline_col = (236, 206, 112, 210) if locked else (108, 120, 142, 185)
        mp = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
        ImageDraw.Draw(mp).rounded_rectangle(
            (0, 0, pw - 1, ph - 1), radius=rad,
            fill=(11, 14, 21, 236), outline=outline_col, width=1
        )
        frame.alpha_composite(mp, (px, y_top))
        cy = y_top + ph // 2
        if locked:
            self._draw_lock_icon(frame, px + pad_x + self._s(4, 3), cy + self._s(1, 1))
        else:
            self._draw_drag_dots(frame, px + pad_x + self._s(1, 1), cy)
        self._draw_shadow_text(
            frame, px + pad_x + extra_w + gap, cy, text, f_micro, (228, 212, 160),
            anchor="lm", blur_shadow=0.35, shadow_alpha=170
        )

    # ============================== COMPOSIÇÃO DO FRAME COMPLETO ==============================

    def compose_frame(self) -> Image.Image:
        """Compõe o frame RGBA completo nas proporções exatas (1080p escalado à tela)."""
        w = self.win_width
        if self._is_idle_pill_mode():
            h = self.idle_pill_h + (self.shadow_pad * 2)
            return self._compose_idle_pill_frame(w, h)

        origin_y = self.skills_only_top_y if self.skills_only else self.cards_start_y
        min_h = (self.skills_only_top_y + self.idle_pill_h + self.shadow_pad) if self.skills_only else (self.cards_start_y + self.shadow_pad)
        h = max(min_h, min(int(self.cur_height), self.max_height))
        frame = Image.new("RGBA", (w, h), (0, 0, 0, 0))

        right_edge = w - self.right_pad

        # Fontes calibradas em 1080p: Topo por header_scale, Cards por cards_scale
        f_total = _FontCache.get("ui_bold", self._sh(24, 14))
        f_turn_dmg = _FontCache.get("ui_black", self._sc(11, 8))
        f_turn_sub = _FontCache.get("ui_semi", self._sc(8, 6))
        f_icon_dmg = _FontCache.get("ui_bold", self._sc(8, 6))
        f_icon_hit = _FontCache.get("ui_bold", self._sc(7, 6))
        f_top_char = _FontCache.get("ui_bold", self._sh(10, 7))
        f_sub_gold = _FontCache.get("ui_bold", self._sh(10, 7))
        f_sub_info = _FontCache.get("ui_semi", self._sh(9, 7))
        f_pct = _FontCache.get("ui_semi", self._sh(9, 7))
        f_delta = _FontCache.get("ui_bold", self._sh(11, 8))  # +1pt e mesma fonte ui_bold do total principal
        float_stroke = max(1, self._sh(1, 1))

        # ---------- 1. Cards de turno (até 3 linhas: turno atual + 2 últimos) ----------
        clip_top = max(0, origin_y - self._sc(5, 3))
        needs_card_clip = any(
            int(round(origin_y + self._turn_cur_y.get(t_idx, 0.0))) - self.shadow_pad < clip_top
            for t_idx in self._turn_order
        )
        cards_target = Image.new("RGBA", (w, h), (0, 0, 0, 0)) if needs_card_clip else frame

        if not self._turn_order:
            if not self.active_char:
                no_heroes_hint = (self.auto_switch_enabled and not self.hero_chars)
                card_w = self._sc(262 if no_heroes_hint else 220, 174 if no_heroes_hint else 148)
                card_h = self._sc(40, 28)
                card_x = right_edge - card_w
                card_y = origin_y + 2
                card_pil = self._get_turn_card_pil(card_w, card_h, 1)
                cards_target.alpha_composite(card_pil, (card_x - self.shadow_pad, card_y - self.shadow_pad))
                prompt_txt = "Aguardando combate (ou filtre Heróis)" if no_heroes_hint else "Clique direito → Personagem"
                f_prompt = _FontCache.get("ui_semi", self._sc(9, 7))
                self._draw_shadow_text(
                    cards_target, card_x + card_w // 2 + self._sc(10, 6), card_y + card_h // 2 + 1,
                    prompt_txt, f_prompt, MONO_COLOR_TEXT_GOLD,
                    anchor="mm", blur_shadow=0.8, ui_scale_override=self.cards_scale
                )
        else:
            for t_idx in self._turn_order:
                card_w = self._turn_widths.get(t_idx, self.card_min_w)
                card_h = self._turn_heights.get(t_idx, self._sc(76, 52))
                icon_sz = self._turn_icon_sizes.get(t_idx, self.icon_base_size)
                card_x = right_edge - card_w
                card_y = int(round(origin_y + self._turn_cur_y.get(t_idx, 0.0)))

                if card_y + card_h + self.shadow_pad <= origin_y or card_y - self.shadow_pad >= h:
                    continue

                card_pil = self._get_turn_card_pil(card_w, card_h, t_idx)
                px_dst = card_x - self.shadow_pad
                py_dst = card_y - self.shadow_pad
                sx0 = max(0, -px_dst)
                sy0 = max(0, -py_dst)
                sx1 = min(card_pil.width, w - px_dst)
                sy1 = min(card_pil.height, h - py_dst)
                if sx1 > sx0 and sy1 > sy0:
                    cards_target.alpha_composite(
                        card_pil,
                        dest=(max(0, px_dst), max(0, py_dst)),
                        source=(sx0, sy0, sx1, sy1)
                    )

                # Cabeçalho à direita do card: "95.804 dano" + "1 alvo : 95.804"
                t_info = self._turns_data[t_idx]
                disp_turn_dmg = int(round(self._turn_disp_total.get(t_idx, t_info["total"])))
                disp_turn_single = int(round(self._turn_disp_single.get(t_idx, t_info["single_max"])))
                t_pulse = self._turn_hit_pulse.get(t_idx, 0.0)
                t_scale = 1.0 + (0.08 * math.sin(t_pulse * math.pi)) if t_pulse > 0.004 else 1.0
                t_col = _lerp_rgb(MONO_COLOR_TEXT_MAIN, (255, 232, 154), t_pulse * 0.55) if t_pulse > 0.004 else MONO_COLOR_TEXT_MAIN
                self._draw_shadow_text(
                    cards_target, card_x + card_w - self._sc(8, 5), card_y + self._sc(11, 7),
                    f"{format_thousands_dot(disp_turn_dmg)} dano",
                    f_turn_dmg, t_col, anchor="rm", blur_shadow=0.45, shadow_alpha=225,
                    scale=t_scale, ui_scale_override=self.cards_scale
                )
                self._draw_shadow_text(
                    cards_target, card_x + card_w - self._sc(8, 5), card_y + self._sc(22, 15),
                    f"1 alvo : {format_thousands_dot(disp_turn_single)}",
                    f_turn_sub, MONO_COLOR_TEXT_MUTED, anchor="rm", blur_shadow=0.35, shadow_alpha=215,
                    ui_scale_override=self.cards_scale
                )

                # Linha única horizontal de ícones
                iy = card_y + self.card_header_h
                ic_pad = self.icon_manager.ICON_PAD
                is_blurring = (self._turn_blur_ttl.get(t_idx, 0.0) > 0.0)

                for sk_name, sk_dmg, sk_hits in t_info["skills"]:
                    skey = (t_idx, sk_name)
                    rel_x = self._icon_cur_x.get(skey)
                    if rel_x is None:
                        continue
                    ix = int(round(card_x + rel_x))
                    sk_pulse = self._skill_hit_pulse.get(skey, 0.0)
                    sk_ease = math.sin(sk_pulse * math.pi) if sk_pulse > 0.004 else 0.0
                    ic_pil = self.icon_manager.get_icon_pil(sk_name, size=icon_sz, blurred=is_blurring, breed_id=getattr(self, "active_breed_id", None))
                    if sk_ease > 0.01 and not is_blurring:
                        ic_sc = 1.0 + (0.12 * sk_ease)
                        nw = max(4, int(round(ic_pil.width * ic_sc)))
                        nh = max(4, int(round(ic_pil.height * ic_sc)))
                        ic_draw = ic_pil.resize((nw, nh), Image.Resampling.BILINEAR)
                        dx0 = ix - ic_pad - ((nw - ic_pil.width) // 2)
                        dy0 = iy - ic_pad - ((nh - ic_pil.height) // 2)
                    else:
                        ic_draw = ic_pil
                        dx0 = ix - ic_pad
                        dy0 = iy - ic_pad
                    isx0 = max(0, -dx0)
                    isy0 = max(0, -dy0)
                    isx1 = min(ic_draw.width, w - dx0)
                    isy1 = min(ic_draw.height, h - dy0)
                    if isx1 > isx0 and isy1 > isy0:
                        cards_target.alpha_composite(
                            ic_draw,
                            dest=(max(0, dx0), max(0, dy0)),
                            source=(isx0, isy0, isx1, isy1)
                        )

                    # Selo "x4" no canto inferior direito do ícone (quando >= 2 acertos)
                    if sk_hits >= 2 and not is_blurring:
                        hkey = ("_hit_badge_", sk_hits, self.cards_scale)
                        hb_img = self._text_sprite_cache.get(hkey)
                        if hb_img is not None:
                            self._text_sprite_cache.move_to_end(hkey)
                        else:
                            bw = self._sc(14 if sk_hits < 10 else 17, 10)
                            bh = self._sc(10, 7)
                            hb_img = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
                            hbd = ImageDraw.Draw(hb_img)
                            hbd.rounded_rectangle(
                                (0, 0, bw - 1, bh - 1), radius=2,
                                fill=(10, 12, 17, 235), outline=(146, 130, 84, 195), width=1
                            )
                            hbd.text((bw // 2, bh // 2), f"x{sk_hits}", font=f_icon_hit, fill=(255, 252, 240, 255), anchor="mm")
                            self._text_sprite_cache[hkey] = hb_img
                            if len(self._text_sprite_cache) > 384:
                                self._text_sprite_cache.popitem(last=False)
                        bx1 = ix + icon_sz - hb_img.width - 1
                        by1 = iy + icon_sz - hb_img.height - 1
                        if 0 <= bx1 and 0 <= by1 and bx1 + hb_img.width <= w and by1 + hb_img.height <= h:
                            cards_target.alpha_composite(hb_img, (bx1, by1))

                    # Dano compacto (702K, 313K, 237K) abaixo do ícone com contagem suave + pulso dourado
                    disp_sk_dmg = int(round(self._skill_disp_dmg.get(skey, sk_dmg)))
                    lbl_col = (140, 146, 158) if is_blurring else MONO_COLOR_TEXT_WHITE
                    lbl_sc = 1.0 + (0.15 * sk_ease) if sk_ease > 0.01 else 1.0
                    lbl_lift = int(round(sk_ease * self._sc(1.5, 1))) if sk_ease > 0.01 else 0
                    self._draw_shadow_text(
                        cards_target, ix + icon_sz // 2, iy + icon_sz + self._sc(7, 5) - lbl_lift,
                        format_compact_damage(disp_sk_dmg),
                        f_icon_dmg, lbl_col, anchor="mm", blur_shadow=0.45,
                        glow_mode="" if is_blurring else "icon_dmg",
                        scale=lbl_sc, ui_scale_override=self.cards_scale
                    )

        if needs_card_clip and clip_top < h:
            frame.alpha_composite(cards_target, dest=(0, clip_top), source=(0, clip_top, w, h))

        empty_lbl = "AGUARDANDO" if (self.auto_switch_enabled and not self.hero_chars) else "SELECIONE"
        rec_char_txt = (self.active_char or empty_lbl).upper()[:16]

        # ---------- 2. Modo Só Skills: topo oculto (apenas micro-barra no hover ou cadeado) ----------
        if self.skills_only:
            micro_y = max(2, (self.skills_only_top_y - self._s(20, 15)) // 2)
            if self.clickthrough:
                self._draw_micro_pill(frame, right_edge, micro_y, "Travado", locked=True)
            elif self._header_hovered:
                self._draw_micro_pill(frame, right_edge, micro_y, rec_char_txt, locked=False)
                pill_img = self._get_hover_controls_pil()
                hx0, hy0, _pw, _ph, _dw, _gw = self._get_hover_pill_rect()
                frame.alpha_composite(pill_img, (hx0, hy0))
            return frame

        # ---------- 3. Cabeçalho limpo em combate (sem caixa escura de recorde) ----------
        shown_record = self._fight_baseline_record or self.records_by_char.get(self.active_char, 0)
        header_cx = right_edge - (self.prog_w // 2)

        # Linha superior flutuante: [AUTO] + NOME DO PERSONAGEM (+ cadeado se click-through)
        top_row_y = self._s(13, 9)
        auto_pil = self._get_auto_badge_pil() if self.auto_switch_enabled else None
        tmp_draw = ImageDraw.Draw(Image.new("RGBA", (4, 4), (0, 0, 0, 0)))
        name_bb = tmp_draw.textbbox((0, 0), rec_char_txt, font=f_top_char, stroke_width=float_stroke)
        name_w = name_bb[2] - name_bb[0]
        row_gap = self._s(6, 4)
        lock_w = self._s(10, 7) if self.clickthrough else 0
        row_total_w = name_w
        if auto_pil is not None:
            row_total_w += auto_pil.width + row_gap
        if lock_w > 0:
            row_total_w += row_gap + lock_w

        row_x = int(round(header_cx - row_total_w / 2.0))
        self._last_top_row_x0 = row_x

        cur_x = row_x
        if auto_pil is not None:
            frame.alpha_composite(auto_pil, (cur_x, top_row_y - auto_pil.height // 2))
            cur_x += auto_pil.width + row_gap
        self._draw_shadow_text(
            frame, cur_x, top_row_y, rec_char_txt, f_top_char, (236, 220, 170),
            anchor="lm", blur_shadow=0.8, shadow_alpha=215, stroke_width=float_stroke
        )
        cur_x += name_w
        if self.clickthrough:
            self._draw_lock_icon(frame, cur_x + row_gap + self._s(4, 3), top_row_y + self._s(1, 1))
        elif self._header_hovered:
            pill_img = self._get_hover_controls_pil()
            hx0, hy0, _pw, _ph, _dw, _gw = self._get_hover_pill_rect()
            frame.alpha_composite(pill_img, (hx0, hy0))

        # Delta flutuante (+28.600) subindo no corredor dedicado de 26px sem encostar no cabeçalho (1 sprite cacheado/hit)
        if self._floating_delta_val > 0 and self._floating_delta_age < self._floating_delta_dur:
            prog_f = self._floating_delta_age / self._floating_delta_dur
            delta_y = self.header_base_y - self._sh(3, 2) - (prog_f * self._sh(13, 8))
            delta_sc = (0.86 + (prog_f / 0.18) * 0.24) if prog_f < 0.18 else (1.10 - ((prog_f - 0.18) / 0.82) * 0.14)
            self._draw_floating_delta(
                frame, header_cx, delta_y,
                self._floating_delta_val, f_delta, float_stroke, prog_f, delta_sc
            )

        # Número principal separado por ponto (166.200) com brilho dourado + sombra destacada + pulso ao somar
        tot_ease = math.sin(self._total_hit_pulse * math.pi) if self._total_hit_pulse > 0.004 else 0.0
        tot_sc = 1.0 + (0.13 * tot_ease) if tot_ease > 0.01 else 1.0
        self._draw_shadow_text(
            frame, header_cx, self.header_base_y + self._s(16, 11),
            format_thousands_dot(int(round(self._disp_total))),
            f_total, MONO_COLOR_TEXT_MAIN, anchor="mm", blur_shadow=2.0, shadow_alpha=225,
            stroke_width=float_stroke, glow_mode="total",
            scale=tot_sc
        )
        self._draw_shadow_text(
            frame, header_cx, self.header_base_y + self._s(35, 24),
            "Dano", f_sub_gold, MONO_COLOR_TEXT_GOLD, anchor="mm", blur_shadow=1.1,
            stroke_width=float_stroke
        )
        if self._combat_targets_count > 0:
            alvos_lbl = "alvo" if self._combat_targets_count == 1 else "alvos"
            sub_txt = f"Em 1 alvo: {format_thousands(self._combat_best_single_target)} · {self._combat_targets_count} {alvos_lbl}"
        else:
            sub_txt = f"Em 1 alvo: {format_thousands(self._combat_best_single_target)}"
        self._draw_shadow_text(
            frame, header_cx, self.header_base_y + self._s(48, 33),
            sub_txt, f_sub_info, MONO_COLOR_TEXT_SUB, anchor="mm", blur_shadow=1.1,
            stroke_width=float_stroke
        )

        # Barra de progresso fina e limpa
        prog_x = right_edge - self.prog_w
        prog_y = self.header_base_y + self._s(58, 39)
        exceeded = (shown_record > 0 and self._target_total > shown_record)
        prog_pil, prog_pad = self._get_progress_bar_pil(self._disp_progress, exceeded=exceeded)
        frame.alpha_composite(prog_pil, (prog_x - prog_pad, prog_y - prog_pad))

        pct_val = (self._target_total / shown_record * 100.0) if shown_record > 0 else (100.0 if self._target_total > 0 else 0.0)
        self._draw_shadow_text(
            frame, prog_x, prog_y + self._s(18, 12),
            format_percent_ptbr(pct_val), f_pct, (242, 245, 252), anchor="lm", blur_shadow=0.8,
            stroke_width=float_stroke
        )
        rec_footer_txt = f"Recorde : {format_thousands(shown_record)}" if shown_record > 0 else "Recorde : —"
        self._draw_shadow_text(
            frame, right_edge, prog_y + self._s(18, 12),
            rec_footer_txt, f_pct, (232, 224, 194), anchor="rm", blur_shadow=0.8,
            stroke_width=float_stroke
        )

        return frame

    def _render(self):
        if not self.visible:
            return
        frame_rgba = self.compose_frame()

        if self._use_layered and self._get_top_hwnd:
            hwnd = self._get_top_hwnd(self.window)
            if hwnd and self._presenter.present(hwnd, frame_rgba, self.pos_x, self.pos_y, self._cur_alpha):
                return
            self._use_layered = False
            self._presenter.cleanup()
            try:
                self.window.attributes("-transparentcolor", MONO_CHROMA_KEY)
                self.window.attributes("-alpha", max(0.20, min(1.0, self._cur_alpha)))
            except Exception:
                pass

        bg_chroma = Image.new("RGBA", frame_rgba.size, (0, 0, 1, 255))
        flat = Image.alpha_composite(bg_chroma, frame_rgba).convert("RGB")
        self._fallback_tk_img = ImageTk.PhotoImage(flat)
        self.canvas.delete("mono_dyn")
        self.canvas.create_image(0, 0, image=self._fallback_tk_img, anchor="nw", tags="mono_dyn")


class ClassicTurnCardsOverlay:
    """
    2ª janela independente e arrastável para o Modo Padrão (Clássico):
    - Exibe até 2 turnos (turno atual no topo + turno passado abaixo) no mesmo motor RGBA 32-bit
      e animações 50 FPS / 0% CPU em repouso do Modo Foco.
    - Seleção inteligente (Opção A): alterna automaticamente para o aliado que age no turno atual
      (`active_turn_actor_seq`), e clicar em qualquer retrato da barra do Modo Padrão inspeciona
      imediatamente os 2 turnos daquele aliado sem apagar o histórico.
    - 100% invisível fora de combate (0 pixels); aparece automaticamente durante o combate ou
      enquanto a janela de Configurações estiver aberta (prévia arrastável para posicionar e escalar).
    """

    _DEMO_TURNS_ORDER = [2, 1]
    _DEMO_TURNS_DATA = {
        2: {
            "total": 95804,
            "single_max": 95804,
            "skills": [
                ("Golpe Enérgico", 48200, 2),
                ("Emboscada", 29104, 1),
                ("Punição", 18500, 1),
            ],
        },
        1: {
            "total": 64320,
            "single_max": 42100,
            "skills": [
                ("Sangue Fervente", 36120, 2),
                ("Fulgurância", 28200, 1),
            ],
        },
    }

    def __init__(
        self,
        root,
        base_dir: str,
        resource_resolver=None,
        get_top_hwnd=None,
        set_taskbar_visibility=None,
        on_position_changed=None,
        on_prev_position_changed=None,
        on_quit=None,
        icon_manager: SkillIconManager = None,
        initial_x=None,
        initial_y=None,
        initial_prev_x=None,
        initial_prev_y=None,
        initial_layout_mode: str = "grouped",
        initial_scale_percent: int = 100,
        initial_enabled: bool = False,
    ):
        self.root = root
        self.base_dir = base_dir
        self._get_top_hwnd = get_top_hwnd
        self._set_taskbar_visibility = set_taskbar_visibility
        self._on_position_changed = on_position_changed
        self._on_prev_position_changed = on_prev_position_changed
        self._on_quit = on_quit

        self.enabled = bool(initial_enabled)
        _raw_lm = str(initial_layout_mode or "grouped").strip().lower()
        self.layout_mode = _raw_lm if _raw_lm in ("grouped", "split", "current_only") else "grouped"
        self._parent_classic_active = False
        self._settings_open = False
        self._is_combat_active = False
        self.visible = False
        self._prev_visible = False
        self.clickthrough = False
        self._topmost_enabled = True

        self.scale_percent = clamp_scale_percent(initial_scale_percent)
        self.icon_manager = icon_manager if icon_manager is not None else SkillIconManager(
            base_dir, resource_resolver=resource_resolver
        )
        self._presenter = _Win32LayeredPresenter()
        self._prev_presenter = _Win32LayeredPresenter()
        self._use_layered = bool(self._presenter.available)
        self._prev_use_layered = bool(self._prev_presenter.available)

        self.screen_w = self.root.winfo_screenwidth()
        self.screen_h = self.root.winfo_screenheight()
        self._init_scaled_metrics(self.screen_w, self.screen_h)

        self.window = tk.Toplevel(self.root)
        self.window.title("Wakfu Damage Meter - Cards de 2 Turnos")
        self.window.overrideredirect(True)
        self.window.config(bg=MONO_CHROMA_KEY)
        if not self._use_layered:
            self.window.attributes("-transparentcolor", MONO_CHROMA_KEY)
            self.window.attributes("-alpha", MONO_ACTIVE_ALPHA)
        self.window.attributes("-topmost", True)
        self.window.protocol("WM_DELETE_WINDOW", self._handle_wm_delete)
        self.window.withdraw()

        self.canvas = tk.Canvas(
            self.window,
            width=self.win_width,
            height=self.max_height,
            bg=MONO_CHROMA_KEY,
            highlightthickness=0,
            bd=0,
        )
        self.canvas.pack(fill="both", expand=True)

        # 2ª janela independente para o Turno Anterior (usada quando layout_mode == "split")
        self.prev_window = tk.Toplevel(self.root)
        self.prev_window.title("Wakfu Damage Meter - Turno Anterior")
        self.prev_window.overrideredirect(True)
        self.prev_window.config(bg=MONO_CHROMA_KEY)
        if not self._prev_use_layered:
            self.prev_window.attributes("-transparentcolor", MONO_CHROMA_KEY)
            self.prev_window.attributes("-alpha", MONO_ACTIVE_ALPHA)
        self.prev_window.attributes("-topmost", True)
        self.prev_window.protocol("WM_DELETE_WINDOW", self._handle_wm_delete)
        self.prev_window.withdraw()

        self.prev_canvas = tk.Canvas(
            self.prev_window,
            width=self.win_width,
            height=self.single_card_max_h,
            bg=MONO_CHROMA_KEY,
            highlightthickness=0,
            bd=0,
        )
        self.prev_canvas.pack(fill="both", expand=True)

        default_x = max(4, self.screen_w - self.win_width - self._sc(16, 8))
        default_y = self._sc(160, 96)
        if isinstance(initial_x, int) and (-self.win_width // 2) <= initial_x <= (self.screen_w - 40):
            self.pos_x = initial_x
        else:
            self.pos_x = default_x
        if isinstance(initial_y, int) and 0 <= initial_y <= (self.screen_h - 60):
            self.pos_y = initial_y
        else:
            self.pos_y = default_y

        default_prev_x = self.pos_x
        default_prev_y = min(self.screen_h - 90, self.pos_y + self.single_card_max_h)
        if isinstance(initial_prev_x, int) and (-self.win_width // 2) <= initial_prev_x <= (self.screen_w - 40):
            self.prev_pos_x = initial_prev_x
        else:
            self.prev_pos_x = default_prev_x
        if isinstance(initial_prev_y, int) and 0 <= initial_prev_y <= (self.screen_h - 60):
            self.prev_pos_y = initial_prev_y
        else:
            self.prev_pos_y = default_prev_y

        # Seleção inteligente (Opção A)
        self._auto_active_char = ""
        self._inspected_char = None
        self._last_seen_turn_actor_seq = 0
        self.active_char = None
        self.active_breed_id = None
        self._is_preview_mode = False
        self._last_snap = None
        self._last_roster_fn = None

        # Estado de layout e animações 50 FPS
        self._turn_order = []
        self._turns_data = {}
        self._turn_widths = {}
        self._turn_heights = {}
        self._turn_icon_sizes = {}
        self._turn_target_y = {}
        self._turn_cur_y = {}
        self._turn_disp_total = {}
        self._turn_disp_single = {}
        self._skill_disp_dmg = {}
        self._turn_hit_pulse = {}
        self._skill_hit_pulse = {}
        self._icon_target_x = {}
        self._icon_cur_x = {}
        self._turn_blur_ttl = {}
        self._seen_turn_keys = set()
        self._prev_char_rendered = None

        # Animação de dano flutuante (+dano) acima do total do turno atual, fora da caixa
        self._floating_delta_val = 0
        self._floating_delta_age = 999.0
        self._floating_delta_dur = 0.78

        self.cur_height = self.top_y + self._sc(96, 68)
        self.prev_cur_height = self.single_card_max_h
        self._cur_alpha = MONO_ACTIVE_ALPHA
        self._hovered = False
        self._prev_hovered = False

        # Caches visuais (LRU)
        self._card_bg_cache = {}
        self._text_sprite_cache = OrderedDict()
        self._delta_sprite_cache = OrderedDict()
        self._fallback_tk_img = None
        self._prev_fallback_tk_img = None
        self._anim_after_id = None
        self._last_anim_ts = time.perf_counter()

        self._drag = {"active": False, "dx": 0, "dy": 0}
        self._prev_drag = {"active": False, "dx": 0, "dy": 0}
        self._bind_events()

    def _sc(self, base_px: float, minimum: int = 1) -> int:
        return max(minimum, int(round(base_px * self.cards_scale)))

    def _init_scaled_metrics(self, screen_w: int, screen_h: int):
        base_scale = compute_ui_scale(screen_w, screen_h)
        self.base_ui_scale = base_scale
        self.cards_scale = round(
            max(0.45, min(3.40, base_scale * (self.scale_percent / 100.0))), 4
        )
        self.right_pad = self._sc(BASE_RIGHT_PAD, 6)
        self.shadow_pad = self._sc(BASE_SHADOW_PAD, 5)
        self.card_radius = self._sc(BASE_CARD_RADIUS, 4)
        self.card_gap = self._sc(BASE_CARD_GAP, 5)
        self.card_header_h = self._sc(BASE_CARD_HEADER_H, 21)
        self.card_pad_x = self._sc(BASE_CARD_PAD_X, 6)
        self.card_pad_bottom = self._sc(BASE_CARD_PAD_BOTTOM, 3)
        self.card_min_w = self._sc(BASE_CARD_MIN_W, 118)
        self.card_max_w = self._sc(BASE_CARD_MAX_W, 250)
        self.icon_base_size = self._sc(BASE_ICON_SIZE, 20)
        self.icon_min_size = self._sc(BASE_ICON_MIN_SIZE, 14)
        self.icon_gap = self._sc(BASE_ICON_GAP, 3)
        self.icon_label_h = self._sc(BASE_ICON_LABEL_H, 9)
        self.top_y = self._sc(BASE_SKILLS_ONLY_TOP_Y, 19)
        self.win_width = self.card_max_w + (self.right_pad * 2)
        est_card_h = self.card_header_h + self.icon_base_size + self.icon_label_h + self.card_pad_bottom
        self.single_card_max_h = self.top_y + est_card_h + (self.shadow_pad * 2) + self._sc(8, 5)
        self.max_height = self.top_y + (est_card_h * CLASSIC_MAX_VISIBLE_TURNS) + self.card_gap + (self.shadow_pad * 3) + self._sc(16, 10)

    def _bind_events(self):
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_release)
        self.prev_canvas.bind("<ButtonPress-1>", self._on_prev_press)
        self.prev_canvas.bind("<B1-Motion>", self._on_prev_drag)
        self.prev_canvas.bind("<ButtonRelease-1>", self._on_prev_release)

    def _on_press(self, ev):
        if self.clickthrough:
            return
        self._drag["active"] = True
        self._drag["dx"] = ev.x_root - self.pos_x
        self._drag["dy"] = ev.y_root - self.pos_y

    def _on_drag(self, ev):
        if not self._drag["active"] or self.clickthrough:
            return
        nx = int(ev.x_root - self._drag["dx"])
        ny = int(ev.y_root - self._drag["dy"])
        nx = max(-self.win_width + 60, min(self.screen_w - 40, nx))
        ny = max(0, min(self.screen_h - 40, ny))
        if nx == self.pos_x and ny == self.pos_y:
            return
        self.pos_x = nx
        self.pos_y = ny
        if self._use_layered and self._get_top_hwnd:
            hwnd = self._get_top_hwnd(self.window)
            if hwnd:
                self._presenter.update_alpha_or_pos(hwnd, self.pos_x, self.pos_y, self._cur_alpha)
                return
        self._apply_geometry()

    def _on_release(self, _ev):
        if not self._drag["active"]:
            return
        self._drag["active"] = False
        if self._on_position_changed:
            try:
                self._on_position_changed(self.pos_x, self.pos_y)
            except Exception:
                pass

    def _on_prev_press(self, ev):
        if self.clickthrough:
            return
        self._prev_drag["active"] = True
        self._prev_drag["dx"] = ev.x_root - self.prev_pos_x
        self._prev_drag["dy"] = ev.y_root - self.prev_pos_y

    def _on_prev_drag(self, ev):
        if not self._prev_drag["active"] or self.clickthrough:
            return
        nx = int(ev.x_root - self._prev_drag["dx"])
        ny = int(ev.y_root - self._prev_drag["dy"])
        nx = max(-self.win_width + 60, min(self.screen_w - 40, nx))
        ny = max(0, min(self.screen_h - 40, ny))
        if nx == self.prev_pos_x and ny == self.prev_pos_y:
            return
        self.prev_pos_x = nx
        self.prev_pos_y = ny
        if self._prev_use_layered and self._get_top_hwnd:
            hwnd = self._get_top_hwnd(self.prev_window)
            if hwnd:
                self._prev_presenter.update_alpha_or_pos(hwnd, self.prev_pos_x, self.prev_pos_y, self._cur_alpha)
                return
        self._apply_prev_geometry()

    def _on_prev_release(self, _ev):
        if not self._prev_drag["active"]:
            return
        self._prev_drag["active"] = False
        if self._on_prev_position_changed:
            try:
                self._on_prev_position_changed(self.prev_pos_x, self.prev_pos_y)
            except Exception:
                pass

    def _handle_wm_delete(self):
        if self._on_quit:
            self._on_quit()
        else:
            self.hide()

    def _apply_geometry(self):
        max_h = self.single_card_max_h if self.layout_mode in ("split", "current_only") else self.max_height
        h = max(self.top_y + self._sc(48, 34), min(int(self.cur_height), max_h))
        try:
            self.window.geometry(f"{self.win_width}x{h}+{self.pos_x}+{self.pos_y}")
            self.canvas.config(width=self.win_width, height=h)
        except Exception:
            pass

    def _apply_prev_geometry(self):
        h = max(self.top_y + self._sc(48, 34), min(int(self.prev_cur_height), self.single_card_max_h))
        try:
            self.prev_window.geometry(f"{self.win_width}x{h}+{self.prev_pos_x}+{self.prev_pos_y}")
            self.prev_canvas.config(width=self.win_width, height=h)
        except Exception:
            pass

    def _should_be_visible(self) -> bool:
        return bool(
            self.enabled
            and self._parent_classic_active
            and (self._is_combat_active or self._settings_open)
        )

    def _should_prev_be_visible(self) -> bool:
        return bool(
            self._should_be_visible()
            and self.layout_mode == "split"
            and len(self._turn_order) >= 2
        )

    def _sync_visibility(self):
        if self._should_be_visible():
            if not self.visible:
                self.show()
            else:
                self._render()
        else:
            if self.visible:
                self.hide()

        if self._should_prev_be_visible():
            if not self._prev_visible:
                self._show_prev_window()
            else:
                self._render_prev()
        else:
            if self._prev_visible:
                self._hide_prev_window()

    def _apply_window_clickthrough(self, win, enabled: bool):
        if sys.platform != "win32" or not self._get_top_hwnd or win is None:
            return
        hwnd = self._get_top_hwnd(win)
        if not hwnd:
            return
        try:
            user32 = ctypes.windll.user32
            user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
            user32.GetWindowLongW.restype = ctypes.c_long
            user32.SetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
            user32.SetWindowLongW.restype = ctypes.c_long
            user32.SetWindowPos.argtypes = [
                ctypes.c_void_p, ctypes.c_void_p,
                ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                ctypes.c_uint,
            ]
            user32.SetWindowPos.restype = ctypes.c_int
            style = user32.GetWindowLongW(hwnd, -20)
            if enabled:
                new_style = style | 0x00080000 | 0x00000020
            else:
                new_style = (style | 0x00080000) & ~0x00000020
            user32.SetWindowLongW(hwnd, -20, new_style)
            user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0002 | 0x0001 | 0x0004 | 0x0010 | 0x0020)
        except Exception:
            pass

    def show(self):
        if self.visible:
            return
        self.visible = True
        self._apply_geometry()
        try:
            if self._set_taskbar_visibility:
                self._set_taskbar_visibility(self.window, show=False)
            self.window.deiconify()
            self.window.update_idletasks()
            if self._set_taskbar_visibility:
                self._set_taskbar_visibility(self.window, show=False)
            self.window.attributes("-topmost", bool(self._topmost_enabled))
            if self._topmost_enabled:
                self.window.lift()
        except Exception:
            pass
        self._apply_window_clickthrough(self.window, self.clickthrough)
        self._render()

    def _show_prev_window(self):
        if self._prev_visible:
            return
        self._prev_visible = True
        self._apply_prev_geometry()
        try:
            if self._set_taskbar_visibility:
                self._set_taskbar_visibility(self.prev_window, show=False)
            self.prev_window.deiconify()
            self.prev_window.update_idletasks()
            if self._set_taskbar_visibility:
                self._set_taskbar_visibility(self.prev_window, show=False)
            self.prev_window.attributes("-topmost", bool(self._topmost_enabled))
            if self._topmost_enabled:
                self.prev_window.lift()
        except Exception:
            pass
        self._apply_window_clickthrough(self.prev_window, self.clickthrough)
        self._render_prev()

    def _hide_prev_window(self):
        if not self._prev_visible:
            return
        self._prev_visible = False
        try:
            self.prev_window.withdraw()
        except Exception:
            pass

    def hide(self):
        self._hide_prev_window()
        if not self.visible:
            return
        self.visible = False
        if self._anim_after_id is not None:
            try:
                self.window.after_cancel(self._anim_after_id)
            except Exception:
                pass
            self._anim_after_id = None
        try:
            self.window.withdraw()
        except Exception:
            pass

    def cleanup(self):
        self.hide()
        for pres in (self._presenter, self._prev_presenter):
            try:
                pres.cleanup()
            except Exception:
                pass
        for win in (self.window, self.prev_window):
            try:
                if win and win.winfo_exists():
                    win.destroy()
            except Exception:
                pass

    def set_enabled(self, enabled: bool):
        flag = bool(enabled)
        if flag == self.enabled:
            return
        self.enabled = flag
        if self.enabled and self._last_snap is not None:
            self.update_from_snapshot(self._last_snap, active_roster_fn=self._last_roster_fn)
        else:
            self._apply_preview_if_needed()
            self._sync_visibility()

    def set_layout_mode(self, layout_mode: str):
        _raw = str(layout_mode or "grouped").strip().lower()
        norm = _raw if _raw in ("grouped", "split", "current_only") else "grouped"
        if norm == self.layout_mode:
            return
        self.layout_mode = norm
        self._recompute_turn_layout(snap_positions=True)
        self._apply_geometry()
        self._apply_prev_geometry()
        self._sync_visibility()

    def set_parent_classic_active(self, active: bool):
        flag = bool(active)
        if flag == self._parent_classic_active:
            return
        self._parent_classic_active = flag
        self._sync_visibility()

    def set_settings_open(self, is_open: bool):
        flag = bool(is_open)
        if flag == self._settings_open:
            return
        self._settings_open = flag
        if self._last_snap is not None:
            self.update_from_snapshot(self._last_snap, active_roster_fn=self._last_roster_fn)
        else:
            self._apply_preview_if_needed()
            self._sync_visibility()

    def set_topmost(self, enabled: bool):
        self._topmost_enabled = bool(enabled)
        for vis, win in ((self.visible, self.window), (self._prev_visible, self.prev_window)):
            if not vis:
                continue
            try:
                win.attributes("-topmost", self._topmost_enabled)
                if self._topmost_enabled:
                    win.lift()
                else:
                    win.lower()
            except Exception:
                pass

    def lift_topmost(self):
        if not self._topmost_enabled or self.clickthrough:
            return
        for vis, win in ((self.visible, self.window), (self._prev_visible, self.prev_window)):
            if not vis:
                continue
            try:
                win.attributes("-topmost", True)
                win.lift()
            except Exception:
                pass

    def set_clickthrough(self, enabled: bool):
        self.clickthrough = bool(enabled)
        self._apply_window_clickthrough(self.window, self.clickthrough)
        self._apply_window_clickthrough(self.prev_window, self.clickthrough)
        if self.visible:
            self._render()
        if self._prev_visible:
            self._render_prev()

    def set_scale_percent(self, scale_percent: int):
        new_pct = clamp_scale_percent(scale_percent)
        if new_pct == self.scale_percent:
            return
        old_win_w = self.win_width
        right_anchor = self.pos_x + old_win_w
        prev_right_anchor = self.prev_pos_x + old_win_w
        self.scale_percent = new_pct
        self._init_scaled_metrics(self.screen_w, self.screen_h)
        self._card_bg_cache.clear()
        self._text_sprite_cache.clear()
        self._delta_sprite_cache.clear()
        self.pos_x = max(
            -self.win_width + 60,
            min(self.screen_w - self.win_width - 4, right_anchor - self.win_width),
        )
        self.pos_y = max(0, min(self.screen_h - 60, self.pos_y))
        self.prev_pos_x = max(
            -self.win_width + 60,
            min(self.screen_w - self.win_width - 4, prev_right_anchor - self.win_width),
        )
        self.prev_pos_y = max(0, min(self.screen_h - 60, self.prev_pos_y))
        self._recompute_turn_layout(snap_positions=True)
        self._apply_geometry()
        self._apply_prev_geometry()
        if self.visible:
            self._render()
        if self._prev_visible:
            self._render_prev()

    def on_new_fight_start(self):
        self._inspected_char = None
        self._turn_order = []
        self._turns_data = {}
        self._turn_widths.clear()
        self._turn_heights.clear()
        self._turn_icon_sizes.clear()
        self._turn_target_y.clear()
        self._turn_cur_y.clear()
        self._turn_disp_total.clear()
        self._turn_disp_single.clear()
        self._skill_disp_dmg.clear()
        self._turn_hit_pulse.clear()
        self._skill_hit_pulse.clear()
        self._icon_target_x.clear()
        self._icon_cur_x.clear()
        self._turn_blur_ttl.clear()
        self._seen_turn_keys.clear()
        self._prev_char_rendered = None
        self._floating_delta_val = 0
        self._floating_delta_age = 999.0

    def inspect_char(self, char_name: str):
        """Inspeciona imediatamente os 2 turnos de um aliado clicado na barra do Modo Padrão."""
        cleaned = str(char_name or "").strip()
        self._inspected_char = cleaned if cleaned else None
        if self._last_snap is not None:
            self.update_from_snapshot(self._last_snap, active_roster_fn=self._last_roster_fn)

    def _pick_ally(self, data_ctx: dict, active_roster: set, snap: dict = None):
        roster_set = set(active_roster or ())
        dmg_map = data_ctx.get("damage") or {}

        if snap and bool(snap.get("is_combat_active")) and not bool(snap.get("fight_ended")):
            actor = snap.get("active_turn_actor")
            actor_seq = int(snap.get("active_turn_actor_seq") or 0)
            if actor and actor_seq > self._last_seen_turn_actor_seq:
                self._last_seen_turn_actor_seq = actor_seq
                if actor in roster_set:
                    self._auto_active_char = actor
                    self._inspected_char = None

        if self._inspected_char and (self._inspected_char in roster_set or self._inspected_char in dmg_map):
            return self._inspected_char

        if self._auto_active_char and (self._auto_active_char in roster_set or self._auto_active_char in dmg_map):
            return self._auto_active_char

        if roster_set:
            ranked = sorted(
                roster_set,
                key=lambda c: (-sum(int(v) for v in (dmg_map.get(c) or {}).values() if int(v) > 0), c.lower()),
            )
            return ranked[0]
        return None

    def _compute_single_row_metrics(self, num_skills: int):
        n = max(1, int(num_skills))
        max_inner = self.card_max_w - (self.card_pad_x * 2)
        icon_size = self.icon_base_size
        icon_gap = self.icon_gap
        needed_inner = n * icon_size + max(0, n - 1) * icon_gap
        if needed_inner > max_inner:
            icon_gap = max(2, int(round((4 if n <= 12 else 3) * self.cards_scale)))
            avail = max_inner - max(0, n - 1) * icon_gap
            icon_size = max(self.icon_min_size, avail // n)
            needed_inner = n * icon_size + max(0, n - 1) * icon_gap
        card_w = max(self.card_min_w, min(self.card_max_w, needed_inner + (self.card_pad_x * 2)))
        card_h = self.card_header_h + icon_size + self.icon_label_h + self.card_pad_bottom
        return int(card_w), int(card_h), int(icon_size), int(icon_gap)

    def _extract_turns_for_char(self, data_ctx: dict, char_name: str):
        if not char_name:
            return [], {}
        damage_by_turn = (data_ctx.get("damage") or {}).get(char_name) or {}
        skills_by_turn = (data_ctx.get("skill_damage") or {}).get(char_name) or {}
        hits_by_turn = (data_ctx.get("skill_hits") or {}).get(char_name) or {}
        targets_by_turn = (data_ctx.get("target_damage") or {}).get(char_name) or {}

        all_turns = {}
        turn_indices = sorted(set(damage_by_turn.keys()) | set(skills_by_turn.keys()), reverse=True)
        for t_idx in turn_indices:
            t_skills = skills_by_turn.get(t_idx) or {}
            t_hits = hits_by_turn.get(t_idx) or {}
            t_targets = targets_by_turn.get(t_idx) or {}
            t_total = int(damage_by_turn.get(t_idx, 0))
            if t_total <= 0 and t_skills:
                t_total = sum(int(v) for v in t_skills.values())
            if t_total <= 0:
                continue
            turn_single_max = max((int(v) for v in t_targets.values()), default=t_total)
            if t_skills:
                ranked_skills = sorted(
                    (
                        (sk, int(val), max(1, int(t_hits.get(sk, 1))))
                        for sk, val in t_skills.items()
                        if int(val) > 0
                    ),
                    key=lambda item: (-item[1], item[0]),
                )
            else:
                ranked_skills = [("Dano", t_total, 1)]
            all_turns[t_idx] = {
                "total": t_total,
                "single_max": turn_single_max,
                "skills": ranked_skills,
            }

        visible_order = [t for t in turn_indices if t in all_turns][:CLASSIC_MAX_VISIBLE_TURNS]
        visible_turns = {t: all_turns[t] for t in visible_order}
        return visible_order, visible_turns

    def _apply_preview_if_needed(self):
        if self._is_combat_active or not self._settings_open:
            return
        self._is_preview_mode = True
        self.active_char = None
        self.active_breed_id = None
        self._turn_order = list(self._DEMO_TURNS_ORDER)
        self._turns_data = {
            t: {
                "total": d["total"],
                "single_max": d["single_max"],
                "skills": list(d["skills"]),
            }
            for t, d in self._DEMO_TURNS_DATA.items()
        }
        self._recompute_turn_layout(snap_positions=True)

    def _recompute_turn_layout(self, snap_positions: bool = False):
        acc_y = 0.0
        for t_idx in self._turn_order:
            t_info = self._turns_data[t_idx]
            skills = t_info["skills"]
            card_w, card_h, icon_sz, icon_gap = self._compute_single_row_metrics(len(skills))
            self._turn_widths[t_idx] = card_w
            self._turn_heights[t_idx] = card_h
            self._turn_icon_sizes[t_idx] = icon_sz
            self._turn_target_y[t_idx] = acc_y
            if snap_positions or t_idx not in self._turn_cur_y:
                self._turn_cur_y[t_idx] = acc_y
            self._turn_disp_total[t_idx] = float(t_info["total"]) if snap_positions else self._turn_disp_total.get(t_idx, float(t_info["total"]))
            self._turn_disp_single[t_idx] = float(t_info["single_max"]) if snap_positions else self._turn_disp_single.get(t_idx, float(t_info["single_max"]))

            n_sk = len(skills)
            row_w = n_sk * icon_sz + max(0, n_sk - 1) * icon_gap
            start_x = card_w - self.card_pad_x - row_w
            for idx_sk, (sk_name, sk_dmg, _sk_hits) in enumerate(skills):
                skey = (t_idx, sk_name)
                tx = float(start_x + idx_sk * (icon_sz + icon_gap))
                self._icon_target_x[skey] = tx
                if snap_positions or skey not in self._icon_cur_x:
                    self._icon_cur_x[skey] = tx
                if snap_positions or skey not in self._skill_disp_dmg:
                    self._skill_disp_dmg[skey] = float(sk_dmg)

            acc_y += card_h + self.card_gap

        if self._turn_order:
            if self.layout_mode in ("split", "current_only"):
                h0 = self._turn_heights.get(self._turn_order[0], self._sc(76, 52))
                self.cur_height = max(self.top_y + self._sc(48, 34), min(int(math.ceil(self.top_y + h0 + self.shadow_pad * 2)), self.single_card_max_h))
                if self.layout_mode == "split" and len(self._turn_order) >= 2:
                    h1 = self._turn_heights.get(self._turn_order[1], self._sc(76, 52))
                    self.prev_cur_height = max(self.top_y + self._sc(48, 34), min(int(math.ceil(self.top_y + h1 + self.shadow_pad * 2)), self.single_card_max_h))
                else:
                    self.prev_cur_height = self.single_card_max_h
            else:
                content_h = int(math.ceil(self.top_y + acc_y + self.shadow_pad))
                self.cur_height = max(self.top_y + self._sc(48, 34), min(content_h, self.max_height))
        else:
            content_h = self.top_y + self._sc(52, 36) + self.shadow_pad
            self.cur_height = max(self.top_y + self._sc(48, 34), min(content_h, self.single_card_max_h if self.layout_mode in ("split", "current_only") else self.max_height))

    def update_from_snapshot(self, snap: dict, active_roster_fn=None):
        """Atualiza o estado visual dos 2 cards a partir do snapshot do motor."""
        self._last_snap = snap
        self._last_roster_fn = active_roster_fn

        cur_dmg_map = snap.get("damage") or {}
        cur_has_dmg = any(
            sum(int(v) for v in (t_map or {}).values() if int(v) > 0) > 0
            for t_map in cur_dmg_map.values()
        )
        is_active = (bool(snap.get("is_combat_active")) or cur_has_dmg) and not bool(snap.get("fight_ended"))
        self._is_combat_active = is_active

        if not self._should_be_visible():
            if not is_active:
                self._inspected_char = None
            if self.visible:
                self.hide()
            return

        if not is_active:
            # Configurações aberta fora de combate -> prévia arrastável (última luta real ou demo)
            self._is_preview_mode = True
            lfd = snap.get("last_fight_data")
            used_last = False
            if isinstance(lfd, dict) and lfd.get("damage"):
                last_roster = (
                    active_roster_fn(lfd, full_snap=snap)
                    if active_roster_fn
                    else set(lfd.get("current_combatants") or ())
                )
                prev_char = self._pick_ally(lfd, last_roster, snap=None)
                if prev_char:
                    ord_l, turns_l = self._extract_turns_for_char(lfd, prev_char)
                    if len(ord_l) >= 2:
                        char_class_map = {**(snap.get("character_class") or {}), **(lfd.get("character_class") or {})}
                        self.active_char = prev_char
                        self.active_breed_id = char_class_map.get(prev_char)
                        self._turn_order = ord_l
                        self._turns_data = turns_l
                        self._recompute_turn_layout(snap_positions=True)
                        used_last = True
            if not used_last:
                self._apply_preview_if_needed()
            self._apply_geometry()
            self._apply_prev_geometry()
            self._sync_visibility()
            return

        # Em combate ao vivo
        self._is_preview_mode = False
        active_roster = (
            active_roster_fn(snap, full_snap=snap)
            if active_roster_fn
            else set(snap.get("current_combatants") or ())
        )
        char_name = self._pick_ally(snap, active_roster, snap=snap)
        char_class_map = snap.get("character_class") or {}
        self.active_char = char_name
        self.active_breed_id = char_class_map.get(char_name) if char_name else None

        new_order, new_turns = self._extract_turns_for_char(snap, char_name)
        char_changed = (char_name != self._prev_char_rendered)
        self._prev_char_rendered = char_name

        if char_changed:
            self._turn_order = list(new_order)
            self._turns_data = dict(new_turns)
            self._turn_cur_y.clear()
            self._turn_target_y.clear()
            self._turn_disp_total.clear()
            self._turn_disp_single.clear()
            self._skill_disp_dmg.clear()
            self._turn_hit_pulse.clear()
            self._skill_hit_pulse.clear()
            self._icon_target_x.clear()
            self._icon_cur_x.clear()
            self._turn_blur_ttl.clear()
            self._seen_turn_keys = set(new_order)
            self._floating_delta_val = 0
            self._floating_delta_age = 999.0
            self._recompute_turn_layout(snap_positions=True)
            self._apply_geometry()
            self._apply_prev_geometry()
            self._sync_visibility()
            return

        prev_turns_data = self._turns_data
        prev_order = self._turn_order
        any_anim = False

        # Detecta entrada de novo turno (slide-in + blur rápido nos anteriores)
        new_top_turn = bool(new_order and (not prev_order or new_order[0] not in self._seen_turn_keys))
        if new_top_turn:
            for old_t in prev_order:
                if old_t in new_turns:
                    self._turn_blur_ttl[old_t] = 0.24
                    any_anim = True

        self._turn_order = list(new_order)
        self._turns_data = dict(new_turns)

        acc_y = 0.0
        for idx_t, t_idx in enumerate(self._turn_order):
            t_info = self._turns_data[t_idx]
            skills = t_info["skills"]
            card_w, card_h, icon_sz, icon_gap = self._compute_single_row_metrics(len(skills))
            self._turn_widths[t_idx] = card_w
            self._turn_heights[t_idx] = card_h
            self._turn_icon_sizes[t_idx] = icon_sz
            self._turn_target_y[t_idx] = acc_y

            if t_idx not in self._seen_turn_keys:
                self._seen_turn_keys.add(t_idx)
                self._turn_cur_y[t_idx] = -float(card_h) if idx_t == 0 else acc_y
                self._turn_disp_total[t_idx] = 0.0
                self._turn_disp_single[t_idx] = 0.0
                self._turn_hit_pulse[t_idx] = 1.0
                if idx_t == 0 and t_info["total"] > 0:
                    self._floating_delta_val = int(t_info["total"])
                    self._floating_delta_age = 0.0
                any_anim = True
            else:
                prev_t = prev_turns_data.get(t_idx)
                if prev_t and t_info["total"] > prev_t["total"]:
                    self._turn_hit_pulse[t_idx] = 1.0
                    if idx_t == 0:
                        self._floating_delta_val = int(t_info["total"] - prev_t["total"])
                        self._floating_delta_age = 0.0
                    any_anim = True
                if abs(self._turn_cur_y.get(t_idx, acc_y) - acc_y) > 0.5:
                    any_anim = True

            prev_sk_map = {sk: (d, h) for sk, d, h in (prev_turns_data.get(t_idx, {}).get("skills") or [])}
            n_sk = len(skills)
            row_w = n_sk * icon_sz + max(0, n_sk - 1) * icon_gap
            start_x = card_w - self.card_pad_x - row_w
            for idx_sk, (sk_name, sk_dmg, sk_hits) in enumerate(skills):
                skey = (t_idx, sk_name)
                tx = float(start_x + idx_sk * (icon_sz + icon_gap))
                self._icon_target_x[skey] = tx
                if skey not in self._icon_cur_x:
                    self._icon_cur_x[skey] = tx + self._sc(14, 8)
                    self._skill_disp_dmg[skey] = 0.0
                    self._skill_hit_pulse[skey] = 1.0
                    any_anim = True
                else:
                    old_d, old_h = prev_sk_map.get(sk_name, (0, 0))
                    if sk_dmg > old_d or sk_hits > old_h:
                        self._skill_hit_pulse[skey] = 1.0
                        any_anim = True
                    if abs(self._icon_cur_x[skey] - tx) > 0.5:
                        any_anim = True

            acc_y += card_h + self.card_gap

        # Limpa chaves fora dos 2 turnos visíveis
        vis_set = set(self._turn_order)
        for d_map in (self._turn_cur_y, self._turn_target_y, self._turn_disp_total, self._turn_disp_single, self._turn_hit_pulse, self._turn_blur_ttl):
            for k in list(d_map.keys()):
                if k not in vis_set:
                    d_map.pop(k, None)
        for d_map in (self._icon_cur_x, self._icon_target_x, self._skill_disp_dmg, self._skill_hit_pulse):
            for k in list(d_map.keys()):
                if k[0] not in vis_set:
                    d_map.pop(k, None)

        if self._turn_order:
            if self.layout_mode in ("split", "current_only"):
                h0 = self._turn_heights.get(self._turn_order[0], self._sc(76, 52))
                self.cur_height = max(self.top_y + self._sc(48, 34), min(int(math.ceil(self.top_y + h0 + self.shadow_pad * 2)), self.single_card_max_h))
                if self.layout_mode == "split" and len(self._turn_order) >= 2:
                    h1 = self._turn_heights.get(self._turn_order[1], self._sc(76, 52))
                    self.prev_cur_height = max(self.top_y + self._sc(48, 34), min(int(math.ceil(self.top_y + h1 + self.shadow_pad * 2)), self.single_card_max_h))
            else:
                content_h = int(math.ceil(self.top_y + acc_y + self.shadow_pad))
                self.cur_height = max(self.top_y + self._sc(48, 34), min(content_h, self.max_height))
        else:
            content_h = self.top_y + self._sc(52, 36) + self.shadow_pad
            self.cur_height = max(self.top_y + self._sc(48, 34), min(content_h, self.single_card_max_h if self.layout_mode in ("split", "current_only") else self.max_height))
        self._apply_geometry()
        self._apply_prev_geometry()
        self._sync_visibility()
        if any_anim and self.visible:
            self._schedule_anim()

    def _schedule_anim(self):
        if self._anim_after_id is None and self.visible:
            self._last_anim_ts = time.perf_counter()
            self._anim_after_id = self.window.after(MONO_ANIM_INTERVAL_MS, self._anim_step)

    def _step_animations_dt(self, dt: float):
        dt = max(0.004, min(0.05, float(dt)))
        pos_factor = 1.0 - pow(1e-7, dt)
        num_factor = 1.0 - pow(1e-8, dt)
        still_animating = False
        needs_recompose = False

        if self._floating_delta_age < self._floating_delta_dur:
            self._floating_delta_age += dt
            needs_recompose = True
            if self._floating_delta_age < self._floating_delta_dur:
                still_animating = True

        for t_idx in self._turn_order:
            target_y = self._turn_target_y.get(t_idx, 0.0)
            cur_y = self._turn_cur_y.get(t_idx, target_y)
            dy = target_y - cur_y
            if abs(dy) > 0.4:
                self._turn_cur_y[t_idx] = cur_y + dy * pos_factor
                still_animating = True
                needs_recompose = True
            elif cur_y != target_y:
                self._turn_cur_y[t_idx] = target_y
                needs_recompose = True

            t_info = self._turns_data[t_idx]
            target_t = t_info["total"]
            cur_t = self._turn_disp_total.get(t_idx, float(target_t))
            dt_val = target_t - cur_t
            if abs(dt_val) > max(1.0, abs(target_t) * 0.0015):
                self._turn_disp_total[t_idx] = cur_t + dt_val * num_factor
                still_animating = True
                needs_recompose = True
            elif cur_t != float(target_t):
                self._turn_disp_total[t_idx] = float(target_t)
                needs_recompose = True

            target_s = t_info["single_max"]
            cur_s = self._turn_disp_single.get(t_idx, float(target_s))
            ds_val = target_s - cur_s
            if abs(ds_val) > max(1.0, abs(target_s) * 0.0015):
                self._turn_disp_single[t_idx] = cur_s + ds_val * num_factor
                still_animating = True
                needs_recompose = True
            elif cur_s != float(target_s):
                self._turn_disp_single[t_idx] = float(target_s)
                needs_recompose = True

            for sk_name, sk_dmg, _sk_hits in t_info["skills"]:
                skey = (t_idx, sk_name)
                cur_sk = self._skill_disp_dmg.get(skey, float(sk_dmg))
                dsk = sk_dmg - cur_sk
                if abs(dsk) > max(1.0, abs(sk_dmg) * 0.002):
                    self._skill_disp_dmg[skey] = cur_sk + dsk * num_factor
                    still_animating = True
                    needs_recompose = True
                elif cur_sk != float(sk_dmg):
                    self._skill_disp_dmg[skey] = float(sk_dmg)
                    needs_recompose = True

        for t_idx in list(self._turn_hit_pulse.keys()):
            rem = self._turn_hit_pulse[t_idx] - (dt / 0.22)
            needs_recompose = True
            if rem > 0.004:
                self._turn_hit_pulse[t_idx] = rem
                still_animating = True
            else:
                self._turn_hit_pulse.pop(t_idx, None)

        for skey in list(self._skill_hit_pulse.keys()):
            rem = self._skill_hit_pulse[skey] - (dt / 0.25)
            needs_recompose = True
            if rem > 0.004:
                self._skill_hit_pulse[skey] = rem
                still_animating = True
            else:
                self._skill_hit_pulse.pop(skey, None)

        for t_idx in list(self._turn_blur_ttl.keys()):
            rem = self._turn_blur_ttl[t_idx] - dt
            if rem > 0:
                self._turn_blur_ttl[t_idx] = rem
                still_animating = True
            else:
                self._turn_blur_ttl.pop(t_idx, None)
                needs_recompose = True

        for key, tx in self._icon_target_x.items():
            cx = self._icon_cur_x.get(key)
            if cx is None:
                self._icon_cur_x[key] = tx
                needs_recompose = True
                continue
            dx = tx - cx
            if abs(dx) > 0.4:
                self._icon_cur_x[key] = cx + dx * pos_factor
                still_animating = True
                needs_recompose = True
            elif cx != tx:
                self._icon_cur_x[key] = tx
                needs_recompose = True

        return still_animating, needs_recompose

    def _anim_step(self):
        self._anim_after_id = None
        if not self.visible:
            return
        now = time.perf_counter()
        dt = now - self._last_anim_ts
        self._last_anim_ts = now
        still_animating, needs_recompose = self._step_animations_dt(dt)
        if needs_recompose:
            self._render()
            if self._prev_visible:
                self._render_prev()
        if still_animating:
            self._anim_after_id = self.window.after(MONO_ANIM_INTERVAL_MS, self._anim_step)

    def _get_turn_theme(self, turn_idx: int):
        idx = max(0, int(turn_idx) - 1) % len(TURN_THEMES)
        return TURN_THEMES[idx]

    def _get_turn_card_pil(self, width: int, height: int, turn_idx: int) -> Image.Image:
        key = (width, height, turn_idx, self.cards_scale)
        cached = self._card_bg_cache.get(key)
        if cached is not None:
            return cached

        accent, badge_fg = self._get_turn_theme(turn_idx)
        pad = self.shadow_pad
        fw, fh = width + pad * 2, height + pad * 2
        rad = self.card_radius

        out = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))

        shad = Image.new("RGBA", (fw, fh), (0, 0, 0, 0))
        ImageDraw.Draw(shad).rounded_rectangle(
            (pad, pad + self._sc(2, 1), pad + width - 1, pad + height + self._sc(1, 1)),
            radius=rad,
            fill=(0, 0, 0, 155),
        )
        shad = _fast_blur(shad, max(2.0, 3.8 * self.cards_scale))
        out = Image.alpha_composite(out, shad)

        s2w, s2h = width * 2, height * 2
        big_m = Image.new("L", (s2w, s2h), 0)
        ImageDraw.Draw(big_m).rounded_rectangle((0, 0, s2w - 1, s2h - 1), radius=rad * 2, fill=255)
        card_mask = big_m.resize((width, height), Image.Resampling.LANCZOS)

        body = Image.new("RGBA", (width, height), MONO_COLOR_CARD_BG)
        card_clipped = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        card_clipped.paste(body, (0, 0), mask=card_mask)

        strip_w = max(2, self._sc(3, 2))
        left_strip = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        ImageDraw.Draw(left_strip).rectangle((0, 0, strip_w - 1, height), fill=(*accent, 248))
        strip_clipped = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        strip_clipped.paste(left_strip, (0, 0), mask=card_mask)
        card_clipped = Image.alpha_composite(card_clipped, strip_clipped)

        denom = max(1, width - 1)
        border_px = []
        for x in range(width):
            t = min(1.0, (x / denom) * 2.2)
            col = _lerp_rgb(accent, MONO_COLOR_CARD_BORDER[:3], t)
            a = int(235 - t * 60)
            border_px.append((*col, a))
        border_img = _h_gradient_rgba(width, height, border_px)

        s2iw, s2ih = (width - 2) * 2, (height - 2) * 2
        big_in = Image.new("L", (s2iw, s2ih), 0)
        ImageDraw.Draw(big_in).rounded_rectangle((0, 0, s2iw - 1, s2ih - 1), radius=max(2, (rad - 1) * 2), fill=255)
        in_mask = big_in.resize((width - 2, height - 2), Image.Resampling.LANCZOS)
        ring = card_mask.copy()
        ring.paste(0, (1, 1), mask=in_mask)
        border_clipped = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        border_clipped.paste(border_img, (0, 0), mask=ring)
        card_clipped = Image.alpha_composite(card_clipped, border_clipped)

        out.alpha_composite(card_clipped, (pad, pad))

        bw = self._sc(18 if int(turn_idx) < 10 else 22, 14)
        bh = self._sc(13, 10)
        bx = pad + self._sc(7, 5)
        by = pad + self._sc(7, 5)
        badge_img = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
        ImageDraw.Draw(badge_img).rounded_rectangle(
            (0, 0, bw - 1, bh - 1), radius=self._sc(3, 2), fill=(*accent, 255)
        )
        b_font = _FontCache.get("ui_bold", self._sc(9, 7))
        ImageDraw.Draw(badge_img).text((bw // 2, bh // 2), f"T{turn_idx}", font=b_font, fill=(*badge_fg, 255), anchor="mm")
        out.alpha_composite(badge_img, (bx, by))

        if len(self._card_bg_cache) > 64:
            self._card_bg_cache.clear()
        self._card_bg_cache[key] = out
        return out

    def _draw_shadow_text(
        self,
        canvas_img: Image.Image,
        x: float,
        y: float,
        text: str,
        font,
        fill_rgb,
        anchor: str = "mm",
        blur_shadow: float = 0.8,
        shadow_alpha: int = 210,
        glow_mode: str = "",
        scale: float = 1.0,
    ):
        ix, iy = int(round(x)), int(round(y))
        eff_scale = self.cards_scale
        scaled_blur = round(blur_shadow * eff_scale, 1)
        key = (text, id(font), tuple(fill_rgb), scaled_blur, int(shadow_alpha), anchor, glow_mode, round(eff_scale, 3))
        cached = self._text_sprite_cache.get(key)
        if cached is not None:
            self._text_sprite_cache.move_to_end(key)
        else:
            tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4), (0, 0, 0, 0)))
            bb = tmp.textbbox((0, 0), text, font=font, anchor=anchor)
            glow_pad = max(5, int(round(7 * eff_scale))) if glow_mode == "icon_dmg" else 0
            pad = int(math.ceil(scaled_blur * 2.5)) + glow_pad + 3
            pw = max(4, (bb[2] - bb[0]) + pad * 2)
            ph = max(4, (bb[3] - bb[1]) + pad * 2)
            ox = pad - bb[0]
            oy = pad - bb[1]
            sprite = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))

            if glow_mode == "icon_dmg":
                ig = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
                ImageDraw.Draw(ig).text((ox, oy), text, font=font, fill=(246, 212, 118, 130), anchor=anchor)
                ig = _fast_blur(ig, max(1.0, 1.8 * eff_scale))
                sprite = Image.alpha_composite(sprite, ig)

            sh = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
            sh_dy = max(1, int(round(1.2 * eff_scale)))
            ImageDraw.Draw(sh).text((ox, oy + sh_dy), text, font=font, fill=(0, 0, 0, shadow_alpha), anchor=anchor)
            if scaled_blur >= 0.4:
                sh = _fast_blur(sh, scaled_blur)
            sprite = Image.alpha_composite(sprite, sh)
            ImageDraw.Draw(sprite).text((ox, oy), text, font=font, fill=(*fill_rgb, 255), anchor=anchor)
            cached = (sprite, ox, oy)
            self._text_sprite_cache[key] = cached
            if len(self._text_sprite_cache) > 384:
                self._text_sprite_cache.popitem(last=False)

        sprite, ox, oy = cached
        if abs(scale - 1.0) > 0.008:
            nw = max(4, int(round(sprite.width * scale)))
            nh = max(4, int(round(sprite.height * scale)))
            sprite = sprite.resize((nw, nh), Image.Resampling.BILINEAR)
            ox = int(round(ox * scale))
            oy = int(round(oy * scale))

        dx = ix - ox
        dy = iy - oy
        sx0 = max(0, -dx)
        sy0 = max(0, -dy)
        sx1 = min(sprite.width, canvas_img.width - dx)
        sy1 = min(sprite.height, canvas_img.height - dy)
        if sx1 > sx0 and sy1 > sy0:
            canvas_img.alpha_composite(
                sprite,
                dest=(max(0, dx), max(0, dy)),
                source=(sx0, sy0, sx1, sy1),
            )

    def _draw_floating_delta(self, canvas_img: Image.Image, x: float, y: float, delta_val: int, font, stroke_w: int, prog_f: float, scale: float):
        """Desenha +dano flutuante fora da caixa, acima do total do turno atual (1 sprite cacheado/hit)."""
        key = (int(delta_val), id(font), int(stroke_w), round(self.cards_scale, 3))
        cached = self._delta_sprite_cache.get(key)
        if cached is not None:
            self._delta_sprite_cache.move_to_end(key)
        else:
            txt = f"+{format_thousands_dot(delta_val)}"
            tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4), (0, 0, 0, 0)))
            bb = tmp.textbbox((0, 0), txt, font=font, anchor="rm", stroke_width=stroke_w)
            blur_r = round(1.0 * self.cards_scale, 1)
            pad = int(math.ceil(blur_r * 2.5)) + stroke_w + 4
            pw = max(4, (bb[2] - bb[0]) + pad * 2)
            ph = max(4, (bb[3] - bb[1]) + pad * 2)
            ox = pad - bb[0]
            oy = pad - bb[1]
            sp = Image.new("RGBA", (pw, ph), (0, 0, 0, 0))
            sh_off = max(1, self._sc(1, 1))
            ImageDraw.Draw(sp).text(
                (ox + sh_off, oy + sh_off), txt, font=font,
                fill=(4, 5, 8, 195), anchor="rm",
                stroke_width=stroke_w, stroke_fill=(4, 5, 8, 195) if stroke_w else None,
            )
            if blur_r > 0.2:
                sp = _fast_blur(sp, blur_r)
            ImageDraw.Draw(sp).text(
                (ox, oy), txt, font=font, fill=(255, 234, 158, 255), anchor="rm",
                stroke_width=stroke_w, stroke_fill=(4, 6, 10, 245) if stroke_w else None,
            )
            cached = (sp, ox, oy)
            self._delta_sprite_cache[key] = cached
            if len(self._delta_sprite_cache) > 32:
                self._delta_sprite_cache.popitem(last=False)

        sp_img, ox, oy = cached
        alpha_mul = max(0.05, min(1.0, 1.0 - (prog_f * 0.72)))
        if alpha_mul < 0.98:
            r, g, b, a = sp_img.split()
            a = a.point(lambda v, m=alpha_mul: int(v * m))
            sp_img = Image.merge("RGBA", (r, g, b, a))
        if abs(scale - 1.0) > 0.008:
            sc = max(0.65, min(1.35, float(scale)))
            nw = max(4, int(round(sp_img.width * sc)))
            nh = max(4, int(round(sp_img.height * sc)))
            sp_img = sp_img.resize((nw, nh), Image.Resampling.BILINEAR)
            ox = int(round(ox * sc))
            oy = int(round(oy * sc))
        dx0 = int(round(x)) - ox
        dy0 = int(round(y)) - oy
        sx0 = max(0, -dx0)
        sy0 = max(0, -dy0)
        sx1 = min(sp_img.width, canvas_img.width - dx0)
        sy1 = min(sp_img.height, canvas_img.height - dy0)
        if sx1 > sx0 and sy1 > sy0:
            canvas_img.alpha_composite(sp_img, dest=(max(0, dx0), max(0, dy0)), source=(sx0, sy0, sx1, sy1))

    def _draw_single_turn_card(
        self,
        cards_target: Image.Image,
        w: int,
        h: int,
        right_edge: int,
        t_idx: int,
        card_y: int,
        f_turn_dmg,
        f_turn_sub,
        f_icon_dmg,
        f_icon_hit,
    ):
        card_w = self._turn_widths.get(t_idx, self.card_min_w)
        card_h = self._turn_heights.get(t_idx, self._sc(76, 52))
        icon_sz = self._turn_icon_sizes.get(t_idx, self.icon_base_size)
        card_x = right_edge - card_w

        if card_y + card_h + self.shadow_pad <= 0 or card_y - self.shadow_pad >= h:
            return

        card_pil = self._get_turn_card_pil(card_w, card_h, t_idx)
        px_dst = card_x - self.shadow_pad
        py_dst = card_y - self.shadow_pad
        sx0 = max(0, -px_dst)
        sy0 = max(0, -py_dst)
        sx1 = min(card_pil.width, w - px_dst)
        sy1 = min(card_pil.height, h - py_dst)
        if sx1 > sx0 and sy1 > sy0:
            cards_target.alpha_composite(
                card_pil,
                dest=(max(0, px_dst), max(0, py_dst)),
                source=(sx0, sy0, sx1, sy1),
            )

        t_info = self._turns_data[t_idx]
        disp_turn_dmg = int(round(self._turn_disp_total.get(t_idx, t_info["total"])))
        disp_turn_single = int(round(self._turn_disp_single.get(t_idx, t_info["single_max"])))
        t_pulse = self._turn_hit_pulse.get(t_idx, 0.0)
        t_scale = 1.0 + (0.08 * math.sin(t_pulse * math.pi)) if t_pulse > 0.004 else 1.0
        t_col = _lerp_rgb(MONO_COLOR_TEXT_MAIN, (255, 232, 154), t_pulse * 0.55) if t_pulse > 0.004 else MONO_COLOR_TEXT_MAIN
        self._draw_shadow_text(
            cards_target, card_x + card_w - self._sc(8, 5), card_y + self._sc(11, 7),
            f"{format_thousands_dot(disp_turn_dmg)} dano",
            f_turn_dmg, t_col, anchor="rm", blur_shadow=0.45, shadow_alpha=225, scale=t_scale,
        )
        self._draw_shadow_text(
            cards_target, card_x + card_w - self._sc(8, 5), card_y + self._sc(22, 15),
            f"1 alvo : {format_thousands_dot(disp_turn_single)}",
            f_turn_sub, MONO_COLOR_TEXT_MUTED, anchor="rm", blur_shadow=0.35, shadow_alpha=215,
        )

        iy = card_y + self.card_header_h
        ic_pad = self.icon_manager.ICON_PAD
        is_blurring = (self._turn_blur_ttl.get(t_idx, 0.0) > 0.0)

        for sk_name, sk_dmg, sk_hits in t_info["skills"]:
            skey = (t_idx, sk_name)
            rel_x = self._icon_cur_x.get(skey)
            if rel_x is None:
                continue
            ix = int(round(card_x + rel_x))
            sk_pulse = self._skill_hit_pulse.get(skey, 0.0)
            sk_ease = math.sin(sk_pulse * math.pi) if sk_pulse > 0.004 else 0.0
            ic_pil = self.icon_manager.get_icon_pil(
                sk_name, size=icon_sz, blurred=is_blurring, breed_id=self.active_breed_id
            )
            if sk_ease > 0.01 and not is_blurring:
                ic_sc = 1.0 + (0.12 * sk_ease)
                nw = max(4, int(round(ic_pil.width * ic_sc)))
                nh = max(4, int(round(ic_pil.height * ic_sc)))
                ic_draw = ic_pil.resize((nw, nh), Image.Resampling.BILINEAR)
                dx0 = ix - ic_pad - ((nw - ic_pil.width) // 2)
                dy0 = iy - ic_pad - ((nh - ic_pil.height) // 2)
            else:
                ic_draw = ic_pil
                dx0 = ix - ic_pad
                dy0 = iy - ic_pad
            isx0 = max(0, -dx0)
            isy0 = max(0, -dy0)
            isx1 = min(ic_draw.width, w - dx0)
            isy1 = min(ic_draw.height, h - dy0)
            if isx1 > isx0 and isy1 > isy0:
                cards_target.alpha_composite(
                    ic_draw,
                    dest=(max(0, dx0), max(0, dy0)),
                    source=(isx0, isy0, isx1, isy1),
                )

            if sk_hits >= 2 and not is_blurring:
                hkey = ("_hit_badge_", sk_hits, self.cards_scale)
                hb_img = self._text_sprite_cache.get(hkey)
                if hb_img is not None:
                    self._text_sprite_cache.move_to_end(hkey)
                else:
                    bw = self._sc(14 if sk_hits < 10 else 17, 10)
                    bh = self._sc(10, 7)
                    hb_img = Image.new("RGBA", (bw, bh), (0, 0, 0, 0))
                    hbd = ImageDraw.Draw(hb_img)
                    hbd.rounded_rectangle(
                        (0, 0, bw - 1, bh - 1), radius=2,
                        fill=(10, 12, 17, 235), outline=(146, 130, 84, 195), width=1,
                    )
                    hbd.text((bw // 2, bh // 2), f"x{sk_hits}", font=f_icon_hit, fill=(255, 252, 240, 255), anchor="mm")
                    self._text_sprite_cache[hkey] = hb_img
                    if len(self._text_sprite_cache) > 384:
                        self._text_sprite_cache.popitem(last=False)
                bx1 = ix + icon_sz - hb_img.width - 1
                by1 = iy + icon_sz - hb_img.height - 1
                if 0 <= bx1 and 0 <= by1 and bx1 + hb_img.width <= w and by1 + hb_img.height <= h:
                    cards_target.alpha_composite(hb_img, (bx1, by1))

            disp_sk_dmg = int(round(self._skill_disp_dmg.get(skey, sk_dmg)))
            lbl_col = (140, 146, 158) if is_blurring else MONO_COLOR_TEXT_WHITE
            lbl_sc = 1.0 + (0.15 * sk_ease) if sk_ease > 0.01 else 1.0
            lbl_lift = int(round(sk_ease * self._sc(1.5, 1))) if sk_ease > 0.01 else 0
            self._draw_shadow_text(
                cards_target, ix + icon_sz // 2, iy + icon_sz + self._sc(7, 5) - lbl_lift,
                format_compact_damage(disp_sk_dmg),
                f_icon_dmg, lbl_col, anchor="mm", blur_shadow=0.45,
                glow_mode="" if is_blurring else "icon_dmg", scale=lbl_sc,
            )

    def compose_frame(self) -> Image.Image:
        w = self.win_width
        is_single_win = self.layout_mode in ("split", "current_only")
        max_h = self.single_card_max_h if is_single_win else self.max_height
        h = max(self.top_y + self._sc(48, 34), min(int(self.cur_height), max_h))
        frame = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        right_edge = w - self.right_pad
        origin_y = self.top_y

        f_turn_dmg = _FontCache.get("ui_black", self._sc(11, 8))
        f_turn_sub = _FontCache.get("ui_semi", self._sc(8, 6))
        f_icon_dmg = _FontCache.get("ui_bold", self._sc(8, 6))
        f_icon_hit = _FontCache.get("ui_bold", self._sc(7, 6))
        f_delta = _FontCache.get("ui_bold", self._sc(11, 8))
        float_stroke = max(1, self._sc(1, 1))

        # Faixa superior (fora da caixa): 100% limpa — apenas o +dano flutuante ao usar skill
        if self._floating_delta_val > 0 and self._floating_delta_age < self._floating_delta_dur:
            prog_f = self._floating_delta_age / self._floating_delta_dur
            delta_y = origin_y - self._sc(6, 4) - (prog_f * self._sc(11, 7))
            delta_sc = (0.86 + (prog_f / 0.18) * 0.24) if prog_f < 0.18 else (1.10 - ((prog_f - 0.18) / 0.82) * 0.14)
            self._draw_floating_delta(
                frame, right_edge - self._sc(8, 5), delta_y,
                self._floating_delta_val, f_delta, float_stroke, prog_f, delta_sc,
            )

        turns_to_draw = self._turn_order[:1] if is_single_win else self._turn_order
        clip_top = max(0, origin_y - self._sc(5, 3))
        needs_card_clip = (not is_single_win) and any(
            int(round(origin_y + self._turn_cur_y.get(t_idx, 0.0))) - self.shadow_pad < clip_top
            for t_idx in turns_to_draw
        )
        cards_target = Image.new("RGBA", (w, h), (0, 0, 0, 0)) if needs_card_clip else frame

        if not turns_to_draw:
            card_w = self._sc(230, 156)
            card_h = self._sc(40, 28)
            card_x = right_edge - card_w
            card_y = origin_y + 2
            card_pil = self._get_turn_card_pil(card_w, card_h, 1)
            cards_target.alpha_composite(card_pil, (card_x - self.shadow_pad, card_y - self.shadow_pad))
            prompt_txt = f"Aguardando golpes · {self.active_char[:14]}" if self.active_char else "Aguardando golpes..."
            f_prompt = _FontCache.get("ui_semi", self._sc(9, 7))
            self._draw_shadow_text(
                cards_target, card_x + card_w // 2 + self._sc(10, 6), card_y + card_h // 2 + 1,
                prompt_txt, f_prompt, MONO_COLOR_TEXT_GOLD, anchor="mm", blur_shadow=0.8,
            )
        else:
            for t_idx in turns_to_draw:
                cy = origin_y if is_single_win else int(round(origin_y + self._turn_cur_y.get(t_idx, 0.0)))
                self._draw_single_turn_card(
                    cards_target, w, h, right_edge, t_idx, cy,
                    f_turn_dmg, f_turn_sub, f_icon_dmg, f_icon_hit,
                )

        if needs_card_clip and clip_top < h:
            frame.alpha_composite(cards_target, dest=(0, clip_top), source=(0, clip_top, w, h))

        return frame

    def compose_prev_frame(self) -> Image.Image:
        """Compõe o frame da 2ª janela independente (Turno Anterior) quando layout_mode == 'split'."""
        w = self.win_width
        h = max(self.top_y + self._sc(48, 34), min(int(self.prev_cur_height), self.single_card_max_h))
        frame = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        if len(self._turn_order) < 2:
            return frame

        right_edge = w - self.right_pad
        origin_y = self.shadow_pad

        f_turn_dmg = _FontCache.get("ui_black", self._sc(11, 8))
        f_turn_sub = _FontCache.get("ui_semi", self._sc(8, 6))
        f_icon_dmg = _FontCache.get("ui_bold", self._sc(8, 6))
        f_icon_hit = _FontCache.get("ui_bold", self._sc(7, 6))

        t_prev = self._turn_order[1]
        self._draw_single_turn_card(
            frame, w, h, right_edge, t_prev, origin_y,
            f_turn_dmg, f_turn_sub, f_icon_dmg, f_icon_hit,
        )
        return frame

    def _render(self):
        if not self.visible:
            return
        frame_rgba = self.compose_frame()
        if self._use_layered and self._get_top_hwnd:
            hwnd = self._get_top_hwnd(self.window)
            if hwnd and self._presenter.present(hwnd, frame_rgba, self.pos_x, self.pos_y, self._cur_alpha):
                return
            self._use_layered = False
            self._presenter.cleanup()
            try:
                self.window.attributes("-transparentcolor", MONO_CHROMA_KEY)
                self.window.attributes("-alpha", max(0.20, min(1.0, self._cur_alpha)))
            except Exception:
                pass
        bg_chroma = Image.new("RGBA", frame_rgba.size, (0, 0, 1, 255))
        flat = Image.alpha_composite(bg_chroma, frame_rgba).convert("RGB")
        self._fallback_tk_img = ImageTk.PhotoImage(flat)
        self.canvas.delete("classic_turns_dyn")
        self.canvas.create_image(0, 0, image=self._fallback_tk_img, anchor="nw", tags="classic_turns_dyn")

    def _render_prev(self):
        if not self._prev_visible:
            return
        frame_rgba = self.compose_prev_frame()
        if self._prev_use_layered and self._get_top_hwnd:
            hwnd = self._get_top_hwnd(self.prev_window)
            if hwnd and self._prev_presenter.present(hwnd, frame_rgba, self.prev_pos_x, self.prev_pos_y, self._cur_alpha):
                return
            self._prev_use_layered = False
            self._prev_presenter.cleanup()
            try:
                self.prev_window.attributes("-transparentcolor", MONO_CHROMA_KEY)
                self.prev_window.attributes("-alpha", max(0.20, min(1.0, self._cur_alpha)))
            except Exception:
                pass
        bg_chroma = Image.new("RGBA", frame_rgba.size, (0, 0, 1, 255))
        flat = Image.alpha_composite(bg_chroma, frame_rgba).convert("RGB")
        self._prev_fallback_tk_img = ImageTk.PhotoImage(flat)
        self.prev_canvas.delete("classic_turns_prev_dyn")
        self.prev_canvas.create_image(0, 0, image=self._prev_fallback_tk_img, anchor="nw", tags="classic_turns_prev_dyn")
