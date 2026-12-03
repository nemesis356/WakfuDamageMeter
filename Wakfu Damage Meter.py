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

import keyboard
from PIL import Image, ImageDraw, ImageTk, ImageOps

try:
    import openpyxl
    from openpyxl.chart import BarChart, LineChart, Reference
    from openpyxl.styles import Font as CellFont, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    from openpyxl.xml.functions import fromstring
    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False

try:
    from modo_monoconta import MonoAccountOverlay
    HAS_MONOCONTA = True
except Exception:
    MonoAccountOverlay = None
    HAS_MONOCONTA = False

from janela_configuracoes import open_settings_window
from historico_combates import (
    CombatHistoryStore,
    HISTORY_DB_FILENAME,
    build_combat_record_from_snapshot,
    load_dashboard_prefs,
    should_ignore_record,
)
try:
    from dashboard_combates import launch_dashboard_subprocess
except Exception:
    launch_dashboard_subprocess = None

# ============================== CONFIG E CORES ==============================

APP_VERSION = "2.0.0.0"
CONFIG_SCHEMA_VERSION = 4
UPDATE_JSON_URL = "https://raw.githubusercontent.com/nemesis356/wakfu-overlay-updater/refs/heads/main/versao.txt"

DEFAULT_LOG_PATH = os.path.expandvars(r"%APPDATA%\zaap\gamesLogs\wakfu\logs")
POLL_INTERVAL_SECONDS = 0.25
CONFIG_FILENAME = "wakfu_damage_meter_config.json"
HISTORY_FILENAME = "historico_danos.json"
EXCEL_FILENAME = "Wakfu_Historico_De_Danos.xlsx"

MAX_FIGHTS_PER_LEVEL = 30
MAX_ENDED_FIGHT_IDS = 500
EXCEL_MIN_DAMAGE_SHARE = 0.10  # Participação mínima (10%) no dano total da faixa de nível para exibição no Excel

EXCEL_CHAR_PALETTE = ["2E6BE6", "D9534F", "2E9E5B", "8E44AD", "E67E22", "16A085"]
C_NS = "http://schemas.openxmlformats.org/drawingml/2006/chart"
A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"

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
    # BUG-009: Feitiços explicitamente de Luz (ex.: Lúmen da Beléfone 1.94) são logados como (Luz) (<elemento base>)
    if "Luz" in found and (
        skill_name in LIGHT_ELEMENT_SKILLS
        or any(str(t).strip() in LIGHT_ELEMENT_SKILLS for t in tag_list)
    ):
        return "Luz"
    # Quando o log traz (Luz) (Fogo) (ex.: Huppermago/Hemofilia), prioriza o elemento base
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
    "Hemorragia", "Hemofilia", "Flamejante", "Conflagração", "Toxinas", "Tetatoxina",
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
UNTAGGED_TARGET_DOTS = frozenset({"Conflagração"})
ENVIRONMENTAL_DAMAGE_TAGS = frozenset({"Artefato de Stasis"})
BLOCK_RE = re.compile(r"^(?P<who>.+?):\s*[\d.]+\s*Bloqueio\b")
LEAVE_BATTLE_RE = re.compile(r"^(?P<who>.+?) abandonou a batalha!\s*$")
OWNED_OBJECT_RE = re.compile(r"^\[(?P<owner>.+?)\]\s+(?P<obj>.+)$")

LEVEL_PREFIX_RE = re.compile(r"^[Nn][íi]vel\s*")
LEVEL_INVALID_CHARS_RE = re.compile(r"[\\/*?:\[\]]")
LEVEL_NUM_RE = re.compile(r"\d+")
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
            self.summon_owner = {}
            self.tag_owner = {}
            self.self_owned_carriers = defaultdict(list)
            self.pending_untagged_dots = defaultdict(list)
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
        initial_ranked = [(name, dmg) for name, dmg in enemies_ranked if name in initial_alive]
        if initial_ranked:
            main_enemy = initial_ranked[0][0]
            enemies_list = [name for name, _ in enemies_ranked]
        elif enemies_ranked:
            main_enemy = enemies_ranked[0][0]
            enemies_list = [name for name, _ in enemies_ranked]
        elif initial_alive:
            enemies_list = sorted(self.enemy_entities)
            main_enemy = sorted(initial_alive)[0]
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
                            same_active_cast = (
                                bool(self.last_cast_spell)
                                and self._resolve_caster_owner(caster) == self.current_caster
                            )
                            if not same_active_cast or tag_name in INDEPENDENT_TRIGGER_TAGS:
                                matched_skill = tag_name
                            break
                        elif tag_name == "Hemofilia":
                            sram = self.tag_owner.get("Hemorragia") or self._find_class_owner("4")
                            if sram:
                                caster = sram
                                self._safe_assign_tag("Hemofilia", sram)
                                matched_skill = "Hemofilia"
                                break
                        elif tag_name in STICKY_OWNER_EFFECTS:
                            if self.current_caster:
                                self._safe_assign_tag(tag_name, self.current_caster)
                            matched_skill = tag_name
                            break

                if (
                    sign == "-"
                    and not is_ally_target
                    and not special_tags
                    and "Luz" in tag_list
                    and "Neutro" not in tag_list
                ):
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
                    self.last_update_ts = time.time()
                    self.version += 1
                return

            status_m = STATUS_APPLY_RE.match(content) if ("(" in content and ("Nv." in content or "Nív." in content)) else None
            if status_m:
                self.is_combat_active = True
                self.active_aoe_effect.clear()
                target_name = status_m.group("target").strip()
                effect = status_m.group("effect").strip()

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
                if target_ally_owner and target_name == self.last_damaged_ally:
                    base_caster = target_ally_owner
                elif self.current_caster and self._is_player_entity(self.current_caster):
                    base_caster = self.current_caster
                elif target_ally_owner:
                    base_caster = target_ally_owner
                elif self.current_caster:
                    base_caster = self.current_caster
                elif self.last_turn_owner and self._is_player_entity(self.last_turn_owner):
                    base_caster = self.last_turn_owner
                else:
                    base_caster = None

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
                self.last_cast_spell = spell
                self.last_cast_is_crit = is_crit_cast
                self._cast_seq += 1
                self.active_raw_caster = raw_caster
                self._last_hit_ctx = None

                if self._is_player_entity(caster):
                    self.casts_total[caster] += 1
                    self.skill_casts_total[caster][spell] += 1
                    if is_crit_cast:
                        self.casts_crit[caster] += 1
                        self.skill_casts_crit[caster][spell] += 1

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
        if not path: return None
        if os.path.isfile(path):
            if os.path.basename(path).lower().startswith(("wakfu_chat", "wakfu_animation")):
                sibling_main = os.path.join(os.path.dirname(path), "wakfu.log")
                if os.path.isfile(sibling_main):
                    return sibling_main
            return path
        if os.path.isdir(path):
            main_log = os.path.join(path, "wakfu.log")
            if os.path.isfile(main_log):
                return main_log
            candidates = [
                f for f in glob.glob(os.path.join(path, "*.log"))
                if not os.path.basename(f).lower().startswith(("wakfu_chat", "wakfu_animation"))
            ]
            return max(candidates, key=os.path.getmtime) if candidates else None
        return None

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
        self.level_dialog_window = None
        self._modal_dialog_open = False
        self._popup_menu_open = False
        self._settings_dropdown_win = None

        self.show_details = False
        self.roster = set()
        self.included_chars = set()
        self.excel_enabled = True
        self.excel_manual_mode = False
        self.excel_manual_chars = set()
        self.last_entered_level = ""
        self.display_mode = "classic"
        self.mono_target_char = ""
        self.mono_auto_switch = False
        self.mono_hero_chars = set()
        self.mono_party_rail_enabled = False
        self.mono_party_rail_x = None
        self.mono_party_rail_y = None
        self.classic_scale_percent = 100
        self.mono_scale_percent = 100
        self.mono_party_rail_scale_percent = 100
        self.mono_x = None
        self.mono_y = None
        self.mono_records = {}
        self.mono_overlay = None

        self._sync_windows(self.app_x, self.app_y)

        self.pending_fight_queue = []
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
        self.state.on_fight_end_callback = self._trigger_level_prompt
        self.state.on_fight_start_callback = self._trigger_fight_start

        self._history_lock = threading.Lock()
        self.combat_history = defaultdict(list)
        self._load_history_db()
        try:
            self.combat_store = CombatHistoryStore(os.path.join(BASE_DIR, HISTORY_DB_FILENAME))
        except Exception:
            self.combat_store = None

        self._last_state_hash = None
        self._last_fast_ui_key = None
        self._last_display_order = None
        self._last_saved_config_json = None
        self._topmost_tick = 0
        self._prev_dialog_open = False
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
        self.mono_scale_var = tk.IntVar(value=100)
        self.mono_party_rail_scale_var = tk.IntVar(value=100)
        self.hotkey_var = tk.StringVar(value="ctrl+f12")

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
                initial_x=self.mono_x,
                initial_y=self.mono_y,
                initial_records=self.mono_records,
                initial_auto_switch=self.mono_auto_switch,
                initial_hero_chars=self.mono_hero_chars,
                initial_party_rail_enabled=self.mono_party_rail_enabled,
                initial_party_rail_x=self.mono_party_rail_x,
                initial_party_rail_y=self.mono_party_rail_y,
                initial_scale_percent=self.mono_scale_percent,
                initial_party_rail_scale_percent=self.mono_party_rail_scale_percent
            )
            self.mono_overlay.set_target_char(self.mono_target_char)

        self.hotkey_manager = CustomHotkeyManager(callback=self._request_clickthrough_toggle)
        self.hotkey_manager.update_hotkey(self.hotkey_var.get())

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
        with self._history_lock:
            for recs in self.combat_history.values():
                for r in recs:
                    known.update(r.get("damage", {}).keys())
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

    def _on_mono_scale_changed(self, value):
        pct = self._clamp_scale_percent(value)
        self.mono_scale_var.set(pct)
        if pct == self.mono_scale_percent:
            return
        self.mono_scale_percent = pct
        if self.mono_overlay is not None:
            self.mono_overlay.set_scale_percent(pct)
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
            self.opacity_var.set(100)
            self.bg_window.withdraw()
            self.root.withdraw()
            self.details_bg.withdraw()
            self.details_root.withdraw()
            self._set_taskbar_visibility(self.root, show=False)
            self.mono_overlay.set_target_char(self.mono_target_char)
            self.mono_overlay.set_auto_switch(self.mono_auto_switch)
            self.mono_overlay.set_party_rail_enabled(self.mono_party_rail_enabled)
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
            self._last_state_hash = None
            self._last_fast_ui_key = None

    # ============================== HISTÓRICO E AGREGAÇÃO EXCEL (MÁX 30 LUTAS) ==============================

    def _normalize_level_key(self, raw_lvl: str) -> str:
        cleaned = LEVEL_PREFIX_RE.sub("", str(raw_lvl).strip())
        cleaned = LEVEL_INVALID_CHARS_RE.sub("-", cleaned).strip()
        return cleaned or "Geral"

    def _parse_timestamp_sort_key(self, ts_str: str):
        try:
            return (0, time.mktime(time.strptime(str(ts_str).strip(), "%d/%m/%Y %H:%M:%S")))
        except Exception:
            return (1, str(ts_str))

    def _trim_level_history(self, norm_lvl: str):
        if len(self.combat_history[norm_lvl]) > MAX_FIGHTS_PER_LEVEL:
            self.combat_history[norm_lvl] = self.combat_history[norm_lvl][-MAX_FIGHTS_PER_LEVEL:]

    def _add_or_merge_fight_record(self, lvl_key: str, timestamp_str: str, damage_dict: dict, trim: bool = True, allow_zero: bool = None):
        if not timestamp_str or not isinstance(damage_dict, dict):
            return False
        clean_dmg = {}
        for k, v in damage_dict.items():
            try:
                val = int(float(v))
                if val >= 0:
                    clean_dmg[str(k).strip()] = val
            except (ValueError, TypeError):
                pass
        if allow_zero is None:
            allow_zero = bool(getattr(self, "excel_manual_mode", False))
        if not clean_dmg or (not allow_zero and max(clean_dmg.values(), default=0) == 0):
            return False

        norm_lvl = self._normalize_level_key(lvl_key)
        ts_clean = str(timestamp_str).strip()
        for existing in self.combat_history[norm_lvl]:
            if existing.get("timestamp") == ts_clean:
                changed = False
                for ch, val in clean_dmg.items():
                    if ch not in existing["damage"] or val > existing["damage"].get(ch, 0):
                        existing["damage"][ch] = val
                        changed = True
                return changed

        self.combat_history[norm_lvl].append({
            "timestamp": ts_clean,
            "damage": clean_dmg
        })
        self.combat_history[norm_lvl].sort(key=lambda r: self._parse_timestamp_sort_key(r.get("timestamp", "")))
        if trim:
            self._trim_level_history(norm_lvl)
        return True

    def _merge_existing_excel(self, filepath: str = None) -> bool:
        if not HAS_OPENPYXL:
            return False
        target_xlsx = filepath or os.path.join(BASE_DIR, EXCEL_FILENAME)
        if not os.path.exists(target_xlsx):
            return False

        before_snapshot = {
            k: [(r["timestamp"], dict(r["damage"])) for r in v]
            for k, v in self.combat_history.items()
        }

        wb_old = None
        try:
            wb_old = openpyxl.load_workbook(target_xlsx, data_only=True)
            for sheetname in wb_old.sheetnames:
                if not sheetname.lower().startswith(("nível", "nivel")):
                    continue
                lvl_key = self._normalize_level_key(sheetname)
                ws_old = wb_old[sheetname]
                if ws_old.max_row < 2:
                    continue

                header_row = [cell.value for cell in ws_old[1]]
                if not header_row:
                    continue

                first_col_txt = str(header_row[0] or "").strip()
                if first_col_txt == "# Luta":
                    ts_col_idx = 1
                elif first_col_txt in ("Data/Hora", "Data / Hora"):
                    ts_col_idx = 0
                else:
                    continue

                char_cols = []
                for col_idx in range(ts_col_idx + 1, len(header_row)):
                    h_val = header_row[col_idx]
                    if h_val is None:
                        break
                    h_str = str(h_val).strip()
                    if not h_str or h_str == "Total da Equipe" or h_str.startswith(("📊", "🏆", "★")):
                        break
                    char_cols.append((col_idx, h_str))

                if not char_cols:
                    continue

                for row_vals in ws_old.iter_rows(min_row=2, values_only=True):
                    if not row_vals or len(row_vals) <= ts_col_idx or row_vals[ts_col_idx] is None:
                        continue
                    ts_str = str(row_vals[ts_col_idx]).strip()
                    if not ts_str or ts_str.upper().startswith(("MÉDIA", "MEDIA", "RECORDE", "TOTAL")):
                        continue
                    dmg_dict = {}
                    for col_idx, char_name in char_cols:
                        if col_idx < len(row_vals) and row_vals[col_idx] is not None:
                            try:
                                dmg_dict[char_name] = int(float(row_vals[col_idx]))
                            except (ValueError, TypeError):
                                pass
                    self._add_or_merge_fight_record(lvl_key, ts_str, dmg_dict, trim=False)
        except Exception:
            pass
        finally:
            if wb_old is not None:
                try: wb_old.close()
                except Exception: pass

        for lvl_k in list(self.combat_history.keys()):
            self.combat_history[lvl_k].sort(key=lambda r: self._parse_timestamp_sort_key(r.get("timestamp", "")))
            self._trim_level_history(lvl_k)

        after_snapshot = {
            k: [(r["timestamp"], dict(r["damage"])) for r in v]
            for k, v in self.combat_history.items()
        }
        return after_snapshot != before_snapshot

    def _load_history_db(self):
        with self._history_lock:
            db_path = os.path.join(BASE_DIR, HISTORY_FILENAME)
            try:
                with open(db_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    for lvl, records in data.items():
                        if isinstance(records, list):
                            for rec in records:
                                if isinstance(rec, dict):
                                    self._add_or_merge_fight_record(lvl, rec.get("timestamp", ""), rec.get("damage", {}), trim=False, allow_zero=True)
            except Exception:
                pass

            for lvl_k in list(self.combat_history.keys()):
                self.combat_history[lvl_k].sort(key=lambda r: self._parse_timestamp_sort_key(r.get("timestamp", "")))
                self._trim_level_history(lvl_k)

            if self._merge_existing_excel():
                self._save_history_db_unlocked()

    def _save_history_db_unlocked(self):
        db_path = os.path.join(BASE_DIR, HISTORY_FILENAME)
        temp_path = os.path.join(BASE_DIR, f"~temp_{HISTORY_FILENAME}")
        try:
            for lvl_k in list(self.combat_history.keys()):
                self._trim_level_history(lvl_k)
            with open(temp_path, "w", encoding="utf-8") as f:
                json.dump(self.combat_history, f, ensure_ascii=False, indent=2)
            os.replace(temp_path, db_path)
        except Exception:
            if os.path.exists(temp_path):
                try: os.remove(temp_path)
                except Exception: pass

    def _save_history_db(self):
        with self._history_lock:
            self._save_history_db_unlocked()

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

    def _open_dashboard(self):
        if launch_dashboard_subprocess is None:
            return
        proc = getattr(self, "_dashboard_proc", None)
        if proc is not None and proc.poll() is None:
            return
        db_path = os.path.join(BASE_DIR, HISTORY_DB_FILENAME)
        self._dashboard_proc = launch_dashboard_subprocess(BASE_DIR, db_path, self._config_path())

    def _trigger_level_prompt(self, end_snap):
        if getattr(self, "combat_store", None) is not None:
            threading.Thread(target=self._persist_combat_to_db, args=(end_snap,), daemon=True).start()
        if not getattr(self, "excel_enabled", True):
            return
        self.pending_fight_queue.append(end_snap)

    def _force_window_focus(self, dialog, entry):
        if not dialog or not dialog.winfo_exists():
            return
        try:
            dialog.attributes("-topmost", True)
            dialog.lift()
            if sys.platform == "win32":
                user32 = ctypes.windll.user32
                kernel32 = ctypes.windll.kernel32
                user32.GetForegroundWindow.argtypes = []
                user32.GetForegroundWindow.restype = ctypes.c_void_p
                user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
                user32.GetWindowThreadProcessId.restype = ctypes.c_uint32
                kernel32.GetCurrentThreadId.argtypes = []
                kernel32.GetCurrentThreadId.restype = ctypes.c_uint32
                user32.AttachThreadInput.argtypes = [ctypes.c_uint32, ctypes.c_uint32, ctypes.c_int]
                user32.AttachThreadInput.restype = ctypes.c_int
                user32.keybd_event.argtypes = [ctypes.c_ubyte, ctypes.c_ubyte, ctypes.c_uint32, ctypes.c_size_t]
                user32.keybd_event.restype = None
                user32.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
                user32.ShowWindow.restype = ctypes.c_int
                user32.BringWindowToTop.argtypes = [ctypes.c_void_p]
                user32.BringWindowToTop.restype = ctypes.c_int
                user32.SetForegroundWindow.argtypes = [ctypes.c_void_p]
                user32.SetForegroundWindow.restype = ctypes.c_int
                user32.SetActiveWindow.argtypes = [ctypes.c_void_p]
                user32.SetActiveWindow.restype = ctypes.c_void_p
                hwnd = self._get_top_hwnd(dialog)
                if hwnd:
                    fg_hwnd = user32.GetForegroundWindow()
                    fg_tid = user32.GetWindowThreadProcessId(fg_hwnd, None) if fg_hwnd else 0
                    cur_tid = kernel32.GetCurrentThreadId()
                    attached = False
                    if fg_tid and fg_tid != cur_tid:
                        attached = bool(user32.AttachThreadInput(fg_tid, cur_tid, True))
                    try:
                        user32.keybd_event(0xFF, 0, 0, 0)
                        user32.keybd_event(0xFF, 0, 2, 0)
                        user32.ShowWindow(hwnd, 5)
                        user32.BringWindowToTop(hwnd)
                        user32.SetForegroundWindow(hwnd)
                        user32.SetActiveWindow(hwnd)
                    finally:
                        if attached:
                            user32.AttachThreadInput(fg_tid, cur_tid, False)
            dialog.focus_force()
            entry.focus_force()
            entry.focus_set()
            entry.icursor(tk.END)
            if entry.get():
                entry.select_range(0, tk.END)
        except Exception:
            pass

    def _select_excel_combat_chars(self, combat_totals: dict) -> dict:
        if not combat_totals:
            return {}

        if getattr(self, "excel_manual_mode", False):
            manual_set = getattr(self, "excel_manual_chars", set())
            return {
                c: max(0, int(v))
                for c, v in combat_totals.items()
                if c in manual_set
            }

        clean_totals = {c: max(0, int(v)) for c, v in combat_totals.items()}
        combat_total_dmg = sum(clean_totals.values())
        if combat_total_dmg <= 0:
            return {}

        # Calcula o dano médio e a participação de cada combatente neste combate antes de salvar
        _combat_avg_dmg = combat_total_dmg / len(clean_totals)
        dps_chars = {
            c: v for c, v in clean_totals.items()
            if v > 0 and (v / combat_total_dmg) >= EXCEL_MIN_DAMAGE_SHARE
        }
        if not dps_chars:
            top_char = max(clean_totals, key=lambda c: clean_totals[c])
            if clean_totals[top_char] > 0:
                dps_chars = {top_char: clean_totals[top_char]}
        return dps_chars

    def _show_level_dialog(self, end_snap):
        if not end_snap or not getattr(self, "excel_enabled", True):
            return
        source = end_snap.get("damage", {})
        active_roster = self._get_active_roster(end_snap)

        totals = {char: sum(source.get(char, {}).values()) for char in active_roster}
        if not totals or max(totals.values(), default=0) == 0:
            return

        excel_totals = self._select_excel_combat_chars(totals)
        if not excel_totals:
            return

        if self.level_dialog_window and self.level_dialog_window.winfo_exists():
            try: self.level_dialog_window.destroy()
            except Exception: pass

        dialog = tk.Toplevel(self.root)
        dialog.withdraw()
        self.level_dialog_window = dialog
        dialog.title("Gravar Combate")
        dialog.config(bg=COLOR_BODY)
        dialog.attributes("-topmost", True)

        if self.display_mode == "monoconta" and self.mono_overlay is not None:
            scr_w = self.root.winfo_screenwidth()
            dialog_x = max(10, min(self.mono_overlay.pos_x + 30, scr_w - 265))
            dialog_y = max(10, self.mono_overlay.pos_y + 60)
        else:
            dialog_x = self.app_x + (APP_WIDTH // 2) - 125
            offset_y = (DETAILS_HEIGHT + 15) if self.show_details else 10
            dialog_y = self.app_y + APP_HEIGHT + offset_y
        dialog.geometry(f"250x120+{dialog_x}+{dialog_y}")

        icon_path = self._resource_path("icone.ico")
        if os.path.exists(icon_path):
            try: dialog.iconbitmap(icon_path)
            except Exception: pass

        tk.Label(dialog, text="Combate encerrado!\nQual a faixa de nível da luta? (ex: 140)", bg=COLOR_BODY, fg="#fff", font=("Segoe UI", 9)).pack(pady=10)

        entry = tk.Entry(dialog, bg="#2a2a35", fg="#fff", insertbackground="#fff", justify="center", font=("Segoe UI", 10, "bold"))
        entry.pack(pady=5)
        if self.last_entered_level:
            entry.insert(0, self.last_entered_level)
            entry.select_range(0, tk.END)

        action_done = {"flag": False}

        def save(event=None):
            if action_done["flag"]:
                return "break"
            action_done["flag"] = True
            raw_lvl = entry.get().strip()
            try:
                dialog.destroy()
            except Exception:
                pass
            if raw_lvl:
                norm_lvl = self._normalize_level_key(raw_lvl)
                self.last_entered_level = norm_lvl
                self._save_config()
                ts_now = time.strftime("%d/%m/%Y %H:%M:%S")
                with self._history_lock:
                    self._add_or_merge_fight_record(norm_lvl, ts_now, excel_totals, trim=True)
                    self._save_history_db_unlocked()
                threading.Thread(target=self._export_excel, kwargs={"silent": True}, daemon=True).start()
            return "break"

        def skip(event=None):
            if action_done["flag"]:
                return "break"
            action_done["flag"] = True
            try:
                dialog.destroy()
            except Exception:
                pass
            return "break"

        btn_frame = tk.Frame(dialog, bg=COLOR_BODY)
        btn_frame.pack()
        tk.Button(btn_frame, text="Salvar", command=save, bg="#4caf7d", fg="#fff", bd=0, width=10).pack(side="left", padx=5)
        tk.Button(btn_frame, text="Ignorar", command=skip, bg="#e05c5c", fg="#fff", bd=0, width=10).pack(side="left", padx=5)

        entry.bind("<Return>", save)
        entry.bind("<KP_Enter>", save)
        entry.bind("<Escape>", skip)
        dialog.bind("<Return>", save)
        dialog.bind("<KP_Enter>", save)
        dialog.bind("<Escape>", skip)

        dialog.update_idletasks()
        self._set_taskbar_visibility(dialog, show=False)
        dialog.deiconify()
        dialog.update_idletasks()
        self._set_taskbar_visibility(dialog, show=False)
        self._force_window_focus(dialog, entry)
        dialog.after(60, lambda: self._force_window_focus(dialog, entry))
        dialog.after(180, lambda: self._force_window_focus(dialog, entry))

    # ============================== EXPORTAÇÃO EXCEL (SIMÉTRICA E CALIBRADA) ==============================

    def _make_txpr_xml(self, size_pt: int, bold: bool = True, color_hex: str = "181920"):
        sz = int(size_pt * 100)
        b_val = "1" if bold else "0"
        return fromstring(
            f'<c:txPr xmlns:c="{C_NS}" xmlns:a="{A_NS}">'
            f'<a:bodyPr/><a:lstStyle/>'
            f'<a:p><a:pPr>'
            f'<a:defRPr sz="{sz}" b="{b_val}">'
            f'<a:solidFill><a:srgbClr val="{color_hex}"/></a:solidFill>'
            f'<a:latin typeface="Segoe UI"/>'
            f'<a:ea typeface="Segoe UI"/>'
            f'<a:cs typeface="Segoe UI"/>'
            f'</a:defRPr>'
            f'</a:pPr><a:endParaRPr lang="pt-BR" sz="{sz}" b="{b_val}"/></a:p>'
            f'</c:txPr>'
        )

    def _make_rich_title_xml(self, text_str: str, size_pt: int, bold: bool = True, color_hex: str = "181920"):
        sz = int(size_pt * 100)
        b_val = "1" if bold else "0"
        safe_txt = (
            str(text_str)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
        )
        return fromstring(
            f'<c:title xmlns:c="{C_NS}" xmlns:a="{A_NS}">'
            f'<c:tx><c:rich>'
            f'<a:bodyPr/><a:lstStyle/>'
            f'<a:p>'
            f'<a:pPr><a:defRPr sz="{sz}" b="{b_val}">'
            f'<a:solidFill><a:srgbClr val="{color_hex}"/></a:solidFill>'
            f'<a:latin typeface="Segoe UI"/>'
            f'<a:ea typeface="Segoe UI"/>'
            f'<a:cs typeface="Segoe UI"/>'
            f'</a:defRPr></a:pPr>'
            f'<a:r>'
            f'<a:rPr lang="pt-BR" sz="{sz}" b="{b_val}">'
            f'<a:solidFill><a:srgbClr val="{color_hex}"/></a:solidFill>'
            f'<a:latin typeface="Segoe UI"/>'
            f'<a:ea typeface="Segoe UI"/>'
            f'<a:cs typeface="Segoe UI"/>'
            f'</a:rPr>'
            f'<a:t>{safe_txt}</a:t>'
            f'</a:r>'
            f'<a:endParaRPr lang="pt-BR" sz="{sz}" b="{b_val}"/>'
            f'</a:p>'
            f'</c:rich></c:tx>'
            f'<c:layout/><c:overlay val="0"/>'
            f'</c:title>'
        )

    def _replace_title_xml(self, parent_el, text_str: str, size_pt: int, bold: bool = True, color_hex: str = "181920"):
        if parent_el is None:
            return
        new_title = self._make_rich_title_xml(text_str, size_pt, bold=bold, color_hex=color_hex)
        old_title = parent_el.find(f"{{{C_NS}}}title")
        if old_title is not None:
            idx = list(parent_el).index(old_title)
            parent_el.remove(old_title)
            parent_el.insert(idx, new_title)
        else:
            parent_el.insert(0, new_title)

    def _inject_chart_font_xml(self, chart, num_series: int, main_title: str, x_title: str, y_title: str):
        chart.style = None
        orig_to_tree = chart.to_tree

        def custom_to_tree(tagname=None, idx=None, namespace=None):
            tree = orig_to_tree(tagname=tagname, idx=idx, namespace=namespace)
            self._replace_title_xml(tree, main_title, 15, bold=True, color_hex="181920")

            plot_area = tree.find(f"{{{C_NS}}}plotArea")
            if plot_area is not None:
                for ax in plot_area.findall(f"{{{C_NS}}}catAx"):
                    self._replace_title_xml(ax, x_title, 13, bold=True, color_hex="181920")
                    old_txpr = ax.find(f"{{{C_NS}}}txPr")
                    if old_txpr is not None:
                        ax.remove(old_txpr)
                    cross_el = ax.find(f"{{{C_NS}}}crossAx")
                    if cross_el is not None:
                        c_idx = list(ax).index(cross_el)
                        ax.insert(c_idx, self._make_txpr_xml(12, bold=True, color_hex="212529"))
                    else:
                        ax.append(self._make_txpr_xml(12, bold=True, color_hex="212529"))

                for ax in plot_area.findall(f"{{{C_NS}}}valAx"):
                    self._replace_title_xml(ax, y_title, 13, bold=True, color_hex="181920")
                    old_txpr = ax.find(f"{{{C_NS}}}txPr")
                    if old_txpr is not None:
                        ax.remove(old_txpr)
                    cross_el = ax.find(f"{{{C_NS}}}crossAx")
                    if cross_el is not None:
                        c_idx = list(ax).index(cross_el)
                        ax.insert(c_idx, self._make_txpr_xml(12, bold=True, color_hex="212529"))
                    else:
                        ax.append(self._make_txpr_xml(12, bold=True, color_hex="212529"))

            old_leg = tree.find(f"{{{C_NS}}}legend")
            if old_leg is not None:
                leg_idx = list(tree).index(old_leg)
                tree.remove(old_leg)
                new_leg = fromstring(f'<c:legend xmlns:c="{C_NS}"><c:legendPos val="t"/></c:legend>')
                for s_idx in range(num_series):
                    le = fromstring(f'<c:legendEntry xmlns:c="{C_NS}"><c:idx val="{s_idx}"/></c:legendEntry>')
                    le.append(self._make_txpr_xml(14, bold=True, color_hex="181920"))
                    new_leg.append(le)
                new_leg.append(fromstring(f'<c:layout xmlns:c="{C_NS}"/>'))
                new_leg.append(fromstring(f'<c:overlay xmlns:c="{C_NS}" val="0"/>'))
                new_leg.append(self._make_txpr_xml(14, bold=True, color_hex="181920"))
                tree.insert(leg_idx, new_leg)
            return tree

        chart.to_tree = custom_to_tree

    def _set_col_width(self, ws, col_letter: str, width_val: float):
        ws.column_dimensions[col_letter].width = float(width_val)

    def _export_excel(self, silent: bool = True):
        if not HAS_OPENPYXL or not getattr(self, "excel_enabled", True):
            return

        try:
            filepath = os.path.join(BASE_DIR, EXCEL_FILENAME)
            temp_filepath = os.path.join(BASE_DIR, f"~temp_{EXCEL_FILENAME}")

            with self._history_lock:
                if not self.combat_history and os.path.exists(filepath):
                    if self._merge_existing_excel(filepath):
                        self._save_history_db_unlocked()
                history_snapshot = {
                    lvl: [
                        {"timestamp": r["timestamp"], "damage": dict(r["damage"])}
                        for r in recs[-MAX_FIGHTS_PER_LEVEL:]
                    ]
                    for lvl, recs in self.combat_history.items() if recs
                }

            if not history_snapshot:
                return

            wb = openpyxl.Workbook()
            default_sheet = wb.active

            dark_header_fill = PatternFill(start_color="181920", end_color="181920", fill_type="solid")
            sub_header_fill = PatternFill(start_color="252733", end_color="252733", fill_type="solid")
            zebra_even_fill = PatternFill(start_color="F3F5F9", end_color="F3F5F9", fill_type="solid")
            zebra_odd_fill = PatternFill(start_color="FFFFFF", end_color="FFFFFF", fill_type="solid")
            mvp_fill = PatternFill(start_color="FFF4CC", end_color="FFF4CC", fill_type="solid")
            record_fill = PatternFill(start_color="DDF3E4", end_color="DDF3E4", fill_type="solid")
            summary_even_fill = PatternFill(start_color="F8F9FC", end_color="F8F9FC", fill_type="solid")

            title_font = CellFont(name="Segoe UI", size=14, bold=True, color="E8C95A")
            white_header_font = CellFont(name="Segoe UI", size=14, bold=True, color="FFFFFF")
            sub_header_font = CellFont(name="Segoe UI", size=13, bold=True, color="FFFFFF")
            idx_font = CellFont(name="Segoe UI", size=13, bold=True, color="495057")
            date_font = CellFont(name="Segoe UI", size=13, bold=True, color="212529")
            num_font = CellFont(name="Segoe UI", size=14, bold=True, color="212529")
            mvp_font = CellFont(name="Segoe UI", size=14, bold=True, color="856404")
            record_font = CellFont(name="Segoe UI", size=14, bold=True, color="155724")
            total_font = CellFont(name="Segoe UI", size=14, bold=True, color="1A1A2E")

            center_align = Alignment(horizontal="center", vertical="center", shrink_to_fit=False)

            thin_side = Side(border_style="thin", color="DCE1E7")
            header_bottom_side = Side(border_style="medium", color="E8C95A")
            cell_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
            header_border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=header_bottom_side)

            char_fills = [
                PatternFill(start_color=c, end_color=c, fill_type="solid")
                for c in EXCEL_CHAR_PALETTE
            ]

            def sort_level_key(val):
                nums = LEVEL_NUM_RE.findall(str(val))
                return (int(nums[0]) if nums else 999999, str(val))

            sheets_created = 0
            for lvl in sorted(history_snapshot.keys(), key=sort_level_key):
                fights = history_snapshot[lvl][-MAX_FIGHTS_PER_LEVEL:]
                if not fights:
                    continue

                raw_chars = set()
                for f in fights:
                    raw_chars.update(f["damage"].keys())

                if getattr(self, "excel_manual_mode", False):
                    manual_set = getattr(self, "excel_manual_chars", set())
                    all_chars = sorted([c for c in raw_chars if c in manual_set])
                    if not all_chars:
                        continue
                else:
                    char_combat_shares = defaultdict(list)
                    char_total_dmg = defaultdict(int)
                    for f in fights:
                        f_dmg = {c: max(0, int(v)) for c, v in f["damage"].items()}
                        f_total = sum(f_dmg.values())
                        if f_total > 0:
                            for c, v in f_dmg.items():
                                char_total_dmg[c] += v
                                char_combat_shares[c].append(v / f_total)

                    if sum(char_total_dmg.values()) <= 0:
                        continue

                    all_chars = sorted([
                        c for c in raw_chars
                        if char_combat_shares[c]
                        and (sum(char_combat_shares[c]) / len(char_combat_shares[c])) >= EXCEL_MIN_DAMAGE_SHARE
                    ])
                    if not all_chars:
                        all_chars = [max(raw_chars, key=lambda c: char_total_dmg[c])]

                clean_lvl = self._normalize_level_key(lvl)
                base_title = f"Nível {clean_lvl}"[:31]
                sheet_title = base_title
                suffix = 2
                while sheet_title in wb.sheetnames:
                    sheet_title = f"{base_title[:28]}_{suffix}"
                    suffix += 1

                ws = wb.create_sheet(title=sheet_title)
                ws.views.sheetView[0].showGridLines = False
                ws.freeze_panes = "A2"
                sheets_created += 1

                max_per_char = {
                    c: max([int(f["damage"].get(c, 0)) for f in fights], default=0)
                    for c in all_chars
                }

                headers = ["# Luta", "Data / Hora"] + all_chars
                ws.append(headers)
                ws.row_dimensions[1].height = 34

                for col_idx in range(1, len(headers) + 1):
                    c_cell = ws.cell(row=1, column=col_idx)
                    c_cell.alignment = center_align
                    c_cell.border = header_border
                    if col_idx <= 2:
                        c_cell.fill = dark_header_fill
                        c_cell.font = title_font
                    else:
                        c_cell.fill = char_fills[(col_idx - 3) % len(char_fills)]
                        c_cell.font = white_header_font

                for fight_num, f in enumerate(fights, start=1):
                    row_idx = fight_num + 1
                    ts_val = f.get("timestamp", "")
                    char_vals = [int(f["damage"].get(c, 0)) for c in all_chars]
                    fight_top_dmg = max(char_vals, default=0)

                    row_data = [f"#{fight_num:02d}", ts_val] + char_vals
                    ws.append(row_data)
                    ws.row_dimensions[row_idx].height = 28

                    base_fill = zebra_even_fill if (row_idx % 2 == 0) else zebra_odd_fill
                    for col_idx in range(1, len(row_data) + 1):
                        d_cell = ws.cell(row=row_idx, column=col_idx)
                        d_cell.border = cell_border
                        d_cell.alignment = center_align
                        if col_idx == 1:
                            d_cell.fill = base_fill
                            d_cell.font = idx_font
                        elif col_idx == 2:
                            d_cell.fill = base_fill
                            d_cell.font = date_font
                        else:
                            c_name = all_chars[col_idx - 3]
                            val = char_vals[col_idx - 3]
                            d_cell.number_format = "#,##0"
                            if val > 0 and val == max_per_char[c_name]:
                                d_cell.fill = record_fill
                                d_cell.font = record_font
                            elif val > 0 and val == fight_top_dmg:
                                d_cell.fill = mvp_fill
                                d_cell.font = mvp_font
                            else:
                                d_cell.fill = base_fill
                                d_cell.font = num_font

                summary_start_col = len(headers) + 2
                summary_end_col = summary_start_col + 4

                ws.merge_cells(
                    start_row=1, start_column=summary_start_col,
                    end_row=1, end_column=summary_end_col
                )
                title_cell = ws.cell(row=1, column=summary_start_col)
                title_cell.value = f"★ RESUMO INDIVIDUAL - NÍVEL {clean_lvl} (ÚLTIMAS {len(fights)}/{MAX_FIGHTS_PER_LEVEL} LUTAS)"
                for col_idx in range(summary_start_col, summary_end_col + 1):
                    m_cell = ws.cell(row=1, column=col_idx)
                    m_cell.fill = dark_header_fill
                    m_cell.font = title_font
                    m_cell.alignment = center_align
                    m_cell.border = header_border

                summary_headers = ["Personagem", "Lutas", "Média / Luta", "Recorde (Máx)", "Total Acumulado"]
                ws.row_dimensions[2].height = max(ws.row_dimensions[2].height or 28, 30)
                for offset, sh_text in enumerate(summary_headers):
                    sh_cell = ws.cell(row=2, column=summary_start_col + offset, value=sh_text)
                    sh_cell.fill = sub_header_fill
                    sh_cell.font = sub_header_font
                    sh_cell.alignment = center_align
                    sh_cell.border = cell_border

                for i_char, c_name in enumerate(all_chars):
                    c_idx = i_char + 3
                    ws.row_dimensions[c_idx].height = max(ws.row_dimensions[c_idx].height or 28, 30)
                    c_all_vals = [int(f["damage"].get(c_name, 0)) for f in fights]
                    c_active_vals = [v for v in c_all_vals if v > 0]
                    c_fights_count = len(c_active_vals) if c_active_vals else len(c_all_vals)
                    c_total = sum(c_all_vals)
                    c_avg = round(c_total / len(c_active_vals)) if c_active_vals else 0
                    c_max = max(c_all_vals) if c_all_vals else 0

                    char_fill = char_fills[i_char % len(char_fills)]
                    row_bg = summary_even_fill if (i_char % 2 == 0) else zebra_odd_fill

                    s_vals = [c_name, c_fights_count, c_avg, c_max, c_total]
                    for offset, s_val in enumerate(s_vals):
                        sc = ws.cell(row=c_idx, column=summary_start_col + offset, value=s_val)
                        sc.border = cell_border
                        sc.alignment = center_align
                        if offset == 0:
                            sc.fill = char_fill
                            sc.font = white_header_font
                        elif offset == 3:
                            sc.fill = record_fill
                            sc.font = record_font
                            sc.number_format = "#,##0"
                        elif offset == 4:
                            sc.fill = mvp_fill
                            sc.font = total_font
                            sc.number_format = "#,##0"
                        else:
                            sc.fill = row_bg
                            sc.font = num_font
                            sc.number_format = "#,##0"

                leg_row = len(all_chars) + 4
                ws.row_dimensions[leg_row].height = max(ws.row_dimensions[leg_row].height or 28, 28)
                ws.merge_cells(start_row=leg_row, start_column=summary_start_col, end_row=leg_row, end_column=summary_end_col)
                leg_cell = ws.cell(
                    row=leg_row, column=summary_start_col,
                    value=f"Legenda:  [★ Dourado = Maior Dano da Luta]   [▲ Verde = Recorde Pessoal]   (Limite: {MAX_FIGHTS_PER_LEVEL} Lutas)"
                )
                leg_cell.font = CellFont(name="Segoe UI", size=11, bold=True, color="212529")
                leg_cell.alignment = center_align

                self._set_col_width(ws, "A", 12)
                self._set_col_width(ws, "B", 26)
                max_char_name_len = max([len(str(c)) for c in all_chars], default=16)
                char_col_w = max(26, int(max_char_name_len * 1.45) + 6)

                for idx in range(3, len(all_chars) + 3):
                    col_letter = get_column_letter(idx)
                    c_len = len(str(headers[idx - 1]))
                    self._set_col_width(ws, col_letter, max(25, int(c_len * 1.45) + 6))

                self._set_col_width(ws, get_column_letter(len(headers) + 1), 3)

                summary_widths = [char_col_w, 12, 19, 20, 23]
                for offset, width_val in enumerate(summary_widths):
                    col_letter = get_column_letter(summary_start_col + offset)
                    self._set_col_width(ws, col_letter, width_val)

                data_ref = Reference(ws, min_col=3, min_row=1, max_row=len(fights) + 1, max_col=2 + len(all_chars))
                cats_ref = Reference(ws, min_col=1, min_row=2, max_row=len(fights) + 1)
                chart_anchor_col = get_column_letter(summary_start_col)
                chart1_start_row = len(all_chars) + 6

                line_title_str = f"Evolução de Dano Individual (Últimas {len(fights)} Lutas) - Nível {clean_lvl}"
                line_chart = LineChart()
                line_chart.title = line_title_str
                line_chart.y_axis.title = "Dano Causado"
                line_chart.x_axis.title = "Número da Luta (#)"
                line_chart.add_data(data_ref, titles_from_data=True)
                line_chart.set_categories(cats_ref)
                line_chart.width = 24
                line_chart.height = 12.5

                for idx_s, serie in enumerate(line_chart.series):
                    cor_hex = EXCEL_CHAR_PALETTE[idx_s % len(EXCEL_CHAR_PALETTE)]
                    serie.graphicalProperties.line.solidFill = cor_hex
                    serie.graphicalProperties.line.width = 30000
                    serie.smooth = True
                    serie.marker.symbol = "circle"
                    serie.marker.size = 8
                    serie.marker.graphicalProperties.solidFill = cor_hex
                    serie.marker.graphicalProperties.line.solidFill = "FFFFFF"

                self._inject_chart_font_xml(line_chart, len(all_chars), line_title_str, "Número da Luta (#)", "Dano Causado")
                ws.add_chart(line_chart, f"{chart_anchor_col}{chart1_start_row}")

                bar_title_str = f"Comparativo Direto por Combate - Nível {clean_lvl}"
                bar_chart = BarChart()
                bar_chart.type = "col"
                bar_chart.grouping = "clustered"
                bar_chart.overlap = -15
                bar_chart.gapWidth = 130
                bar_chart.title = bar_title_str
                bar_chart.y_axis.title = "Dano Causado"
                bar_chart.x_axis.title = "Número da Luta (#)"
                bar_chart.add_data(data_ref, titles_from_data=True)
                bar_chart.set_categories(cats_ref)
                bar_chart.width = 24
                bar_chart.height = 12.5

                for idx_s, serie in enumerate(bar_chart.series):
                    cor_hex = EXCEL_CHAR_PALETTE[idx_s % len(EXCEL_CHAR_PALETTE)]
                    serie.graphicalProperties.solidFill = cor_hex
                    serie.graphicalProperties.line.solidFill = cor_hex

                self._inject_chart_font_xml(bar_chart, len(all_chars), bar_title_str, "Número da Luta (#)", "Dano Causado")
                ws.add_chart(bar_chart, f"{chart_anchor_col}{chart1_start_row + 24}")

            if sheets_created == 0:
                return

            if default_sheet in wb.worksheets:
                wb.remove(default_sheet)

            with self._history_lock:
                try:
                    wb.save(temp_filepath)
                    os.replace(temp_filepath, filepath)
                except PermissionError:
                    if os.path.exists(temp_filepath):
                        try: os.remove(temp_filepath)
                        except Exception: pass
        except Exception:
            pass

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

    def _check_for_updates(self):
        if not UPDATE_JSON_URL.startswith("http"): return
        try:
            url_with_cachebuster = f"{UPDATE_JSON_URL}?t={int(time.time())}"
            req = urllib.request.Request(url_with_cachebuster, headers={
                'User-Agent': 'WakfuDamageMeterUpdater',
                'Cache-Control': 'no-cache',
                'Pragma': 'no-cache'
            })
            with urllib.request.urlopen(req, timeout=5) as response:
                data = json.loads(response.read().decode('utf-8'))

            latest_version = data.get("version")
            download_url = data.get("download_url")

            if latest_version and self._is_newer_version(latest_version, APP_VERSION):
                self.root.after(2000, lambda: self._ask_update(latest_version, download_url))
        except Exception:
            pass

    def _ask_update(self, latest_version, download_url):
        self._modal_dialog_open = True
        try:
            ans = messagebox.askyesno("Atualização Disponível",
                f"Uma nova versão ({latest_version}) do Wakfu Damage Meter está disponível!\n\nDeseja baixar e instalar agora automaticamente?")
        finally:
            self._modal_dialog_open = False
        if ans:
            dl_window = tk.Toplevel(self.root)
            dl_window.withdraw()
            dl_window.title("Atualizando...")
            dl_window.geometry("300x100")
            dl_window.configure(bg=COLOR_BODY)
            dl_window.attributes("-topmost", True)
            tk.Label(dl_window, text="Baixando e instalando atualização...\nPor favor, aguarde.", bg=COLOR_BODY, fg="#ffffff").pack(expand=True)
            dl_window.update_idletasks()
            self._set_taskbar_visibility(dl_window, show=False)
            dl_window.deiconify()
            dl_window.update_idletasks()
            self._set_taskbar_visibility(dl_window, show=False)
            threading.Thread(target=self._perform_update, args=(download_url, dl_window), daemon=True).start()

    def _perform_update(self, download_url, dl_window):
        try:
            zip_path = os.path.join(BASE_DIR, "update_temp.zip")
            extract_path = os.path.join(BASE_DIR, "update_temp_dir")
            bat_path = os.path.join(BASE_DIR, "atualizador_ninja.bat")

            req = urllib.request.Request(download_url, headers={'User-Agent': 'Mozilla/5.0'})
            with urllib.request.urlopen(req) as response, open(zip_path, 'wb') as out_file:
                shutil.copyfileobj(response, out_file)

            if os.path.exists(extract_path):
                shutil.rmtree(extract_path)
            os.makedirs(extract_path)

            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                zip_ref.extractall(extract_path)

            bat_content = f"""@echo off
cd /d "{BASE_DIR}"
title Wakfu Damage Meter - Instalador
echo ===================================================
echo Instalando a nova versao...
echo O processo levara apenas alguns segundos.
echo ===================================================
timeout /t 3 /nobreak > NUL

xcopy /E /Y /C "update_temp_dir\\Wakfu Damage Meter\\*" ".\\*"

rmdir /S /Q "update_temp_dir"
del "update_temp.zip"

start "" "Wakfu Damage Meter.exe"
del "%~f0"
"""
            with open(bat_path, "w", encoding="utf-8") as bat_file:
                bat_file.write(bat_content)

            os.startfile(bat_path)
            self.root.after(0, self._quit_app)

        except Exception as e:
            err_msg = str(e)
            def _on_err():
                try:
                    if dl_window and dl_window.winfo_exists():
                        dl_window.destroy()
                except Exception:
                    pass
                messagebox.showerror("Erro de Atualização", f"Ocorreu um erro ao atualizar: {err_msg}")
            self.root.after(0, _on_err)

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
        alpha = max(0.10, min(1.0, pct / 100.0))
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
            self.excel_enabled = bool(data.get("excel_enabled", True))
            self.excel_manual_mode = bool(data.get("excel_manual_mode", False))
            self.excel_manual_chars = set(data.get("excel_manual_chars", []))
            raw_mode = str(data.get("display_mode", "classic")).strip().lower()
            self.display_mode = "monoconta" if raw_mode == "monoconta" else "classic"
            self.mono_target_char = str(data.get("mono_target_char", "") or "").strip()
            self.mono_auto_switch = bool(data.get("mono_auto_switch", False))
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
            if "log_path" in data: self.log_path_var.set(data["log_path"])
            if "hotkey" in data: self.hotkey_var.set(data["hotkey"])
            if "last_level" in data: self.last_entered_level = str(data["last_level"])
            self.classic_opacity_percent = max(10, min(100, int(data.get("opacity_percent", 10))))
            self.opacity_var.set(100 if self.display_mode == "monoconta" else self.classic_opacity_percent)
            self.classic_scale_percent = self._clamp_scale_percent(data.get("classic_scale_percent", 100))
            self.mono_scale_percent = self._clamp_scale_percent(data.get("mono_scale_percent", 100))
            self.mono_party_rail_scale_percent = self._clamp_scale_percent(data.get("mono_party_rail_scale_percent", 100))
            self.classic_scale_var.set(self.classic_scale_percent)
            self.mono_scale_var.set(self.mono_scale_percent)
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
                "mono_party_rail_enabled": bool(self.mono_party_rail_enabled),
                "mono_party_rail_x": self.mono_party_rail_x,
                "mono_party_rail_y": self.mono_party_rail_y,
                "mono_hero_chars": sorted(self.mono_hero_chars),
                "mono_x": self.mono_x,
                "mono_y": self.mono_y,
                "mono_records": dict(sorted(self.mono_records.items())),
                "excel_enabled": bool(self.excel_enabled),
                "excel_manual_mode": bool(self.excel_manual_mode),
                "excel_manual_chars": sorted(self.excel_manual_chars),
                "opacity_percent": int(self.classic_opacity_percent),
                "classic_scale_percent": int(self.classic_scale_percent),
                "mono_scale_percent": int(self.mono_scale_percent),
                "mono_party_rail_scale_percent": int(self.mono_party_rail_scale_percent),
                "dashboard_ignore_training_dummy": bool(dash_prefs.get("ignore_training_dummy", False)),
                "dashboard_ignored_monsters": list(dash_prefs.get("ignored_monsters") or []),
                "log_path": self.log_path_var.get(),
                "hotkey": self.hotkey_var.get(),
                "last_level": self.last_entered_level,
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

        if hasattr(self, 'level_dialog_window') and self.level_dialog_window and self.level_dialog_window.winfo_exists():
            dialog_x = self.app_x + (cw // 2) - 125
            offset_y = (cdh + 15) if self.show_details else 10
            dialog_y = self.app_y + ch + offset_y
            self.level_dialog_window.geometry(f"250x120+{dialog_x}+{dialog_y}")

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
                    if not self.show_details:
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
                if self.view_last_fight:
                    self.view_last_fight = False
                    self.selected_char = None
                    self._last_state_hash = None

            dialog_open = (
                self.level_dialog_window is not None
                and self.level_dialog_window.winfo_exists()
            )
            if self.pending_fight_queue and not dialog_open:
                snap_to_process = self.pending_fight_queue.pop(0)
                self._show_level_dialog(snap_to_process)
                dialog_open = (
                    self.level_dialog_window is not None
                    and self.level_dialog_window.winfo_exists()
                )

            self._topmost_tick = (self._topmost_tick + 1) % 4
            dialog_state_changed = (dialog_open != self._prev_dialog_open)
            self._prev_dialog_open = dialog_open

            is_mono_mode = (self.display_mode == "monoconta" and self.mono_overlay is not None)

            any_popup_open = bool(getattr(self, "_popup_menu_open", False)) or (
                self.mono_overlay is not None and self.mono_overlay.is_popup_open()
            )
            if not self.clickthrough and not self._modal_dialog_open and not any_popup_open and (self._topmost_tick == 0 or dialog_state_changed):
                if dialog_open:
                    self.level_dialog_window.attributes("-topmost", True)
                    self.level_dialog_window.lift()
                else:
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

                    if hasattr(self, 'settings_window') and self.settings_window and self.settings_window.winfo_exists():
                        self.settings_window.attributes("-topmost", True)
                        self.settings_window.lift()

            if is_mono_mode:
                hero_sig = tuple(sorted(self.mono_hero_chars))
                fast_mono_key = (
                    self.state.version, self.display_mode,
                    self.mono_target_char, self.mono_auto_switch, self.mono_party_rail_enabled,
                    hero_sig, self.clickthrough
                )
                if fast_mono_key != self._last_fast_ui_key:
                    snap = self.state.snapshot()
                    self.mono_overlay.update_from_snapshot(snap, active_roster_fn=self._get_active_roster)
                    self._last_fast_ui_key = (
                        snap["version"], self.display_mode,
                        self.mono_target_char, self.mono_auto_switch, self.mono_party_rail_enabled,
                        hero_sig, self.clickthrough
                    )
            else:
                fast_ui_key = (
                    self.state.version, self.mode_var.get(),
                    self.clickthrough, self.show_details, self.selected_char,
                    self.details_scroll_y, self.view_last_fight, self.display_mode
                )
                if self._last_state_hash is None or fast_ui_key != self._last_fast_ui_key:
                    snap = self.state.snapshot()
                    self._update_bar(snap)
                    self._last_fast_ui_key = (
                        snap["version"], self.mode_var.get(),
                        self.clickthrough, self.show_details, self.selected_char,
                        self.details_scroll_y, self.view_last_fight, self.display_mode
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
        self.classic_opacity_percent = max(10, min(100, int(self.opacity_var.get())))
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
            if getattr(self, "mono_overlay", None) is not None:
                try: self.mono_overlay.cleanup()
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
        _APP_MUTEX = _k32.CreateMutexW(None, False, "WakfuDamageMeter_Mutex_2_0_0_0")
        if _k32.GetLastError() == 183:
            sys.exit(0)
    app = OverlayApp()
    app.run()