"""
Wakfu Damage Meter - Class Recognition Engine (v1.7.0.0)
========================================================
- GARANTIA DE SEGURANÇA: Leitura 100% passiva de arquivos de texto (.log). Zero injeção de memória.
- Correções da v1.6.0.40:
  1. Restauração do breed 19 para Huppermago e breed 18 para Eliotrope (confirmado via logs/prints reais em jogo).
  2. Proibição de cache em avatares fallback (letra inicial): garante que o quadrado colorido nunca trave o carregamento do retrato real da classe.
  3. Reconhecimento suplementar de classe por feitiços característicos (caso o medidor seja aberto com a luta já em andamento).
  4. Proteção total do Zobal e seus clones mantida da v1.6.0.38/39.
"""

import base64
import ctypes
import glob
import json
import os
import re
import sys
import threading
import time
import tkinter as tk
import unicodedata
from collections import defaultdict, deque
from tkinter import filedialog, messagebox
import urllib.request
import zipfile
import shutil
import subprocess

import keyboard
from PIL import Image, ImageDraw, ImageTk, ImageOps

try:
    from modo_monoconta import MonoAccountOverlay, ClassicTurnCardsOverlay
    HAS_MONOCONTA = True
except Exception:
    MonoAccountOverlay = None
    ClassicTurnCardsOverlay = None
    HAS_MONOCONTA = False

from janela_configuracoes import open_settings_window
from janela_atualizacao import UpdateWindow
from historico_combates import (
    CombatHistoryStore,
    HISTORY_DB_FILENAME,
    build_combat_record_from_snapshot,
    classify_boss_kind,
    load_dashboard_prefs,
    should_ignore_record,
)
try:
    from dashboard_combates import launch_dashboard_subprocess, focus_existing_dashboard_window
except Exception:
    launch_dashboard_subprocess = None
    focus_existing_dashboard_window = None

# ============================== CONFIG E CORES ==============================

APP_VERSION = "2.0.8.2"
CONFIG_SCHEMA_VERSION = 4
UPDATE_API_URL = "https://api.github.com/repos/nemesis356/wakfu-overlay-updater/contents/versao.txt"
UPDATE_JSON_URL = "https://raw.githubusercontent.com/nemesis356/wakfu-overlay-updater/refs/heads/main/versao.txt"

def _get_steam_library_roots():
    roots = []
    seen = set()

    def _add_root(p):
        if not p:
            return
        norm = os.path.normpath(os.path.expandvars(p))
        key = norm.lower()
        if key not in seen and os.path.isdir(norm):
            seen.add(key)
            roots.append(norm)

    try:
        import winreg
        for hive, subkey, val_name in (
            (winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam", "SteamPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\Valve\Steam", "InstallPath"),
            (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Valve\Steam", "InstallPath"),
        ):
            try:
                with winreg.OpenKey(hive, subkey) as k:
                    val, _ = winreg.QueryValueEx(k, val_name)
                    _add_root(str(val))
            except OSError:
                pass
    except Exception:
        pass

    for fallback in (r"C:\Program Files (x86)\Steam", r"C:\Program Files\Steam"):
        _add_root(fallback)

    # Descobre bibliotecas extras em libraryfolders.vdf (ex.: D:\SteamLibrary)
    extra_libs = []
    for root in list(roots):
        vdf_path = os.path.join(root, "steamapps", "libraryfolders.vdf")
        if os.path.isfile(vdf_path):
            try:
                with open(vdf_path, "r", encoding="utf-8", errors="ignore") as vf:
                    content = vf.read()
                for m in re.finditer(r'"path"\s+"([^"]+)"', content):
                    lib_path = m.group(1).replace("\\\\", "\\")
                    extra_libs.append(lib_path)
            except OSError:
                pass
    for lib in extra_libs:
        _add_root(lib)

    return roots


def _clean_user_path(path: str) -> str:
    cleaned = str(path or "").strip().strip('"').strip("'").strip()
    if not cleaned:
        return ""
    return os.path.normpath(os.path.expandvars(cleaned))


def resolve_wakfu_log_file(path: str):
    """Resolve um caminho (pasta ou arquivo) para o wakfu.log principal (suporta subpasta logs/ e aspas)."""
    cleaned = _clean_user_path(path)
    if not cleaned:
        return None
    if os.path.isfile(cleaned):
        if os.path.basename(cleaned).lower().startswith(("wakfu_chat", "wakfu_animation")):
            sibling_main = os.path.join(os.path.dirname(cleaned), "wakfu.log")
            if os.path.isfile(sibling_main):
                return sibling_main
        return cleaned
    if os.path.isdir(cleaned):
        search_dirs = [cleaned]
        nested_logs = os.path.join(cleaned, "logs")
        if os.path.isdir(nested_logs):
            search_dirs.append(nested_logs)
        for sdir in search_dirs:
            main_log = os.path.join(sdir, "wakfu.log")
            if os.path.isfile(main_log):
                return main_log
        for sdir in search_dirs:
            candidates = [
                f for f in glob.glob(os.path.join(sdir, "*.log"))
                if not os.path.basename(f).lower().startswith(("wakfu_chat", "wakfu_animation"))
            ]
            if candidates:
                return max(candidates, key=os.path.getmtime)
    return None


def _get_zaap2_log_candidates():
    """Retorna pastas candidatas de logs do novo Ankama Launcher (zaap2)."""
    cands = [
        r"%APPDATA%\zaap2\repositories\production\wakfu\main\windows\logs\logs",
        r"%APPDATA%\zaap2\repositories\production\wakfu\main\windows\logs",
        r"%APPDATA%\zaap2\gamesLogs\wakfu\logs",
    ]
    zaap2_repos = os.path.expandvars(r"%APPDATA%\zaap2\repositories")
    if os.path.isdir(zaap2_repos):
        for pat in (
            os.path.join(zaap2_repos, "*", "wakfu", "*", "*", "logs", "logs"),
            os.path.join(zaap2_repos, "*", "wakfu", "*", "*", "logs"),
        ):
            for match in glob.glob(pat):
                if os.path.isdir(match):
                    cands.append(match)
    return cands


def detect_default_log_path(extra_candidates=None):
    """Detecta automaticamente a pasta de logs do Wakfu (Ankama Launcher zaap/zaap2 ou Steam)."""
    zaap_default = os.path.expandvars(r"%APPDATA%\zaap\gamesLogs\wakfu\logs")
    candidates = []
    seen = set()

    def _add_cand(p):
        if not p:
            return
        norm = _clean_user_path(p)
        if not norm:
            return
        key = norm.lower()
        if key not in seen:
            seen.add(key)
            candidates.append(norm)

    if extra_candidates is not None:
        for p in extra_candidates:
            _add_cand(p)
    else:
        _add_cand(zaap_default)
        for z2 in _get_zaap2_log_candidates():
            _add_cand(z2)
        _add_cand(r"%LOCALAPPDATA%\Ankama\Wakfu\game\logs")
        for steam_root in _get_steam_library_roots():
            _add_cand(os.path.join(steam_root, "steamapps", "common", "Wakfu", "game", "logs"))
            _add_cand(os.path.join(steam_root, "steamapps", "common", "Wakfu", "logs"))

    best_dir = None
    best_mtime = -1.0
    first_existing_dir = None
    for cand in candidates:
        if not os.path.isdir(cand):
            continue
        if first_existing_dir is None:
            first_existing_dir = cand
        resolved_log = resolve_wakfu_log_file(cand)
        if resolved_log and os.path.isfile(resolved_log):
            try:
                mt = os.path.getmtime(resolved_log)
            except OSError:
                mt = 0.0
            if mt > best_mtime:
                best_mtime = mt
                best_dir = os.path.dirname(resolved_log)

    if best_dir:
        return best_dir
    if first_existing_dir:
        return first_existing_dir
    return zaap_default


DEFAULT_LOG_PATH = detect_default_log_path()
POLL_INTERVAL_SECONDS = 0.25
CONFIG_FILENAME = "wakfu_damage_meter_config.json"

MAX_ENDED_FIGHT_IDS = 500

BASE_DIR = os.path.dirname(os.path.abspath(sys.argv[0]))
AVATAR_DIR = os.path.join(BASE_DIR, "avatares")
os.makedirs(AVATAR_DIR, exist_ok=True)

APP_WIDTH = 475
APP_HEIGHT = 125
DETAILS_HEIGHT = 210
DETAILS_ROW_HEIGHT = 28
DETAILS_VISIBLE_ROWS = 5

CHROMA_KEY = "#000001"
COLOR_HEADER = "#151515"
COLOR_BODY = "#1c1c1c"
CARD_NORMAL_BG = "#262626"
CARD_NORMAL_OUTLINE = "#1a1a1a"
CARD_MVP_OUTLINE = "#e8c95a"

TAB_ACTIVE_BG = "#2d2d2d"
TAB_ACTIVE_OUTLINE = "#e8c95a"

TEXT_YELLOW = "#e8c95a"
TEXT_GRAY = "#a0a0a0"

# Tabela Oficial de IDs de Raça (AvatarBreed) do motor do Wakfu:
# 15 = Kilorf (Ouginak) | 16 = Steamer | 18 = Eliotrope | 19 = Huppermago | 20 = Beléfone
CLASS_MAP = {
    "1": ["Feca", "Féca"],
    "2": ["Osamodas", "Osa"],
    "3": ["Enutrof", "Enu"],
    "4": ["Sram"],
    "5": ["Xelor", "Xélor"],
    "6": ["Ecaflip", "Eca"],
    "7": ["Eniripsa", "Eniripsia", "Eni"],
    "8": ["Iop"],
    "9": ["Cra", "Crâ"],
    "10": ["Sadida", "Sadi"],
    "11": ["Sacrier", "Sacrieur", "Sacri"],
    "12": ["Pandawa", "Panda"],
    "13": ["Ladino", "Roublard", "Rogue"],
    "14": ["Zobal", "Masqueraider", "Zob"],
    "15": ["Kilorf", "Ouginak"],
    "16": ["Steamer", "Foggernaut"],
    "17": ["Eliotrope", "Elio"],
    "18": ["Eliotrope", "Elio"],
    "19": ["Huppermago", "Huppermage", "Hupper", "Hupermago", "Hupermage", "Huper"],
    "20": ["Belefone", "Beléfone", "Bellaphone", "Béllephone"]
}

ROUBLARD_BOMBS = frozenset({
    "Bomba de Fogo", "Bomba de Água", "Bomba de Agua",
    "Bomba Imolante", "Bomba Ofuscante", "Bomba Asfixiante",
    "Bomba Paralisante", "Bomba Cegante", "Bomba Pegajosa",
    "Explobomba", "Megabomba",
})

STEAMER_TOWERS = frozenset({
    "Torre", "Torre Steamer", "Torreta", "Torrella", "Torre de Stasis",
})

STEAMER_TOWER_SPELLS = frozenset({
    "Tiro de Alinhamento", "Tiro de Destruição",
})

XELOR_MECHANISMS = frozenset({
    "Engrenagem", "Roda Dentada", "Sinistro", "Mostrador",
})

# Mecanismos sem turno próprio cujo dano no Wakfu é oficialmente Indireto (Guia 1.93)
INDIRECT_MECHANISM_NAMES = ROUBLARD_BOMBS | STEAMER_TOWERS | XELOR_MECHANISMS

# Exceções explicitamente DIRETAS no Wakfu (Guia 1.93: Balizas Cra p.66, Distorção Xelor p.6, Cataclismo Elio p.6, Cinetose Sacrier p.7)
EXPLICIT_DIRECT_TAGS = frozenset({
    "Baliza de Destruição", "Baliza de Contato", "Baliza de Alinhamento",
    "Distorção", "Cataclismo", "Cinetose",
})

# Efeitos, estados, glifos, armadilhas, colisões e sublimações sempre INDIRETOS (Guia 1.93)
ALWAYS_INDIRECT_TAGS = frozenset({
    "Flamejante",
    "Felintuição", "Glifo Felintuição",
    "Rastro de Wakfu",
    "Propagador", "Propagador Postergado", "Marca Dessade", "Marca Eting",
    "Colisões Dolorosas", "Gangrena",
    "Glifo", "Glifo Flamejante", "Glifo Fluvial", "Glifo Terrestre", "Escudo Magma",
    "Fratura", "Canino", "Glifo Canino", "Faro", "Força Sábia",
    "Retorno da Adaga", "Pérfida Lâmina", "Tiro Surpresa", "Tétano",
    "Muro de Pólvora", "Glifo Muro de Pólvora",
    "Aura Lunar", "Influência Lunar", "Veneno PA", "Veneno PM", "Sangramento",
    "Cianose",
    "Toxinas", "Amaldiçoado", "Intoxicado",
    "Hemofilia", "Hemorragia", "Marca Letal",
    "Armadilha de Silêncio", "Armadilha de Laceração", "Armadilha de Névoa",
    "Armadilha de Repulsão", "Armadilha de Atração", "Armadilha de Teletransporte",
    "Armadilha de Emboscada", "Armadilha de Repulsão II", "Armadilha de Atração II",
    "Armadilha de Teletransporte II", "Armadilha surpresa!", "Armadição",
    "Glifo Flambado", "Rodas Quentes",
    "Danos de colisão", "Danos de Colisão", "Colisão", "Colisão!", "Empurrões Violentos",
    "Presságios Violentos", "Hora Atual", "Murchidão",
    "Perdido",
    # Beléfone (Guia 1.94 / 1.94.1: apenas Hidrólise [glifo], Lúmen e Gãodra causam dano indireto)
    "Gãodra", "Gaodra", "Lúmen", "Lumen",
    "Glifo Hidrólise", "Glifo de Hidrólise", "Glifo Nogdra",
    "Contra-Ataque", "Contra-ataque", "Propagação", "Ruptura Violenta",
    "Arma de Luz", "Casco", "Represália", "Espinhos", "Postura de Contra-ataque",
})
INDIRECT_TAG_PATTERNS_RE = re.compile(r"^(?:Terremoto\s+n[íi]vel\s+.+|Glifo\s+.+)$", re.IGNORECASE)

SRAM_DOUBLES = frozenset({
    "Dublê", "Dublê Sram", "Duble", "Duble Sram", "Double", "Double Sram"
})

ZOBAL_CLONES = frozenset({
    "Duplo", "Duplo Zobal", "Clone", "Clone Zobal",
    "Espírito Mascarado", "Espirito Mascarado", "Double Zobal"
})

SPECIAL_SUMMON_NAMES = ROUBLARD_BOMBS | SRAM_DOUBLES | ZOBAL_CLONES
SUMMON_OR_CLONE_TAGS = SRAM_DOUBLES | ZOBAL_CLONES | frozenset({
    "Awaw", "Ladinobot", "Miaw", "Miaw Negro",
    "Boneca", "Boneca Bloqueadora", "Boneca Inflável", "Boneca Sacrificial",
    "Boneca Louca", "Boneca Gulosa", "A Louca", "A Bloqueadora", "A Inflável",
    "A Sacrificial", "A Gulosa", "Coelho", "Papatudo",
})
DAMAGE_ELEMENT_MAP = {
    "fogo": "Fogo",
    "água": "Água",
    "agua": "Água",
    "terra": "Terra",
    "ar": "Ar",
    "stasis": "Stasis",
    "luz": "Luz",
    "cromático": "Luz",
    "cromatico": "Luz",
    "neutro": "Neutro",
    "neutro - roubo de vida": "Neutro",
}
PRIMARY_ELEMENTS = frozenset({"Fogo", "Água", "Terra", "Ar", "Stasis"})
LIGHT_ELEMENT_SKILLS = frozenset({"Lúmen", "Lumen"})


def _extract_damage_element(tag_list, skill_name: str = None) -> str:
    """Extrai o elemento principal de dano de uma linha -PV (garante 1 elemento por golpe)."""
    if not tag_list:
        return "Neutro"
    found = []
    for raw_t in tag_list:
        norm = DAMAGE_ELEMENT_MAP.get(str(raw_t).strip().lower())
        if norm:
            found.append(norm)
    if not found:
        return "Neutro"
    # No Wakfu, todo dano de Luz/Cromático (feitiços de Luz, passivos e sublimações como
    # Lúmen, Drosera, Canino, Força Sábia, Contra-Ataque, Flamejante, Propagação,
    # Hemofilia e Distorção) é logado como (Luz) (<elemento da maior maestria>).
    # Prioriza "Luz" para refletir o elemento real sem contabilizar Terra/Fogo inexistentes.
    if "Luz" in found:
        return "Luz"
    for elem in found:
        if elem in PRIMARY_ELEMENTS:
            return elem
    return found[0]


TRAINING_DUMMY_NAMES = frozenset({"Rolha de Poço"})
MULTI_CLIENT_DEDUP_WINDOW_MS = 600
MULTI_CLIENT_CREATION_WINDOW_MS = 2000
TAB_COORDS = {"Dano": ("", 39), "Cura": ("", 102), "Armadura": ("", 170)}
VALID_AVATAR_EXTS = (".png", ".jpg", ".jpeg", ".webp")

# ============================== REGEX ================================

LOG_TS_RE = re.compile(r"\b(\d{2}):(\d{2}):(\d{2}),(\d{3})\b")
FL_BREED_RE = re.compile(
    r"\[_FL_\] fightId=(?P<fight_id>\d+) (?P<name>.+?) breed : (?P<breed>\d+)(?:\s*\[(?P<fighter_id>[^\]]+)\]\s*isControlledByAI=(?P<ai>true|false))?"
)
FL_BYTES_RE = re.compile(rb"[^\r\n]*\[_FL_\] fightId=\d+[^\r\n]*")
PLAYER_LEVEL_RE = re.compile(r"\[Registro de Jogo\]\s*(?P<name>.+?) agora está (?:em seu nível real|no nível ajustado) \d+")
EXP_GAIN_RE = re.compile(r"^(?P<name>.+?):\s*\+[\d.]+\s*pontos de EXP\.")

COMBAT_LINE_RE = re.compile(r"\[Registro de Lutas\]\s*(.*)$")
CAST_RE = re.compile(r"^(?P<caster>.+?) lança (?P<spell>.+?)\.(?P<crit> \(Crítico\))?\s*$")
WEAPON_ATTACK_RE = re.compile(r"^(?P<caster>.+?)\s+ataca com sua arma\.(?P<crit> \(Crítico\))?\s*$")
SUMMON_RE = re.compile(r"^(?P<caster>.+?):\s*Invoca (?:um |uma |o |a )?(?P<summon>.+?)\.?\s*$")
PV_RE = re.compile(r"^(?P<target>.+?):\s*(?P<sign>[+-])(?P<amount>\d[\d.]*)\s*PV\b(?P<tags>.*)$")
ARMOR_RE = re.compile(r"^(?P<target>.+?):\s*(?P<amount>\d[\d.]*)\s*Armadura\b")
FIGHT_END_RE = re.compile(r"(?:O combate terminou|\[FIGHT\] End fight(?:\s+with id\s+(?P<fight_id>\d+))?)")

IGNORED_TAGS = frozenset({
    # Elementos, mitigação e tags genéricas do motor
    "Água", "Agua", "Ar", "Terra", "Fogo", "Luz", "Trevas", "Sombras", "Neutro", "Stasis",
    "Neutro - Roubo de Vida", "Parada!", "Perdido", "crítico", "não crítico", "permanente",
    # Linhas extras de dano de feitiços (armadura, colisão, ricochete, combo, bônus condicional)
    "Armadura", "Danos aumentados", "danos adicionais", "Danos armazenados",
    "Danos Aumentados & Murro Concentrado", "Murro Concentrado",
    "Danos de colisão", "Danos de Colisão", "Colisão", "Colisão!", "Colisões Dolorosas",
    "Primeiro Ricochete", "Primeiro ricochete", "Segundo Ricochete", "Segundo ricochete",
    "Terceiro ricochete", "Ricochete", "Ricochete 1", "Ricochete 2", "Ricochete preciso",
    "Combo de danos extras", "Combo de roubo de vida", "Combo de empurrão", "Combo de Empurrão",
    "Combo de Afluxo", "Combo de Fluxo", "Combo de Fluxus", "Combo de Jabs",
    "Combo de Pancadas", "Combo de Refluxo", "Combo de Ventania", "Combo PA",
    # Sub-efeitos / recursos consumidos de classes (NÃO são feitiços separados)
    "Ponto Fraco", "Ponto Fraco Reforçado", "Retorno da Adaga", "Bomba Colocada",
    "Runa Consumida", "Runas Consumidas", "Runa Gerada", "Runa Fogo Consumida", "Runa Ar",
    "Alteração do Claro-Escuro", "Coração de Luz ativo", "Transcendência Elementar",
    "Crivado", "Superaquecimento", "Ventura", "Ah, Ventura!!!", "Costa Ilusória",
    "Hemorragia Consumida", "Raiva Consumida", "Classocarga Consumida",
    "Covardocarga Consumida", "Psicocarga Consumida", "Ferimento Profundo",
    "Em carne viva", "Pérfida Lâmina", "Estripar", "Alvo de Costas",
    "Potência Total", "Irritação", "Dádiva Celeste", "Mestre Feca",
    "Telefrag Par", "Telefrag Ímpar", "Resíduo Temporal", "Pacto Horário",
    "Sacrifício Final", "Flagelo Magmático", "Abrasamento", "Incineração",
    "Artilharia Pesada", "Artilharia Perfuradora", "Carga Dragontina", "Zona de Irradiação",
    "Fúria Sanguinária", "Punição", "Castigo", "Estilhaçador", "Estilhaçar!",
    "Fúria", "Entalhe", "Retorno das Chamas",
    # Condições posicionais, de turno ou de PW
    "0 PW", "10 PW", "Isolado", "Personagem isolado", "Chefe isolado",
    "Carrega um Inimigo", "Presa em contato", "Contato", "corpo a corpo",
    "Ativação a curta distância", "Ativação a distância", "Ativação de costas",
    "Se o alvo estiver de frente para você", "Turno par", "Turno ímpar",
    "Réplica", "Simples", "Dobro", "Dobrado", "Triplicado"
})

IGNORED_TAG_PATTERNS_RE = re.compile(
    r"^(?:"
    r"\d+\s+inimigos?\s+atingidos?|"
    r"Terremoto\s+n[íi]vel\s+.+|"
    r"Germinado\s+n[íi]vel\s+.+|"
    r"N[íi]vel\s+\d+|"
    r"Combo\s+de\s+.+|"
    r"Runa\s+.+\s+Consumida|"
    r"Belaura\s+.+|"
    r"Pulsar\s+I+|"
    r"\d+\s+turnos?|"
    r"o\s+bônus\s+dura\s+\d+\s+turnos?"
    r")$",
    re.IGNORECASE
)

def _is_ignored_tag(tag: str) -> bool:
    if not tag:
        return True
    if tag in IGNORED_TAGS:
        return True
    return bool(IGNORED_TAG_PATTERNS_RE.match(tag))

# Fontes de dano genuinamente independentes (Sublimações de dano ativo, DoTs/Venenos,
# Armadilhas, Bombas, Glifos, Marcas, Invocações, Torres, Balizas e Portais) que
# podem disparar durante o lançamento de um feitiço e DEVEM aparecer com ícone próprio.
INDEPENDENT_TRIGGER_TAGS = frozenset({
    # Sublimações de dano ativo / reflexo / estado ofensivo
    "Ruptura Violenta", "Contra-Ataque", "Contra-ataque", "Propagação",
    "Arma de Luz", "Represália", "Casco", "Pegando Fogo", "Aura de Chamas",
    "Arrogância", "Loucura Vampírica", "Espinhos",
    # Estados indiretos / venenos / sangramentos / queimaduras (Guia 1.93)
    "Hemorragia", "Hemofilia", "Flamejante", "Toxinas", "Tetatoxina",
    "Amaldiçoado", "Intoxicado", "Fratura", "Gangrena", "Escudo Magma",
    "Gãodra", "Gaodra", "Lúmen", "Lumen",
    "Glifo Hidrólise", "Glifo de Hidrólise", "Glifo Nogdra",
    "Propagador", "Propagador Postergado", "Tiro Surpresa", "Aura Lunar", "Influência Lunar",
    "Tétano", "Sangramento", "Envenenamento", "Briga Feia", "Cianose",
    "Dissolução", "Faro", "Força Sábia", "Veneno PA", "Veneno PM",
    "Veneno Fulminante", "Solas Ardentes", "Cuspe Ardente", "Ferido",
    "Distorção", "Gelo Temporal", "Engrenagem", "Roda Dentada", "Sinistro",
    "Relógio", "Ampulheta", "Presságios Violentos", "Murchidão",
    "Enjoo de Movimento", "Queimador de Wakfu", "Postura de Contra-ataque",
    "Armadição", "Pêndulos Acertados",
    # Marcas, glifos, armadilhas, balizas, invocações e réplicas
    "Marca Mille", "Marca Devolta", "Marca Letal", "Marca de Wakfu",
    "Marca Dessade", "Marca Eting", "Espinhosa",
    "Glifo", "Glifo Flamejante", "Glifo Fluvial", "Glifo Terrestre",
    "Glifo Felintuição", "Felintuição", "Rastro de Wakfu", "Glifo Canino",
    "Muro de Pólvora", "Glifo Muro de Pólvora", "Glifo Flambado", "Rodas Quentes",
    "Baliza de Destruição", "Baliza de Contato", "Baliza de Alinhamento",
    "Torre", "Tiro de Alinhamento", "Tiro de Destruição",
    "Microbot", "Awaw", "Ladinobot", "Portal",
    "Armadilha de Silêncio", "Armadilha de Laceração", "Armadilha de Névoa",
    "Armadilha de Repulsão", "Armadilha de Atração", "Armadilha de Teletransporte",
    "Armadilha de Emboscada", "Armadilha de Repulsão II", "Armadilha de Atração II",
    "Armadilha de Teletransporte II", "Armadilha surpresa!",
    "Réplica de Chuva de Flechas", "Réplica de Sangria Mortal",
}) | SPECIAL_SUMMON_NAMES
TAG_EXTRACT_RE = re.compile(r"\(([^)]+)\)")
TURN_END_RE = re.compile(r"segundos? adiados? para o turno seguinte\.")
STATUS_APPLY_RE = re.compile(r"^(?P<target>.+?):\s*(?P<effect>[^(]+?)\s*\([^)]*(?:Nv\.|Nív\.)[^)]*\).*$")
GLYPH_RE = re.compile(r"^.+?:\s*Coloca (?:o |a )?(?:[Gg]lifo|[Aa]rmadilha|[Mm]arca|[Ss]ímbolo) (?P<effect>.+?)\.?\s*$")

SELF_OWNED_EFFECTS = frozenset({"Flamejante"})
REFLECT_DAMAGE_TAGS = frozenset({
    "Contra-Ataque", "Contra-ataque", "Casco", "Represália", "Espinhos", "Postura de Contra-ataque"
})
STICKY_OWNER_EFFECTS = frozenset({"Tetatoxina"})
UNTAGGED_TARGET_DOTS = frozenset()
# Dano ambiental / Bônus de turno do Wakfu (não pertencem à build do personagem e são descartados)
ENVIRONMENTAL_DAMAGE_TAGS = frozenset({"Artefato de Stasis", "Conflagração"})
IGNORED_UNTAGGED_DOTS = frozenset({"Conflagração"})
IGNORED_TURN_BONUS_SPELLS = frozenset({"Braseiro"})
# Estados/efeitos exclusivos de uma única classe no Wakfu (evita sequestro entre turnos por last_turn_owner)
CLASS_EXCLUSIVE_TAGS = {
    # Sram ("4")
    "Hemofilia": "4",
    "Hemorragia": "4",
    # Kilorf / Ouginak ("15")
    "Força Sábia": "15",
    "Canino": "15",
    "Glifo Canino": "15",
    "Briga Feia": "15",
    "Faro": "15",
    # Beléfone ("20")
    "Gãodra": "20",
    "Gaodra": "20",
    "Lúmen": "20",
    "Lumen": "20",
    "Glifo Hidrólise": "20",
    "Glifo de Hidrólise": "20",
    "Glifo Nogdra": "20",
}
BLOCK_RE = re.compile(r"^(?P<who>.+?):\s*[\d.]+\s*Bloqueio\b")
LEAVE_BATTLE_RE = re.compile(r"^(?P<who>.+?) abandonou a batalha!\s*$")
OWNED_OBJECT_RE = re.compile(r"^\[(?P<owner>.+?)\]\s+(?P<obj>.+)$")

VERSION_PART_RE = re.compile(r"(\d+|[a-zA-Z]+)")
COMBAT_TAG_PREFIX = "[Registro de Lutas]"
COMBAT_TAG_PREFIX_LEN = len(COMBAT_TAG_PREFIX)

# ============================== LÓGICA CORE =================================

class FightState:
    def __init__(self, whitelist_getter=None, on_class_discovered=None):
        self.lock = threading.Lock()
        self.whitelist_getter = whitelist_getter or (lambda: set())
        self.on_class_discovered = on_class_discovered
        self.version = 0
        self.character_class = {}
        self.is_ai_controlled = {}
        self.ended_fight_ids = set()
        self._ended_fight_order = deque()
        self.last_fight_data = None
        self.on_fight_end_callback = None
        self.on_fight_start_callback = None
        self.active_turn_actor_seq = 0
        self.reset(is_initial=True)

    def _mark_fight_id_ended(self, fight_id: str):
        if not fight_id or fight_id in self.ended_fight_ids:
            return
        self.ended_fight_ids.add(fight_id)
        self._ended_fight_order.append(fight_id)
        while len(self._ended_fight_order) > MAX_ENDED_FIGHT_IDS:
            oldest = self._ended_fight_order.popleft()
            self.ended_fight_ids.discard(oldest)

    def load_persisted_classes(self, classes_dict, ai_dict):
        with self.lock:
            if isinstance(classes_dict, dict):
                for k, v in classes_dict.items():
                    if str(v) in CLASS_MAP:
                        self.character_class[k] = str(v)
            if isinstance(ai_dict, dict):
                for k, v in ai_dict.items():
                    if v is False:
                        self.is_ai_controlled[k] = False

    def reset(self, is_initial=False):
        with self.lock:
            if not is_initial and (getattr(self, 'characters', set()) or getattr(self, 'current_combatants', set())):
                has_any_action = any(
                    bool(d) for d in (self.damage, self.received, self.healing, self.armor)
                )
                if has_any_action:
                    self.last_fight_data = self._build_fight_payload_locked()

            self.version += 1
            self.current_fight_id = None
            self.fight_start_ts_ms = None
            self.fight_end_ts_ms = None
            self.fight_start_wall = None
            self.fight_end_wall = None
            self._fight_start_mono = None
            self._fight_end_mono = None
            self.character_turn = defaultdict(lambda: 1)
            self.awaiting_new_turn_for = defaultdict(bool)
            self.current_caster = None
            self.active_turn_owner = None
            self.last_turn_owner = None
            self.last_placed_glyph = {}
            self.last_glyph_owner = None
            self.active_turn_actor = None
            self.active_raw_caster = None
            self.last_cast_spell = None
            self.last_cast_is_crit = False
            self._cast_seq = 0
            self._pending_noncrit_cast = None
            self._counted_cast_keys = set()
            self._last_hit_ctx = None
            self.last_damaged_ally = None
            self.combat_phase_started = False
            self.fight_ended = False
            self._last_creation_ts_ms = None
            self._fight_client_count = 1
            self._fl_fighter_seen_counts = defaultdict(int)
            self._mc_pending_dups = defaultdict(deque)

            self.damage = defaultdict(lambda: defaultdict(int))
            self.skill_damage = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
            self.skill_hits = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
            self.target_damage = defaultdict(lambda: defaultdict(lambda: defaultdict(int)))
            self.element_damage = defaultdict(lambda: defaultdict(int))
            self.origin_damage = defaultdict(lambda: {"direto": 0, "invocacoes": 0, "indireto": 0})
            self.casts_total = defaultdict(int)
            self.casts_crit = defaultdict(int)
            self.skill_casts_total = defaultdict(lambda: defaultdict(int))
            self.skill_casts_crit = defaultdict(lambda: defaultdict(int))
            self.max_hit_by_char = {}
            self.enemy_damage_taken = defaultdict(int)
            self.pvp_hit_detected = False
            self.received = defaultdict(lambda: defaultdict(int))
            self.healing = defaultdict(lambda: defaultdict(int))
            self.armor = defaultdict(lambda: defaultdict(int))

            self.characters = set()
            self.current_combatants = set()
            self.enemy_entities = set()
            self.initial_enemies = set()
            self.initial_enemy_ids = defaultdict(set)
            self.summon_owner = {}
            self.tag_owner = {}
            self.self_owned_carriers = defaultdict(list)
            self.pending_untagged_dots = defaultdict(list)
            self.pending_ignored_untagged_dots = defaultdict(list)
            self.active_aoe_effect = {}
            self.last_blocker = None
            self.last_damaged = None
            self.last_update_ts = None
            self.is_combat_active = False

    def _is_player_entity(self, name: str) -> bool:
        if name in SPECIAL_SUMMON_NAMES:
            return False
        if name in self.current_combatants:
            return True
        if name in self.whitelist_getter():
            return True
        if name in self.summon_owner:
            return False
        ai = self.is_ai_controlled.get(name)
        if ai is False:
            return True
        if ai is True:
            return False
        return self.character_class.get(name) in CLASS_MAP

    def _find_class_owner(self, target_breed: str):
        char_class = self.character_class
        for name in self.current_combatants:
            if char_class.get(name) == target_breed and self._is_player_entity(name):
                return name
        for name in self.characters:
            if name not in self.current_combatants and char_class.get(name) == target_breed and self._is_player_entity(name):
                return name
        for name, breed in char_class.items():
            if breed == target_breed and self._is_player_entity(name):
                return name
        return None

    def _mark_pending_noncrit_cast_eligible(self, caster: str):
        pending = self._pending_noncrit_cast
        if pending is not None and pending[0] == caster and pending[2] == self._cast_seq:
            _, spell, _ = pending
            self.casts_total[caster] += 1
            self.skill_casts_total[caster][spell] += 1
            self._pending_noncrit_cast = None

    def _resolve_caster_owner(self, name: str) -> str:
        if not name:
            return name
        if name in self.current_combatants or name in self.whitelist_getter():
            return name
        if name in self.summon_owner:
            return self.summon_owner[name]
        if name in ROUBLARD_BOMBS:
            roub = self._find_class_owner("13")
            if roub:
                self.summon_owner[name] = roub
                self.enemy_entities.discard(name)
                return roub
        if name in SRAM_DOUBLES:
            sram = self._find_class_owner("4")
            if sram:
                self.summon_owner[name] = sram
                self.enemy_entities.discard(name)
                return sram
        if name in ZOBAL_CLONES:
            zob = self._find_class_owner("14")
            if zob:
                self.summon_owner[name] = zob
                self.enemy_entities.discard(name)
                return zob
        if not self._is_player_entity(name):
            tag_own = self.tag_owner.get(name)
            if tag_own and self._is_player_entity(tag_own) and tag_own != name:
                self.summon_owner[name] = tag_own
                self.enemy_entities.discard(name)
                return tag_own
        return name

    def _safe_assign_tag(self, effect_name: str, owner_name: str):
        if effect_name in self.current_combatants or effect_name in self.whitelist_getter():
            if effect_name != owner_name:
                return
        is_new_owner_player = self._is_player_entity(owner_name)
        if is_new_owner_player:
            self.tag_owner[effect_name] = owner_name
        else:
            current_owner = self.tag_owner.get(effect_name)
            if not current_owner or not self._is_player_entity(current_owner):
                self.tag_owner[effect_name] = owner_name

    def _compute_fight_metadata_locked(self) -> dict:
        duration_sec = 0.0
        if self.fight_start_ts_ms is not None and self.fight_end_ts_ms is not None:
            diff_ms = (self.fight_end_ts_ms - self.fight_start_ts_ms) % 86400000
            if diff_ms <= 6 * 3600 * 1000:
                duration_sec = round(diff_ms / 1000.0, 1)
        elif self._fight_start_mono is not None:
            end_m = self._fight_end_mono if self._fight_end_mono is not None else time.monotonic()
            duration_sec = round(max(0.0, end_m - self._fight_start_mono), 1)

        has_ai_enemy = any(
            (e not in self.summon_owner and e not in SPECIAL_SUMMON_NAMES and not self._is_player_entity(e))
            for e in self.enemy_entities
        )
        fight_type = "PvP" if (self.pvp_hit_detected and not has_ai_enemy) else "PvM"

        enemies_ranked = sorted(
            ((name, dmg) for name, dmg in self.enemy_damage_taken.items() if dmg > 0),
            key=lambda it: (-it[1], it[0]),
        )
        initial_alive = self.initial_enemies & self.enemy_entities
        enemy_counts = {
            name: max(1, len(ids)) for name, ids in self.initial_enemy_ids.items()
        }

        def _per_unit_key(item):
            name, dmg = item
            cnt = enemy_counts.get(name, 1)
            return (-(dmg / cnt), -dmg, name)

        # 1. Prioridade absoluta: Chefe Supremo > Chefe de Calabouço (nunca deixa adds roubarem o título do Chefe)
        all_enemy_candidates = list(dict.fromkeys(
            [name for name, _ in enemies_ranked]
            + sorted(initial_alive)
            + sorted(self.enemy_entities)
        ))
        boss_ult = [n for n in all_enemy_candidates if classify_boss_kind(title=n) == "ultimate"]
        boss_dng = [n for n in all_enemy_candidates if classify_boss_kind(title=n) == "dungeon"]

        initial_ranked = sorted(
            ((name, dmg) for name, dmg in enemies_ranked if name in initial_alive),
            key=_per_unit_key,
        )
        enemies_ranked_per_unit = sorted(enemies_ranked, key=_per_unit_key)

        if boss_ult:
            boss_ult.sort(key=lambda n: _per_unit_key((n, self.enemy_damage_taken.get(n, 0))))
            main_enemy = boss_ult[0]
            enemies_list = [main_enemy] + [n for n in all_enemy_candidates if n != main_enemy]
        elif boss_dng:
            boss_dng.sort(key=lambda n: _per_unit_key((n, self.enemy_damage_taken.get(n, 0))))
            main_enemy = boss_dng[0]
            enemies_list = [main_enemy] + [n for n in all_enemy_candidates if n != main_enemy]
        elif initial_ranked:
            # 2. Fallback inteligente: maior dano médio por exemplar (1 Chefe com 40k PV vence 3 mobs de 15k = 45k)
            main_enemy = initial_ranked[0][0]
            enemies_list = [name for name, _ in enemies_ranked]
        elif enemies_ranked_per_unit:
            main_enemy = enemies_ranked_per_unit[0][0]
            enemies_list = [name for name, _ in enemies_ranked]
        elif initial_alive:
            enemies_list = sorted(self.enemy_entities)
            main_enemy = sorted(initial_alive, key=lambda n: (enemy_counts.get(n, 1), n))[0]
        elif self.enemy_entities:
            enemies_list = sorted(self.enemy_entities)
            main_enemy = enemies_list[0]
        else:
            enemies_list = []
            main_enemy = "Combate PvP" if fight_type == "PvP" else "Combate"

        max_hit_global = None
        for cname, mh in self.max_hit_by_char.items():
            if not self._is_player_entity(cname):
                continue
            if max_hit_global is None or mh["amount"] > max_hit_global["amount"]:
                max_hit_global = {"char": cname, **mh}

        return {
            "fight_id": self.current_fight_id,
            "started_at": self.fight_start_wall or time.strftime("%Y-%m-%d %H:%M:%S"),
            "ended_at": self.fight_end_wall,
            "duration_sec": duration_sec,
            "fight_type": fight_type,
            "main_enemy": main_enemy,
            "enemies": enemies_list,
            "max_hit_global": max_hit_global,
        }

    def _build_fight_payload_locked(self) -> dict:
        return {
            "damage": {c: dict(t) for c, t in self.damage.items()},
            "skill_damage": {
                c: {t: dict(sk) for t, sk in turns.items()}
                for c, turns in self.skill_damage.items()
            },
            "skill_hits": {
                c: {t: dict(sk) for t, sk in turns.items()}
                for c, turns in self.skill_hits.items()
            },
            "target_damage": {
                c: {t: dict(tg) for t, tg in turns.items()}
                for c, turns in self.target_damage.items()
            },
            "element_damage": {c: dict(el) for c, el in self.element_damage.items()},
            "origin_damage": {c: dict(og) for c, og in self.origin_damage.items()},
            "casts_total": dict(self.casts_total),
            "casts_crit": dict(self.casts_crit),
            "skill_casts_total": {c: dict(sk) for c, sk in self.skill_casts_total.items()},
            "skill_casts_crit": {c: dict(sk) for c, sk in self.skill_casts_crit.items()},
            "max_hit_by_char": {c: dict(mh) for c, mh in self.max_hit_by_char.items()},
            "received": {c: dict(t) for c, t in self.received.items()},
            "healing": {c: dict(t) for c, t in self.healing.items()},
            "armor": {c: dict(t) for c, t in self.armor.items()},
            "characters": set(self.characters),
            "current_combatants": set(self.current_combatants),
            "enemy_entities": set(self.enemy_entities),
            "character_class": dict(self.character_class),
            "is_ai_controlled": dict(self.is_ai_controlled),
            "summon_owner": dict(self.summon_owner),
            "fight_meta": self._compute_fight_metadata_locked(),
        }

    def snapshot(self):
        with self.lock:
            payload = self._build_fight_payload_locked()
            payload.update({
                "version": self.version,
                "last_fight_data": self.last_fight_data,
                "last_update_ts": self.last_update_ts,
                "is_combat_active": self.is_combat_active,
                "fight_ended": self.fight_ended,
                "active_turn_actor": self.active_turn_actor,
                "active_turn_actor_seq": self.active_turn_actor_seq,
            })
            return payload

    def register_fl_line(self, raw_line: str):
        breed_m = FL_BREED_RE.search(raw_line)
        if breed_m:
            name = breed_m.group("name").strip()
            breed = breed_m.group("breed").strip()
            ai_str = breed_m.group("ai")
            if breed not in CLASS_MAP or name in SPECIAL_SUMMON_NAMES:
                return
            if ai_str == "true":
                with self.lock:
                    if breed in ("4", "14"):
                        if self.character_class.get(name) != breed:
                            self.character_class[name] = breed
                        return
                    if (
                        self.is_ai_controlled.get(name) is not False
                        and name not in self.current_combatants
                        and name not in self.characters
                    ):
                        self.is_ai_controlled[name] = True
                return
            changed = False
            with self.lock:
                if self.character_class.get(name) != breed:
                    self.character_class[name] = breed
                    changed = True
                if ai_str == "false" and self.is_ai_controlled.get(name) is not False:
                    self.is_ai_controlled[name] = False
                    changed = True
            if changed and self.on_class_discovered:
                self.on_class_discovered()

    def prescan_lines(self, lines):
        self.reset(is_initial=True)
        start_indices = []

        for idx, raw_line in enumerate(lines):
            if "[_FL_]" in raw_line:
                self.register_fl_line(raw_line)
            elif "CREATION DU COMBAT" in raw_line:
                start_indices.append(idx)
            elif "[Registro de Jogo]" in raw_line:
                lvl_m = PLAYER_LEVEL_RE.search(raw_line)
                if lvl_m:
                    p_name = lvl_m.group("name").strip()
                    with self.lock:
                        self.is_ai_controlled[p_name] = False

        if start_indices:
            start_from = start_indices[-2] if len(start_indices) >= 2 else start_indices[-1]
            for raw_line in lines[start_from:]:
                self.process_line(raw_line, suppress_callbacks=True)
        elif lines:
            for raw_line in lines:
                self.process_line(raw_line, suppress_callbacks=True)

        if not self.is_combat_active:
            self.reset(is_initial=False)

    @staticmethod
    def _parse_log_ts_ms(raw_line: str):
        m = LOG_TS_RE.search(raw_line)
        if not m:
            return None
        h, mi, s, ms = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
        return ((h * 60 + mi) * 60 + s) * 1000 + ms

    def _is_multi_client_duplicate(self, event_key, ts_ms) -> bool:
        """
        Deduplica eventos duplicados quando >= 2 clientes do Wakfu escrevem no mesmo wakfu.log.
        Usa cota (N - 1) por evento processado dentro da janela de tempo, preservando hits
        legítimos repetidos em AoE (ex.: 2 alvos idênticos recebendo o mesmo dano).
        Em sessão single-client (_fight_client_count == 1), nunca descarta nenhuma linha.
        """
        if self._fight_client_count < 2 or ts_ms is None:
            return False
        q = self._mc_pending_dups[event_key]
        while q:
            delta = (ts_ms - q[0][0]) % 86400000
            if delta > MULTI_CLIENT_DEDUP_WINDOW_MS:
                q.popleft()
            else:
                break
        if q:
            q[0][1] -= 1
            if q[0][1] <= 0:
                q.popleft()
            return True
        q.append([ts_ms, self._fight_client_count - 1])
        if len(self._mc_pending_dups) > 512:
            # Limpeza leve de chaves antigas para manter memória constante
            for k in list(self._mc_pending_dups.keys()):
                dq = self._mc_pending_dups[k]
                while dq and ((ts_ms - dq[0][0]) % 86400000) > MULTI_CLIENT_DEDUP_WINDOW_MS:
                    dq.popleft()
                if not dq:
                    del self._mc_pending_dups[k]
        return False

    def process_line(self, raw_line: str, suppress_callbacks: bool = False):
        ts_ms = self._parse_log_ts_ms(raw_line)

        if "[Registro de Jogo]" in raw_line:
            lvl_m = PLAYER_LEVEL_RE.search(raw_line)
            if lvl_m:
                p_name = lvl_m.group("name").strip()
                changed = False
                with self.lock:
                    if self.is_ai_controlled.get(p_name) is not False:
                        self.is_ai_controlled[p_name] = False
                        changed = True
                if changed and not suppress_callbacks and self.on_class_discovered:
                    self.on_class_discovered()
            return

        if "CREATION DU COMBAT" in raw_line:
            with self.lock:
                is_dup_creation = (
                    self._last_creation_ts_ms is not None
                    and ts_ms is not None
                    and 0 <= ((ts_ms - self._last_creation_ts_ms) % 86400000) <= MULTI_CLIENT_CREATION_WINDOW_MS
                    and not self.combat_phase_started
                    and not self.damage
                )
                if is_dup_creation:
                    self._fight_client_count += 1
                    return
            self.reset()
            with self.lock:
                self._last_creation_ts_ms = ts_ms
                self.fight_start_ts_ms = ts_ms
                self.fight_start_wall = time.strftime("%Y-%m-%d %H:%M:%S")
                self._fight_start_mono = time.monotonic()
                self.is_combat_active = True
                self.fight_ended = False
                self.last_update_ts = time.time()
                self.version += 1
            if not suppress_callbacks and self.on_fight_start_callback:
                self.on_fight_start_callback()
            return

        if "[_FL_]" in raw_line:
            breed_m = FL_BREED_RE.search(raw_line)
            if breed_m:
                name = breed_m.group("name").strip()
                breed = breed_m.group("breed").strip()
                ai_str = breed_m.group("ai")
                fight_id = breed_m.group("fight_id")
                fighter_id = breed_m.group("fighter_id")
                is_ai = (ai_str == "true") if ai_str is not None else None

                should_start_new_fight = False
                if fight_id:
                    with self.lock:
                        if (
                            self.fight_ended
                            and fight_id != self.current_fight_id
                            and fight_id not in self.ended_fight_ids
                        ):
                            should_start_new_fight = True

                if should_start_new_fight:
                    self.reset()
                    with self.lock:
                        self.current_fight_id = fight_id
                        self.is_combat_active = True
                        self.fight_ended = False
                        self.last_update_ts = time.time()
                        self.version += 1
                    if not suppress_callbacks and self.on_fight_start_callback:
                        self.on_fight_start_callback()

                changed = False
                with self.lock:
                    if (
                        fight_id
                        and fighter_id
                        and not self.fight_ended
                        and (self.current_fight_id is None or fight_id == self.current_fight_id)
                    ):
                        fkey = (fight_id, fighter_id.strip())
                        seen_n = self._fl_fighter_seen_counts[fkey] + 1
                        self._fl_fighter_seen_counts[fkey] = seen_n
                        if seen_n > self._fight_client_count:
                            self._fight_client_count = seen_n
                    if name in ROUBLARD_BOMBS:
                        roub = self._find_class_owner("13")
                        if roub:
                            self.summon_owner[name] = roub
                            self.enemy_entities.discard(name)
                            self._safe_assign_tag(name, roub)
                        return

                    if name in SRAM_DOUBLES:
                        sram = self._find_class_owner("4")
                        if sram:
                            self.summon_owner[name] = sram
                            self.enemy_entities.discard(name)
                            self._safe_assign_tag(name, sram)
                        return

                    if name in ZOBAL_CLONES:
                        zob = self._find_class_owner("14")
                        if zob:
                            self.summon_owner[name] = zob
                            self.enemy_entities.discard(name)
                            self._safe_assign_tag(name, zob)
                        return

                    is_known_human = (
                        name in self.current_combatants
                        or name in self.whitelist_getter()
                        or self.is_ai_controlled.get(name) is False
                        or (name in self.characters and breed in CLASS_MAP and name not in self.enemy_entities)
                        or (name == self.current_caster and breed in CLASS_MAP)
                    )
                    if is_known_human:
                        if breed in CLASS_MAP and self.character_class.get(name) != breed:
                            self.character_class[name] = breed
                            changed = True
                        self.summon_owner.pop(name, None)
                        self.enemy_entities.discard(name)
                        self.is_ai_controlled[name] = False
                        if not self.fight_ended:
                            self.current_combatants.add(name)
                            if fight_id and self.current_fight_id is None:
                                self.current_fight_id = fight_id
                            self.is_combat_active = True
                        self.version += 1
                        if changed and not suppress_callbacks and self.on_class_discovered:
                            self.on_class_discovered()
                        return

                    # Vincula diretamente pelo [_FL_] apenas:
                    # (a) clones de classe controlados por IA (ex: Zobal/Sram, breed == classe do conjurador);
                    # (b) invocações controladas pelo jogador (isControlledByAI=false com breed fora de CLASS_MAP,
                    #     ex: Osamodas/Sadida/Steamer) criadas durante o turno do jogador.
                    # Ondas de monstros (isControlledByAI=true com breed fora de CLASS_MAP) seguem como inimigos.
                    is_class_ai_clone = (
                        is_ai is True
                        and breed in CLASS_MAP
                        and breed == self.character_class.get(self.current_caster)
                    )
                    is_player_controlled_summon = (
                        is_ai is False
                        and breed not in CLASS_MAP
                    )
                    if (
                        self.combat_phase_started
                        and name not in self.current_combatants
                        and name not in self.whitelist_getter()
                        and self.current_caster
                        and self._is_player_entity(self.current_caster)
                        and name != self.current_caster
                        and (is_class_ai_clone or is_player_controlled_summon)
                    ):
                        self.summon_owner[name] = self.current_caster
                        self.enemy_entities.discard(name)
                        self._safe_assign_tag(name, self.current_caster)
                        return

                    if breed in CLASS_MAP and is_ai is not True and name not in self.summon_owner:
                        if self.character_class.get(name) != breed:
                            self.character_class[name] = breed
                            changed = True
                        if is_ai is False and self.is_ai_controlled.get(name) is not False:
                            self.is_ai_controlled[name] = False
                            changed = True

                    if self.fight_ended:
                        if changed and not suppress_callbacks and self.on_class_discovered:
                            self.on_class_discovered()
                        return

                    if self.current_fight_id and fight_id and fight_id != self.current_fight_id:
                        if changed and not suppress_callbacks and self.on_class_discovered:
                            self.on_class_discovered()
                        return

                    is_ally_candidate = (
                        name in self.whitelist_getter()
                        or is_ai is False
                        or (is_ai is None and breed in CLASS_MAP)
                    )

                    if is_ai is True:
                        if name not in self.summon_owner and name not in self.current_combatants:
                            self.enemy_entities.add(name)
                            if not self.combat_phase_started:
                                self.initial_enemies.add(name)
                                if fighter_id:
                                    self.initial_enemy_ids[name].add(fighter_id.strip())
                            if self.is_ai_controlled.get(name) is not False:
                                self.is_ai_controlled[name] = True
                    else:
                        if name not in self.summon_owner:
                            if self.character_class.get(name) != breed and breed in CLASS_MAP:
                                self.character_class[name] = breed
                                changed = True
                            if is_ai is False and self.is_ai_controlled.get(name) is not False:
                                self.is_ai_controlled[name] = False
                                if breed in CLASS_MAP:
                                    changed = True
                            if is_ally_candidate:
                                self.current_combatants.add(name)
                                if fight_id and self.current_fight_id is None:
                                    self.current_fight_id = fight_id
                                self.is_combat_active = True
                    self.version += 1
                if changed and not suppress_callbacks and self.on_class_discovered:
                    self.on_class_discovered()
            return

        if "O combate terminou" in raw_line or "[FIGHT] End fight" in raw_line:
            end_m = FIGHT_END_RE.search(raw_line)
        else:
            end_m = None
        if end_m:
            ended_id = end_m.group("fight_id")
            with self.lock:
                if ended_id:
                    if ended_id in self.ended_fight_ids:
                        return
                    if self.current_fight_id and ended_id != self.current_fight_id:
                        return
                    self._mark_fight_id_ended(ended_id)
                elif self.current_fight_id:
                    self._mark_fight_id_ended(self.current_fight_id)
                if not self.fight_ended:
                    self.fight_ended = True
                    if ts_ms is not None:
                        self.fight_end_ts_ms = ts_ms
                    self.fight_end_wall = time.strftime("%Y-%m-%d %H:%M:%S")
                    self._fight_end_mono = time.monotonic()
                    self.active_turn_actor = None
                    self.version += 1
                    if self.is_combat_active:
                        self.is_combat_active = False
                        if not suppress_callbacks and self.on_fight_end_callback:
                            end_snap = self._build_fight_payload_locked()
                            self.on_fight_end_callback(end_snap)
            return

        combat_idx = raw_line.find(COMBAT_TAG_PREFIX)
        if combat_idx == -1:
            return
        content = raw_line[combat_idx + COMBAT_TAG_PREFIX_LEN:].strip()
        if not content:
            return

        exp_m = EXP_GAIN_RE.match(content) if "EXP." in content else None
        if exp_m:
            p_name = exp_m.group("name").strip()
            changed = False
            with self.lock:
                if p_name not in self.summon_owner and self.is_ai_controlled.get(p_name) is not False:
                    self.is_ai_controlled[p_name] = False
                    self.characters.add(p_name)
                    self.version += 1
                    changed = True
            if changed and not suppress_callbacks and self.on_class_discovered:
                self.on_class_discovered()
            return

        with self.lock:
            if self.fight_ended:
                return
            if ts_ms is not None:
                if self.fight_start_ts_ms is None:
                    self.fight_start_ts_ms = ts_ms
                    self.fight_start_wall = time.strftime("%Y-%m-%d %H:%M:%S")
                    self._fight_start_mono = time.monotonic()
                self.fight_end_ts_ms = ts_ms
                self._fight_end_mono = time.monotonic()

            if self._fight_client_count >= 2 and ts_ms is not None:
                is_turn_end_line = ("para o turno seguinte." in content and bool(TURN_END_RE.search(content)))
                dedup_key = ("__TURN_END__",) if is_turn_end_line else content
                if self._is_multi_client_duplicate(dedup_key, ts_ms):
                    return

            summon_m = SUMMON_RE.match(content) if "Invoca " in content else None
            if summon_m:
                self.is_combat_active = True
                owner = summon_m.group("caster").strip()
                summon = summon_m.group("summon").strip()
                resolved_owner = self._resolve_caster_owner(owner)

                # Inimigos já conhecidos (ex.: Rolha de Poço no treino ou monstros spawnados por
                # mecânicas de sala) NUNCA devem ser convertidos em invocação aliada.
                if (
                    summon in self.enemy_entities
                    or summon in TRAINING_DUMMY_NAMES
                    or (self.last_cast_spell == "Invocação" and summon not in SPECIAL_SUMMON_NAMES)
                ):
                    self.enemy_entities.add(summon)
                    self.summon_owner.pop(summon, None)
                    self.version += 1
                    return

                if (
                    summon == resolved_owner
                    or summon in self.whitelist_getter()
                    or self.character_class.get(summon) in CLASS_MAP
                ):
                    self.summon_owner.pop(summon, None)
                    self.enemy_entities.discard(summon)
                    if self._is_player_entity(resolved_owner):
                        self.current_combatants.add(resolved_owner)
                        self.characters.add(resolved_owner)
                    self.version += 1
                    return

                if self._is_player_entity(resolved_owner) and summon != resolved_owner:
                    self.summon_owner[summon] = resolved_owner
                    self.enemy_entities.discard(summon)
                    self.current_combatants.discard(summon)
                    self.characters.discard(summon)
                    if summon not in self.whitelist_getter() and self.character_class.get(summon) not in CLASS_MAP:
                        self.is_ai_controlled.pop(summon, None)
                        self.character_class.pop(summon, None)
                    self._safe_assign_tag(summon, resolved_owner)
                    self.version += 1
                elif not self._is_player_entity(resolved_owner):
                    self.enemy_entities.add(summon)
                return

            pv_m = PV_RE.match(content) if " PV" in content else None
            if pv_m:
                self.is_combat_active = True
                amount_str = pv_m.group("amount")
                amount = int(amount_str.replace(".", "")) if "." in amount_str else int(amount_str)
                if amount == 0:
                    return
                sign = pv_m.group("sign")
                target = pv_m.group("target").strip()

                owned_obj_m = OWNED_OBJECT_RE.match(target) if target.startswith("[") else None
                is_owned_obstacle = bool(owned_obj_m)
                if owned_obj_m:
                    obj_owner = owned_obj_m.group("owner").strip()
                    if not self._is_player_entity(obj_owner):
                        self.enemy_entities.add(target)

                is_target_player = self._is_player_entity(target)
                is_pure_ally_summon = (
                    (target in self.summon_owner or target in SPECIAL_SUMMON_NAMES)
                    and target not in self.enemy_entities
                )
                is_ally_target = is_target_player or is_pure_ally_summon

                received_updated = False
                if sign == "-":
                    if is_target_player:
                        self.last_damaged_ally = target
                    if (
                        not is_owned_obstacle
                        and target not in self.summon_owner
                        and target not in SPECIAL_SUMMON_NAMES
                        and target not in self.enemy_entities
                    ):
                        self.received[target][self.character_turn[target]] += amount
                        self.characters.add(target)
                        received_updated = True

                tags_str = pv_m.group("tags")
                tag_list = TAG_EXTRACT_RE.findall(tags_str) if "(" in tags_str else ()
                if sign == "-" and tag_list and any(t in ENVIRONMENTAL_DAMAGE_TAGS for t in tag_list):
                    self.last_update_ts = time.time()
                    self.version += 1
                    return
                special_tags = [t for t in tag_list if not _is_ignored_tag(t)] if tag_list else ()
                caster = self.current_caster
                matched_skill = None

                if special_tags:
                    for tag_name in reversed(special_tags):
                        if tag_name in ROUBLARD_BOMBS:
                            roub = self._find_class_owner("13")
                            if roub:
                                caster = roub
                                matched_skill = tag_name
                                break
                        if tag_name in SRAM_DOUBLES:
                            sram = self._find_class_owner("4")
                            if sram:
                                caster = sram
                                matched_skill = tag_name
                                break
                        if tag_name in ZOBAL_CLONES:
                            zob = self._find_class_owner("14")
                            if zob:
                                caster = zob
                                matched_skill = tag_name
                                break
                        if tag_name in REFLECT_DAMAGE_TAGS and (self.last_damaged_ally or self.last_damaged or self.last_blocker):
                            caster = self.last_damaged_ally or self.last_damaged or self.last_blocker
                            matched_skill = tag_name
                            break
                        elif tag_name in SELF_OWNED_EFFECTS:
                            if tag_name in self.active_aoe_effect:
                                caster = self.active_aoe_effect[tag_name]
                            else:
                                carriers = self.self_owned_carriers.get(tag_name)
                                caster = (
                                    carriers.pop(0) if carriers
                                    else (self.current_caster or self.tag_owner.get(tag_name))
                                )
                                if caster:
                                    self.active_aoe_effect[tag_name] = caster
                                    resolved_self_owner = self._resolve_caster_owner(caster)
                                    if (
                                        self._is_player_entity(resolved_self_owner)
                                        and (
                                            self.active_turn_owner is None
                                            or not self._is_player_entity(self.active_turn_owner)
                                        )
                                    ):
                                        if self.active_turn_owner and self.active_turn_owner != resolved_self_owner:
                                            self.awaiting_new_turn_for[self.active_turn_owner] = True
                                        self.active_turn_owner = resolved_self_owner
                                        if self.awaiting_new_turn_for[resolved_self_owner]:
                                            self.character_turn[resolved_self_owner] += 1
                                            self.awaiting_new_turn_for[resolved_self_owner] = False
                            matched_skill = tag_name
                            break
                        elif tag_name in self.tag_owner:
                            caster = self.tag_owner[tag_name]
                            expected_breed = CLASS_EXCLUSIVE_TAGS.get(tag_name)
                            if expected_breed:
                                resolved_owner = self._resolve_caster_owner(caster)
                                if self.character_class.get(resolved_owner) != expected_breed:
                                    cls_owner = (
                                        (self.tag_owner.get("Hemorragia") if tag_name == "Hemofilia" else None)
                                        or self._find_class_owner(expected_breed)
                                    )
                                    if cls_owner:
                                        caster = cls_owner
                                        self._safe_assign_tag(tag_name, cls_owner)
                            same_active_cast = (
                                bool(self.last_cast_spell)
                                and self._resolve_caster_owner(caster) == self.current_caster
                            )
                            if not same_active_cast or tag_name in INDEPENDENT_TRIGGER_TAGS:
                                matched_skill = tag_name
                            break
                        elif tag_name in CLASS_EXCLUSIVE_TAGS:
                            expected_breed = CLASS_EXCLUSIVE_TAGS[tag_name]
                            cls_owner = (
                                (self.tag_owner.get("Hemorragia") if tag_name == "Hemofilia" else None)
                                or self._find_class_owner(expected_breed)
                            )
                            if cls_owner:
                                caster = cls_owner
                                self._safe_assign_tag(tag_name, cls_owner)
                                matched_skill = tag_name
                                break
                        elif tag_name in STICKY_OWNER_EFFECTS:
                            if self.current_caster:
                                self._safe_assign_tag(tag_name, self.current_caster)
                            matched_skill = tag_name
                            break

                is_ally_direct_cast_in_progress = (
                    bool(self.last_cast_spell)
                    and bool(self.current_caster)
                    and self._is_player_entity(self.current_caster)
                )
                if (
                    sign == "-"
                    and not is_ally_target
                    and not special_tags
                    and "Luz" in tag_list
                    and "Neutro" not in tag_list
                ):
                    if not is_ally_direct_cast_in_progress and self.pending_ignored_untagged_dots.get(target):
                        ign_q = self.pending_ignored_untagged_dots[target]
                        ign_q.pop(0)
                        if not ign_q:
                            self.pending_ignored_untagged_dots.pop(target, None)
                        self.last_update_ts = time.time()
                        self.version += 1
                        return
                    resolved_c = self._resolve_caster_owner(caster) if caster else None
                    if not resolved_c or not self._is_player_entity(resolved_c):
                        pending_owners = self.pending_untagged_dots.get(target)
                        if pending_owners:
                            entry = pending_owners.pop(0)
                            if isinstance(entry, tuple):
                                caster, matched_skill = entry
                            else:
                                caster = entry
                            if not pending_owners:
                                self.pending_untagged_dots.pop(target, None)

                # Dano indireto de fim de turno sem tag logo após TURN_END_RE (ex.: Glifo Hidrólise do Beléfone)
                if (
                    sign == "-"
                    and not is_ally_target
                    and not caster
                    and not special_tags
                    and self.last_turn_owner
                    and self._is_player_entity(self.last_turn_owner)
                ):
                    if self.last_placed_glyph.get(self.last_turn_owner):
                        caster = self.last_turn_owner
                        if not matched_skill:
                            matched_skill = self.last_placed_glyph[caster]
                    elif (
                        self.last_glyph_owner
                        and self._is_player_entity(self.last_glyph_owner)
                        and self.last_placed_glyph.get(self.last_glyph_owner)
                    ):
                        caster = self.last_glyph_owner
                        if not matched_skill:
                            matched_skill = self.last_placed_glyph[caster]
                    else:
                        caster = self.last_turn_owner

                if sign == "+" and is_ally_target:
                    resolved_c = self._resolve_caster_owner(caster) if caster else None
                    if not resolved_c or not self._is_player_entity(resolved_c):
                        caster = self._resolve_caster_owner(target)

                if caster:
                    raw_caster_for_pv = caster
                    caster = self._resolve_caster_owner(caster)
                    if caster not in self.enemy_entities:
                        self.characters.add(caster)
                    turn_to_log = self.character_turn[caster]
                    self.last_update_ts = time.time()

                    is_ally_caster = self._is_player_entity(caster)

                    if sign == "-":
                        if caster != target:
                            if is_ally_caster and is_target_player and self.is_ai_controlled.get(caster) is False and self.is_ai_controlled.get(target) is False:
                                self.pvp_hit_detected = True
                            if not (is_ally_caster and is_ally_target):
                                self.damage[caster][turn_to_log] += amount
                                if matched_skill:
                                    skill_name = matched_skill
                                elif self.last_cast_spell and caster == self.current_caster:
                                    indep = next(
                                        (t for t in reversed(special_tags) if t in INDEPENDENT_TRIGGER_TAGS),
                                        None
                                    )
                                    skill_name = indep if indep else self.last_cast_spell
                                elif special_tags:
                                    last_tag = special_tags[-1]
                                    if self.last_cast_spell and last_tag.rstrip("!") == self.last_cast_spell:
                                        skill_name = self.last_cast_spell
                                    else:
                                        skill_name = last_tag
                                elif self.last_cast_spell:
                                    skill_name = self.last_cast_spell
                                else:
                                    skill_name = "Efeito Indireto"
                                self.skill_damage[caster][turn_to_log][skill_name] += amount
                                is_direct_cast = (
                                    bool(self.last_cast_spell)
                                    and skill_name == self.last_cast_spell
                                    and caster == self.current_caster
                                    and self._cast_seq > 0
                                )
                                if is_direct_cast:
                                    cast_key = (caster, turn_to_log, skill_name, self._cast_seq)
                                    if cast_key not in self._counted_cast_keys:
                                        self._counted_cast_keys.add(cast_key)
                                        self.skill_hits[caster][turn_to_log][skill_name] += 1
                                else:
                                    self.skill_hits[caster][turn_to_log][skill_name] += 1
                                self.target_damage[caster][turn_to_log][target] += amount

                                # Elemento do dano (somente em dano: Fogo/Água/Terra/Ar/Luz/Stasis/Neutro)
                                elem = _extract_damage_element(tag_list, skill_name=skill_name)
                                self.element_damage[caster][elem] += amount

                                # Origem do dano (Guia Empírico 1.93): Direto / Invocações (summons e clones) / Indireto
                                is_explicit_direct = (
                                    skill_name in EXPLICIT_DIRECT_TAGS
                                    or any(t in EXPLICIT_DIRECT_TAGS for t in tag_list)
                                    or (
                                        is_direct_cast
                                        and skill_name == "Torre"
                                        and (not self.active_raw_caster or self.active_raw_caster == caster)
                                        and raw_caster_for_pv == caster
                                    )
                                )
                                is_indirect_mechanism = (
                                    not is_explicit_direct
                                    and (
                                        skill_name in INDIRECT_MECHANISM_NAMES
                                        or skill_name in STEAMER_TOWER_SPELLS
                                        or raw_caster_for_pv in INDIRECT_MECHANISM_NAMES
                                        or (is_direct_cast and self.active_raw_caster in INDIRECT_MECHANISM_NAMES)
                                        or any(t in INDIRECT_MECHANISM_NAMES for t in special_tags)
                                    )
                                )
                                is_elio_raiva = (
                                    self.character_class.get(caster) in ("17", "18")
                                    and (skill_name == "Raiva" or any(t == "Raiva" for t in tag_list))
                                )
                                is_indirect_effect_tag = (
                                    not is_explicit_direct
                                    and (
                                        skill_name in ALWAYS_INDIRECT_TAGS
                                        or is_elio_raiva
                                        or any(
                                            (t in ALWAYS_INDIRECT_TAGS or bool(INDIRECT_TAG_PATTERNS_RE.match(t)))
                                            for t in tag_list
                                        )
                                    )
                                )
                                is_from_summon_or_clone = (
                                    not is_explicit_direct
                                    and not is_indirect_mechanism
                                    and not is_indirect_effect_tag
                                    and (
                                        (is_direct_cast and bool(self.active_raw_caster) and self.active_raw_caster != caster)
                                        or (
                                            raw_caster_for_pv != caster
                                            and (raw_caster_for_pv in self.summon_owner or raw_caster_for_pv in SPECIAL_SUMMON_NAMES)
                                        )
                                        or (skill_name in self.summon_owner or skill_name in SUMMON_OR_CLONE_TAGS)
                                    )
                                )
                                if is_explicit_direct:
                                    origin = "direto"
                                elif is_indirect_mechanism or is_indirect_effect_tag:
                                    origin = "indireto"
                                elif is_from_summon_or_clone:
                                    origin = "invocacoes"
                                elif not is_direct_cast:
                                    origin = "indireto"
                                else:
                                    origin = "direto"
                                self.origin_damage[caster][origin] += amount
                                if is_direct_cast:
                                    self._mark_pending_noncrit_cast_eligible(caster)

                                # Maior impacto (Max Hit) recombinando linha complementar (Armadura) do mesmo golpe
                                hit_is_crit = (
                                    (is_direct_cast and self.last_cast_is_crit)
                                    or any(str(t).strip().lower() in ("crítico", "critico") for t in tag_list)
                                )
                                is_armor_split = any(str(t).strip() == "Armadura" for t in tag_list)
                                prev_ctx = self._last_hit_ctx
                                if (
                                    is_armor_split
                                    and prev_ctx is not None
                                    and prev_ctx[0] == caster
                                    and prev_ctx[1] == target
                                    and prev_ctx[2] == skill_name
                                    and prev_ctx[3] == self._cast_seq
                                ):
                                    combined_hit = prev_ctx[4] + amount
                                    self._last_hit_ctx = (caster, target, skill_name, self._cast_seq, combined_hit)
                                    hit_impact = combined_hit
                                else:
                                    self._last_hit_ctx = (caster, target, skill_name, self._cast_seq, amount)
                                    hit_impact = amount

                                cur_mh = self.max_hit_by_char.get(caster)
                                if cur_mh is None or hit_impact > cur_mh["amount"]:
                                    self.max_hit_by_char[caster] = {
                                        "amount": int(hit_impact),
                                        "spell": skill_name,
                                        "target": target,
                                        "turn": int(turn_to_log),
                                        "element": elem,
                                        "origin": origin,
                                        "crit": bool(hit_is_crit),
                                    }

                                if is_ally_caster and not is_ally_target and not is_owned_obstacle:
                                    self.enemy_damage_taken[target] += amount

                                self.last_damaged = target
                    else:
                        if is_ally_target:
                            self.healing[caster][turn_to_log] += amount
                            is_direct_heal = (
                                not special_tags
                                or all(t.rstrip("!") == (self.last_cast_spell or "") for t in special_tags)
                            )
                            if caster == self.current_caster and is_direct_heal:
                                self._mark_pending_noncrit_cast_eligible(caster)

                    self.version += 1
                elif received_updated:
                    self.last_update_ts = time.time()
                    self.version += 1
                return

            armor_m = ARMOR_RE.match(content) if " Armadura" in content else None
            if armor_m:
                self.is_combat_active = True
                amount_str = armor_m.group("amount")
                amount = int(amount_str.replace(".", "")) if "." in amount_str else int(amount_str)
                if amount == 0:
                    return
                target = armor_m.group("target").strip()
                is_pure_ally_summon = (
                    (target in self.summon_owner or target in SPECIAL_SUMMON_NAMES)
                    and target not in self.enemy_entities
                )
                is_ally_target = (self._is_player_entity(target) or is_pure_ally_summon)
                if not is_ally_target:
                    return

                if self.current_caster and self._is_player_entity(self.current_caster) and target != self.last_damaged_ally:
                    caster = self.current_caster
                else:
                    caster = self._resolve_caster_owner(target)

                if self._is_player_entity(caster):
                    self.characters.add(caster)
                    self.armor[caster][self.character_turn[caster]] += amount
                    armor_tail = content[armor_m.end():]
                    armor_tags = TAG_EXTRACT_RE.findall(armor_tail) if "(" in armor_tail else ()
                    armor_special_tags = [t for t in armor_tags if not _is_ignored_tag(t)] if armor_tags else ()
                    is_direct_armor = (
                        not armor_special_tags
                        or all(t.rstrip("!") == (self.last_cast_spell or "") for t in armor_special_tags)
                    )
                    if caster == self.current_caster and is_direct_armor:
                        self._mark_pending_noncrit_cast_eligible(caster)
                    self.last_update_ts = time.time()
                    self.version += 1
                return

            status_m = STATUS_APPLY_RE.match(content) if ("(" in content and ("Nv." in content or "Nív." in content)) else None
            if status_m:
                self.is_combat_active = True
                self.active_aoe_effect.clear()
                target_name = status_m.group("target").strip()
                effect = status_m.group("effect").strip()

                if effect in IGNORED_UNTAGGED_DOTS:
                    if not self._is_player_entity(target_name):
                        self.pending_ignored_untagged_dots[target_name].append(effect)
                    return

                if effect in ROUBLARD_BOMBS or target_name in ROUBLARD_BOMBS:
                    roub = self._find_class_owner("13")
                    if roub:
                        if target_name in ROUBLARD_BOMBS:
                            self.summon_owner[target_name] = roub
                            self.enemy_entities.discard(target_name)
                            self.current_caster = roub
                        self._safe_assign_tag(effect, roub)
                    return

                if effect in SRAM_DOUBLES or target_name in SRAM_DOUBLES:
                    sram = self._find_class_owner("4")
                    if sram:
                        if target_name in SRAM_DOUBLES:
                            self.summon_owner[target_name] = sram
                            self.enemy_entities.discard(target_name)
                            self.current_caster = sram
                        self._safe_assign_tag(effect, sram)
                    return

                if effect in ZOBAL_CLONES or target_name in ZOBAL_CLONES:
                    zob = self._find_class_owner("14")
                    if zob:
                        if target_name in ZOBAL_CLONES:
                            self.summon_owner[target_name] = zob
                            self.enemy_entities.discard(target_name)
                            self.current_caster = zob
                        self._safe_assign_tag(effect, zob)
                    return

                target_ally_owner = self.summon_owner.get(target_name) or (
                    target_name if self._is_player_entity(target_name) else None
                )
                existing_tag_owner = self.tag_owner.get(effect)
                if target_ally_owner and target_name == self.last_damaged_ally:
                    base_caster = target_ally_owner
                elif self.current_caster and self._is_player_entity(self.current_caster):
                    base_caster = self.current_caster
                elif target_ally_owner:
                    base_caster = target_ally_owner
                elif self.current_caster:
                    base_caster = self.current_caster
                elif existing_tag_owner and self._is_player_entity(existing_tag_owner):
                    # Entre turnos (current_caster is None), reaplicações de DoTs/estados em inimigos
                    # não devem ser roubadas por self.last_turn_owner (outro aliado que encerrou o turno).
                    base_caster = existing_tag_owner
                elif self.last_turn_owner and self._is_player_entity(self.last_turn_owner):
                    base_caster = self.last_turn_owner
                else:
                    base_caster = None

                expected_breed = CLASS_EXCLUSIVE_TAGS.get(effect)
                if expected_breed:
                    resolved_base = self._resolve_caster_owner(base_caster) if base_caster else None
                    if not resolved_base or self.character_class.get(resolved_base) != expected_breed:
                        if existing_tag_owner and self.character_class.get(self._resolve_caster_owner(existing_tag_owner)) == expected_breed:
                            base_caster = existing_tag_owner
                        else:
                            cls_owner = (
                                (self.tag_owner.get("Hemorragia") if effect == "Hemofilia" else None)
                                or self._find_class_owner(expected_breed)
                            )
                            if cls_owner:
                                base_caster = cls_owner

                if base_caster:
                    owner_caster = self._resolve_caster_owner(base_caster)
                    if effect in SELF_OWNED_EFFECTS:
                        resolved_target = self._resolve_caster_owner(target_name)
                        carriers = self.self_owned_carriers[effect]
                        if resolved_target in carriers: carriers.remove(resolved_target)
                        carriers.append(resolved_target)
                        self._safe_assign_tag(effect, resolved_target)
                    else:
                        if (
                            effect in UNTAGGED_TARGET_DOTS
                            and self._is_player_entity(owner_caster)
                            and not self._is_player_entity(target_name)
                        ):
                            self.pending_untagged_dots[target_name].append((owner_caster, effect))
                        if not _is_ignored_tag(effect):
                            self._safe_assign_tag(effect, owner_caster)
                return

            cast_m = CAST_RE.match(content) if " lança " in content else None
            weapon_m = WEAPON_ATTACK_RE.match(content) if (cast_m is None and "ataca com sua arma" in content) else None
            if cast_m or weapon_m:
                self.is_combat_active = True
                self.combat_phase_started = True
                self.last_turn_owner = None
                self.active_aoe_effect.clear()
                self.last_damaged_ally = None
                raw_caster = (cast_m.group("caster") if cast_m else weapon_m.group("caster")).strip()
                caster = self._resolve_caster_owner(raw_caster)
                spell = cast_m.group("spell").strip() if cast_m else "Ataque com Arma"
                is_crit_cast = bool(cast_m.group("crit") if cast_m else weapon_m.group("crit"))
                is_ignored_turn_bonus = spell in IGNORED_TURN_BONUS_SPELLS
                self.last_cast_spell = None if is_ignored_turn_bonus else spell
                self.last_cast_is_crit = False if is_ignored_turn_bonus else is_crit_cast
                if not is_ignored_turn_bonus:
                    self._cast_seq += 1
                self.active_raw_caster = raw_caster
                self._last_hit_ctx = None
                self._pending_noncrit_cast = None

                if self._is_player_entity(caster) and not is_ignored_turn_bonus:
                    if is_crit_cast:
                        self.casts_total[caster] += 1
                        self.skill_casts_total[caster][spell] += 1
                        self.casts_crit[caster] += 1
                        self.skill_casts_crit[caster][spell] += 1
                    else:
                        # Skills ativas/utilitárias que não causam crítico (buffs, movimentação,
                        # geração de recursos) só entram no denominador se produzirem dano, cura ou armadura.
                        self._pending_noncrit_cast = (caster, spell, self._cast_seq)

                if raw_caster == caster:
                    if self.active_turn_owner and self.active_turn_owner != caster:
                        self.awaiting_new_turn_for[self.active_turn_owner] = True
                    self.active_turn_owner = caster
                    if self.awaiting_new_turn_for[caster]:
                        self.character_turn[caster] += 1
                        self.awaiting_new_turn_for[caster] = False
                elif raw_caster not in SRAM_DOUBLES and raw_caster not in ZOBAL_CLONES:
                    if self.active_turn_owner:
                        self.awaiting_new_turn_for[self.active_turn_owner] = True
                        self.active_turn_owner = None

                self.current_caster = caster
                if caster not in self.enemy_entities:
                    self.characters.add(caster)
                    if self._is_player_entity(caster):
                        self.current_combatants.add(caster)
                    if self._is_player_entity(caster) or self.is_ai_controlled.get(caster) is not True:
                        self.active_turn_actor = caster
                        self.active_turn_actor_seq += 1
                if not is_ignored_turn_bonus:
                    self._safe_assign_tag(spell, caster)
                self.version += 1
                return

            if "para o turno seguinte." in content and TURN_END_RE.search(content):
                self.combat_phase_started = True
                self.active_aoe_effect.clear()
                ended_owner = self.active_turn_owner or self.current_caster or self.last_damaged_ally
                self.last_damaged_ally = None
                if self.active_turn_owner:
                    if (
                        (self.active_raw_caster in SRAM_DOUBLES and self.character_class.get(self.active_turn_owner) == "4")
                        or (self.active_raw_caster in ZOBAL_CLONES and self.character_class.get(self.active_turn_owner) == "14")
                    ):
                        self.active_raw_caster = self.active_turn_owner
                        self.current_caster = self.active_turn_owner
                        self.last_cast_spell = None
                        self.version += 1
                        return
                    self.awaiting_new_turn_for[self.active_turn_owner] = True
                self.last_turn_owner = (
                    ended_owner
                    if (ended_owner and self._is_player_entity(ended_owner))
                    else None
                )
                self.current_caster = None
                self.active_turn_owner = None
                self.active_raw_caster = None
                self.last_cast_spell = None
                self.last_cast_is_crit = False
                self._last_hit_ctx = None
                self._pending_noncrit_cast = None
                self.version += 1
                return

            leave_m = LEAVE_BATTLE_RE.match(content) if "abandonou a batalha!" in content else None
            if leave_m:
                who = leave_m.group("who").strip()
                pending_owners = self.pending_untagged_dots.get(who)
                if pending_owners:
                    pending_owners.pop(0)
                    if not pending_owners:
                        self.pending_untagged_dots.pop(who, None)
                ign_q = self.pending_ignored_untagged_dots.get(who)
                if ign_q:
                    ign_q.pop(0)
                    if not ign_q:
                        self.pending_ignored_untagged_dots.pop(who, None)
                return

            block_m = BLOCK_RE.match(content) if " Bloqueio" in content else None
            if block_m:
                self.last_blocker = block_m.group("who").strip()
                return

            glyph_m = GLYPH_RE.match(content) if ("Coloca " in content and self.current_caster) else None
            if glyph_m:
                effect = glyph_m.group("effect").strip()
                owner_caster = self._resolve_caster_owner(self.current_caster)
                self._safe_assign_tag(effect, owner_caster)
                self.last_placed_glyph[owner_caster] = effect
                if self._is_player_entity(owner_caster):
                    self.last_glyph_owner = owner_caster
                self.version += 1
                return

# ============================== THREADS =================================

class CustomHotkeyManager:
    """
    Gerenciador de atalho global com 3 camadas de confiabilidade no Windows:
      1. Win32 RegisterHotKey nativo (com MOD_NOREPEAT) em thread dedicada — imune a tecla presa
         e a timeouts de hook WH_KEYBOARD_LL da biblioteca keyboard.
      2. Fallback automático via GetAsyncKeyState (borda de subida) caso outro app já tenha
         registrado o mesmo atalho no Windows — lê o estado físico real das teclas sem travar.
      3. Fallback para keyboard.add_hotkey para combinações não mapeadas ou sistemas não-Windows.
    Inclui debounce de 300ms para impedir disparo duplo ao segurar o atalho.
    """

    _MOD_MAP = {
        "alt": 0x0001,
        "ctrl": 0x0002, "control": 0x0002,
        "shift": 0x0004,
        "win": 0x0008, "windows": 0x0008, "super": 0x0008,
    }
    _SPECIAL_VK = {
        "esc": 0x1B, "escape": 0x1B, "tab": 0x09, "space": 0x20, "enter": 0x0D, "return": 0x0D,
        "backspace": 0x08, "insert": 0x2D, "ins": 0x2D, "delete": 0x2E, "del": 0x2E,
        "home": 0x24, "end": 0x23, "page up": 0x21, "pageup": 0x21, "pgup": 0x21,
        "page down": 0x22, "pagedown": 0x22, "pgdn": 0x22,
        "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
        "pause": 0x13, "scroll lock": 0x91, "num lock": 0x90, "caps lock": 0x14,
        "print screen": 0x2C, "prtsc": 0x2C,
        "-": 0xBD, "=": 0xBB, "[": 0xDB, "]": 0xDD, ";": 0xBA, "'": 0xDE,
        ",": 0xBC, ".": 0xBE, "/": 0xBF, "\\": 0xDC, "`": 0xC0,
    }

    def __init__(self, callback):
        self.callback = callback
        self.current_hotkey = None
        self._lock = threading.Lock()
        self._last_fire_ts = 0.0
        self._debounce_s = 0.30
        self._stop_event = None
        self._worker_thread = None
        self._worker_tid = None
        self._kb_registered = False

    @classmethod
    def parse_win32_hotkey(cls, hotkey_str: str):
        """Converte string como 'ctrl+f12' em (mods_bitmask, vk_code) ou (None, None)."""
        if not hotkey_str:
            return None, None
        parts = [p.strip().lower() for p in str(hotkey_str).split("+") if p.strip()]
        if not parts:
            return None, None
        mods = 0
        main_keys = []
        for p in parts:
            if p in cls._MOD_MAP:
                mods |= cls._MOD_MAP[p]
            else:
                main_keys.append(p)
        if len(main_keys) != 1:
            return None, None
        key = main_keys[0]
        vk = None
        if key.startswith("f") and key[1:].isdigit():
            fnum = int(key[1:])
            if 1 <= fnum <= 24:
                vk = 0x70 + (fnum - 1)
        elif len(key) == 1 and "a" <= key <= "z":
            vk = ord(key.upper())
        elif len(key) == 1 and "0" <= key <= "9":
            vk = ord(key)
        elif key.startswith("num ") and len(key) == 5 and key[4].isdigit():
            vk = 0x60 + int(key[4])
        else:
            vk = cls._SPECIAL_VK.get(key)
        if vk is None:
            return None, None
        return mods, vk

    def _fire_debounced(self):
        now = time.monotonic()
        with self._lock:
            if (now - self._last_fire_ts) < self._debounce_s:
                return
            self._last_fire_ts = now
        try:
            self.callback()
        except Exception:
            pass

    def stop(self):
        if self._stop_event is not None:
            self._stop_event.set()
        if sys.platform == "win32" and self._worker_tid:
            try:
                WM_QUIT = 0x0012
                u32 = ctypes.windll.user32
                u32.PostThreadMessageW.argtypes = [ctypes.c_uint32, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
                u32.PostThreadMessageW.restype = ctypes.c_int
                u32.PostThreadMessageW(int(self._worker_tid), WM_QUIT, 0, 0)
            except Exception:
                pass
        if self._worker_thread is not None and self._worker_thread.is_alive():
            try:
                self._worker_thread.join(timeout=0.5)
            except Exception:
                pass
        self._worker_thread = None
        self._worker_tid = None
        self._stop_event = None
        if self._kb_registered and self.current_hotkey:
            try:
                keyboard.remove_hotkey(self.current_hotkey)
            except Exception:
                pass
            self._kb_registered = False

    def _win32_hotkey_loop(self, mods: int, vk: int, stop_ev: threading.Event):
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        self._worker_tid = kernel32.GetCurrentThreadId()

        class _MSG(ctypes.Structure):
            _fields_ = [
                ("hwnd", ctypes.c_void_p),
                ("message", ctypes.c_uint),
                ("wParam", ctypes.c_size_t),
                ("lParam", ctypes.c_ssize_t),
                ("time", ctypes.c_uint32),
                ("pt_x", ctypes.c_long),
                ("pt_y", ctypes.c_long),
            ]

        HOTKEY_ID = 1
        MOD_NOREPEAT = 0x4000
        WM_HOTKEY = 0x0312

        kernel32.GetCurrentThreadId.argtypes = []
        kernel32.GetCurrentThreadId.restype = ctypes.c_uint32
        self._worker_tid = kernel32.GetCurrentThreadId()
        user32.RegisterHotKey.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint, ctypes.c_uint]
        user32.RegisterHotKey.restype = ctypes.c_int
        user32.UnregisterHotKey.argtypes = [ctypes.c_void_p, ctypes.c_int]
        user32.UnregisterHotKey.restype = ctypes.c_int
        user32.PeekMessageW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_uint]
        user32.PeekMessageW.restype = ctypes.c_int
        user32.GetMessageW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint]
        user32.GetMessageW.restype = ctypes.c_int

        # Força criação da fila de mensagens antes de registrar o hotkey
        msg = _MSG()
        user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)

        registered = bool(user32.RegisterHotKey(None, HOTKEY_ID, mods | MOD_NOREPEAT, vk))
        if registered:
            try:
                while not stop_ev.is_set():
                    res = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                    if res <= 0 or stop_ev.is_set():
                        break
                    if msg.message == WM_HOTKEY and msg.wParam == HOTKEY_ID:
                        self._fire_debounced()
            finally:
                try:
                    user32.UnregisterHotKey(None, HOTKEY_ID)
                except Exception:
                    pass
            return

        # Fallback Win32: leitura direta do estado físico via GetAsyncKeyState (nunca trava tecla presa)
        user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
        user32.GetAsyncKeyState.restype = ctypes.c_short
        mod_checks = []
        if mods & 0x0002: mod_checks.append((0x11,))          # VK_CONTROL
        if mods & 0x0001: mod_checks.append((0x12,))          # VK_MENU (Alt)
        if mods & 0x0004: mod_checks.append((0x10,))          # VK_SHIFT
        if mods & 0x0008: mod_checks.append((0x5B, 0x5C))     # VK_LWIN / VK_RWIN

        was_combo_down = False
        while not stop_ev.is_set():
            key_down = bool(user32.GetAsyncKeyState(vk) & 0x8000)
            mods_ok = True
            if key_down:
                for vk_opts in mod_checks:
                    if not any(bool(user32.GetAsyncKeyState(m_vk) & 0x8000) for m_vk in vk_opts):
                        mods_ok = False
                        break
            combo_down = key_down and mods_ok
            if combo_down and not was_combo_down:
                self._fire_debounced()
            was_combo_down = combo_down
            stop_ev.wait(0.05)

    def update_hotkey(self, new_hotkey):
        self.stop()
        self.current_hotkey = (new_hotkey or "").strip().lower()
        if not self.current_hotkey:
            return

        if sys.platform == "win32":
            mods, vk = self.parse_win32_hotkey(self.current_hotkey)
            if vk is not None:
                stop_ev = threading.Event()
                self._stop_event = stop_ev
                t = threading.Thread(
                    target=self._win32_hotkey_loop,
                    args=(mods, vk, stop_ev),
                    daemon=True
                )
                self._worker_thread = t
                t.start()
                return

        try:
            keyboard.add_hotkey(self.current_hotkey, self._fire_debounced, suppress=False)
            self._kb_registered = True
        except Exception:
            self._kb_registered = False

class Win32TrayIcon:
    """
    Ícone nativo na Bandeja do Sistema (área de notificação do Windows) usando apenas Win32 ctypes.
    Zero dependências externas; funciona no .py e no executável PyInstaller sem alterar o forja.bat.
    Oferece menu de botão direito (Configurações, Alternar Modo, Click-through e Fechar) e
    remove o ícone automaticamente ao encerrar o processo.
    """

    _WM_TRAY = 0x0400 + 20   # WM_USER + 20
    _WM_DESTROY = 0x0002
    _WM_CLOSE = 0x0010
    _WM_NULL = 0x0000
    _WM_COMMAND = 0x0111
    _WM_LBUTTONDBLCLK = 0x0203
    _WM_RBUTTONUP = 0x0205

    _NIM_ADD = 0x00000000
    _NIM_DELETE = 0x00000002
    _NIF_MESSAGE = 0x00000001
    _NIF_ICON = 0x00000002
    _NIF_TIP = 0x00000004

    _ID_SETTINGS = 1001
    _ID_TOGGLE_MODE = 1002
    _ID_TOGGLE_CT = 1003
    _ID_QUIT = 1004
    _ID_DASHBOARD = 1005

    def __init__(self, tooltip: str, icon_path: str, on_action):
        self.tooltip = str(tooltip or "Wakfu Damage Meter")[:127]
        self.icon_path = icon_path
        self.on_action = on_action
        self._available = (sys.platform == "win32")
        self._thread = None
        self._hwnd = None
        self._hicon = None
        self._icon_owned = False
        self._icon_added = False
        self._stop_requested = threading.Event()
        self._lock = threading.Lock()
        self._wndproc_ref = None
        self._wm_taskbar_created = 0
        self._nid = None

    def start(self):
        if not self._available or (self._thread and self._thread.is_alive()):
            return
        self._stop_requested.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_requested.set()
        if not self._available:
            return
        with self._lock:
            hwnd = self._hwnd
            nid = self._nid
            added = self._icon_added
            self._icon_added = False
        if added and nid is not None:
            try:
                shell32 = ctypes.windll.shell32
                shell32.Shell_NotifyIconW.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
                shell32.Shell_NotifyIconW.restype = ctypes.c_int
                shell32.Shell_NotifyIconW(self._NIM_DELETE, ctypes.byref(nid))
            except Exception:
                pass
        if hwnd:
            try:
                user32 = ctypes.windll.user32
                user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
                user32.PostMessageW.restype = ctypes.c_int
                user32.PostMessageW(hwnd, self._WM_CLOSE, 0, 0)
            except Exception:
                pass
        if self._thread and self._thread.is_alive() and threading.current_thread() is not self._thread:
            try:
                self._thread.join(timeout=0.35)
            except Exception:
                pass

    def _run_loop(self):
        try:
            user32 = ctypes.windll.user32
            shell32 = ctypes.windll.shell32
            kernel32 = ctypes.windll.kernel32

            WNDPROC = ctypes.WINFUNCTYPE(
                ctypes.c_ssize_t, ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t
            )

            class _WNDCLASSW(ctypes.Structure):
                _fields_ = [
                    ("style", ctypes.c_uint),
                    ("lpfnWndProc", WNDPROC),
                    ("cbClsExtra", ctypes.c_int),
                    ("cbWndExtra", ctypes.c_int),
                    ("hInstance", ctypes.c_void_p),
                    ("hIcon", ctypes.c_void_p),
                    ("hCursor", ctypes.c_void_p),
                    ("hbrBackground", ctypes.c_void_p),
                    ("lpszMenuName", ctypes.c_wchar_p),
                    ("lpszClassName", ctypes.c_wchar_p),
                ]

            class _NOTIFYICONDATAW(ctypes.Structure):
                _fields_ = [
                    ("cbSize", ctypes.c_uint32),
                    ("hWnd", ctypes.c_void_p),
                    ("uID", ctypes.c_uint32),
                    ("uFlags", ctypes.c_uint32),
                    ("uCallbackMessage", ctypes.c_uint32),
                    ("hIcon", ctypes.c_void_p),
                    ("szTip", ctypes.c_wchar * 128),
                    ("dwState", ctypes.c_uint32),
                    ("dwStateMask", ctypes.c_uint32),
                    ("szInfo", ctypes.c_wchar * 256),
                    ("uTimeoutOrVersion", ctypes.c_uint32),
                    ("szInfoTitle", ctypes.c_wchar * 64),
                    ("dwInfoFlags", ctypes.c_uint32),
                    ("guidItem", ctypes.c_ubyte * 16),
                    ("hBalloonIcon", ctypes.c_void_p),
                ]

            class _POINT(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

            class _MSG(ctypes.Structure):
                _fields_ = [
                    ("hwnd", ctypes.c_void_p),
                    ("message", ctypes.c_uint),
                    ("wParam", ctypes.c_size_t),
                    ("lParam", ctypes.c_ssize_t),
                    ("time", ctypes.c_uint32),
                    ("pt_x", ctypes.c_long),
                    ("pt_y", ctypes.c_long),
                ]

            kernel32.GetModuleHandleW.argtypes = [ctypes.c_wchar_p]
            kernel32.GetModuleHandleW.restype = ctypes.c_void_p

            user32.RegisterClassW.argtypes = [ctypes.c_void_p]
            user32.RegisterClassW.restype = ctypes.c_uint16
            user32.CreateWindowExW.argtypes = [
                ctypes.c_uint32, ctypes.c_wchar_p, ctypes.c_wchar_p, ctypes.c_uint32,
                ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p
            ]
            user32.CreateWindowExW.restype = ctypes.c_void_p
            user32.DefWindowProcW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
            user32.DefWindowProcW.restype = ctypes.c_ssize_t
            user32.DestroyWindow.argtypes = [ctypes.c_void_p]
            user32.DestroyWindow.restype = ctypes.c_int
            user32.PostQuitMessage.argtypes = [ctypes.c_int]
            user32.PostQuitMessage.restype = None
            user32.GetMessageW.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint]
            user32.GetMessageW.restype = ctypes.c_int
            user32.TranslateMessage.argtypes = [ctypes.c_void_p]
            user32.TranslateMessage.restype = ctypes.c_int
            user32.DispatchMessageW.argtypes = [ctypes.c_void_p]
            user32.DispatchMessageW.restype = ctypes.c_ssize_t
            user32.LoadImageW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_int, ctypes.c_int, ctypes.c_uint]
            user32.LoadImageW.restype = ctypes.c_void_p
            user32.LoadIconW.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
            user32.LoadIconW.restype = ctypes.c_void_p
            user32.DestroyIcon.argtypes = [ctypes.c_void_p]
            user32.DestroyIcon.restype = ctypes.c_int
            user32.CreatePopupMenu.argtypes = []
            user32.CreatePopupMenu.restype = ctypes.c_void_p
            user32.AppendMenuW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_wchar_p]
            user32.AppendMenuW.restype = ctypes.c_int
            user32.TrackPopupMenu.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
            user32.TrackPopupMenu.restype = ctypes.c_int
            user32.DestroyMenu.argtypes = [ctypes.c_void_p]
            user32.DestroyMenu.restype = ctypes.c_int
            user32.GetCursorPos.argtypes = [ctypes.c_void_p]
            user32.GetCursorPos.restype = ctypes.c_int
            user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
            user32.SetForegroundWindow.restype = ctypes.c_int
            user32.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_size_t, ctypes.c_ssize_t]
            user32.PostMessageW.restype = ctypes.c_int
            user32.RegisterWindowMessageW.argtypes = [ctypes.c_wchar_p]
            user32.RegisterWindowMessageW.restype = ctypes.c_uint
            shell32.Shell_NotifyIconW.argtypes = [ctypes.c_uint32, ctypes.c_void_p]
            shell32.Shell_NotifyIconW.restype = ctypes.c_int

            self._wm_taskbar_created = user32.RegisterWindowMessageW("TaskbarCreated")

            def _show_tray_menu(hwnd_val):
                hmenu = user32.CreatePopupMenu()
                if not hmenu:
                    return
                try:
                    MF_STRING = 0x0000
                    MF_SEPARATOR = 0x0800
                    TPM_RIGHTBUTTON = 0x0002
                    TPM_RETURNCMD = 0x0100
                    TPM_NONOTIFY = 0x0080
                    user32.AppendMenuW(hmenu, MF_STRING, self._ID_DASHBOARD, "Abrir Dashboard")
                    user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
                    user32.AppendMenuW(hmenu, MF_STRING, self._ID_SETTINGS, "Configurações")
                    user32.AppendMenuW(hmenu, MF_STRING, self._ID_TOGGLE_MODE, "Alternar Modo (Padrão / Foco)")
                    user32.AppendMenuW(hmenu, MF_STRING, self._ID_TOGGLE_CT, "Alternar Click-through")
                    user32.AppendMenuW(hmenu, MF_SEPARATOR, 0, None)
                    user32.AppendMenuW(hmenu, MF_STRING, self._ID_QUIT, "Fechar")

                    pt = _POINT()
                    user32.GetCursorPos(ctypes.byref(pt))
                    user32.SetForegroundWindow(hwnd_val)
                    cmd_id = user32.TrackPopupMenu(
                        hmenu, TPM_RIGHTBUTTON | TPM_RETURNCMD | TPM_NONOTIFY,
                        pt.x, pt.y, 0, hwnd_val, None
                    )
                    user32.PostMessageW(hwnd_val, self._WM_NULL, 0, 0)

                    if cmd_id == self._ID_DASHBOARD and self.on_action:
                        self.on_action("dashboard")
                    elif cmd_id == self._ID_SETTINGS and self.on_action:
                        self.on_action("settings")
                    elif cmd_id == self._ID_TOGGLE_MODE and self.on_action:
                        self.on_action("toggle_mode")
                    elif cmd_id == self._ID_TOGGLE_CT and self.on_action:
                        self.on_action("toggle_clickthrough")
                    elif cmd_id == self._ID_QUIT and self.on_action:
                        self.on_action("quit")
                finally:
                    user32.DestroyMenu(hmenu)

            def _wnd_proc(hwnd_val, msg_id, wparam, lparam):
                if msg_id == self._WM_TRAY:
                    ev = int(lparam) & 0xFFFF
                    if ev == self._WM_RBUTTONUP:
                        _show_tray_menu(hwnd_val)
                        return 0
                    if ev == self._WM_LBUTTONDBLCLK:
                        if self.on_action:
                            self.on_action("settings")
                        return 0
                elif self._wm_taskbar_created and msg_id == self._wm_taskbar_created:
                    with self._lock:
                        nid_cur = self._nid
                    if nid_cur is not None and not self._stop_requested.is_set():
                        shell32.Shell_NotifyIconW(self._NIM_ADD, ctypes.byref(nid_cur))
                        with self._lock:
                            self._icon_added = True
                    return 0
                elif msg_id == self._WM_CLOSE:
                    user32.DestroyWindow(hwnd_val)
                    return 0
                elif msg_id == self._WM_DESTROY:
                    user32.PostQuitMessage(0)
                    return 0
                return user32.DefWindowProcW(hwnd_val, msg_id, wparam, lparam)

            self._wndproc_ref = WNDPROC(_wnd_proc)
            hinst = kernel32.GetModuleHandleW(None)
            cls_name = f"WakfuDamageMeterTray_{os.getpid()}"

            wc = _WNDCLASSW()
            wc.lpfnWndProc = self._wndproc_ref
            wc.hInstance = hinst
            wc.lpszClassName = cls_name
            user32.RegisterClassW(ctypes.byref(wc))

            hwnd = user32.CreateWindowExW(
                0, cls_name, "WakfuDamageMeterTray", 0,
                0, 0, 0, 0, None, None, hinst, None
            )
            if not hwnd:
                return

            hicon = None
            icon_owned = False
            if self.icon_path and os.path.isfile(self.icon_path):
                IMAGE_ICON = 1
                LR_LOADFROMFILE = 0x0010
                hicon = user32.LoadImageW(None, self.icon_path, IMAGE_ICON, 16, 16, LR_LOADFROMFILE)
                if hicon:
                    icon_owned = True
            if not hicon:
                hicon = user32.LoadIconW(None, ctypes.c_void_p(32512))  # IDI_APPLICATION

            nid = _NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(_NOTIFYICONDATAW)
            nid.hWnd = hwnd
            nid.uID = 1
            nid.uFlags = self._NIF_MESSAGE | self._NIF_ICON | self._NIF_TIP
            nid.uCallbackMessage = self._WM_TRAY
            nid.hIcon = hicon
            nid.szTip = self.tooltip

            with self._lock:
                self._hwnd = hwnd
                self._hicon = hicon
                self._icon_owned = icon_owned
                self._nid = nid

            if not self._stop_requested.is_set():
                ok = shell32.Shell_NotifyIconW(self._NIM_ADD, ctypes.byref(nid))
                with self._lock:
                    self._icon_added = bool(ok)

            msg = _MSG()
            while not self._stop_requested.is_set():
                res = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if res <= 0:
                    break
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception:
            pass
        finally:
            try:
                with self._lock:
                    nid_f = self._nid
                    added_f = self._icon_added
                    hicon_f = self._hicon
                    owned_f = self._icon_owned
                    self._icon_added = False
                    self._hwnd = None
                    self._hicon = None
                    self._icon_owned = False
                if added_f and nid_f is not None:
                    ctypes.windll.shell32.Shell_NotifyIconW(self._NIM_DELETE, ctypes.byref(nid_f))
                if owned_f and hicon_f:
                    ctypes.windll.user32.DestroyIcon(hicon_f)
            except Exception:
                pass


class LogTailer(threading.Thread):
    def __init__(self, state: FightState, path_getter):
        super().__init__(daemon=True)
        self.state = state
        self.path_getter = path_getter
        self._stop_flag = threading.Event()
        self._file_obj = None
        self._current_file_path = None
        self._file_id = None
        self._byte_offset = 0
        self._line_buffer = b""
        self._is_first_open = True
        self._reparse_requested = threading.Event()

    def stop(self): self._stop_flag.set()
    def request_reparse(self): self._reparse_requested.set()

    def _open_log_shared(self, filepath: str):
        if sys.platform == "win32":
            try:
                import msvcrt
                kernel32 = ctypes.windll.kernel32
                GENERIC_READ = 0x80000000
                FILE_SHARE_READ = 0x00000001
                FILE_SHARE_WRITE = 0x00000002
                FILE_SHARE_DELETE = 0x00000004
                OPEN_EXISTING = 3
                FILE_ATTRIBUTE_NORMAL = 0x00000080
                INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

                kernel32.CreateFileW.argtypes = [
                    ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_uint32,
                    ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_void_p
                ]
                kernel32.CreateFileW.restype = ctypes.c_void_p
                handle = kernel32.CreateFileW(
                    filepath,
                    GENERIC_READ,
                    FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE,
                    None,
                    OPEN_EXISTING,
                    FILE_ATTRIBUTE_NORMAL,
                    None
                )
                if handle is not None and handle != INVALID_HANDLE_VALUE:
                    fd = msvcrt.open_osfhandle(handle, os.O_RDONLY | os.O_BINARY)
                    return os.fdopen(fd, "rb")
            except Exception:
                pass
        return open(filepath, "rb")

    def _get_file_identity(self, filepath: str):
        try:
            st = os.stat(filepath)
            return (st.st_dev, st.st_ino), st.st_size
        except OSError:
            return None, None

    def _consume_bytes(self, raw_bytes: bytes, flush_incomplete: bool = False):
        if not raw_bytes and not (flush_incomplete and self._line_buffer):
            return
        data = self._line_buffer + raw_bytes
        if flush_incomplete:
            self._line_buffer = b""
            complete = data
        else:
            last_nl = data.rfind(b"\n")
            if last_nl == -1:
                self._line_buffer = data
                return
            complete = data[:last_nl + 1]
            self._line_buffer = data[last_nl + 1:]

        process_line = self.state.process_line
        for line in complete.decode("utf-8", errors="replace").splitlines():
            process_line(line)

    def _resolve_log_file(self, path: str):
        return resolve_wakfu_log_file(path)

    def _fast_binary_fl_scan(self, filepath: str, max_offset: int = None):
        try:
            with open(filepath, "rb") as bf:
                chunk_size = 1048576
                overlap = b""
                bytes_read = 0
                while True:
                    if max_offset is not None and bytes_read >= max_offset:
                        break
                    to_read = chunk_size if max_offset is None else min(chunk_size, max_offset - bytes_read)
                    chunk = bf.read(to_read)
                    if not chunk:
                        break
                    bytes_read += len(chunk)
                    data = overlap + chunk
                    last_nl = data.rfind(b"\n")
                    if last_nl != -1:
                        searchable = data[:last_nl]
                        overlap = data[last_nl + 1:]
                    else:
                        searchable = data
                        overlap = b""
                    if b"[_FL_]" in searchable:
                        for match in FL_BYTES_RE.finditer(searchable):
                            line_str = match.group(0).decode("utf-8", errors="replace")
                            self.state.register_fl_line(line_str)
        except Exception:
            pass

    def _scan_backup_logs_for_classes(self, target_file: str):
        log_dir = os.path.dirname(target_file)
        if not os.path.isdir(log_dir):
            return []
        rotated = [
            f for f in glob.glob(os.path.join(log_dir, "wakfu*.log"))
            if os.path.abspath(f) != os.path.abspath(target_file)
            and not os.path.basename(f).lower().startswith(("wakfu_chat", "wakfu_animation"))
        ]
        rotated.sort(key=os.path.getmtime)
        prev_tail_lines = []
        for r_file in rotated[-5:]:
            self._fast_binary_fl_scan(r_file)
        if rotated:
            newest_backup = rotated[-1]
            try:
                with open(newest_backup, "rb") as bf:
                    bf.seek(0, 2)
                    bsize = bf.tell()
                    boff = max(0, bsize - 524288)
                    bf.seek(boff)
                    if boff > 0:
                        bf.readline()
                    prev_tail_lines = bf.read().decode("utf-8", errors="replace").splitlines(True)
            except Exception:
                pass
        return prev_tail_lines

    def run(self):
        while not self._stop_flag.is_set():
            try:
                configured_path = self.path_getter()
                if self._reparse_requested.is_set():
                    if self._file_obj:
                        try: self._file_obj.close()
                        except Exception: pass
                    self._file_obj = None
                    self._current_file_path = None
                    self._file_id = None
                    self._byte_offset = 0
                    self._line_buffer = b""
                    self._is_first_open = True
                    self._reparse_requested.clear()

                if self._file_obj is not None and self._current_file_path:
                    desired_file = self._resolve_log_file(configured_path)
                    if desired_file and os.path.abspath(desired_file).lower() != os.path.abspath(self._current_file_path).lower():
                        try: self._file_obj.close()
                        except Exception: pass
                        self._file_obj = None
                        self._current_file_path = None
                        self._file_id = None
                        self._byte_offset = 0
                        self._line_buffer = b""
                        self._is_first_open = True

                if self._file_obj is None:
                    target_file = self._resolve_log_file(configured_path)
                    if target_file is None or not os.path.exists(target_file):
                        self._stop_flag.wait(POLL_INTERVAL_SECONDS)
                        continue

                    try:
                        self._file_obj = self._open_log_shared(target_file)
                    except PermissionError:
                        self._stop_flag.wait(POLL_INTERVAL_SECONDS)
                        continue

                    self._current_file_path = target_file
                    self._file_id, file_size = self._get_file_identity(target_file)
                    if file_size is None:
                        file_size = 0
                    self._line_buffer = b""

                    if self._is_first_open:
                        self._is_first_open = False
                        prev_lines = self._scan_backup_logs_for_classes(target_file)

                        scan_window = 2097152
                        scan_offset = max(0, file_size - scan_window)

                        if scan_offset > 0:
                            self._fast_binary_fl_scan(target_file, max_offset=scan_offset)
                            self._file_obj.seek(scan_offset)
                            self._file_obj.readline()
                            raw_recent = self._file_obj.read()
                            self._byte_offset = self._file_obj.tell()
                            recent_lines = raw_recent.decode("utf-8", errors="replace").splitlines(True)
                        else:
                            self._file_obj.seek(0)
                            raw_recent = self._file_obj.read()
                            self._byte_offset = self._file_obj.tell()
                            recent_lines = prev_lines + raw_recent.decode("utf-8", errors="replace").splitlines(True)

                        self.state.prescan_lines(recent_lines)
                    else:
                        self._file_obj.seek(0)
                        self._byte_offset = 0

                try:
                    self._file_obj.seek(self._byte_offset)
                    chunk = self._file_obj.read()
                    if chunk:
                        self._byte_offset += len(chunk)
                        self._consume_bytes(chunk, flush_incomplete=False)

                    if self._current_file_path:
                        new_id, disk_size = self._get_file_identity(self._current_file_path)
                        rotated = (
                            new_id is None
                            or (self._file_id is not None and new_id != self._file_id)
                            or (disk_size is not None and disk_size < self._byte_offset)
                        )
                        if rotated:
                            # Drena qualquer resto escrito no arquivo antigo antes da rotação
                            try:
                                self._file_obj.seek(self._byte_offset)
                                tail_rest = self._file_obj.read()
                                if tail_rest:
                                    self._consume_bytes(tail_rest, flush_incomplete=True)
                                elif self._line_buffer:
                                    self._consume_bytes(b"", flush_incomplete=True)
                            except Exception:
                                pass
                            try: self._file_obj.close()
                            except Exception: pass
                            self._file_obj = None
                            self._file_id = None
                            self._byte_offset = 0
                            self._line_buffer = b""
                            continue
                except PermissionError:
                    pass
                except Exception:
                    if self._file_obj:
                        try: self._file_obj.close()
                        except Exception: pass
                    self._file_obj = None
                    self._file_id = None
                    self._byte_offset = 0
                    self._line_buffer = b""

                self._stop_flag.wait(POLL_INTERVAL_SECONDS)
            except Exception:
                self._stop_flag.wait(POLL_INTERVAL_SECONDS)

# ============================== APLICAÇÃO PRINCIPAL ==============================

class OverlayApp:
    def __init__(self):
        self.app_x = 200
        self.app_y = 50

        self.root = tk.Tk()
        self.root.title(f"Wakfu Damage Meter v{APP_VERSION}")
        self.root.overrideredirect(True)
        self.root.config(bg=CHROMA_KEY)
        self.root.attributes("-transparentcolor", CHROMA_KEY)
        self.root.attributes("-topmost", True)

        self.bg_window = tk.Toplevel(self.root)
        self.bg_window.overrideredirect(True)
        self.bg_window.config(bg=COLOR_BODY)
        self.bg_window.attributes("-topmost", True)

        self.details_root = tk.Toplevel(self.root)
        self.details_root.overrideredirect(True)
        self.details_root.config(bg=CHROMA_KEY)
        self.details_root.attributes("-transparentcolor", CHROMA_KEY)
        self.details_root.attributes("-topmost", True)

        self.details_bg = tk.Toplevel(self.root)
        self.details_bg.overrideredirect(True)
        self.details_bg.config(bg=COLOR_BODY)
        self.details_bg.attributes("-topmost", True)

        for _w_close in (self.root, self.bg_window, self.details_root, self.details_bg):
            try:
                _w_close.protocol("WM_DELETE_WINDOW", self._quit_app)
            except Exception:
                pass

        icon_path = self._resource_path("icone.ico")
        if os.path.exists(icon_path):
            try:
                self.root.iconbitmap(icon_path)
            except Exception: pass

        self.settings_window = None
        self._modal_dialog_open = False
        self._popup_menu_open = False
        self._settings_dropdown_win = None

        self.show_details = False
        self.roster = set()
        self.included_chars = set()
        self.display_mode = "classic"
        self.mono_target_char = ""
        self.mono_auto_switch = False
        self.mono_skills_only = False
        self.mono_hero_chars = set()
        self.mono_party_rail_enabled = False
        self.mono_party_rail_x = None
        self.mono_party_rail_y = None
        self.classic_scale_percent = 100
        self.classic_turn_cards_enabled = False
        self.classic_turn_cards_layout = "grouped"
        self.classic_turns_x = None
        self.classic_turns_y = None
        self.classic_turn2_x = None
        self.classic_turn2_y = None
        self.classic_turns_scale_percent = 100
        self.mono_scale_percent = 100
        self.mono_header_scale_percent = 100
        self.mono_cards_scale_percent = 100
        self.mono_party_rail_scale_percent = 100
        self.update_available_version = None
        self.mono_x = None
        self.mono_y = None
        self.mono_records = {}
        self.mono_overlay = None
        self.classic_turns_overlay = None

        self._sync_windows(self.app_x, self.app_y)

        self.pending_fight_start = False
        self.pending_clickthrough_toggle = False
        self.pending_config_save = False
        self._pending_tray_actions = deque()
        self._quitting = False
        self.tray_icon = None

        self.state = FightState(
            whitelist_getter=lambda: self.included_chars,
            on_class_discovered=self._request_config_save
        )
        self.state.on_fight_end_callback = self._on_fight_end
        self.state.on_fight_start_callback = self._trigger_fight_start

        try:
            self.combat_store = CombatHistoryStore(os.path.join(BASE_DIR, HISTORY_DB_FILENAME))
        except Exception:
            self.combat_store = None

        self._last_state_hash = None
        self._last_fast_ui_key = None
        self._last_display_order = None
        self._last_saved_config_json = None
        self._topmost_tick = 0
        self._overlays_yielded_to_dashboard = False
        self.clickthrough = False

        self.view_last_fight = False
        self.selected_char = None
        self.details_scroll_y = 0
        self.max_scroll = 0
        self.details_auto_scroll = True

        self.details_bg.withdraw()
        self.details_root.withdraw()

        self.log_path_var = tk.StringVar(value=DEFAULT_LOG_PATH)
        self.mode_var = tk.StringVar(value="Dano")
        self.classic_opacity_percent = 10
        self.opacity_var = tk.IntVar(value=10)
        self.classic_scale_var = tk.IntVar(value=100)
        self.classic_turns_scale_var = tk.IntVar(value=100)
        self.mono_scale_var = tk.IntVar(value=100)
        self.mono_header_scale_var = tk.IntVar(value=100)
        self.mono_cards_scale_var = tk.IntVar(value=100)
        self.mono_party_rail_scale_var = tk.IntVar(value=100)
        self.hotkey_var = tk.StringVar(value="ctrl+f12")
        self.dashboard_hotkey_var = tk.StringVar(value="ctrl+f11")

        self._avatar_cache = {}
        self._avatar_dir_index = {}
        self._rounded_mask_cache = {}
        self._active_card_avatars = []

        self._load_config()
        self._apply_opacity()

        self._rebuild_classic_scale_assets()

        self._build_unified_ui()
        self._sync_windows(self.app_x, self.app_y)
        self._start_drag_bindings()

        if HAS_MONOCONTA and MonoAccountOverlay is not None:
            self.mono_overlay = MonoAccountOverlay(
                root=self.root,
                base_dir=BASE_DIR,
                resource_resolver=self._resource_path,
                get_top_hwnd=self._get_top_hwnd,
                set_taskbar_visibility=self._set_taskbar_visibility,
                on_open_settings=self._open_settings,
                on_open_dashboard=self._open_dashboard,
                on_switch_to_classic=lambda: self._set_display_mode("classic"),
                on_quit=self._quit_app,
                on_position_changed=self._on_mono_position_changed,
                on_record_updated=self._on_mono_record_updated,
                get_selectable_chars=self._get_mono_selectable_chars,
                on_target_char_changed=self._on_mono_target_char_changed,
                on_auto_switch_changed=self._on_mono_auto_switch_changed,
                on_hero_chars_changed=self._on_mono_hero_chars_changed,
                find_avatar_file=self._find_avatar_file,
                on_party_rail_changed=self._on_mono_party_rail_changed,
                on_party_rail_position_changed=self._on_mono_party_rail_position_changed,
                on_skills_only_changed=self._on_mono_skills_only_changed,
                initial_x=self.mono_x,
                initial_y=self.mono_y,
                initial_records=self.mono_records,
                initial_auto_switch=self.mono_auto_switch,
                initial_hero_chars=self.mono_hero_chars,
                initial_party_rail_enabled=self.mono_party_rail_enabled,
                initial_party_rail_x=self.mono_party_rail_x,
                initial_party_rail_y=self.mono_party_rail_y,
                initial_skills_only=self.mono_skills_only,
                initial_scale_percent=self.mono_scale_percent,
                initial_header_scale_percent=self.mono_header_scale_percent,
                initial_cards_scale_percent=self.mono_cards_scale_percent,
                initial_party_rail_scale_percent=self.mono_party_rail_scale_percent
            )
            self.mono_overlay.set_target_char(self.mono_target_char)

        if HAS_MONOCONTA and ClassicTurnCardsOverlay is not None:
            shared_icons = self.mono_overlay.icon_manager if self.mono_overlay is not None else None
            self.classic_turns_overlay = ClassicTurnCardsOverlay(
                root=self.root,
                base_dir=BASE_DIR,
                resource_resolver=self._resource_path,
                get_top_hwnd=self._get_top_hwnd,
                set_taskbar_visibility=self._set_taskbar_visibility,
                on_position_changed=self._on_classic_turns_position_changed,
                on_prev_position_changed=self._on_classic_turn2_position_changed,
                on_quit=self._quit_app,
                icon_manager=shared_icons,
                initial_x=self.classic_turns_x,
                initial_y=self.classic_turns_y,
                initial_prev_x=self.classic_turn2_x,
                initial_prev_y=self.classic_turn2_y,
                initial_layout_mode=self.classic_turn_cards_layout,
                initial_scale_percent=self.classic_turns_scale_percent,
                initial_enabled=self.classic_turn_cards_enabled,
            )

        self.hotkey_manager = CustomHotkeyManager(callback=self._request_clickthrough_toggle)
        self.hotkey_manager.update_hotkey(self.hotkey_var.get())
        self.dashboard_hotkey_manager = CustomHotkeyManager(callback=self._request_open_dashboard)
        self.dashboard_hotkey_manager.update_hotkey(self.dashboard_hotkey_var.get())

        self.tray_icon = Win32TrayIcon(
            tooltip=f"Wakfu Damage Meter v{APP_VERSION}",
            icon_path=icon_path,
            on_action=self._on_tray_action
        )
        self.tray_icon.start()

        self.tailer = LogTailer(self.state, lambda: self.log_path_var.get())
        self.tailer.start()

        self.root.after(100, self._apply_window_region)
        self.root.after(150, self._apply_display_mode)
        self.root.after(200, self._refresh_loop)

        threading.Thread(target=self._check_for_updates, daemon=True).start()

    def _on_tray_action(self, action: str):
        self._pending_tray_actions.append(action)
        if action == "quit":
            # Garante encerramento definitivo mesmo se o loop do Tkinter estiver bloqueado
            def _watchdog_exit():
                time.sleep(1.5)
                os._exit(0)
            threading.Thread(target=_watchdog_exit, daemon=True).start()

    def _request_clickthrough_toggle(self):
        self.pending_clickthrough_toggle = True

    def _request_config_save(self):
        self.pending_config_save = True

    def _trigger_fight_start(self):
        self.pending_fight_start = True

    def _on_mono_position_changed(self, x: int, y: int):
        self.mono_x = int(x)
        self.mono_y = int(y)
        self._save_config()

    def _on_mono_record_updated(self, records_dict: dict):
        if isinstance(records_dict, dict):
            self.mono_records = {
                str(k): int(v) for k, v in records_dict.items()
                if isinstance(v, (int, float)) and int(v) > 0
            }
            self._save_config()

    def _get_mono_selectable_chars(self):
        snap = self.state.snapshot()
        cur_damage = snap.get("damage") or {}
        cur_has_dmg = any(sum(t.values()) > 0 for t in cur_damage.values())
        is_active = bool(snap.get("is_combat_active")) and not bool(snap.get("fight_ended"))

        if is_active or cur_has_dmg:
            data_ctx = snap
        elif snap.get("last_fight_data"):
            data_ctx = snap["last_fight_data"]
        else:
            data_ctx = snap

        active_roster = self._get_active_roster(data_ctx, full_snap=snap)
        dmg_map = data_ctx.get("damage") or {}
        combat_chars = sorted(
            active_roster,
            key=lambda c: (-sum((dmg_map.get(c) or {}).values()), c)
        )

        summons = set(snap.get("summon_owner", {}).keys()) | SPECIAL_SUMMON_NAMES
        ai_map = snap.get("is_ai_controlled", {})
        class_map = snap.get("character_class", {})
        known = (
            set(self.roster)
            | set(self.included_chars)
            | set(self.mono_records.keys())
            | set(self.mono_hero_chars)
        )
        for cname, breed in class_map.items():
            if cname not in summons and breed in CLASS_MAP and ai_map.get(cname) is False:
                known.add(cname)
        if self.mono_target_char:
            known.add(self.mono_target_char)

        other_chars = sorted(known - set(combat_chars))
        return combat_chars, other_chars

    def _on_mono_target_char_changed(self, char_name: str):
        cleaned = (char_name or "").strip()
        self.mono_target_char = cleaned
        settings_var = getattr(self, "_settings_mono_char_var", None)
        if settings_var is not None and self.settings_window and self.settings_window.winfo_exists():
            try:
                settings_var.set(cleaned)
            except Exception:
                pass
        if self.mono_overlay is not None:
            self.mono_overlay.set_target_char(cleaned)
            if self.display_mode == "monoconta":
                snap_now = self.state.snapshot()
                self.mono_overlay.update_from_snapshot(snap_now, active_roster_fn=self._get_active_roster)
        self._last_fast_ui_key = None
        self._save_config()

    def _on_mono_auto_switch_changed(self, enabled: bool):
        flag = bool(enabled)
        self.mono_auto_switch = flag
        self.mono_party_rail_enabled = flag
        if self.mono_overlay is not None:
            self.mono_overlay.set_auto_switch(flag)
            self.mono_overlay.set_party_rail_enabled(flag)
            if self.display_mode == "monoconta":
                snap_now = self.state.snapshot()
                self.mono_overlay.update_from_snapshot(snap_now, active_roster_fn=self._get_active_roster)
        sync_fn = getattr(self, "_settings_sync_mono_heroes_fn", None)
        if sync_fn and self.settings_window and self.settings_window.winfo_exists():
            try:
                sync_fn()
            except Exception:
                pass
        self._last_fast_ui_key = None
        self._save_config()

    def _on_mono_party_rail_changed(self, enabled: bool):
        flag = bool(enabled)
        self.mono_party_rail_enabled = flag
        if self.mono_overlay is not None:
            self.mono_overlay.set_party_rail_enabled(flag)
            if self.display_mode == "monoconta":
                snap_now = self.state.snapshot()
                self.mono_overlay.update_from_snapshot(snap_now, active_roster_fn=self._get_active_roster)
        self._last_fast_ui_key = None
        self._save_config()

    def _on_mono_party_rail_position_changed(self, x: int, y: int):
        self.mono_party_rail_x = int(x)
        self.mono_party_rail_y = int(y)
        self._save_config()

    def _on_mono_skills_only_changed(self, enabled: bool):
        flag = bool(enabled)
        self.mono_skills_only = flag
        if self.mono_overlay is not None:
            self.mono_overlay.set_skills_only(flag)
            if self.display_mode == "monoconta":
                snap_now = self.state.snapshot()
                self.mono_overlay.update_from_snapshot(snap_now, active_roster_fn=self._get_active_roster)
        sync_fn = getattr(self, "_settings_sync_mono_heroes_fn", None)
        if sync_fn and self.settings_window and self.settings_window.winfo_exists():
            try:
                sync_fn()
            except Exception:
                pass
        self._last_fast_ui_key = None
        self._save_config()

    @staticmethod
    def _clamp_scale_percent(val) -> int:
        try:
            iv = int(round(float(val) / 5.0) * 5)
        except (ValueError, TypeError):
            return 100
        return max(75, min(150, iv))

    def _cs(self, px: float, minimum: int = 1) -> int:
        return max(minimum, int(round(px * (self.classic_scale_percent / 100.0))))

    def _cfont(self, base_pt: int, bold: bool = False):
        sz = max(6, int(round(base_pt * (self.classic_scale_percent / 100.0))))
        return ("Segoe UI", sz, "bold") if bold else ("Segoe UI", sz)

    def _rebuild_classic_scale_assets(self):
        w = self._cs(APP_WIDTH, 320)
        h_det = self._cs(DETAILS_HEIGHT, 140)
        self.img_header_bg = self._create_rounded_bg(w, self._cs(34, 24), self._cs(10, 6), fill=COLOR_HEADER, outline=COLOR_HEADER, width=1)
        self.img_pill_active = self._create_rounded_bg(self._cs(66, 46), self._cs(26, 18), self._cs(13, 9), fill=TAB_ACTIVE_BG, outline=TAB_ACTIVE_OUTLINE, width=1)
        self.img_card_normal = self._create_rounded_bg(self._cs(60, 42), self._cs(76, 54), self._cs(6, 4), fill=CARD_NORMAL_BG, outline=CARD_NORMAL_OUTLINE, width=1)
        self.img_card_mvp = self._create_rounded_bg(self._cs(60, 42), self._cs(76, 54), self._cs(6, 4), fill=CARD_NORMAL_BG, outline=CARD_MVP_OUTLINE, width=max(1, self._cs(2, 1)))
        self.img_details_bg = self._create_rounded_bg(w, h_det, self._cs(10, 6), fill=COLOR_HEADER, outline=CARD_NORMAL_OUTLINE, width=1)

    def _redraw_classic_static_header(self):
        if not hasattr(self, "canvas") or self.canvas is None:
            return
        self.canvas.config(width=self._cs(APP_WIDTH, 320), height=self._cs(APP_HEIGHT, 88))
        self.details_canvas.config(width=self._cs(APP_WIDTH, 320), height=self._cs(DETAILS_HEIGHT, 140))
        self.canvas.delete("static_hdr")
        self.canvas.create_image(0, 0, image=self.img_header_bg, anchor="nw", tags="static_hdr")
        self.canvas.create_text(self._cs(434), self._cs(17), text="⚙", fill=TEXT_GRAY, font=self._cfont(11), anchor="center", tags="static_hdr")
        self.canvas.create_text(self._cs(458), self._cs(17), text="✕", fill=TEXT_GRAY, font=self._cfont(10), anchor="center", tags="static_hdr")
        self.canvas.tag_lower("static_hdr")

    def _on_classic_scale_changed(self, value):
        pct = self._clamp_scale_percent(value)
        self.classic_scale_var.set(pct)
        if pct == self.classic_scale_percent:
            return
        self.classic_scale_percent = pct
        self._rebuild_classic_scale_assets()
        self._redraw_classic_static_header()
        self._sync_windows(self.app_x, self.app_y)
        self._apply_window_region()
        self._last_state_hash = None
        self._last_fast_ui_key = None
        if self.display_mode != "monoconta":
            self._update_bar(self.state.snapshot())
        self._save_config()

    def _on_classic_turn_cards_changed(self, enabled: bool):
        flag = bool(enabled)
        self.classic_turn_cards_enabled = flag
        if self.classic_turns_overlay is not None:
            self.classic_turns_overlay.set_enabled(flag)
            if self.display_mode != "monoconta":
                snap_now = self.state.snapshot()
                self.classic_turns_overlay.update_from_snapshot(snap_now, active_roster_fn=self._get_active_roster)
        self._last_fast_ui_key = None
        self._save_config()

    def _on_classic_turns_position_changed(self, x: int, y: int):
        self.classic_turns_x = int(x)
        self.classic_turns_y = int(y)
        self._save_config()

    def _on_classic_turn2_position_changed(self, x: int, y: int):
        self.classic_turn2_x = int(x)
        self.classic_turn2_y = int(y)
        self._save_config()

    def _on_classic_turn_cards_layout_changed(self, layout: str):
        raw = str(layout or "grouped").strip().lower()
        norm = raw if raw in ("grouped", "split", "current_only") else "grouped"
        if norm == self.classic_turn_cards_layout:
            return
        self.classic_turn_cards_layout = norm
        if self.classic_turns_overlay is not None:
            self.classic_turns_overlay.set_layout_mode(norm)
        self._last_fast_ui_key = None
        self._save_config()

    def _on_classic_turns_scale_changed(self, value):
        pct = self._clamp_scale_percent(value)
        self.classic_turns_scale_var.set(pct)
        if pct == self.classic_turns_scale_percent:
            return
        self.classic_turns_scale_percent = pct
        if self.classic_turns_overlay is not None:
            self.classic_turns_overlay.set_scale_percent(pct)
        self._save_config()

    def _reset_classic_scales(self):
        self.classic_scale_percent = 100
        self.classic_turns_scale_percent = 100
        self.classic_scale_var.set(100)
        self.classic_turns_scale_var.set(100)
        self._rebuild_classic_scale_assets()
        self._redraw_classic_static_header()
        self._sync_windows(self.app_x, self.app_y)
        self._apply_window_region()
        self._last_state_hash = None
        self._last_fast_ui_key = None
        if self.display_mode != "monoconta":
            self._update_bar(self.state.snapshot())
        if self.classic_turns_overlay is not None:
            self.classic_turns_overlay.set_scale_percent(100)
        self._save_config()

    def _on_settings_visibility_changed(self, is_open: bool):
        if self.classic_turns_overlay is not None:
            self.classic_turns_overlay.set_settings_open(bool(is_open))
            if self.display_mode != "monoconta":
                snap_now = self.state.snapshot()
                self.classic_turns_overlay.update_from_snapshot(snap_now, active_roster_fn=self._get_active_roster)
        self._last_fast_ui_key = None

    def _on_mono_scale_changed(self, value):
        pct = self._clamp_scale_percent(value)
        self.mono_scale_var.set(pct)
        self.mono_header_scale_var.set(pct)
        self.mono_cards_scale_var.set(pct)
        if pct == self.mono_scale_percent and pct == self.mono_header_scale_percent and pct == self.mono_cards_scale_percent:
            return
        self.mono_scale_percent = pct
        self.mono_header_scale_percent = pct
        self.mono_cards_scale_percent = pct
        if self.mono_overlay is not None:
            self.mono_overlay.set_scale_percent(pct)
        self._save_config()

    def _on_mono_header_scale_changed(self, value):
        pct = self._clamp_scale_percent(value)
        self.mono_header_scale_var.set(pct)
        self.mono_scale_var.set(pct)
        if pct == self.mono_header_scale_percent:
            return
        self.mono_header_scale_percent = pct
        self.mono_scale_percent = pct
        if self.mono_overlay is not None:
            self.mono_overlay.set_header_scale_percent(pct)
        self._save_config()

    def _on_mono_cards_scale_changed(self, value):
        pct = self._clamp_scale_percent(value)
        self.mono_cards_scale_var.set(pct)
        if pct == self.mono_cards_scale_percent:
            return
        self.mono_cards_scale_percent = pct
        if self.mono_overlay is not None:
            self.mono_overlay.set_cards_scale_percent(pct)
        self._save_config()

    def _on_mono_party_rail_scale_changed(self, value):
        pct = self._clamp_scale_percent(value)
        self.mono_party_rail_scale_var.set(pct)
        if pct == self.mono_party_rail_scale_percent:
            return
        self.mono_party_rail_scale_percent = pct
        if self.mono_overlay is not None:
            self.mono_overlay.set_party_rail_scale_percent(pct)
        self._save_config()

    def _reset_mono_scales(self):
        self.mono_scale_percent = 100
        self.mono_header_scale_percent = 100
        self.mono_cards_scale_percent = 100
        self.mono_party_rail_scale_percent = 100
        self.mono_scale_var.set(100)
        self.mono_header_scale_var.set(100)
        self.mono_cards_scale_var.set(100)
        self.mono_party_rail_scale_var.set(100)
        if self.mono_overlay is not None:
            self.mono_overlay.set_scale_percent(100)
            self.mono_overlay.set_party_rail_scale_percent(100)
        self._save_config()

    def _on_mono_hero_chars_changed(self, hero_chars):
        cleaned = {str(c).strip() for c in (hero_chars or ()) if str(c).strip()}
        self.mono_hero_chars = cleaned
        if self.mono_overlay is not None:
            self.mono_overlay.set_hero_chars(cleaned)
            if self.display_mode == "monoconta":
                snap_now = self.state.snapshot()
                self.mono_overlay.update_from_snapshot(snap_now, active_roster_fn=self._get_active_roster)
        sync_fn = getattr(self, "_settings_sync_mono_heroes_fn", None)
        if sync_fn and self.settings_window and self.settings_window.winfo_exists():
            try:
                sync_fn()
            except Exception:
                pass
        self._last_fast_ui_key = None
        self._save_config()

    def _set_display_mode(self, mode: str):
        target_mode = "monoconta" if (mode == "monoconta" and self.mono_overlay is not None) else "classic"
        self.display_mode = target_mode
        self._apply_display_mode()
        sync_fn = getattr(self, "_settings_sync_mode_fn", None)
        if sync_fn and self.settings_window and self.settings_window.winfo_exists():
            try:
                sync_fn(target_mode)
            except Exception:
                pass
        self._save_config()

    def _apply_display_mode(self):
        if self.display_mode == "monoconta" and self.mono_overlay is not None:
            if self.classic_turns_overlay is not None:
                self.classic_turns_overlay.set_parent_classic_active(False)
            self.opacity_var.set(100)
            self.bg_window.withdraw()
            self.root.withdraw()
            self.details_bg.withdraw()
            self.details_root.withdraw()
            self._set_taskbar_visibility(self.root, show=False)
            self.mono_overlay.set_target_char(self.mono_target_char)
            self.mono_overlay.set_auto_switch(self.mono_auto_switch)
            self.mono_overlay.set_party_rail_enabled(self.mono_party_rail_enabled)
            self.mono_overlay.set_skills_only(self.mono_skills_only)
            self.mono_overlay.set_hero_chars(self.mono_hero_chars)
            self.mono_overlay.set_clickthrough(self.clickthrough)
            self.mono_overlay.show()
            snap = self.state.snapshot()
            self.mono_overlay.update_from_snapshot(snap, active_roster_fn=self._get_active_roster)
            self._last_fast_ui_key = None
        else:
            if self.mono_overlay is not None:
                self.mono_overlay.hide()
            self.opacity_var.set(self.classic_opacity_percent)
            self._apply_opacity()
            self._set_taskbar_visibility(self.bg_window, show=False)
            self._set_taskbar_visibility(self.root, show=False)
            self.bg_window.deiconify()
            self.root.deiconify()
            if self.show_details:
                self.details_bg.deiconify()
                self.details_root.deiconify()
            self._sync_windows()
            self._apply_window_region()
            if self.classic_turns_overlay is not None:
                self.classic_turns_overlay.set_layout_mode(self.classic_turn_cards_layout)
                self.classic_turns_overlay.set_enabled(self.classic_turn_cards_enabled)
                self.classic_turns_overlay.set_clickthrough(self.clickthrough)
                self.classic_turns_overlay.set_parent_classic_active(True)
                snap = self.state.snapshot()
                self.classic_turns_overlay.update_from_snapshot(snap, active_roster_fn=self._get_active_roster)
            self._last_state_hash = None
            self._last_fast_ui_key = None

    # ============================== HISTÓRICO SQLITE E DASHBOARD ==============================

    def _persist_combat_to_db(self, end_snap):
        store = getattr(self, "combat_store", None)
        if store is None or not isinstance(end_snap, dict):
            return
        try:
            active_roster = self._get_active_roster(end_snap, full_snap=end_snap)
            record = build_combat_record_from_snapshot(
                end_snap,
                active_roster=active_roster,
                class_map=CLASS_MAP,
                special_summon_names=SPECIAL_SUMMON_NAMES,
                included_chars=self.included_chars,
            )
            if record is None:
                return
            prefs = load_dashboard_prefs(self._config_path())
            if should_ignore_record(
                record,
                ignore_training_dummy=prefs.get("ignore_training_dummy", False),
                ignored_monsters=prefs.get("ignored_monsters") or [],
            ):
                return
            store.save_record(record)
        except Exception:
            pass

    def _is_dashboard_foreground(self) -> bool:
        """Retorna True quando a janela da própria Dashboard está aberta e em primeiro plano."""
        proc = getattr(self, "_dashboard_proc", None)
        if proc is None or proc.poll() is not None:
            return False
        if sys.platform != "win32":
            return False
        try:
            user32 = ctypes.windll.user32
            user32.GetForegroundWindow.argtypes = []
            user32.GetForegroundWindow.restype = ctypes.c_void_p
            user32.GetClassNameW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
            user32.GetClassNameW.restype = ctypes.c_int
            user32.GetWindowTextW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_int]
            user32.GetWindowTextW.restype = ctypes.c_int

            fg = user32.GetForegroundWindow()
            if not fg:
                return False
            cls_buf = ctypes.create_unicode_buffer(64)
            user32.GetClassNameW(fg, cls_buf, 64)
            if cls_buf.value != "Chrome_WidgetWin_1":
                return False
            txt_buf = ctypes.create_unicode_buffer(128)
            user32.GetWindowTextW(fg, txt_buf, 128)
            title = (txt_buf.value or "").strip()
            return title == "Dashboard" or title.startswith("Dashboard —") or title.startswith("Dashboard -")
        except Exception:
            return False

    def _apply_overlays_topmost(self, enabled: bool):
        """Ativa ou rebaixa o topmost das janelas do aplicativo (ex.: para ficarem sob a Dashboard)."""
        flag = bool(enabled)
        self._overlays_yielded_to_dashboard = not flag
        is_mono_mode = (self.display_mode == "monoconta" and self.mono_overlay is not None)

        for win in (self.bg_window, self.root, self.details_bg, self.details_root):
            try:
                win.attributes("-topmost", flag)
                if not flag:
                    win.lower()
            except Exception:
                pass

        if flag and not is_mono_mode:
            try:
                self.bg_window.lift()
                self.root.lift()
                if self.show_details:
                    self.details_bg.lift()
                    self.details_root.lift()
            except Exception:
                pass

        if self.mono_overlay is not None:
            try:
                self.mono_overlay.set_topmost(flag)
            except Exception:
                pass
        if self.classic_turns_overlay is not None:
            try:
                self.classic_turns_overlay.set_topmost(flag)
            except Exception:
                pass

        if hasattr(self, "settings_window") and self.settings_window:
            try:
                if self.settings_window.winfo_exists():
                    self.settings_window.attributes("-topmost", flag)
                    if flag:
                        self.settings_window.lift()
                    else:
                        self.settings_window.lower()
            except Exception:
                pass

    def _open_dashboard(self):
        if launch_dashboard_subprocess is None:
            return
        proc = getattr(self, "_dashboard_proc", None)
        if proc is not None and proc.poll() is None:
            if focus_existing_dashboard_window is not None:
                focus_existing_dashboard_window()
            return
        db_path = os.path.join(BASE_DIR, HISTORY_DB_FILENAME)
        self._dashboard_proc = launch_dashboard_subprocess(BASE_DIR, db_path, self._config_path())

    def _on_fight_end(self, end_snap):
        if getattr(self, "combat_store", None) is not None:
            threading.Thread(target=self._persist_combat_to_db, args=(end_snap,), daemon=True).start()

    # ============================== AUTO UPDATER ==============================

    def _is_newer_version(self, latest, current):
        def parse_v(version_string):
            cleaned = str(version_string or "").strip().lstrip("vV")
            parts = VERSION_PART_RE.findall(cleaned)
            return [int(p) if p.isdigit() else p.lower() for p in parts]

        v_latest = parse_v(latest)
        v_current = parse_v(current)

        max_len = max(len(v_latest), len(v_current))
        while len(v_latest) < max_len: v_latest.append(0)
        while len(v_current) < max_len: v_current.append(0)

        for l, c in zip(v_latest, v_current):
            if type(l) != type(c):
                return str(l) > str(c)
            if l > c: return True
            if l < c: return False
        return False

    def _fetch_latest_update_info(self):
        """Consulta a versão mais recente (API do GitHub sem cache CDN primeiro; fallback para raw)."""
        headers = {
            "User-Agent": "WakfuDamageMeterUpdater",
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
        }
        last_err = None
        if UPDATE_API_URL.startswith("http"):
            try:
                req_api = urllib.request.Request(UPDATE_API_URL, headers=headers)
                with urllib.request.urlopen(req_api, timeout=6) as response:
                    meta = json.loads(response.read().decode("utf-8"))
                raw_b64 = meta.get("content") or ""
                if raw_b64:
                    data = json.loads(base64.b64decode(raw_b64).decode("utf-8"))
                    return data.get("version"), data.get("download_url")
            except Exception as exc:
                last_err = exc

        if UPDATE_JSON_URL.startswith("http"):
            url_with_cachebuster = f"{UPDATE_JSON_URL}?t={int(time.time())}"
            req = urllib.request.Request(url_with_cachebuster, headers=headers)
            with urllib.request.urlopen(req, timeout=6) as response:
                data = json.loads(response.read().decode("utf-8"))
            return data.get("version"), data.get("download_url")

        if last_err:
            raise last_err
        return None, None

    def _check_for_updates(self):
        try:
            latest_version, download_url = self._fetch_latest_update_info()
            if latest_version and download_url and self._is_newer_version(latest_version, APP_VERSION):
                self.update_available_version = str(latest_version).lstrip("vV")
                self.root.after(2000, lambda: self._ask_update(latest_version, download_url))
        except Exception:
            pass

    def _check_for_updates_manual(self, on_result=None):
        """Verificação manual acionada pela janela de Configurações (sem reiniciar o app)."""
        def _worker():
            try:
                latest_version, download_url = self._fetch_latest_update_info()
                if latest_version and download_url and self._is_newer_version(latest_version, APP_VERSION):
                    self.update_available_version = str(latest_version).lstrip("vV")
                    def _on_avail():
                        if callable(on_result):
                            try:
                                on_result("available", latest_version)
                            except Exception:
                                pass
                        self._ask_update(latest_version, download_url)
                    self.root.after(0, _on_avail)
                else:
                    self.update_available_version = None
                    if callable(on_result):
                        self.root.after(0, lambda: on_result("up_to_date", latest_version or APP_VERSION))
            except Exception:
                if callable(on_result):
                    self.root.after(0, lambda: on_result("error", None))

        threading.Thread(target=_worker, daemon=True).start()

    def _ask_update(self, latest_version, download_url):
        existing = getattr(self, "_update_window", None)
        try:
            if existing and existing.winfo_exists():
                existing.lift()
                return
        except Exception:
            pass

        self._modal_dialog_open = True

        def _on_close():
            self._modal_dialog_open = False
            self._update_window = None

        def _on_start(win):
            threading.Thread(
                target=self._perform_update,
                args=(download_url, win),
                daemon=True,
            ).start()

        self._update_window = UpdateWindow(
            self.root,
            current_version=APP_VERSION,
            latest_version=latest_version,
            on_start_update=_on_start,
            on_close=_on_close,
            set_taskbar_fn=self._set_taskbar_visibility,
        )

    def _perform_update(self, download_url, dl_window):
        try:
            zip_path = os.path.join(BASE_DIR, "update_temp.zip")
            extract_path = os.path.join(BASE_DIR, "update_temp_dir")
            bat_path = os.path.join(BASE_DIR, "atualizador_ninja.bat")

            req = urllib.request.Request(download_url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=30) as response, open(zip_path, "wb") as out_file:
                total_bytes = int(response.headers.get("Content-Length") or 0)
                downloaded = 0
                start_ts = time.monotonic()
                last_ui_ts = 0.0
                while True:
                    chunk = response.read(65536)
                    if not chunk:
                        break
                    out_file.write(chunk)
                    downloaded += len(chunk)
                    now = time.monotonic()
                    if now - last_ui_ts >= 0.08:
                        elapsed = max(0.05, now - start_ts)
                        speed = downloaded / elapsed
                        pct = (downloaded / total_bytes * 100.0) if total_bytes > 0 else 0.0
                        dl_window.set_downloading(pct, downloaded, total_bytes, speed)
                        last_ui_ts = now
                elapsed = max(0.05, time.monotonic() - start_ts)
                dl_window.set_downloading(100.0, downloaded, total_bytes or downloaded, downloaded / elapsed)

            if os.path.exists(extract_path):
                shutil.rmtree(extract_path)
            os.makedirs(extract_path)

            with zipfile.ZipFile(zip_path, "r") as zip_ref:
                members = zip_ref.infolist()
                total_members = len(members)
                dl_window.set_extracting(0, total_members)
                for idx, member in enumerate(members, start=1):
                    zip_ref.extract(member, extract_path)
                    if idx == total_members or idx % 5 == 0:
                        dl_window.set_extracting(idx, total_members)

            dl_window.set_applying()

            bat_content = f"""@echo off
cd /d "{BASE_DIR}"
ping 127.0.0.1 -n 3 > NUL
xcopy /E /Y /C "update_temp_dir\\Wakfu Damage Meter\\*" ".\\*" > NUL 2>&1
rmdir /S /Q "update_temp_dir" > NUL 2>&1
del /Q "update_temp.zip" > NUL 2>&1
start "" "Wakfu Damage Meter.exe"
del "%~f0" > NUL 2>&1
"""
            with open(bat_path, "w", encoding="utf-8") as bat_file:
                bat_file.write(bat_content)

            si = subprocess.STARTUPINFO()
            si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
            si.wShowWindow = getattr(subprocess, "SW_HIDE", 0)
            creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
            subprocess.Popen(
                ["cmd.exe", "/c", bat_path],
                cwd=BASE_DIR,
                startupinfo=si,
                creationflags=creation_flags,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
            )
            self.root.after(450, self._quit_app)

        except Exception:
            dl_window.set_error(
                "A conexão foi interrompida durante o download. Sua versão atual continua funcionando normalmente."
            )

    # =========================================================================

    def _resource_path(self, relative_path):
        paths_to_try = []
        if hasattr(sys, '_MEIPASS'):
            paths_to_try.append(os.path.join(sys._MEIPASS, relative_path))
        paths_to_try.append(os.path.join(BASE_DIR, relative_path))
        paths_to_try.append(os.path.join(os.path.dirname(sys.executable), relative_path))

        for p in paths_to_try:
            if os.path.exists(p):
                return p
        return os.path.join(BASE_DIR, relative_path)

    def _apply_opacity(self):
        pct = self.classic_opacity_percent if getattr(self, "display_mode", "classic") == "monoconta" else self.opacity_var.get()
        alpha = max(0.0, min(1.0, pct / 100.0))
        self.bg_window.attributes("-alpha", alpha)
        self.details_bg.attributes("-alpha", alpha)

    def _get_top_hwnd(self, window):
        if sys.platform != "win32" or not window:
            return None
        try:
            if not window.winfo_exists():
                return None
            user32 = ctypes.windll.user32
            user32.GetAncestor.argtypes = [ctypes.c_void_p, ctypes.c_uint]
            user32.GetAncestor.restype = ctypes.c_void_p
            user32.GetParent.argtypes = [ctypes.c_void_p]
            user32.GetParent.restype = ctypes.c_void_p
            wid = window.winfo_id()
            # GA_ROOT = 2 obtém sempre o HWND top-level real da janela no Windows
            return user32.GetAncestor(wid, 2) or user32.GetParent(wid) or wid
        except Exception:
            return None

    def _set_taskbar_visibility(self, window, show: bool = False):
        if sys.platform != "win32" or not window:
            return
        try:
            hwnd = self._get_top_hwnd(window)
            if not hwnd:
                return
            user32 = ctypes.windll.user32
            user32.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
            user32.GetWindowLongW.restype = ctypes.c_long
            user32.SetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
            user32.SetWindowLongW.restype = ctypes.c_long
            user32.IsWindowVisible.argtypes = [ctypes.c_void_p]
            user32.IsWindowVisible.restype = ctypes.c_int
            user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
            user32.ShowWindow.restype = ctypes.c_int
            user32.SetWindowPos.argtypes = [
                ctypes.c_void_p, ctypes.c_void_p,
                ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                ctypes.c_uint
            ]
            user32.SetWindowPos.restype = ctypes.c_int

            GWL_EXSTYLE = -20
            WS_EX_APPWINDOW = 0x00040000
            WS_EX_TOOLWINDOW = 0x00000080
            SW_HIDE = 0
            SW_SHOWNA = 8
            SWP_NOMOVE = 0x0002
            SWP_NOSIZE = 0x0001
            SWP_NOZORDER = 0x0004
            SWP_NOACTIVATE = 0x0010
            SWP_FRAMECHANGED = 0x0020

            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            if show:
                new_style = (style | WS_EX_APPWINDOW) & ~WS_EX_TOOLWINDOW
            else:
                new_style = (style | WS_EX_TOOLWINDOW) & ~WS_EX_APPWINDOW

            if new_style == style:
                return

            # No Windows, a barra de tarefas só registra/remove o ícone ao alternar
            # a visibilidade Win32 (SW_HIDE -> SetWindowLongW -> SW_SHOWNA)
            was_visible = bool(user32.IsWindowVisible(hwnd))
            if was_visible:
                user32.ShowWindow(hwnd, SW_HIDE)

            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, new_style)
            user32.SetWindowPos(
                hwnd, 0, 0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED
            )

            if was_visible:
                user32.ShowWindow(hwnd, SW_SHOWNA)
        except Exception:
            pass

    def _apply_window_region(self):
        if sys.platform == "win32":
            try:
                gdi32 = ctypes.windll.gdi32
                user32 = ctypes.windll.user32

                self.root.update_idletasks()
                self.bg_window.update_idletasks()

                # Mantém o aplicativo fora da barra de tarefas (visível apenas na bandeja do sistema)
                self._set_taskbar_visibility(self.root, show=False)
                self._set_taskbar_visibility(self.bg_window, show=False)
                self._set_taskbar_visibility(self.details_bg, show=False)
                self._set_taskbar_visibility(self.details_root, show=False)
                self.root.lift(self.bg_window)

                gdi32.CreateRoundRectRgn.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int]
                gdi32.CreateRoundRectRgn.restype = ctypes.c_void_p
                gdi32.DeleteObject.argtypes = [ctypes.c_void_p]
                gdi32.DeleteObject.restype = ctypes.c_int
                user32.SetWindowRgn.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
                user32.SetWindowRgn.restype = ctypes.c_int

                cw = self._cs(APP_WIDTH, 320)
                ch = self._cs(APP_HEIGHT, 88)
                cdh = self._cs(DETAILS_HEIGHT, 140)
                cr = self._cs(15, 10)
                for win, h in (
                    (self.root, ch),
                    (self.bg_window, ch),
                    (self.details_root, cdh),
                    (self.details_bg, cdh),
                ):
                    hwnd = self._get_top_hwnd(win)
                    if hwnd:
                        rgn = gdi32.CreateRoundRectRgn(0, 0, cw, h, cr, cr)
                        if rgn and not user32.SetWindowRgn(hwnd, rgn, True):
                            gdi32.DeleteObject(rgn)
            except Exception:
                pass

    def _create_rounded_bg(self, w, h, radius, fill, outline=None, width=0):
        img = Image.new("RGBA", (w, h), (0,0,0,0))
        draw = ImageDraw.Draw(img)
        offset = width // 2
        draw.rounded_rectangle(
            (offset, offset, w - 1 - offset, h - 1 - offset),
            radius, fill=fill, outline=outline, width=width
        )
        return ImageTk.PhotoImage(img)

    def _load_config(self):
        try:
            with open(self._config_path(), "r", encoding="utf-8") as f:
                data = json.load(f)
            self.included_chars = set(data.get("included_characters", []))
            self.roster = set(data.get("roster", list(self.included_chars)))
            raw_mode = str(data.get("display_mode", "classic")).strip().lower()
            self.display_mode = "monoconta" if raw_mode == "monoconta" else "classic"
            self.mono_target_char = str(data.get("mono_target_char", "") or "").strip()
            self.mono_auto_switch = bool(data.get("mono_auto_switch", False))
            self.mono_skills_only = bool(data.get("mono_skills_only", False))
            self.mono_party_rail_enabled = bool(data.get("mono_party_rail_enabled", self.mono_auto_switch))
            self.mono_party_rail_x = data.get("mono_party_rail_x") if isinstance(data.get("mono_party_rail_x"), int) else None
            self.mono_party_rail_y = data.get("mono_party_rail_y") if isinstance(data.get("mono_party_rail_y"), int) else None
            raw_heroes = data.get("mono_hero_chars", [])
            if isinstance(raw_heroes, list):
                self.mono_hero_chars = {str(c).strip() for c in raw_heroes if str(c).strip()}
            else:
                self.mono_hero_chars = set()
            self.mono_x = data.get("mono_x") if isinstance(data.get("mono_x"), int) else None
            self.mono_y = data.get("mono_y") if isinstance(data.get("mono_y"), int) else None
            raw_recs = data.get("mono_records")
            if isinstance(raw_recs, dict):
                self.mono_records = {
                    str(k): int(v) for k, v in raw_recs.items()
                    if isinstance(v, (int, float)) and int(v) > 0
                }
            if "log_path" in data:
                saved_log_path = _clean_user_path(data["log_path"])
                saved_log_file = resolve_wakfu_log_file(saved_log_path)
                default_log_file = resolve_wakfu_log_file(DEFAULT_LOG_PATH)
                use_saved = False
                if saved_log_file and os.path.isfile(saved_log_file):
                    use_saved = True
                    # Se o caminho salvo for a pasta antiga do launcher (zaap) e houver um log mais recente
                    # em outra instalação detectada (ex.: zaap2 ou Steam), migra automaticamente.
                    old_zaap_dir = os.path.normpath(os.path.expandvars(r"%APPDATA%\zaap\gamesLogs\wakfu\logs")).lower()
                    if (
                        saved_log_path.lower() == old_zaap_dir
                        and default_log_file
                        and os.path.abspath(default_log_file).lower() != os.path.abspath(saved_log_file).lower()
                    ):
                        try:
                            if os.path.getmtime(default_log_file) > os.path.getmtime(saved_log_file):
                                use_saved = False
                        except OSError:
                            pass
                elif saved_log_path and not default_log_file and os.path.exists(saved_log_path):
                    use_saved = True
                if use_saved:
                    self.log_path_var.set(saved_log_path)
            if "hotkey" in data: self.hotkey_var.set(data["hotkey"])
            if "dashboard_hotkey" in data: self.dashboard_hotkey_var.set(data["dashboard_hotkey"])
            self.classic_opacity_percent = max(0, min(100, int(data.get("opacity_percent", 10))))
            self.opacity_var.set(100 if self.display_mode == "monoconta" else self.classic_opacity_percent)
            self.classic_scale_percent = self._clamp_scale_percent(data.get("classic_scale_percent", 100))
            self.classic_turn_cards_enabled = bool(data.get("classic_turn_cards_enabled", False))
            raw_ct_layout = str(data.get("classic_turn_cards_layout", "grouped") or "grouped").strip().lower()
            self.classic_turn_cards_layout = raw_ct_layout if raw_ct_layout in ("grouped", "split", "current_only") else "grouped"
            self.classic_turns_x = data.get("classic_turns_x") if isinstance(data.get("classic_turns_x"), int) else None
            self.classic_turns_y = data.get("classic_turns_y") if isinstance(data.get("classic_turns_y"), int) else None
            self.classic_turn2_x = data.get("classic_turn2_x") if isinstance(data.get("classic_turn2_x"), int) else None
            self.classic_turn2_y = data.get("classic_turn2_y") if isinstance(data.get("classic_turn2_y"), int) else None
            self.classic_turns_scale_percent = self._clamp_scale_percent(data.get("classic_turns_scale_percent", 100))
            legacy_mono_scale = self._clamp_scale_percent(data.get("mono_scale_percent", 100))
            self.mono_header_scale_percent = self._clamp_scale_percent(data.get("mono_header_scale_percent", legacy_mono_scale))
            self.mono_cards_scale_percent = self._clamp_scale_percent(data.get("mono_cards_scale_percent", legacy_mono_scale))
            self.mono_scale_percent = self.mono_header_scale_percent
            self.mono_party_rail_scale_percent = self._clamp_scale_percent(data.get("mono_party_rail_scale_percent", 100))
            self.classic_scale_var.set(self.classic_scale_percent)
            self.classic_turns_scale_var.set(self.classic_turns_scale_percent)
            self.mono_scale_var.set(self.mono_scale_percent)
            self.mono_header_scale_var.set(self.mono_header_scale_percent)
            self.mono_cards_scale_var.set(self.mono_cards_scale_percent)
            self.mono_party_rail_scale_var.set(self.mono_party_rail_scale_percent)

            if data.get("schema_version") == CONFIG_SCHEMA_VERSION:
                known_classes = data.get("known_classes", {})
                known_ai = data.get("known_ai", {})
                self.state.load_persisted_classes(known_classes, known_ai)
        except Exception: pass

    def _save_config(self):
        temp_path = None
        try:
            with self.state.lock:
                summons = set(self.state.summon_owner.keys()) | SPECIAL_SUMMON_NAMES
                ai_map = dict(self.state.is_ai_controlled)
                class_map = dict(self.state.character_class)
            known_classes = {
                k: v for k, v in class_map.items()
                if k not in summons and v in CLASS_MAP and ai_map.get(k) is False
            }
            known_ai = {
                k: False for k, v in ai_map.items()
                if k not in summons and v is False and class_map.get(k) in CLASS_MAP
            }
            cfg_path = self._config_path()
            dash_prefs = load_dashboard_prefs(cfg_path)
            payload = json.dumps({
                "schema_version": CONFIG_SCHEMA_VERSION,
                "included_characters": sorted(self.included_chars),
                "roster": sorted(self.roster),
                "display_mode": self.display_mode,
                "mono_target_char": self.mono_target_char,
                "mono_auto_switch": bool(self.mono_auto_switch),
                "mono_skills_only": bool(self.mono_skills_only),
                "mono_party_rail_enabled": bool(self.mono_party_rail_enabled),
                "mono_party_rail_x": self.mono_party_rail_x,
                "mono_party_rail_y": self.mono_party_rail_y,
                "mono_hero_chars": sorted(self.mono_hero_chars),
                "mono_x": self.mono_x,
                "mono_y": self.mono_y,
                "mono_records": dict(sorted(self.mono_records.items())),
                "opacity_percent": int(self.classic_opacity_percent),
                "classic_scale_percent": int(self.classic_scale_percent),
                "classic_turn_cards_enabled": bool(self.classic_turn_cards_enabled),
                "classic_turn_cards_layout": self.classic_turn_cards_layout,
                "classic_turns_x": self.classic_turns_x,
                "classic_turns_y": self.classic_turns_y,
                "classic_turn2_x": self.classic_turn2_x,
                "classic_turn2_y": self.classic_turn2_y,
                "classic_turns_scale_percent": int(self.classic_turns_scale_percent),
                "mono_scale_percent": int(self.mono_header_scale_percent),
                "mono_header_scale_percent": int(self.mono_header_scale_percent),
                "mono_cards_scale_percent": int(self.mono_cards_scale_percent),
                "mono_party_rail_scale_percent": int(self.mono_party_rail_scale_percent),
                "dashboard_ignore_training_dummy": bool(dash_prefs.get("ignore_training_dummy", False)),
                "dashboard_ignored_monsters": list(dash_prefs.get("ignored_monsters") or []),
                "log_path": self.log_path_var.get(),
                "hotkey": self.hotkey_var.get(),
                "dashboard_hotkey": self.dashboard_hotkey_var.get(),
                "known_classes": known_classes,
                "known_ai": known_ai
            }, ensure_ascii=False, indent=2)
            if payload == getattr(self, "_last_saved_config_json", None) and os.path.exists(cfg_path):
                return
            temp_path = os.path.join(BASE_DIR, f"~temp_{CONFIG_FILENAME}")
            with open(temp_path, "w", encoding="utf-8") as f:
                f.write(payload)
            os.replace(temp_path, cfg_path)
            self._last_saved_config_json = payload
        except Exception:
            if temp_path and os.path.exists(temp_path):
                try: os.remove(temp_path)
                except Exception: pass

    def _config_path(self) -> str:
        return os.path.join(BASE_DIR, CONFIG_FILENAME)

    def _build_unified_ui(self):
        cw = self._cs(APP_WIDTH, 320)
        ch = self._cs(APP_HEIGHT, 88)
        cdh = self._cs(DETAILS_HEIGHT, 140)
        self.canvas = tk.Canvas(self.root, width=cw, height=ch, bg=CHROMA_KEY, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        self.canvas.bind("<Button-1>", self._on_canvas_click)
        self.canvas.bind("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind("<Button-4>", self._on_mousewheel)
        self.canvas.bind("<Button-5>", self._on_mousewheel)

        self.details_canvas = tk.Canvas(self.details_root, width=cw, height=cdh, bg=CHROMA_KEY, highlightthickness=0)
        self.details_canvas.pack(fill="both", expand=True)

        self.details_canvas.bind("<MouseWheel>", self._on_mousewheel)
        self.details_canvas.bind("<Button-4>", self._on_mousewheel)
        self.details_canvas.bind("<Button-5>", self._on_mousewheel)
        self._redraw_classic_static_header()

    def _on_mousewheel(self, event):
        if not self.show_details or self.max_scroll <= 0:
            return
        step = self._cs(DETAILS_ROW_HEIGHT, 18)
        if event.num == 5 or event.delta < 0:
            self.details_scroll_y += step
        elif event.num == 4 or event.delta > 0:
            self.details_scroll_y -= step

        self.details_scroll_y = max(0, min(self.details_scroll_y, self.max_scroll))
        self.details_auto_scroll = (self.details_scroll_y >= self.max_scroll)
        self._last_state_hash = None

    def _sync_windows(self, x=None, y=None):
        if x is not None: self.app_x = x
        if y is not None: self.app_y = y

        cw = self._cs(APP_WIDTH, 320)
        ch = self._cs(APP_HEIGHT, 88)
        cdh = self._cs(DETAILS_HEIGHT, 140)
        self.root.geometry(f"{cw}x{ch}+{self.app_x}+{self.app_y}")
        self.bg_window.geometry(f"{cw}x{ch}+{self.app_x}+{self.app_y}")

        det_y = self.app_y + ch + 5
        self.details_root.geometry(f"{cw}x{cdh}+{self.app_x}+{det_y}")
        self.details_bg.geometry(f"{cw}x{cdh}+{self.app_x}+{det_y}")

    def _toggle_details(self):
        self.show_details = not self.show_details
        if self.show_details:
            self.details_auto_scroll = True
            self.details_scroll_y = 0
            self._set_taskbar_visibility(self.details_bg, show=False)
            self._set_taskbar_visibility(self.details_root, show=False)
            self.details_bg.deiconify()
            self.details_root.deiconify()
            self.details_bg.update_idletasks()
            self.details_root.update_idletasks()
            self._set_taskbar_visibility(self.details_bg, show=False)
            self._set_taskbar_visibility(self.details_root, show=False)
            self._sync_windows()
            self.details_bg.lift()
            self.details_root.lift()
        else:
            self.details_bg.withdraw()
            self.details_root.withdraw()
            self._sync_windows()
        self._last_state_hash = None

    def _on_canvas_click(self, event):
        sc = max(0.5, self.classic_scale_percent / 100.0)
        x, y = event.x / sc, event.y / sc
        if y <= 35:
            if 5 <= x <= 72:
                self.mode_var.set("Dano")
                self.details_auto_scroll = True
            elif 73 <= x <= 131:
                self.mode_var.set("Cura")
                self.details_auto_scroll = True
            elif 132 <= x <= 208:
                self.mode_var.set("Armadura")
                self.details_auto_scroll = True
            elif 209 <= x <= 274:
                snap = self.state.snapshot()
                if snap.get("last_fight_data"):
                    self.view_last_fight = not self.view_last_fight
                else:
                    self.view_last_fight = False
                self.selected_char = None
                self.details_auto_scroll = True
                self._last_state_hash = None
            elif 275 <= x <= 336:
                self._toggle_details()
            elif 337 <= x <= 421:
                self._open_dashboard()
            elif 422 <= x <= 447:
                self._open_settings()
            elif 448 <= x <= 475:
                self._quit_app()

            self._last_state_hash = None
        else:
            if self._last_display_order is not None:
                display_order = self._last_display_order
            else:
                snap = self.state.snapshot()
                data_context = self._get_target_state_data(snap)
                source = self._current_source(data_context)
                active_roster = self._get_active_roster(data_context, full_snap=snap)
                totals = {char: sum(source.get(char, {}).values()) for char in active_roster}
                display_order = self._get_ranked_display_order(active_roster, totals)

            for i, name in enumerate(display_order):
                base_x = 20 + (i * 75)
                if base_x <= x <= base_x + 60:
                    self.selected_char = name
                    self.details_auto_scroll = True
                    self.details_scroll_y = 0
                    if self.classic_turn_cards_enabled and self.classic_turns_overlay is not None:
                        self.classic_turns_overlay.inspect_char(name)
                    elif not self.show_details:
                        self._toggle_details()
                    self._last_state_hash = None
                    break

    def _strip_accents_lower(self, s: str) -> str:
        if not s:
            return ""
        return "".join(
            c for c in unicodedata.normalize("NFD", str(s))
            if unicodedata.category(c) != "Mn"
        ).strip().lower()

    def _get_avatar_dir_maps(self, av_dir: str):
        try:
            mtime_ns = os.stat(av_dir).st_mtime_ns
        except OSError:
            return None
        dir_index = getattr(self, "_avatar_dir_index", None)
        if dir_index is None:
            dir_index = {}
            self._avatar_dir_index = dir_index
        cached = dir_index.get(av_dir)
        if cached and cached[0] == mtime_ns:
            return cached[1], cached[2]
        exact_map = {}
        norm_map = {}
        try:
            for fname in os.listdir(av_dir):
                root_name, ext = os.path.splitext(fname)
                ext_low = ext.lower()
                if ext_low not in VALID_AVATAR_EXTS:
                    continue
                full_path = os.path.join(av_dir, fname)
                if not os.path.isfile(full_path):
                    continue
                exact_map.setdefault((root_name, ext_low), full_path)
                norm_key = self._strip_accents_lower(root_name)
                norm_map.setdefault(norm_key, full_path)
        except OSError:
            return None
        dir_index[av_dir] = (mtime_ns, exact_map, norm_map)
        return exact_map, norm_map

    def _find_avatar_file(self, name: str, breed_id: str = None):
        search_names = []
        if name:
            search_names.append(str(name))
        if breed_id:
            b_str = str(breed_id).strip()
            class_names = CLASS_MAP.get(b_str)
            if class_names:
                search_names.extend(class_names)
            search_names.append(b_str)

        avatar_dirs = [AVATAR_DIR]
        bundled_av = self._resource_path("avatares")
        if os.path.isdir(bundled_av) and os.path.abspath(bundled_av) != os.path.abspath(AVATAR_DIR):
            avatar_dirs.append(bundled_av)

        normalized_targets = None
        for av_dir in avatar_dirs:
            maps = self._get_avatar_dir_maps(av_dir)
            if not maps:
                continue
            exact_map, norm_map = maps
            for s_name in search_names:
                for ext in VALID_AVATAR_EXTS:
                    found = exact_map.get((s_name, ext))
                    if found:
                        return found

            if normalized_targets is None:
                normalized_targets = [self._strip_accents_lower(s) for s in search_names if s]
            for target_norm in normalized_targets:
                found = norm_map.get(target_norm)
                if found:
                    return found

        return None

    def _get_rounded_mask(self, size: int):
        mask_cache = getattr(self, "_rounded_mask_cache", None)
        if mask_cache is None:
            mask_cache = {}
            self._rounded_mask_cache = mask_cache
        mask = mask_cache.get(size)
        if mask is None:
            mask = Image.new("L", (size, size), 0)
            draw = ImageDraw.Draw(mask)
            draw.rounded_rectangle((0, 0, size - 1, size - 1), 4, fill=255)
            mask_cache[size] = mask
        return mask

    def _get_avatar(self, name, size, breed_id=None):
        b_key = str(breed_id).strip() if breed_id else None
        cache_key = (name, b_key, size)
        if cache_key in self._avatar_cache:
            return self._avatar_cache[cache_key]

        img_path = self._find_avatar_file(name, b_key)
        is_fallback = False

        if img_path:
            try:
                with Image.open(img_path) as raw_img:
                    img = raw_img.convert("RGBA")
                img = ImageOps.fit(img, (size, size), method=Image.Resampling.LANCZOS)
                mask = self._get_rounded_mask(size)
                rounded_img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
                rounded_img.paste(img, (0, 0), mask=mask)
                img = rounded_img
            except Exception:
                img = self._generate_fallback_avatar(name, size)
                is_fallback = True
        else:
            img = self._generate_fallback_avatar(name, size)
            is_fallback = True

        tk_img = ImageTk.PhotoImage(img)
        # Nunca salva no cache se for fallback (quadrado colorido com letra inicial),
        # garantindo que assim que a classe/imagem for identificada ela carregue na hora!
        if not is_fallback:
            self._avatar_cache[cache_key] = tk_img
        return tk_img

    def _generate_fallback_avatar(self, name, size):
        colors = ["#7c5cff", "#4caf7d", "#e05c5c", "#4ea1d3", "#e0a13d"]
        idx = sum(ord(c) for c in name) % len(colors) if name else 0
        color = colors[idx]

        img = Image.new("RGBA", (size, size), (0,0,0,0))
        draw = ImageDraw.Draw(img)
        draw.rounded_rectangle((0, 0, size-1, size-1), 4, fill=color)
        text = name[0].upper() if name else "?"
        draw.text((size//2 - 4, size//2 - 7), text, fill="#ffffff")
        return img

    def _format_num(self, val):
        if val == 0: return "0"
        return f"{val:,}".replace(",", " ")

    def _refresh_loop(self):
        try:
            while self._pending_tray_actions:
                tray_act = self._pending_tray_actions.popleft()
                if tray_act == "quit":
                    self._quit_app()
                    return
                elif tray_act == "dashboard":
                    self._open_dashboard()
                elif tray_act == "settings":
                    self._open_settings()
                elif tray_act == "toggle_mode":
                    next_mode = "classic" if self.display_mode == "monoconta" else "monoconta"
                    self._set_display_mode(next_mode)
                elif tray_act == "toggle_clickthrough":
                    self._toggle_clickthrough()

            if self.pending_clickthrough_toggle:
                self.pending_clickthrough_toggle = False
                self._toggle_clickthrough()

            if self.pending_config_save:
                self.pending_config_save = False
                self._save_config()

            if self.pending_fight_start:
                self.pending_fight_start = False
                self.details_auto_scroll = True
                self.details_scroll_y = 0
                if self.mono_overlay is not None:
                    self.mono_overlay.on_new_fight_start()
                if self.classic_turns_overlay is not None:
                    self.classic_turns_overlay.on_new_fight_start()
                if self.view_last_fight:
                    self.view_last_fight = False
                    self.selected_char = None
                    self._last_state_hash = None

            self._topmost_tick = (self._topmost_tick + 1) % 4
            is_mono_mode = (self.display_mode == "monoconta" and self.mono_overlay is not None)

            dash_fg = self._is_dashboard_foreground()
            if dash_fg:
                if not self._overlays_yielded_to_dashboard:
                    self._apply_overlays_topmost(False)
            elif self._overlays_yielded_to_dashboard:
                self._apply_overlays_topmost(True)

            any_popup_open = bool(getattr(self, "_popup_menu_open", False)) or (
                self.mono_overlay is not None and self.mono_overlay.is_popup_open()
            )
            if not dash_fg and not self.clickthrough and not self._modal_dialog_open and not any_popup_open and self._topmost_tick == 0:
                if is_mono_mode:
                    self.mono_overlay.lift_topmost()
                else:
                    self.bg_window.attributes("-topmost", True)
                    self.root.attributes("-topmost", True)
                    self.bg_window.lift()
                    self.root.lift()
                    if self.show_details:
                        self.details_bg.attributes("-topmost", True)
                        self.details_root.attributes("-topmost", True)
                        self.details_bg.lift()
                        self.details_root.lift()
                    if self.classic_turns_overlay is not None:
                        self.classic_turns_overlay.lift_topmost()

                if hasattr(self, 'settings_window') and self.settings_window and self.settings_window.winfo_exists():
                        self.settings_window.attributes("-topmost", True)
                        self.settings_window.lift()

            if is_mono_mode:
                hero_sig = tuple(sorted(self.mono_hero_chars))
                fast_mono_key = (
                    self.state.version, self.display_mode,
                    self.mono_target_char, self.mono_auto_switch, self.mono_party_rail_enabled,
                    self.mono_skills_only, hero_sig, self.clickthrough
                )
                if fast_mono_key != self._last_fast_ui_key:
                    snap = self.state.snapshot()
                    self.mono_overlay.update_from_snapshot(snap, active_roster_fn=self._get_active_roster)
                    self._last_fast_ui_key = (
                        snap["version"], self.display_mode,
                        self.mono_target_char, self.mono_auto_switch, self.mono_party_rail_enabled,
                        self.mono_skills_only, hero_sig, self.clickthrough
                    )
            else:
                settings_open_now = bool(
                    getattr(self, "settings_window", None) and self.settings_window.winfo_exists()
                )
                fast_ui_key = (
                    self.state.version, self.mode_var.get(),
                    self.clickthrough, self.show_details, self.selected_char,
                    self.details_scroll_y, self.view_last_fight, self.display_mode,
                    self.classic_turn_cards_enabled, self.classic_turn_cards_layout, settings_open_now
                )
                if self._last_state_hash is None or fast_ui_key != self._last_fast_ui_key:
                    snap = self.state.snapshot()
                    self._update_bar(snap)
                    if self.classic_turns_overlay is not None:
                        self.classic_turns_overlay.update_from_snapshot(snap, active_roster_fn=self._get_active_roster)
                    self._last_fast_ui_key = (
                        snap["version"], self.mode_var.get(),
                        self.clickthrough, self.show_details, self.selected_char,
                        self.details_scroll_y, self.view_last_fight, self.display_mode,
                        self.classic_turn_cards_enabled, self.classic_turn_cards_layout, settings_open_now
                    )
        except Exception:
            pass
        finally:
            self.root.after(250, self._refresh_loop)

    def _get_target_state_data(self, snap):
        if self.view_last_fight:
            return snap.get("last_fight_data") or {}
        return snap

    def _current_source(self, data_context):
        mode = self.mode_var.get()
        if mode == "Cura": return data_context.get("healing", {})
        if mode == "Armadura": return data_context.get("armor", {})
        return data_context.get("damage", {})

    def _get_active_roster(self, data_context, full_snap=None):
        active_roster = set()
        if not data_context:
            return active_roster
        if full_snap is None:
            full_snap = self.state.snapshot()
        if data_context is full_snap:
            char_class_dict = full_snap.get("character_class") or {}
            ai_dict = full_snap.get("is_ai_controlled") or {}
        else:
            char_class_dict = {**full_snap.get("character_class", {}), **(data_context.get("character_class") or {})}
            ai_dict = {**full_snap.get("is_ai_controlled", {}), **(data_context.get("is_ai_controlled") or {})}
        combatants = data_context.get("current_combatants") or set()
        summon_keys = data_context.get("summon_owner") or {}
        summons = (set(summon_keys.keys()) | SPECIAL_SUMMON_NAMES) - combatants

        candidates = combatants | (data_context.get("characters") or set())
        for name in candidates:
            if name in self.included_chars or name in combatants:
                active_roster.add(name)
                continue
            if name in summons:
                continue
            is_ai = ai_dict.get(name)
            breed = char_class_dict.get(name)
            if is_ai is False:
                active_roster.add(name)
            elif is_ai is None and breed in CLASS_MAP:
                active_roster.add(name)

        return active_roster

    def _get_ranked_display_order(self, active_roster, totals):
        return sorted(active_roster, key=lambda c: (-totals.get(c, 0), c))[:6]

    def _update_bar(self, snap):
        data_context = self._get_target_state_data(snap)
        source = self._current_source(data_context)
        active_roster = self._get_active_roster(data_context, full_snap=snap)
        char_class_dict = (
            snap.get("character_class") or {}
            if data_context is snap
            else {**snap.get("character_class", {}), **(data_context.get("character_class") or {})}
        )

        totals = {char: sum(source.get(char, {}).values()) for char in active_roster}
        roster_breeds = tuple((c, char_class_dict.get(c)) for c in sorted(active_roster))

        current_hash = (
            snap["version"], self.mode_var.get(),
            roster_breeds, tuple(sorted(totals.items())),
            self.clickthrough, self.show_details, self.selected_char,
            self.details_scroll_y, self.view_last_fight, self.classic_scale_percent
        )
        if current_hash == self._last_state_hash: return
        self._last_state_hash = current_hash

        self.canvas.delete("dynamic")
        self._active_card_avatars.clear()

        cw = self._cs(APP_WIDTH, 320)
        cdh = self._cs(DETAILS_HEIGHT, 140)
        hdr_cy = self._cs(17)
        f_tab = self._cfont(9, bold=True)

        active_mode = self.mode_var.get()
        active_x = self._cs(TAB_COORDS.get(active_mode, ("", 50))[1])

        self.canvas.create_image(active_x, hdr_cy, image=self.img_pill_active, anchor="center", tags="dynamic")

        for t_name, (t_disp, t_x) in TAB_COORDS.items():
            color = TEXT_YELLOW if t_name == active_mode else TEXT_GRAY
            self.canvas.create_text(self._cs(t_x), hdr_cy, text=t_name, fill=color, font=f_tab, anchor="center", tags="dynamic")

        hist_color = "#4caf7d" if self.view_last_fight else TEXT_GRAY
        self.canvas.create_text(self._cs(242), hdr_cy, text="Passado", fill=hist_color, font=f_tab, anchor="center", tags="dynamic")

        det_color = TEXT_YELLOW if self.show_details else TEXT_GRAY
        self.canvas.create_text(self._cs(306), hdr_cy, text="Detalhes", fill=det_color, font=f_tab, anchor="center", tags="dynamic")

        self.canvas.create_text(self._cs(378), hdr_cy, text="Dashboard", fill="#FFE066", font=f_tab, anchor="center", tags="dynamic")
        if self.clickthrough:
            self.canvas.create_text(self._cs(419), hdr_cy, text="🔒", fill=TEXT_YELLOW, font=self._cfont(8), anchor="center", tags="dynamic")

        display_order = self._get_ranked_display_order(active_roster, totals) if active_roster else []
        self._last_display_order = display_order

        if display_order:
            max_val = totals.get(display_order[0], 0)
            av_sz = self._cs(50, 32)
            av_off = self._cs(5, 3)

            for i, name in enumerate(display_order):
                val = totals.get(name, 0)
                is_mvp = (val > 0 and val == max_val)

                base_x = self._cs(20 + (i * 75))
                base_y = self._cs(42)

                card_bg = self.img_card_mvp if is_mvp else self.img_card_normal
                self.canvas.create_image(base_x, base_y, image=card_bg, anchor="nw", tags="dynamic")

                breed_id = char_class_dict.get(name)
                tk_avatar = self._get_avatar(name, size=av_sz, breed_id=breed_id)
                self._active_card_avatars.append(tk_avatar)
                self.canvas.create_image(base_x + av_off, base_y + av_off, image=tk_avatar, anchor="nw", tags="dynamic")

                self.canvas.create_text(base_x + self._cs(30), base_y + self._cs(65), text=self._format_num(val), fill=TEXT_YELLOW, font=f_tab, anchor="center", tags="dynamic")

        if self.show_details:
            self.details_canvas.delete("dynamic_det")

            self.details_canvas.create_image(0, 0, image=self.img_details_bg, anchor="nw", tags="dynamic_det")

            target_char = self.selected_char
            if target_char not in active_roster and display_order:
                target_char = display_order[0]

            if target_char:
                char_data = source.get(target_char, {})
                sorted_turns = sorted(char_data.items())
                total_val = sum(v for k, v in sorted_turns)
                total_turns = len(sorted_turns)
                avg = total_val // total_turns if total_turns > 0 else 0

                list_start_y = self._cs(65)
                row_h = self._cs(DETAILS_ROW_HEIGHT, 18)
                visible_h = DETAILS_VISIBLE_ROWS * row_h
                list_end_y = list_start_y + visible_h

                self.max_scroll = max(0, (total_turns * row_h) - visible_h)
                if self.details_auto_scroll:
                    self.details_scroll_y = self.max_scroll
                else:
                    self.details_scroll_y = max(0, min(self.details_scroll_y, self.max_scroll))

                self._last_state_hash = (
                    snap["version"], self.mode_var.get(),
                    roster_breeds, tuple(sorted(totals.items())),
                    self.clickthrough, self.show_details, self.selected_char,
                    self.details_scroll_y, self.view_last_fight, self.classic_scale_percent
                )

                if total_turns == 0:
                    self.details_canvas.create_text(cw // 2, list_start_y + self._cs(30), text="Aguardando ações em combate...", fill=TEXT_GRAY, font=self._cfont(9), anchor="center", tags="dynamic_det")
                else:
                    max_turn_val = max(v for k, v in sorted_turns) if sorted_turns else 1
                    if max_turn_val == 0: max_turn_val = 1

                    for i, (turn_idx, turn_val) in enumerate(sorted_turns):
                        y = list_start_y + (i * row_h) - self.details_scroll_y

                        if y + row_h <= list_start_y or y >= list_end_y:
                            continue

                        if i % 2 == 0:
                            self.details_canvas.create_rectangle(self._cs(15), y, cw - self._cs(15), y + row_h, fill="#222222", outline="", tags="dynamic_det")

                        self.details_canvas.create_text(self._cs(25), y + row_h // 2, text=f"T. {turn_idx}", fill=TEXT_GRAY, font=self._cfont(9), anchor="w", tags="dynamic_det")
                        self.details_canvas.create_text(self._cs(75), y + row_h // 2, text=self._format_num(turn_val), fill="#ffffff", font=self._cfont(9, bold=True), anchor="w", tags="dynamic_det")

                        bar_x = self._cs(160)
                        bar_max_w = self._cs(200)
                        bar_pad = self._cs(10, 5)
                        bar_w = int((turn_val / max_turn_val) * bar_max_w)
                        self.details_canvas.create_rectangle(bar_x, y + bar_pad, bar_x + bar_max_w, y + row_h - bar_pad, fill="#151515", outline="", tags="dynamic_det")
                        if bar_w > 0:
                            self.details_canvas.create_rectangle(bar_x, y + bar_pad, bar_x + bar_w, y + row_h - bar_pad, fill=TEXT_YELLOW, outline="", tags="dynamic_det")

                        pct = int((turn_val / total_val) * 100) if total_val > 0 else 0
                        self.details_canvas.create_text(self._cs(370), y + row_h // 2, text=f"{pct}%", fill=TEXT_GRAY, font=self._cfont(8), anchor="w", tags="dynamic_det")

                self.details_canvas.create_rectangle(0, 0, cw, list_start_y, fill=COLOR_HEADER, outline="", tags="dynamic_det")
                title_color = "#4caf7d" if self.view_last_fight else TEXT_YELLOW
                self.details_canvas.create_text(self._cs(20), self._cs(18), text=f"📊 Estatísticas: {target_char}", fill=title_color, font=self._cfont(10, bold=True), anchor="w", tags="dynamic_det")
                self.details_canvas.create_text(self._cs(20), self._cs(40), text=f"Total: {self._format_num(total_val)}  |  Média: {self._format_num(avg)} / turno", fill="#ffffff", font=self._cfont(9), anchor="w", tags="dynamic_det")

            else:
                self.details_canvas.create_text(cw // 2, cdh // 2, text="Nenhum personagem ativo para análise.", fill=TEXT_GRAY, font=self._cfont(9), anchor="center", tags="dynamic_det")

    def _open_settings(self):
        open_settings_window(
            self,
            app_version=APP_VERSION,
            class_map=CLASS_MAP,
            special_summon_names=SPECIAL_SUMMON_NAMES,
        )

    def _update_custom_hotkey(self):
        new_hk = self.hotkey_var.get().strip().lower()
        self.hotkey_var.set(new_hk)
        self.hotkey_manager.update_hotkey(new_hk)
        self._save_config()

    def _request_open_dashboard(self):
        try:
            self.root.after(0, self._open_dashboard)
        except Exception:
            pass

    def _update_dashboard_hotkey(self):
        new_hk = self.dashboard_hotkey_var.get().strip().lower()
        self.dashboard_hotkey_var.set(new_hk)
        if hasattr(self, "dashboard_hotkey_manager") and self.dashboard_hotkey_manager:
            self.dashboard_hotkey_manager.update_hotkey(new_hk)
        self._save_config()

    def _choose_path(self, parent_win):
        self._modal_dialog_open = True
        try:
            chosen = filedialog.askdirectory(parent=parent_win, initialdir=self.log_path_var.get() or ".")
        finally:
            self._modal_dialog_open = False
        if chosen:
            self.log_path_var.set(chosen)
            self._save_config()
            self.tailer.request_reparse()
        if parent_win and parent_win.winfo_exists():
            parent_win.lift()

    def _on_opacity_change(self, value):
        if self.display_mode == "monoconta":
            if self.opacity_var.get() != 100:
                self.opacity_var.set(100)
            return
        self.classic_opacity_percent = max(0, min(100, int(self.opacity_var.get())))
        self._apply_opacity()
        self._save_config()

    def _apply_clickthrough_hwnd(self, hwnd, enabled: bool):
        if sys.platform != "win32" or not hwnd:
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
            if enabled:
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

    def _toggle_clickthrough(self):
        self.clickthrough = not self.clickthrough
        self._last_state_hash = None
        self._last_fast_ui_key = None
        if self.mono_overlay is not None:
            self.mono_overlay.set_clickthrough(self.clickthrough)
        if self.classic_turns_overlay is not None:
            self.classic_turns_overlay.set_clickthrough(self.clickthrough)
        if sys.platform == "win32":
            for window in [self.root, self.bg_window, self.details_root, self.details_bg]:
                hwnd = self._get_top_hwnd(window)
                if hwnd:
                    self._apply_clickthrough_hwnd(hwnd, self.clickthrough)
        if not self.clickthrough and self.display_mode != "monoconta":
            try:
                self.root.lift(self.bg_window)
            except Exception:
                pass

    def _start_drag_bindings(self):
        self._drag_data = {"x": 0, "y": 0, "dragging": False}

        def on_press(event):
            if event.y < 40:
                self._drag_data["x"] = event.x_root - self.app_x
                self._drag_data["y"] = event.y_root - self.app_y
                self._drag_data["dragging"] = True
            else:
                self._drag_data["dragging"] = False

        def on_drag(event):
            if self._drag_data.get("dragging"):
                self._sync_windows(event.x_root - self._drag_data["x"], event.y_root - self._drag_data["y"])

        self.canvas.bind("<ButtonPress-1>", on_press, add="+")
        self.canvas.bind("<B1-Motion>", on_drag, add="+")
        self.bg_window.bind("<ButtonPress-1>", lambda e: self.root.lift(self.bg_window))
        self.details_bg.bind("<ButtonPress-1>", lambda e: self.details_root.lift(self.details_bg))

    def _quit_app(self):
        if getattr(self, "_quitting", False):
            os._exit(0)
            return
        self._quitting = True
        try:
            if getattr(self, "tray_icon", None) is not None:
                try: self.tray_icon.stop()
                except Exception: pass
            if hasattr(self, "tailer") and self.tailer:
                try: self.tailer.stop()
                except Exception: pass
            if hasattr(self, "hotkey_manager") and self.hotkey_manager:
                try: self.hotkey_manager.stop()
                except Exception: pass
            if hasattr(self, "dashboard_hotkey_manager") and self.dashboard_hotkey_manager:
                try: self.dashboard_hotkey_manager.stop()
                except Exception: pass
            if getattr(self, "mono_overlay", None) is not None:
                try: self.mono_overlay.cleanup()
                except Exception: pass
            if getattr(self, "classic_turns_overlay", None) is not None:
                try: self.classic_turns_overlay.cleanup()
                except Exception: pass
            dash_proc = getattr(self, "_dashboard_proc", None)
            if dash_proc is not None and dash_proc.poll() is None:
                try:
                    if dash_proc.stdin:
                        dash_proc.stdin.close()
                except Exception:
                    pass
                try:
                    dash_proc.wait(timeout=1.2)
                except Exception:
                    try:
                        dash_proc.terminate()
                    except Exception:
                        pass
            try: self._save_config()
            except Exception: pass
            try: keyboard.unhook_all()
            except Exception: pass
            try: self.root.quit()
            except Exception: pass
            try: self.root.destroy()
            except Exception: pass
        finally:
            os._exit(0)

    def run(self):
        self.root.mainloop()

_APP_MUTEX = None

if __name__ == "__main__":
    if "--dashboard" in sys.argv:
        import dashboard_combates as _dc
        _dc.main([a for a in sys.argv[1:] if a != "--dashboard"])
        sys.exit(0)
    if sys.platform == "win32":
        _k32 = ctypes.windll.kernel32
        _k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        _k32.CreateMutexW.restype = ctypes.c_void_p
        _k32.GetLastError.argtypes = []
        _k32.GetLastError.restype = ctypes.c_uint32
        _APP_MUTEX_GLOBAL = _k32.CreateMutexW(None, False, "WakfuDamageMeter_SingleInstance_Mutex")
        if _k32.GetLastError() == 183:
            sys.exit(0)
        _APP_MUTEX = _k32.CreateMutexW(None, False, "WakfuDamageMeter_Mutex_2_0_8_2")
        if _k32.GetLastError() == 183:
            sys.exit(0)
    app = OverlayApp()
    app.run()