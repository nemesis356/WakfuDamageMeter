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

# ============================== CONFIG E CORES ==============================

APP_VERSION = "1.7.1.1"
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
    "Bomba Imolante", "Bomba Ofuscante",
    "Bomba Paralisante", "Bomba Cegante", "Megabomba"
})

SRAM_DOUBLES = frozenset({
    "Dublê", "Dublê Sram", "Duble", "Duble Sram", "Double", "Double Sram"
})

ZOBAL_CLONES = frozenset({
    "Duplo", "Duplo Zobal", "Clone", "Clone Zobal",
    "Espírito Mascarado", "Espirito Mascarado", "Double Zobal"
})

SPECIAL_SUMMON_NAMES = ROUBLARD_BOMBS | SRAM_DOUBLES | ZOBAL_CLONES
TRAINING_DUMMY_NAMES = frozenset({"Rolha de Poço"})
MULTI_CLIENT_DEDUP_WINDOW_MS = 600
MULTI_CLIENT_CREATION_WINDOW_MS = 2000
TAB_COORDS = {"Dano": ("", 50), "Cura": ("", 126), "Armadura": ("", 204)}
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
    "Represália", "Casco", "Pegando Fogo", "Aura de Chamas",
    "Arrogância", "Loucura Vampírica", "Espinhos",
    # Estados indiretos / venenos / sangramentos / queimaduras
    "Hemorragia", "Hemofilia", "Flamejante", "Conflagração", "Toxinas", "Tetatoxina",
    "Tétano", "Sangramento", "Envenenamento", "Briga Feia", "Cianose",
    "Dissolução", "Faro", "Força Sábia", "Veneno PA", "Veneno PM",
    "Veneno Fulminante", "Solas Ardentes", "Cuspe Ardente", "Ferido",
    "Distorção", "Gelo Temporal", "Engrenagem", "Sinistro",
    "Enjoo de Movimento", "Queimador de Wakfu", "Postura de Contra-ataque",
    "Armadição", "Pêndulos Acertados",
    # Marcas, glifos, armadilhas, balizas, invocações e réplicas
    "Marca Mille", "Marca Devolta", "Marca Letal", "Marca de Wakfu",
    "Espinhosa", "Glifo", "Glifo Flamejante",
    "Baliza de Destruição", "Baliza de Contato", "Baliza de Alinhamento",
    "Torre", "Microbot", "Awaw", "Ladinobot", "Portal",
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
                    self.last_fight_data = {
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
                        "received": {c: dict(t) for c, t in self.received.items()},
                        "healing": {c: dict(t) for c, t in self.healing.items()},
                        "armor": {c: dict(t) for c, t in self.armor.items()},
                        "characters": set(self.characters),
                        "current_combatants": set(self.current_combatants),
                        "character_class": dict(self.character_class),
                        "is_ai_controlled": dict(self.is_ai_controlled),
                        "summon_owner": dict(self.summon_owner)
                    }

            self.version += 1
            self.current_fight_id = None
            self.character_turn = defaultdict(lambda: 1)
            self.awaiting_new_turn_for = defaultdict(bool)
            self.current_caster = None
            self.active_turn_owner = None
            self.last_turn_owner = None
            self.last_placed_glyph = {}
            self.active_turn_actor = None
            self.active_raw_caster = None
            self.last_cast_spell = None
            self._cast_seq = 0
            self._counted_cast_keys = set()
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
            self.received = defaultdict(lambda: defaultdict(int))
            self.healing = defaultdict(lambda: defaultdict(int))
            self.armor = defaultdict(lambda: defaultdict(int))

            self.characters = set()
            self.current_combatants = set()
            self.enemy_entities = set()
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

    def snapshot(self):
        with self.lock:
            return {
                "version": self.version,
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
                "received": {c: dict(t) for c, t in self.received.items()},
                "healing": {c: dict(t) for c, t in self.healing.items()},
                "armor": {c: dict(t) for c, t in self.armor.items()},
                "characters": set(self.characters),
                "current_combatants": set(self.current_combatants),
                "character_class": dict(self.character_class),
                "is_ai_controlled": dict(self.is_ai_controlled),
                "summon_owner": dict(self.summon_owner),
                "last_fight_data": self.last_fight_data,
                "last_update_ts": self.last_update_ts,
                "is_combat_active": self.is_combat_active,
                "fight_ended": self.fight_ended,
                "active_turn_actor": self.active_turn_actor,
                "active_turn_actor_seq": self.active_turn_actor_seq
            }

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
                    self.active_turn_actor = None
                    self.version += 1
                    if self.is_combat_active:
                        self.is_combat_active = False
                        if not suppress_callbacks and self.on_fight_end_callback:
                            end_snap = {
                                "damage": {c: dict(t) for c, t in self.damage.items()},
                                "characters": set(self.characters),
                                "current_combatants": set(self.current_combatants),
                                "character_class": dict(self.character_class),
                                "is_ai_controlled": dict(self.is_ai_controlled),
                                "summon_owner": dict(self.summon_owner)
                            }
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
                    caster = self.last_turn_owner
                    if not matched_skill and self.last_placed_glyph.get(caster):
                        matched_skill = self.last_placed_glyph[caster]

                if sign == "+" and is_ally_target:
                    resolved_c = self._resolve_caster_owner(caster) if caster else None
                    if not resolved_c or not self._is_player_entity(resolved_c):
                        caster = self._resolve_caster_owner(target)

                if caster:
                    caster = self._resolve_caster_owner(caster)
                    if caster not in self.enemy_entities:
                        self.characters.add(caster)
                    turn_to_log = self.character_turn[caster]
                    self.last_update_ts = time.time()

                    is_ally_caster = self._is_player_entity(caster)

                    if sign == "-":
                        if caster != target:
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
                self.last_cast_spell = spell
                self._cast_seq += 1
                self.active_raw_caster = raw_caster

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

                    if cmd_id == self._ID_SETTINGS and self.on_action:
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
        self.hotkey_var = tk.StringVar(value="ctrl+f12")

        self._avatar_cache = {}
        self._avatar_dir_index = {}
        self._rounded_mask_cache = {}
        self._active_card_avatars = []

        self._load_config()
        self._apply_opacity()

        self.img_header_bg = self._create_rounded_bg(APP_WIDTH, 34, 10, fill=COLOR_HEADER, outline=COLOR_HEADER, width=1)
        self.img_pill_active = self._create_rounded_bg(74, 26, 13, fill=TAB_ACTIVE_BG, outline=TAB_ACTIVE_OUTLINE, width=1)
        self.img_card_normal = self._create_rounded_bg(60, 76, 6, fill=CARD_NORMAL_BG, outline=CARD_NORMAL_OUTLINE, width=1)
        self.img_card_mvp = self._create_rounded_bg(60, 76, 6, fill=CARD_NORMAL_BG, outline=CARD_MVP_OUTLINE, width=2)
        self.img_details_bg = self._create_rounded_bg(APP_WIDTH, DETAILS_HEIGHT, 10, fill=COLOR_HEADER, outline=CARD_NORMAL_OUTLINE, width=1)

        self._build_unified_ui()
        self._start_drag_bindings()

        if HAS_MONOCONTA and MonoAccountOverlay is not None:
            self.mono_overlay = MonoAccountOverlay(
                root=self.root,
                base_dir=BASE_DIR,
                resource_resolver=self._resource_path,
                get_top_hwnd=self._get_top_hwnd,
                set_taskbar_visibility=self._set_taskbar_visibility,
                on_open_settings=self._open_settings,
                on_switch_to_classic=lambda: self._set_display_mode("classic"),
                on_quit=self._quit_app,
                on_position_changed=self._on_mono_position_changed,
                on_record_updated=self._on_mono_record_updated,
                get_selectable_chars=self._get_mono_selectable_chars,
                on_target_char_changed=self._on_mono_target_char_changed,
                on_auto_switch_changed=self._on_mono_auto_switch_changed,
                on_hero_chars_changed=self._on_mono_hero_chars_changed,
                initial_x=self.mono_x,
                initial_y=self.mono_y,
                initial_records=self.mono_records,
                initial_auto_switch=self.mono_auto_switch,
                initial_hero_chars=self.mono_hero_chars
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
        if self.mono_overlay is not None:
            self.mono_overlay.set_auto_switch(flag)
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

    def _trigger_level_prompt(self, end_snap):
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

                for win, h in (
                    (self.root, APP_HEIGHT),
                    (self.bg_window, APP_HEIGHT),
                    (self.details_root, DETAILS_HEIGHT),
                    (self.details_bg, DETAILS_HEIGHT),
                ):
                    hwnd = self._get_top_hwnd(win)
                    if hwnd:
                        rgn = gdi32.CreateRoundRectRgn(0, 0, APP_WIDTH, h, 15, 15)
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
            payload = json.dumps({
                "schema_version": CONFIG_SCHEMA_VERSION,
                "included_characters": sorted(self.included_chars),
                "roster": sorted(self.roster),
                "display_mode": self.display_mode,
                "mono_target_char": self.mono_target_char,
                "mono_auto_switch": bool(self.mono_auto_switch),
                "mono_hero_chars": sorted(self.mono_hero_chars),
                "mono_x": self.mono_x,
                "mono_y": self.mono_y,
                "mono_records": dict(sorted(self.mono_records.items())),
                "excel_enabled": bool(self.excel_enabled),
                "excel_manual_mode": bool(self.excel_manual_mode),
                "excel_manual_chars": sorted(self.excel_manual_chars),
                "opacity_percent": int(self.classic_opacity_percent),
                "log_path": self.log_path_var.get(),
                "hotkey": self.hotkey_var.get(),
                "last_level": self.last_entered_level,
                "known_classes": known_classes,
                "known_ai": known_ai
            }, ensure_ascii=False, indent=2)
            cfg_path = self._config_path()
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
        self.canvas = tk.Canvas(self.root, width=APP_WIDTH, height=APP_HEIGHT, bg=CHROMA_KEY, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        self.canvas.create_image(0, 0, image=self.img_header_bg, anchor="nw")
        self.canvas.create_text(434, 17, text="⚙", fill=TEXT_GRAY, font=("Segoe UI", 11), anchor="center")
        self.canvas.create_text(458, 17, text="✕", fill=TEXT_GRAY, font=("Segoe UI", 10), anchor="center")
        self.canvas.bind("<Button-1>", self._on_canvas_click)

        self.canvas.bind("<MouseWheel>", self._on_mousewheel)
        self.canvas.bind("<Button-4>", self._on_mousewheel)
        self.canvas.bind("<Button-5>", self._on_mousewheel)

        self.details_canvas = tk.Canvas(self.details_root, width=APP_WIDTH, height=DETAILS_HEIGHT, bg=CHROMA_KEY, highlightthickness=0)
        self.details_canvas.pack(fill="both", expand=True)

        self.details_canvas.bind("<MouseWheel>", self._on_mousewheel)
        self.details_canvas.bind("<Button-4>", self._on_mousewheel)
        self.details_canvas.bind("<Button-5>", self._on_mousewheel)

    def _on_mousewheel(self, event):
        if not self.show_details or self.max_scroll <= 0:
            return
        if event.num == 5 or event.delta < 0:
            self.details_scroll_y += DETAILS_ROW_HEIGHT
        elif event.num == 4 or event.delta > 0:
            self.details_scroll_y -= DETAILS_ROW_HEIGHT

        self.details_scroll_y = max(0, min(self.details_scroll_y, self.max_scroll))
        self.details_auto_scroll = (self.details_scroll_y >= self.max_scroll)
        self._last_state_hash = None

    def _sync_windows(self, x=None, y=None):
        if x is not None: self.app_x = x
        if y is not None: self.app_y = y

        self.root.geometry(f"{APP_WIDTH}x{APP_HEIGHT}+{self.app_x}+{self.app_y}")
        self.bg_window.geometry(f"{APP_WIDTH}x{APP_HEIGHT}+{self.app_x}+{self.app_y}")

        det_y = self.app_y + APP_HEIGHT + 5
        self.details_root.geometry(f"{APP_WIDTH}x{DETAILS_HEIGHT}+{self.app_x}+{det_y}")
        self.details_bg.geometry(f"{APP_WIDTH}x{DETAILS_HEIGHT}+{self.app_x}+{det_y}")

        if getattr(self, "display_mode", "classic") != "monoconta" and hasattr(self, 'settings_window') and self.settings_window and self.settings_window.winfo_exists():
            self.settings_window.geometry(f"370x685+{self.app_x}+{det_y}")

        if hasattr(self, 'level_dialog_window') and self.level_dialog_window and self.level_dialog_window.winfo_exists():
            dialog_x = self.app_x + (APP_WIDTH // 2) - 125
            offset_y = (DETAILS_HEIGHT + 15) if self.show_details else 10
            dialog_y = self.app_y + APP_HEIGHT + offset_y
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
        x, y = event.x, event.y
        if y <= 35:
            if 5 <= x <= 89:
                self.mode_var.set("Dano")
                self.details_auto_scroll = True
            elif 90 <= x <= 164:
                self.mode_var.set("Cura")
                self.details_auto_scroll = True
            elif 165 <= x <= 244:
                self.mode_var.set("Armadura")
                self.details_auto_scroll = True
            elif 245 <= x <= 334:
                snap = self.state.snapshot()
                if snap.get("last_fight_data"):
                    self.view_last_fight = not self.view_last_fight
                else:
                    self.view_last_fight = False
                self.selected_char = None
                self.details_auto_scroll = True
                self._last_state_hash = None
            elif 335 <= x <= 421:
                self._toggle_details()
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
                    self.mono_target_char, self.mono_auto_switch, hero_sig,
                    self.clickthrough
                )
                if fast_mono_key != self._last_fast_ui_key:
                    snap = self.state.snapshot()
                    self.mono_overlay.update_from_snapshot(snap, active_roster_fn=self._get_active_roster)
                    self._last_fast_ui_key = (
                        snap["version"], self.display_mode,
                        self.mono_target_char, self.mono_auto_switch, hero_sig,
                        self.clickthrough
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
            self.details_scroll_y, self.view_last_fight
        )
        if current_hash == self._last_state_hash: return
        self._last_state_hash = current_hash

        self.canvas.delete("dynamic")
        self._active_card_avatars.clear()

        active_mode = self.mode_var.get()
        active_x = TAB_COORDS.get(active_mode, ("", 50))[1]

        self.canvas.create_image(active_x, 17, image=self.img_pill_active, anchor="center", tags="dynamic")

        for t_name, (t_disp, t_x) in TAB_COORDS.items():
            color = TEXT_YELLOW if t_name == active_mode else TEXT_GRAY
            self.canvas.create_text(t_x, 17, text=t_name, fill=color, font=("Segoe UI", 9, "bold"), anchor="center", tags="dynamic")

        hist_color = "#4caf7d" if self.view_last_fight else TEXT_GRAY
        self.canvas.create_text(290, 17, text="⏳ Passado", fill=hist_color, font=("Segoe UI", 9, "bold"), anchor="center", tags="dynamic")

        det_color = TEXT_YELLOW if self.show_details else TEXT_GRAY
        self.canvas.create_text(376, 17, text="📊 Detalhes", fill=det_color, font=("Segoe UI", 9, "bold"), anchor="center", tags="dynamic")
        if self.clickthrough:
            self.canvas.create_text(418, 17, text="🔒", fill=TEXT_YELLOW, font=("Segoe UI", 8), anchor="center", tags="dynamic")

        display_order = self._get_ranked_display_order(active_roster, totals) if active_roster else []
        self._last_display_order = display_order

        if display_order:
            max_val = totals.get(display_order[0], 0)

            for i, name in enumerate(display_order):
                val = totals.get(name, 0)
                is_mvp = (val > 0 and val == max_val)

                base_x = 20 + (i * 75)
                base_y = 42

                card_bg = self.img_card_mvp if is_mvp else self.img_card_normal
                self.canvas.create_image(base_x, base_y, image=card_bg, anchor="nw", tags="dynamic")

                breed_id = char_class_dict.get(name)
                tk_avatar = self._get_avatar(name, size=50, breed_id=breed_id)
                self._active_card_avatars.append(tk_avatar)
                self.canvas.create_image(base_x + 5, base_y + 5, image=tk_avatar, anchor="nw", tags="dynamic")

                self.canvas.create_text(base_x + 30, base_y + 65, text=self._format_num(val), fill=TEXT_YELLOW, font=("Segoe UI", 9, "bold"), anchor="center", tags="dynamic")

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

                list_start_y = 65
                row_h = DETAILS_ROW_HEIGHT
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
                    self.details_scroll_y, self.view_last_fight
                )

                if total_turns == 0:
                    self.details_canvas.create_text(APP_WIDTH//2, list_start_y + 30, text="Aguardando ações em combate...", fill=TEXT_GRAY, font=("Segoe UI", 9), anchor="center", tags="dynamic_det")
                else:
                    max_turn_val = max(v for k, v in sorted_turns) if sorted_turns else 1
                    if max_turn_val == 0: max_turn_val = 1

                    for i, (turn_idx, turn_val) in enumerate(sorted_turns):
                        y = list_start_y + (i * row_h) - self.details_scroll_y

                        if y + row_h <= list_start_y or y >= list_end_y:
                            continue

                        if i % 2 == 0:
                            self.details_canvas.create_rectangle(15, y, APP_WIDTH - 15, y + row_h, fill="#222222", outline="", tags="dynamic_det")

                        self.details_canvas.create_text(25, y + row_h//2, text=f"T. {turn_idx}", fill=TEXT_GRAY, font=("Segoe UI", 9), anchor="w", tags="dynamic_det")
                        self.details_canvas.create_text(75, y + row_h//2, text=self._format_num(turn_val), fill="#ffffff", font=("Segoe UI", 9, "bold"), anchor="w", tags="dynamic_det")

                        bar_max_w = 200
                        bar_w = int((turn_val / max_turn_val) * bar_max_w)
                        self.details_canvas.create_rectangle(160, y + 10, 160 + bar_max_w, y + row_h - 10, fill="#151515", outline="", tags="dynamic_det")
                        if bar_w > 0:
                            self.details_canvas.create_rectangle(160, y + 10, 160 + bar_w, y + row_h - 10, fill=TEXT_YELLOW, outline="", tags="dynamic_det")

                        pct = int((turn_val / total_val) * 100) if total_val > 0 else 0
                        self.details_canvas.create_text(370, y + row_h//2, text=f"{pct}%", fill=TEXT_GRAY, font=("Segoe UI", 8), anchor="w", tags="dynamic_det")

                self.details_canvas.create_rectangle(0, 0, APP_WIDTH, list_start_y, fill=COLOR_HEADER, outline="", tags="dynamic_det")
                title_color = "#4caf7d" if self.view_last_fight else TEXT_YELLOW
                self.details_canvas.create_text(20, 18, text=f"📊 Estatísticas: {target_char}", fill=title_color, font=("Segoe UI", 10, "bold"), anchor="w", tags="dynamic_det")
                self.details_canvas.create_text(20, 40, text=f"Total: {self._format_num(total_val)}  |  Média: {self._format_num(avg)} / turno", fill="#ffffff", font=("Segoe UI", 9), anchor="w", tags="dynamic_det")

            else:
                self.details_canvas.create_text(APP_WIDTH//2, DETAILS_HEIGHT//2, text="Nenhum personagem ativo para análise.", fill=TEXT_GRAY, font=("Segoe UI", 9), anchor="center", tags="dynamic_det")

    def _open_settings(self):
        if hasattr(self, 'settings_window') and self.settings_window and self.settings_window.winfo_exists():
            try:
                self.settings_window.deiconify()
                self.settings_window.attributes("-topmost", True)
                self.settings_window.lift()
                self.settings_window.focus_force()
            except Exception:
                pass
            return

        self._last_state_hash = None

        tw = tk.Toplevel(self.root)
        tw.withdraw()
        self.settings_window = tw
        tw.title("Configurações")

        icon_path = self._resource_path("icone.ico")
        if os.path.exists(icon_path):
            try: tw.iconbitmap(icon_path)
            except Exception: pass

        scr_w = self.root.winfo_screenwidth()
        scr_h = self.root.winfo_screenheight()
        win_w = 386
        win_h = min(745, max(520, scr_h - 60))
        max_x = max(10, scr_w - win_w - 10)
        max_y = max(10, scr_h - win_h - 15)
        if self.display_mode == "monoconta" and self.mono_overlay is not None:
            win_x = max(10, min(self.mono_overlay.pos_x - (win_w + 10), max_x))
            win_y = max(10, min(self.mono_overlay.pos_y, max_y))
        else:
            win_x = max(10, min(self.app_x, max_x))
            win_y = max(10, min(self.app_y + APP_HEIGHT + 5, max_y))
        tw.geometry(f"{win_w}x{win_h}+{win_x}+{win_y}")

        tw.configure(bg="#1a1a20")
        tw.attributes("-topmost", True)

        outer_wrap = tk.Frame(tw, bg="#1a1a20")
        outer_wrap.pack(fill="both", expand=True)
        outer_canvas = tk.Canvas(outer_wrap, bg="#1a1a20", highlightthickness=0, bd=0)
        outer_sb = tk.Scrollbar(outer_wrap, orient="vertical", command=outer_canvas.yview)
        body = tk.Frame(outer_canvas, bg="#1a1a20")
        body.bind("<Configure>", lambda e: outer_canvas.configure(scrollregion=outer_canvas.bbox("all")))
        outer_win_id = outer_canvas.create_window((0, 0), window=body, anchor="nw")
        outer_canvas.bind("<Configure>", lambda e: outer_canvas.itemconfig(outer_win_id, width=e.width))
        outer_canvas.configure(yscrollcommand=outer_sb.set)
        outer_canvas.pack(side="left", fill="both", expand=True)
        outer_sb.pack(side="right", fill="y")

        def _on_outer_wheel(ev):
            if ev.num == 5 or getattr(ev, "delta", 0) < 0:
                outer_canvas.yview_scroll(2, "units")
            elif ev.num == 4 or getattr(ev, "delta", 0) > 0:
                outer_canvas.yview_scroll(-2, "units")

        outer_canvas.bind("<MouseWheel>", _on_outer_wheel)
        body.bind("<MouseWheel>", _on_outer_wheel)

        def _make_scrollable_list(parent, height_px):
            container = tk.Frame(parent, bg="#16161c", highlightbackground="#2a2a35", highlightthickness=1)
            container.pack(fill="x", padx=10, pady=(4, 6))
            canvas = tk.Canvas(container, bg="#16161c", height=height_px, highlightthickness=0)
            scrollbar = tk.Scrollbar(container, orient="vertical", command=canvas.yview)
            inner = tk.Frame(canvas, bg="#16161c")

            inner.bind(
                "<Configure>",
                lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
            )
            win_id = canvas.create_window((0, 0), window=inner, anchor="nw")
            canvas.bind("<Configure>", lambda e: canvas.itemconfig(win_id, width=e.width))
            canvas.configure(yscrollcommand=scrollbar.set)

            canvas.pack(side="left", fill="both", expand=True)
            scrollbar.pack(side="right", fill="y")

            def _on_wheel(ev):
                if ev.num == 5 or getattr(ev, "delta", 0) < 0:
                    canvas.yview_scroll(1, "units")
                elif ev.num == 4 or getattr(ev, "delta", 0) > 0:
                    canvas.yview_scroll(-1, "units")
                return "break"

            canvas.bind("<MouseWheel>", _on_wheel)
            inner.bind("<MouseWheel>", _on_wheel)
            return inner, _on_wheel

        # ==================== MODO DE EXIBIÇÃO (PADRÃO / FOCO) ====================
        tk.Label(body, text="Modo de Exibição:", bg="#1a1a20", fg=TEXT_YELLOW, font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=(8,0))

        display_mode_var = tk.StringVar(value=self.display_mode)
        mono_char_var = tk.StringVar(value=self.mono_target_char)
        mono_auto_var = tk.BooleanVar(value=self.mono_auto_switch)
        self._settings_mono_char_var = mono_char_var

        mode_row = tk.Frame(body, bg="#1a1a20")
        mode_row.pack(fill="x", padx=10, pady=(2, 2))

        def on_display_mode_change():
            chosen_mode = display_mode_var.get()
            self._set_display_mode(chosen_mode)
            _update_mono_char_ui()

        tk.Radiobutton(
            mode_row, text="Modo Padrão (Equipe)", variable=display_mode_var, value="classic",
            command=on_display_mode_change, bg="#1a1a20", fg="#fff", selectcolor="#333",
            activebackground="#1a1a20", activeforeground="#fff"
        ).pack(side="left", padx=(0, 6))

        rb_mono = tk.Radiobutton(
            mode_row, text="Modo Foco (Solo / Heróis)", variable=display_mode_var, value="monoconta",
            command=on_display_mode_change, bg="#1a1a20", fg="#fff", selectcolor="#333",
            activebackground="#1a1a20", activeforeground="#fff",
            state="normal" if (self.mono_overlay is not None) else "disabled"
        )
        rb_mono.pack(side="left")

        mono_char_frame = tk.Frame(body, bg="#1a1a20")
        mono_char_frame.pack(fill="x", padx=10, pady=(2, 4))
        mono_char_lbl = tk.Label(mono_char_frame, text="Personagem monitorado (obrigatório):", bg="#1a1a20", fg="#aaa", font=("Segoe UI", 8))
        mono_char_lbl.pack(anchor="w")

        mono_input_row = tk.Frame(mono_char_frame, bg="#1a1a20")
        mono_input_row.pack(fill="x", pady=(2, 0))
        mono_entry = tk.Entry(
            mono_input_row, textvariable=mono_char_var,
            bg="#2a2a35", fg="#fff", insertbackground="#fff",
            disabledbackground="#1e1e26", disabledforeground="#666"
        )
        mono_entry.pack(side="left", fill="x", expand=True)

        def _close_mono_dropdown():
            self._popup_menu_open = False
            dd = getattr(self, "_settings_dropdown_win", None)
            self._settings_dropdown_win = None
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
            self._on_mono_target_char_changed(cleaned)

        def _toggle_mono_dropdown():
            dd_existing = getattr(self, "_settings_dropdown_win", None)
            if dd_existing is not None:
                try:
                    if dd_existing.winfo_exists():
                        _close_mono_dropdown()
                        return
                except Exception:
                    pass

            combat_chars, other_chars = self._get_mono_selectable_chars()
            self._popup_menu_open = True

            drop = tk.Toplevel(tw)
            drop.withdraw()
            drop.overrideredirect(True)
            drop.config(bg="#4a4a5e")
            drop.attributes("-topmost", True)
            self._settings_dropdown_win = drop

            inner_d = tk.Frame(drop, bg="#1a1a20", padx=2, pady=3)
            inner_d.pack(fill="both", expand=True, padx=1, pady=1)

            total_rows = (
                (1 + len(combat_chars) if combat_chars else 0)
                + (1 + len(other_chars) if other_chars else 0)
            )
            if total_rows > 10:
                d_canvas = tk.Canvas(inner_d, bg="#1a1a20", height=230, highlightthickness=0, bd=0)
                d_sb = tk.Scrollbar(inner_d, orient="vertical", command=d_canvas.yview)
                list_d = tk.Frame(d_canvas, bg="#1a1a20")
                list_d.bind("<Configure>", lambda e: d_canvas.configure(scrollregion=d_canvas.bbox("all")))
                d_wid = d_canvas.create_window((0, 0), window=list_d, anchor="nw")
                d_canvas.bind("<Configure>", lambda e: d_canvas.itemconfig(d_wid, width=e.width))
                d_canvas.configure(yscrollcommand=d_sb.set)
                d_canvas.pack(side="left", fill="both", expand=True)
                d_sb.pack(side="right", fill="y")
                def _d_wheel(ev):
                    if ev.num == 5 or getattr(ev, "delta", 0) < 0:
                        d_canvas.yview_scroll(1, "units")
                    elif ev.num == 4 or getattr(ev, "delta", 0) > 0:
                        d_canvas.yview_scroll(-1, "units")
                d_canvas.bind("<MouseWheel>", _d_wheel)
                list_d.bind("<MouseWheel>", _d_wheel)
            else:
                list_d = inner_d
                _d_wheel = None

            def _add_d_hdr(txt):
                l = tk.Label(list_d, text=txt, bg="#1a1a20", fg="#8a8f9c", font=("Segoe UI", 8, "bold"), anchor="w", padx=8, pady=2)
                l.pack(fill="x")
                if _d_wheel: l.bind("<MouseWheel>", _d_wheel)

            def _add_d_char(cname):
                is_sel = (self.mono_target_char == cname)
                fg_c = TEXT_YELLOW if is_sel else "#ffffff"
                prefix = "✓ " if is_sel else "   "
                l = tk.Label(
                    list_d, text=f"{prefix}{cname}", bg="#1a1a20", fg=fg_c,
                    font=("Segoe UI", 9, "bold" if is_sel else "normal"),
                    anchor="w", padx=8, pady=4, cursor="hand2"
                )
                l.pack(fill="x")
                l.bind("<Enter>", lambda e, w=l: w.config(bg="#2d2d38", fg=TEXT_YELLOW))
                l.bind("<Leave>", lambda e, w=l, f=fg_c: w.config(bg="#1a1a20", fg=f))
                l.bind("<Button-1>", lambda e, n=cname: _apply_mono_char(n))
                if _d_wheel: l.bind("<MouseWheel>", _d_wheel)

            if not combat_chars and not other_chars:
                _add_d_hdr("Nenhum personagem detectado")
            else:
                if combat_chars:
                    _add_d_hdr("— Em Combate —")
                    for cname in combat_chars:
                        _add_d_char(cname)
                if other_chars:
                    if combat_chars:
                        tk.Frame(list_d, bg="#2c2c38", height=1).pack(fill="x", padx=6, pady=3)
                    _add_d_hdr("— Outros Conhecidos —")
                    for cname in other_chars:
                        _add_d_char(cname)

            def _on_drop_focus_out(ev=None):
                def _chk():
                    if self._settings_dropdown_win is not drop:
                        return
                    try:
                        foc = self.root.focus_get()
                        if foc is not None and foc.winfo_toplevel() is drop:
                            return
                    except Exception:
                        pass
                    _close_mono_dropdown()
                tw.after(120, _chk)

            drop.bind("<Escape>", lambda e: _close_mono_dropdown())
            drop.bind("<FocusOut>", _on_drop_focus_out)

            drop.update_idletasks()
            try:
                rx = mono_input_row.winfo_rootx()
                ry = mono_input_row.winfo_rooty() + mono_input_row.winfo_height() + 2
                rw = max(220, mono_input_row.winfo_width())
            except Exception:
                rx, ry, rw = win_x + 10, win_y + 110, 260
            dh = max(36, drop.winfo_reqheight() if hasattr(drop, "winfo_reqheight") else 120)
            s_w = self.root.winfo_screenwidth()
            s_h = self.root.winfo_screenheight()
            dx = max(4, min(rx, s_w - rw - 6))
            dy = max(4, min(ry, s_h - dh - 8))
            drop.geometry(f"{rw}x{dh}+{dx}+{dy}")

            self._set_taskbar_visibility(drop, show=False)
            drop.deiconify()
            drop.attributes("-topmost", True)
            drop.lift()
            drop.focus_force()

        mono_pick_btn = tk.Button(
            mono_input_row, text="▼", command=_toggle_mono_dropdown,
            bg="#333", fg="#fff", bd=0, padx=7,
            activebackground="#444", activeforeground=TEXT_YELLOW,
            cursor="hand2"
        )
        mono_pick_btn.pack(side="left", padx=(4, 0))
        def _on_settings_destroy(ev):
            if ev.widget is tw:
                _close_mono_dropdown()
                self._settings_sync_mode_fn = None
                self._settings_sync_mono_heroes_fn = None
        tw.bind("<Destroy>", _on_settings_destroy)

        def _refresh_mono_char_menu():
            pass

        mono_save_btn = tk.Button(
            mono_input_row, text="Aplicar", command=lambda: _apply_mono_char(),
            bg="#4caf7d", fg="#fff", bd=0, padx=6
        )
        mono_save_btn.pack(side="left", padx=(4, 0))
        mono_entry.bind("<Return>", lambda e: _apply_mono_char())

        # ==================== TROCA AUTOMÁTICA POR TURNO (HERÓIS) ====================
        cb_mono_auto = tk.Checkbutton(
            mono_char_frame,
            text="Troca automática por turno (Heróis)",
            variable=mono_auto_var,
            bg="#1a1a20", fg="#fff", selectcolor="#333",
            activebackground="#1a1a20", activeforeground="#fff",
            disabledforeground="#666666"
        )
        cb_mono_auto.pack(anchor="w", pady=(4, 0))

        mono_heroes_panel = tk.Frame(mono_char_frame, bg="#1a1a20")
        mono_heroes_status_lbl = tk.Label(mono_heroes_panel, text="", bg="#1a1a20", fg="#4caf7d", font=("Segoe UI", 8))
        mono_heroes_status_lbl.pack(anchor="w", padx=2, pady=(0, 2))

        hero_add_row = tk.Frame(mono_heroes_panel, bg="#1a1a20")
        hero_add_row.pack(fill="x", pady=(0, 2))
        new_hero_char_var = tk.StringVar()
        hero_entry = tk.Entry(
            hero_add_row, textvariable=new_hero_char_var,
            bg="#2a2a35", fg="#fff", insertbackground="#fff",
            disabledbackground="#1e1e26", disabledforeground="#666"
        )
        hero_entry.pack(side="left", fill="x", expand=True)
        hero_add_btn = tk.Button(hero_add_row, text="Adicionar", bg="#4caf7d", fg="#fff", bd=0, padx=6)
        hero_add_btn.pack(side="left", padx=(4, 0))

        hero_list_frame, hero_list_wheel = _make_scrollable_list(mono_heroes_panel, height_px=72)

        def _get_known_hero_candidates():
            combat_c, other_c = self._get_mono_selectable_chars()
            ordered = []
            seen = set()
            for cname in list(combat_c) + sorted(self.mono_hero_chars) + list(other_c):
                cn = str(cname).strip()
                if cn and cn not in seen:
                    seen.add(cn)
                    ordered.append(cn)
            return ordered

        def refresh_hero_list():
            for widget in hero_list_frame.winfo_children():
                widget.destroy()
            is_mono = (display_mode_var.get() == "monoconta" and self.mono_overlay is not None)
            is_auto = bool(mono_auto_var.get())
            n_sel = len(self.mono_hero_chars)
            if n_sel > 0:
                mono_heroes_status_lbl.config(
                    text=f"Heróis marcados ({n_sel}): troca na 1ª ação direta do turno.",
                    fg="#4caf7d" if (is_mono and is_auto) else "#777777"
                )
            else:
                mono_heroes_status_lbl.config(
                    text="Marque ao menos 1 Herói abaixo para ativar a troca.",
                    fg="#e0a13d" if (is_mono and is_auto) else "#777777"
                )
            candidates = _get_known_hero_candidates()
            if not candidates:
                tk.Label(
                    hero_list_frame,
                    text="Nenhum personagem detectado ainda. Adicione acima.",
                    bg="#16161c", fg="#777", font=("Segoe UI", 8)
                ).pack(anchor="w", padx=6, pady=4)
                return
            for name in candidates:
                row = tk.Frame(hero_list_frame, bg="#16161c")
                row.pack(fill="x", pady=1, padx=4)
                var = tk.BooleanVar(value=name in self.mono_hero_chars)
                cb = tk.Checkbutton(
                    row, text=name, variable=var,
                    state="normal" if (is_mono and is_auto) else "disabled",
                    bg="#16161c", fg="#fff" if (is_mono and is_auto) else "#666666",
                    disabledforeground="#555555",
                    selectcolor="#333", activebackground="#16161c", activeforeground="#fff"
                )
                cb.var = var
                cb.pack(side="left")
                cb.config(command=lambda n=name, v=var: toggle_hero_char(n, v))
                cb.bind("<MouseWheel>", hero_list_wheel)
                if name in self.mono_hero_chars and name not in self.roster:
                    tk.Button(
                        row, text="✕",
                        state="normal" if (is_mono and is_auto) else "disabled",
                        command=lambda n=name: remove_hero_char(n),
                        bg="#16161c", fg="#e05c5c", bd=0
                    ).pack(side="right")

        def toggle_hero_char(n, v):
            updated = set(self.mono_hero_chars)
            if v.get():
                updated.add(n)
            else:
                updated.discard(n)
            self._on_mono_hero_chars_changed(updated)

        def remove_hero_char(n):
            updated = set(self.mono_hero_chars)
            updated.discard(n)
            self._on_mono_hero_chars_changed(updated)

        def add_hero_char():
            name = new_hero_char_var.get().strip()
            if not name:
                return
            new_hero_char_var.set("")
            updated = set(self.mono_hero_chars)
            updated.add(name)
            self._on_mono_hero_chars_changed(updated)

        hero_add_btn.config(command=add_hero_char)
        hero_entry.bind("<Return>", lambda e: add_hero_char())

        def on_mono_auto_toggle():
            self._on_mono_auto_switch_changed(bool(mono_auto_var.get()))

        cb_mono_auto.config(command=on_mono_auto_toggle)

        tk.Label(body, text="Pasta do Log:", bg="#1a1a20", fg="#aaa").pack(anchor="w", padx=10, pady=(6,0))
        path_frame = tk.Frame(body, bg="#1a1a20")
        path_frame.pack(fill="x", padx=10, pady=2)
        tk.Entry(path_frame, textvariable=self.log_path_var, bg="#2a2a35", fg="#fff", insertbackground="#fff").pack(side="left", fill="x", expand=True)
        tk.Button(path_frame, text="...", command=lambda: self._choose_path(tw), bg="#333", fg="#fff", bd=0).pack(side="left", padx=(5,0))

        opacity_lbl = tk.Label(body, text="Opacidade do Fundo (%):", bg="#1a1a20", fg="#aaa")
        opacity_lbl.pack(anchor="w", padx=10, pady=(8,0))
        opacity_scale = tk.Scale(body, from_=10, to=100, orient="horizontal", variable=self.opacity_var, command=self._on_opacity_change, bg="#1a1a20", fg="#fff", highlightthickness=0)
        opacity_scale.pack(fill="x", padx=10)

        def _update_mono_char_ui():
            is_mono = (display_mode_var.get() == "monoconta" and self.mono_overlay is not None)
            is_auto = bool(mono_auto_var.get())
            st_ctrl = "normal" if is_mono else "disabled"
            mono_entry.config(state=st_ctrl)
            mono_pick_btn.config(state=st_ctrl)
            mono_save_btn.config(state=st_ctrl, bg="#4caf7d" if is_mono else "#333333")
            cb_mono_auto.config(state=st_ctrl, fg="#fff" if is_mono else "#666666")
            if is_mono and is_auto:
                mono_char_lbl.config(text="Personagem inicial / inspeção manual:")
                hero_entry.config(state="normal")
                hero_add_btn.config(state="normal", bg="#4caf7d")
                if not mono_heroes_panel.winfo_ismapped():
                    mono_heroes_panel.pack(fill="x", pady=(2, 2))
            else:
                mono_char_lbl.config(text="Personagem monitorado (obrigatório):")
                hero_entry.config(state="disabled")
                hero_add_btn.config(state="disabled", bg="#333333")
                if mono_heroes_panel.winfo_ismapped():
                    mono_heroes_panel.pack_forget()
            refresh_hero_list()
            if is_mono:
                self.opacity_var.set(100)
                opacity_scale.config(state="disabled", fg="#777777")
                opacity_lbl.config(text="Opacidade do Fundo (%): 100% em combate (Modo Foco)", fg=TEXT_YELLOW)
            else:
                self.opacity_var.set(self.classic_opacity_percent)
                opacity_scale.config(state="normal", fg="#ffffff")
                opacity_lbl.config(text="Opacidade do Fundo (%):", fg="#aaaaaa")

        def _sync_settings_mode_external(new_mode: str):
            if display_mode_var.get() != new_mode:
                display_mode_var.set(new_mode)
            _update_mono_char_ui()

        def _sync_settings_mono_heroes_external():
            if bool(mono_auto_var.get()) != bool(self.mono_auto_switch):
                mono_auto_var.set(bool(self.mono_auto_switch))
            _update_mono_char_ui()

        self._settings_sync_mode_fn = _sync_settings_mode_external
        self._settings_sync_mono_heroes_fn = _sync_settings_mono_heroes_external
        _refresh_mono_char_menu()
        _update_mono_char_ui()

        tk.Label(body, text="Atalho (Click-through):", bg="#1a1a20", fg="#aaa").pack(anchor="w", padx=10, pady=(6,0))
        hk_frame = tk.Frame(body, bg="#1a1a20")
        hk_frame.pack(fill="x", padx=10, pady=2)
        hk_entry = tk.Entry(hk_frame, textvariable=self.hotkey_var, bg="#2a2a35", fg="#fff", insertbackground="#fff")
        hk_entry.pack(side="left", fill="x", expand=True)
        tk.Button(hk_frame, text="Salvar", command=self._update_custom_hotkey, bg="#333", fg="#fff", bd=0).pack(side="left", padx=(5,0))

        tk.Label(body, text="Companheiros (Heróis são automáticos):", bg="#1a1a20", fg=TEXT_YELLOW, font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=(10,0))

        add_frame = tk.Frame(body, bg="#1a1a20")
        add_frame.pack(fill="x", padx=10, pady=2)
        new_char_var = tk.StringVar()
        entry = tk.Entry(add_frame, textvariable=new_char_var, bg="#2a2a35", fg="#fff", insertbackground="#fff")
        entry.pack(side="left", fill="x", expand=True)

        list_frame, list_wheel = _make_scrollable_list(body, height_px=70)

        def refresh_list():
            for widget in list_frame.winfo_children(): widget.destroy()
            for name in sorted(self.roster):
                row = tk.Frame(list_frame, bg="#16161c")
                row.pack(fill="x", pady=1, padx=4)

                var = tk.BooleanVar(value=name in self.included_chars)
                cb = tk.Checkbutton(row, text=name, variable=var, bg="#16161c", fg="#fff", selectcolor="#333", activebackground="#16161c", activeforeground="#fff")
                cb.var = var
                cb.pack(side="left")
                cb.config(command=lambda n=name, v=var: toggle(n, v))
                cb.bind("<MouseWheel>", list_wheel)

                btn_del = tk.Button(row, text="✕", command=lambda n=name: remove(n), bg="#16161c", fg="#e05c5c", bd=0)
                btn_del.pack(side="right")

        def add_char():
            name = new_char_var.get().strip()
            if name:
                self.included_chars.add(name)
                self.roster.add(name)
                new_char_var.set("")
                self._save_config()
                self._last_state_hash = None
                refresh_list()
                refresh_excel_list()
                refresh_hero_list()

        tk.Button(add_frame, text="Adicionar", command=add_char, bg="#4caf7d", fg="#fff", bd=0).pack(side="left", padx=(5,0))
        entry.bind("<Return>", lambda e: add_char())

        def toggle(n, v):
            if v.get(): self.included_chars.add(n)
            else: self.included_chars.discard(n)
            self._save_config()
            self._last_state_hash = None

        def remove(n):
            self.roster.discard(n)
            self.included_chars.discard(n)
            self._save_config()
            self._last_state_hash = None
            refresh_list()
            refresh_excel_list()
            refresh_hero_list()

        refresh_list()

        # ==================== PLANILHA EXCEL E PÓS-COMBATE ====================
        tk.Label(body, text="Planilha Excel (Relatório e janela pós-combate):", bg="#1a1a20", fg=TEXT_YELLOW, font=("Segoe UI", 9, "bold")).pack(anchor="w", padx=10, pady=(8,0))

        excel_enabled_var = tk.BooleanVar(value=self.excel_enabled)
        manual_mode_var = tk.BooleanVar(value=self.excel_manual_mode)
        excel_status_lbl = tk.Label(body, text="", bg="#1a1a20", fg="#4caf7d", font=("Segoe UI", 8))

        cb_excel_enabled = tk.Checkbutton(
            body,
            text="Gerar planilha Excel e abrir janela ao fim do combate",
            variable=excel_enabled_var,
            bg="#1a1a20", fg="#fff", selectcolor="#333",
            activebackground="#1a1a20", activeforeground="#fff"
        )
        cb_excel_enabled.pack(anchor="w", padx=8, pady=(2, 0))

        cb_manual = tk.Checkbutton(
            body,
            text="Selecionar manualmente (desativa identificação automática)",
            variable=manual_mode_var,
            bg="#1a1a20", fg="#fff", selectcolor="#333",
            activebackground="#1a1a20", activeforeground="#fff"
        )
        cb_manual.pack(anchor="w", padx=8, pady=(0, 0))
        excel_status_lbl.pack(anchor="w", padx=12, pady=(0, 2))

        excel_add_frame = tk.Frame(body, bg="#1a1a20")
        excel_add_frame.pack(fill="x", padx=10, pady=2)
        new_excel_char_var = tk.StringVar()
        excel_entry = tk.Entry(excel_add_frame, textvariable=new_excel_char_var, bg="#2a2a35", fg="#fff", insertbackground="#fff", disabledbackground="#1e1e26", disabledforeground="#666")
        excel_entry.pack(side="left", fill="x", expand=True)
        excel_add_btn = tk.Button(excel_add_frame, text="Adicionar", bg="#4caf7d", fg="#fff", bd=0)
        excel_add_btn.pack(side="left", padx=(5,0))

        excel_list_frame, excel_list_wheel = _make_scrollable_list(body, height_px=88)

        def _update_excel_mode_ui():
            is_enabled = bool(excel_enabled_var.get())
            ctrl_state = "normal" if is_enabled else "disabled"
            cb_manual.config(state=ctrl_state, fg="#fff" if is_enabled else "#666666")
            excel_entry.config(state=ctrl_state)
            excel_add_btn.config(state=ctrl_state, bg="#4caf7d" if is_enabled else "#333333")

            if not is_enabled:
                excel_status_lbl.config(
                    text="Desativado: nenhuma janela ou planilha será gerada.",
                    fg="#e07b5c"
                )
            elif manual_mode_var.get():
                excel_status_lbl.config(
                    text="Modo Manual ativo: salva exclusivamente os marcados abaixo.",
                    fg=TEXT_YELLOW
                )
            else:
                excel_status_lbl.config(
                    text="Modo Automático: identifica os causadores de dano do combate.",
                    fg="#4caf7d"
                )

        def on_excel_enabled_toggle():
            self.excel_enabled = bool(excel_enabled_var.get())
            if not self.excel_enabled:
                self.pending_fight_queue.clear()
                if self.level_dialog_window and self.level_dialog_window.winfo_exists():
                    try: self.level_dialog_window.destroy()
                    except Exception: pass
            _update_excel_mode_ui()
            self._save_config()
            refresh_excel_list()

        def on_manual_mode_toggle():
            self.excel_manual_mode = bool(manual_mode_var.get())
            _update_excel_mode_ui()
            self._save_config()
            refresh_excel_list()
            if self.excel_enabled:
                threading.Thread(target=self._export_excel, kwargs={"silent": True}, daemon=True).start()

        cb_excel_enabled.config(command=on_excel_enabled_toggle)
        cb_manual.config(command=on_manual_mode_toggle)

        def _get_known_excel_candidates():
            snap = self.state.snapshot()
            summons = set(snap.get("summon_owner", {}).keys()) | SPECIAL_SUMMON_NAMES
            ai_map = snap.get("is_ai_controlled", {})
            class_map = snap.get("character_class", {})
            candidates = set(self.roster) | set(self.included_chars) | set(self.excel_manual_chars)
            for name, breed in class_map.items():
                if name not in summons and breed in CLASS_MAP and ai_map.get(name) is False:
                    candidates.add(name)
            with self._history_lock:
                for recs in self.combat_history.values():
                    for r in recs:
                        candidates.update(r.get("damage", {}).keys())
            return sorted(candidates)

        def refresh_excel_list():
            for widget in excel_list_frame.winfo_children(): widget.destroy()
            candidates = _get_known_excel_candidates()
            is_enabled = bool(excel_enabled_var.get())
            is_manual = bool(manual_mode_var.get())
            if not candidates:
                tk.Label(
                    excel_list_frame,
                    text="Nenhum personagem detectado ainda. Adicione acima.",
                    bg="#16161c", fg="#777", font=("Segoe UI", 8)
                ).pack(anchor="w", padx=6, pady=4)
                return

            for name in candidates:
                row = tk.Frame(excel_list_frame, bg="#16161c")
                row.pack(fill="x", pady=1, padx=4)

                var = tk.BooleanVar(value=name in self.excel_manual_chars)
                cb = tk.Checkbutton(
                    row,
                    text=name,
                    variable=var,
                    state="normal" if is_enabled else "disabled",
                    bg="#16161c",
                    fg="#fff" if (is_enabled and is_manual) else "#888888",
                    disabledforeground="#555555",
                    selectcolor="#333",
                    activebackground="#16161c",
                    activeforeground="#fff"
                )
                cb.var = var
                cb.pack(side="left")
                cb.config(command=lambda n=name, v=var: toggle_excel_char(n, v))
                cb.bind("<MouseWheel>", excel_list_wheel)

                if name in self.excel_manual_chars and name not in self.roster:
                    tk.Button(
                        row, text="✕",
                        state="normal" if is_enabled else "disabled",
                        command=lambda n=name: remove_excel_char(n),
                        bg="#16161c", fg="#e05c5c", bd=0
                    ).pack(side="right")

        def toggle_excel_char(n, v):
            if not self.excel_enabled:
                return
            if v.get():
                self.excel_manual_chars.add(n)
                if not manual_mode_var.get():
                    manual_mode_var.set(True)
                    self.excel_manual_mode = True
                    _update_excel_mode_ui()
            else:
                self.excel_manual_chars.discard(n)
            self._save_config()
            refresh_excel_list()
            threading.Thread(target=self._export_excel, kwargs={"silent": True}, daemon=True).start()

        def remove_excel_char(n):
            if not self.excel_enabled:
                return
            self.excel_manual_chars.discard(n)
            self._save_config()
            refresh_excel_list()
            threading.Thread(target=self._export_excel, kwargs={"silent": True}, daemon=True).start()

        def add_excel_char():
            if not self.excel_enabled:
                return
            name = new_excel_char_var.get().strip()
            if name:
                self.excel_manual_chars.add(name)
                if not manual_mode_var.get():
                    manual_mode_var.set(True)
                    self.excel_manual_mode = True
                    _update_excel_mode_ui()
                new_excel_char_var.set("")
                self._save_config()
                refresh_excel_list()
                threading.Thread(target=self._export_excel, kwargs={"silent": True}, daemon=True).start()

        excel_add_btn.config(command=add_excel_char)
        excel_entry.bind("<Return>", lambda e: add_excel_char())

        _update_excel_mode_ui()
        refresh_excel_list()

        tk.Label(body, text=f"Wakfu Damage Meter v{APP_VERSION}", bg="#1a1a20", fg="#555555", font=("Segoe UI", 8)).pack(pady=(4, 8))
        tw.update_idletasks()
        self._set_taskbar_visibility(tw, show=False)
        tw.deiconify()
        tw.update_idletasks()
        self._set_taskbar_visibility(tw, show=False)
        tw.attributes("-topmost", True)
        tw.lift()
        tw.focus_force()
        tw.after(50, lambda: tw.winfo_exists() and (tw.attributes("-topmost", True), tw.lift(), tw.focus_force()))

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
    if sys.platform == "win32":
        _k32 = ctypes.windll.kernel32
        _k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        _k32.CreateMutexW.restype = ctypes.c_void_p
        _k32.GetLastError.argtypes = []
        _k32.GetLastError.restype = ctypes.c_uint32
        _APP_MUTEX = _k32.CreateMutexW(None, False, "WakfuDamageMeter_Mutex_1_7_1_1")
        if _k32.GetLastError() == 183:
            sys.exit(0)
    app = OverlayApp()
    app.run()