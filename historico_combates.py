"""Armazenamento local em SQLite para histórico rico de combates (Etapa 1 / Dashboard v2.0).

Regras de projeto respeitadas:
- 100% nativo em Python (`sqlite3` + `json`, zero dependências externas).
- Registra exclusivamente entidades aliadas (jogadores, Companheiros marcados e
  summons/clones atribuídos ao dono em `origins.invocacoes`); monstros inimigos
  aparecem apenas como metadados (título/alvos), nunca no ranking de combatentes.
- Retenção automática das últimas 100 lutas não fixadas (`pinned = 0`), preservando
  indefinidamente todas as lutas fixadas pelo jogador.
- Escrita segura (SQLite WAL + escrita atômica para Exportar JSON).
"""

from contextlib import contextmanager
import json
import os
import re
import sqlite3
import threading
import time
import unicodedata

HISTORY_DB_FILENAME = "historico_combates.db"
MAX_UNPINNED_FIGHTS = 100
HISTORY_SCHEMA_VERSION = 1
TRAINING_DUMMY_TITLES = frozenset({"rolha de poço", "rolha de poco", "grande saco de batatas"})

# Catálogo offline PT-BR de Chefes Supremos e Chefes de Calabouço do Wakfu
# (nomes normalizados sem acento e em minúsculas; usa casamento por frase/palavra inteira para evitar falsos positivos).
# Nomes curtos/genéricos exigem igualdade exata (BUG-010: evita falsos positivos em nomes compostos)
ULTIMATE_BOSS_EXACT = frozenset({
    "kali",
    "nox",
})

ULTIMATE_BOSS_PATTERNS = (
    "excarnus",
    "milkar",
    "amilkar",
    "corvo negro",
    "magmog",
    "gobbalrog",
    "dragao-porco",
    "dragao porco",
    "porco-dragao",
    "porco dragao",
    "garra de aco",
    "bico de aco",
    "nogord",
    "ogrest",
    "neo-ogrest",
    "rushu",
    "neo-rushu",
    "toross",
    "neo-toross",
    "noximilien",
    "neo-nox",
    "cire momore",
    "ignemikhal",
)

DUNGEON_BOSS_EXACT = frozenset({
    "sombra",
    "patife",
    "piktus",
    "mihmol",
    "telob",
    "flaxhid",
    "potofeu",
    "womewo",
    "khaang",
    "convolvula",
    "ar'nan",
    "arnan",
    "zulnara",
    "a freira",
})

DUNGEON_BOSS_PATTERNS = (
    # Chefes clássicos / Astrub / Nações / Ilhas iniciais e intermediárias (12-110)
    "papatudo real",
    "papatudo celestial",
    "chefe de guerra papatudo",
    "rei papatudo",
    "tofu real",
    "tofu imperial",
    "tofucaloso",
    "javali real",
    "smagador real",
    "gelatina real",
    "blop real",
    "dragoperu real",
    "papa-mosca real",
    "caranguejo real",
    "escarafolha real",
    "escaraforiz dourado",
    "escaraforiz imperial",
    "shin larva",
    "larviolenta",
    "arakne magna",
    "arakne regencial",
    "arakne real",
    "bworka",
    "bwork magico",
    "chefe de guerra bwork",
    "mulobo",
    "abraknideo ancestral",
    "chao mole",
    "vampyro",
    "conde wagnar",
    "viktoria franz kenstein",
    "viktoria-france kenstein",
    "bilbymoule",
    "yech'ti'wawa",
    "yech'ti",
    "corvo-chefe",
    "rato preto",
    "rato branco",
    "kralamor",
    "sr. miaw",
    "espetor",
    "tormentor",
    "capitao chafer",
    "rei chafer",
    "chafer ronin",
    "chafer lancero",
    "mestre corvo",
    "pohl, o polvo",
    "khaang",
    "convolvula",
    # Faixas 111-170 (Frigost, Wabbits, Zinit Baixo, Dimensões Divinas)
    "hagen-glass",
    "embaixatriz",
    "embassatroll",
    "mestre flaxhid",
    "mihmol, o empalador",
    "telob, o xama-esporo",
    "potofeu, grande mestre",
    "lin shi",
    "wa wabbit",
    "missiz frizz",
    "conde traspafrent",
    "harebourg",
    "sylarg",
    "nileza",
    "klime",
    "rainha dos ladroes",
    "rainha schnek",
    "rei nidas",
    "rei perfuratroz",
    "vertox",
    "mallox",
    "baleiabot",
    # Moon / Zinit / Osamosa / Shukrute / Ilha das Brumas / Endgame (171-245)
    "krokosch",
    "kanniball ebil",
    "kanibru",
    "koko, o nutt",
    "tropikos",
    "pandora",
    "minibulia",
    "sor'hon",
    "sorhon",
    "senhor da chama",
    "tundrazor",
    "razortempo",
    "badgerox",
    "dathura",
    "founoroshi",
    "tal kasha",
    "scorpisoteio",
    "escorpisoteador",
    "crustacerebro",
    "chefe de guerra zulnara",
    "mestre da bruma",
    "guardiao das nevoas",
)


def _norm_boss_text(text: str) -> str:
    s = unicodedata.normalize("NFKD", str(text or ""))
    s = "".join(ch for ch in s if not unicodedata.combining(ch))
    return re.sub(r"\s+", " ", s).strip().lower()


def _matches_boss_pattern(norm_name: str, pattern: str) -> bool:
    if not norm_name or not pattern:
        return False
    if norm_name == pattern:
        return True
    return re.search(rf"(?<![a-z0-9]){re.escape(pattern)}(?![a-z0-9])", norm_name) is not None


def classify_boss_kind(
    title: str = "",
    enemies_text: str = "",
    enemies: list | tuple | None = None,
) -> str | None:
    """Classifica o combate como 'ultimate' (Chefe Supremo), 'dungeon' (Chefe de Calabouço) ou None.

    Estrutura já preparada para 'archmonster' assim que o ícone oficial for adicionado.
    """
    candidates = []
    if title:
        candidates.append(title)
    if enemies:
        candidates.extend(enemies)
    if enemies_text:
        candidates.extend(e.strip() for e in str(enemies_text).split(",") if e.strip())

    norm_candidates = [_norm_boss_text(c) for c in candidates if str(c or "").strip()]
    if not norm_candidates:
        return None

    for cand in norm_candidates:
        if cand in ULTIMATE_BOSS_EXACT:
            return "ultimate"
        for pat in ULTIMATE_BOSS_PATTERNS:
            if _matches_boss_pattern(cand, pat):
                return "ultimate"

    for cand in norm_candidates:
        if cand in DUNGEON_BOSS_EXACT:
            return "dungeon"
        for pat in DUNGEON_BOSS_PATTERNS:
            if _matches_boss_pattern(cand, pat):
                return "dungeon"

    return None


def should_ignore_record(
    record: dict,
    ignore_training_dummy: bool = False,
    ignored_monsters=None,
) -> bool:
    """Retorna True se o combate deve ser ignorado com base em Rolha de Poço ou monstros ignorados."""
    if not isinstance(record, dict):
        return True
    meta = record.get("meta") or {}
    title_l = str(meta.get("title") or "").strip().lower()
    enemies_l = [str(e).strip().lower() for e in (meta.get("enemies") or ()) if str(e).strip()]

    if ignore_training_dummy:
        if title_l in TRAINING_DUMMY_TITLES:
            return True
        if enemies_l and all(e in TRAINING_DUMMY_TITLES for e in enemies_l):
            return True

    ignored_set = {str(m).strip().lower() for m in (ignored_monsters or ()) if str(m).strip()}
    if ignored_set:
        if title_l in ignored_set:
            return True
        if enemies_l and all(e in ignored_set for e in enemies_l):
            return True
    return False


def load_dashboard_prefs(config_path: str) -> dict:
    """Lê preferências do Dashboard (ignorar Rolha de Poço + monstros ignorados) do JSON de config."""
    default = {"ignore_training_dummy": False, "ignored_monsters": []}
    if not config_path or not os.path.isfile(config_path):
        return default
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        if not isinstance(raw, dict):
            return default
        ign_dummy = bool(raw.get("dashboard_ignore_training_dummy", False))
        raw_list = raw.get("dashboard_ignored_monsters") or []
        cleaned = []
        seen = set()
        if isinstance(raw_list, list):
            for item in raw_list:
                s = str(item or "").strip()
                if s and s.lower() not in seen:
                    seen.add(s.lower())
                    cleaned.append(s)
        return {"ignore_training_dummy": ign_dummy, "ignored_monsters": cleaned}
    except Exception:
        return default


def save_dashboard_prefs(config_path: str, ignore_training_dummy: bool, ignored_monsters: list) -> dict:
    """Atualiza atomicamente apenas as preferências do Dashboard no JSON de config existente."""
    cleaned = []
    seen = set()
    for item in (ignored_monsters or ()):
        s = str(item or "").strip()
        if s and s.lower() not in seen:
            seen.add(s.lower())
            cleaned.append(s)
    prefs = {"ignore_training_dummy": bool(ignore_training_dummy), "ignored_monsters": cleaned}
    if not config_path:
        return prefs
    abs_cfg = os.path.abspath(config_path)
    data = {}
    if os.path.isfile(abs_cfg):
        try:
            with open(abs_cfg, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            data = {}
    data["dashboard_ignore_training_dummy"] = prefs["ignore_training_dummy"]
    data["dashboard_ignored_monsters"] = prefs["ignored_monsters"]
    parent = os.path.dirname(abs_cfg)
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp = os.path.join(parent or ".", f"~temp_{os.path.basename(abs_cfg)}")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=False)
    os.replace(tmp, abs_cfg)
    return prefs

DEFAULT_CLASS_LABELS = {
    "1": "Feca", "2": "Osamodas", "3": "Enutrof", "4": "Sram", "5": "Xelor",
    "6": "Ecaflip", "7": "Eniripsa", "8": "Iop", "9": "Cra", "10": "Sadida",
    "11": "Sacrier", "12": "Pandawa", "13": "Ladino", "14": "Zobal",
    "15": "Kilorf", "16": "Steamer", "17": "Eliotrope", "18": "Eliotrope",
    "19": "Huppermago", "20": "Beléfone",
}


def compute_element_percentages(elem_damage: dict) -> tuple[dict[str, int], list[dict]]:
    """
    Converte dano absoluto por elemento em porcentagens inteiras que somam exatamente 100%
    (método do maior resto / Hamilton), ordenadas do maior para o menor, no formato
    exibido ao lado de cada personagem no Dashboard (ex.: Fogo 63% · Terra 29% · Ar 8%).
    """
    items = sorted(
        ((str(el), int(v)) for el, v in (elem_damage or {}).items() if int(v) > 0),
        key=lambda it: (-it[1], it[0]),
    )
    total = sum(v for _, v in items)
    if total <= 0:
        return {}, []

    exact = [(el, v, (v * 100.0) / total) for el, v in items]
    floors = [int(p) for _, _, p in exact]
    remainder = 100 - sum(floors)
    order = sorted(range(len(exact)), key=lambda i: (-(exact[i][2] - floors[i]), -exact[i][1], exact[i][0]))
    for idx in order[:max(0, remainder)]:
        floors[idx] += 1

    pct_map: dict[str, int] = {}
    badges: list[dict] = []
    for (el, dmg, pct_exact), pct_int in zip(exact, floors):
        if pct_int <= 0:
            continue
        pct_map[el] = pct_int
        badges.append({
            "element": el,
            "pct": pct_int,
            "pct_exact": round(pct_exact, 1),
            "damage": dmg,
        })
    return pct_map, badges


def build_combat_record_from_snapshot(
    snap: dict,
    active_roster=None,
    class_map: dict = None,
    special_summon_names=None,
    included_chars=None,
):
    """
    Constrói o registro estruturado de combate pronto para persistência e Dashboard.
    Retorna None se o combate não tiver nenhuma métrica relevante de aliados.
    """
    if not isinstance(snap, dict):
        return None

    dmg_map = snap.get("damage") or {}
    heal_map = snap.get("healing") or {}
    armor_map = snap.get("armor") or {}
    recv_map = snap.get("received") or {}
    sk_dmg_map = snap.get("skill_damage") or {}
    sk_hits_map = snap.get("skill_hits") or {}
    tgt_dmg_map = snap.get("target_damage") or {}
    elem_map = snap.get("element_damage") or {}
    orig_map = snap.get("origin_damage") or {}
    casts_tot_map = snap.get("casts_total") or {}
    casts_crit_map = snap.get("casts_crit") or {}
    sk_casts_tot_map = snap.get("skill_casts_total") or {}
    sk_casts_crit_map = snap.get("skill_casts_crit") or {}
    mh_map = snap.get("max_hit_by_char") or {}
    char_class = snap.get("character_class") or {}
    ai_map = snap.get("is_ai_controlled") or {}
    summon_owner = snap.get("summon_owner") or {}
    enemies_set = set(snap.get("enemy_entities") or ())
    special_set = set(special_summon_names or ())
    included_set = set(included_chars or ())
    c_map = class_map if isinstance(class_map, dict) else DEFAULT_CLASS_LABELS

    # Determina exclusivamente aliados (jogadores + Companheiros; summons/clones ficam sob o dono)
    if active_roster is not None:
        allies = {
            c for c in active_roster
            if c and c not in enemies_set and c not in summon_owner and c not in special_set
        }
    else:
        candidates = (
            set(snap.get("current_combatants") or ())
            | set(snap.get("characters") or ())
            | set(dmg_map.keys())
            | set(heal_map.keys())
            | set(armor_map.keys())
        )
        allies = set()
        for name in candidates:
            if not name or name in enemies_set or name in summon_owner or name in special_set:
                continue
            if name in included_set or name in (snap.get("current_combatants") or ()):
                allies.add(name)
            elif ai_map.get(name) is False:
                allies.add(name)
            elif ai_map.get(name) is None and str(char_class.get(name) or "") in c_map:
                allies.add(name)

    if not allies:
        return None

    # Mapeia summons/clones por dono aliado (única IA associada no banco)
    summons_by_owner = {}
    for s_name, owner in summon_owner.items():
        if owner in allies and s_name != owner:
            summons_by_owner.setdefault(owner, []).append(s_name)
    for owner in summons_by_owner:
        summons_by_owner[owner].sort()

    meta_in = snap.get("fight_meta") or {}
    duration_sec = float(meta_in.get("duration_sec") or 0.0)
    started_at = str(meta_in.get("started_at") or time.strftime("%Y-%m-%d %H:%M:%S"))
    ended_at = meta_in.get("ended_at") or time.strftime("%Y-%m-%d %H:%M:%S")
    fight_id = str(meta_in.get("fight_id") or "") or None
    fight_type = "PvP" if meta_in.get("fight_type") == "PvP" else "PvM"
    enemies_list = [str(e) for e in (meta_in.get("enemies") or []) if str(e).strip()]
    title = str(meta_in.get("main_enemy") or "").strip() or (
        enemies_list[0] if enemies_list else ("Combate PvP" if fight_type == "PvP" else "Combate")
    )
    # Garante que Chefe Supremo / Chefe de Calabouço presente na luta sempre prevaleça no título
    if classify_boss_kind(title=title) is None and enemies_list:
        ult_match = next((e for e in enemies_list if classify_boss_kind(title=e) == "ultimate"), None)
        dng_match = next((e for e in enemies_list if classify_boss_kind(title=e) == "dungeon"), None)
        if ult_match:
            title = ult_match
        elif dng_match:
            title = dng_match

    total_damage = 0
    total_healing = 0
    total_armor = 0
    total_received = 0
    total_casts = 0
    crit_casts = 0
    max_turn_seen = 0
    turn_totals_by_char = {}

    raw_combatants = []
    for name in sorted(allies):
        t_dmg = {int(t): int(v) for t, v in (dmg_map.get(name) or {}).items() if int(v) > 0}
        t_heal = {int(t): int(v) for t, v in (heal_map.get(name) or {}).items() if int(v) > 0}
        t_arm = {int(t): int(v) for t, v in (armor_map.get(name) or {}).items() if int(v) > 0}
        t_rec = {int(t): int(v) for t, v in (recv_map.get(name) or {}).items() if int(v) > 0}

        c_dmg = sum(t_dmg.values())
        c_heal = sum(t_heal.values())
        c_arm = sum(t_arm.values())
        c_rec = sum(t_rec.values())
        c_casts = int(casts_tot_map.get(name, 0) or 0)
        c_crits = min(c_casts, int(casts_crit_map.get(name, 0) or 0))

        all_turns = sorted(set(t_dmg) | set(t_heal) | set(t_arm) | set(t_rec))
        if all_turns:
            max_turn_seen = max(max_turn_seen, all_turns[-1])
        turns_active = max(len(t_dmg), len(all_turns), 1 if (c_dmg or c_heal or c_arm or c_casts) else 0)

        # Elementos (porcentagem total por elemento causado pelo personagem no combate, somando 100%)
        c_elems = {str(el): int(v) for el, v in (elem_map.get(name) or {}).items() if int(v) > 0}
        elem_sum = sum(c_elems.values())
        if c_dmg > 0 and elem_sum < c_dmg:
            c_elems["Neutro"] = c_elems.get("Neutro", 0) + (c_dmg - elem_sum)
        c_elem_pcts, c_elem_badges = compute_element_percentages(c_elems) if c_dmg > 0 else ({}, [])

        # Origem do dano (Direto / Invocações / Indireto)
        raw_og = orig_map.get(name) or {}
        c_origins = {
            "direto": max(0, int(raw_og.get("direto", 0) or 0)),
            "invocacoes": max(0, int(raw_og.get("invocacoes", 0) or 0)),
            "indireto": max(0, int(raw_og.get("indireto", 0) or 0)),
        }
        og_sum = c_origins["direto"] + c_origins["invocacoes"] + c_origins["indireto"]
        if c_dmg > 0 and og_sum < c_dmg:
            c_origins["direto"] += (c_dmg - og_sum)

        # Turno a turno detalhado (feitiços, hits, alvos)
        sk_d_char = sk_dmg_map.get(name) or {}
        sk_h_char = sk_hits_map.get(name) or {}
        tg_d_char = tgt_dmg_map.get(name) or {}
        sk_c_tot = sk_casts_tot_map.get(name) or {}
        sk_c_crit = sk_casts_crit_map.get(name) or {}

        turns_detail = {}
        skills_agg = {}
        for t_idx in all_turns:
            t_sk_d = sk_d_char.get(t_idx) or {}
            t_sk_h = sk_h_char.get(t_idx) or {}
            t_tg_d = tg_d_char.get(t_idx) or {}
            sk_list = []
            for sk_name, sk_val in sorted(t_sk_d.items(), key=lambda it: (-int(it[1]), str(it[0]))):
                iv = int(sk_val)
                if iv <= 0:
                    continue
                hv = max(1, int(t_sk_h.get(sk_name, 1) or 1))
                sk_list.append({"name": str(sk_name), "damage": iv, "hits": hv})
                agg = skills_agg.setdefault(str(sk_name), {"name": str(sk_name), "damage": 0, "hits": 0})
                agg["damage"] += iv
                agg["hits"] += hv
            turns_detail[str(t_idx)] = {
                "damage": t_dmg.get(t_idx, 0),
                "healing": t_heal.get(t_idx, 0),
                "armor": t_arm.get(t_idx, 0),
                "received": t_rec.get(t_idx, 0),
                "skills": sk_list,
                "targets": {str(tg): int(v) for tg, v in t_tg_d.items() if int(v) > 0},
            }
            if t_dmg.get(t_idx, 0) > 0:
                turn_totals_by_char.setdefault(t_idx, {})[name] = t_dmg[t_idx]

        # Enriquece resumo agregado por feitiço com taxa de crítico
        skills_summary = []
        for sk_name, agg in sorted(skills_agg.items(), key=lambda it: (-it[1]["damage"], it[0])):
            sc_tot = int(sk_c_tot.get(sk_name, 0) or 0)
            sc_crit = min(sc_tot, int(sk_c_crit.get(sk_name, 0) or 0))
            skills_summary.append({
                "name": sk_name,
                "damage": agg["damage"],
                "hits": agg["hits"],
                "casts": sc_tot,
                "crits": sc_crit,
                "crit_rate_pct": round((sc_crit / sc_tot) * 100.0, 1) if sc_tot > 0 else 0.0,
            })

        breed_id = str(char_class.get(name) or "").strip() or None
        cls_names = c_map.get(breed_id) if breed_id else None
        if isinstance(cls_names, (list, tuple)) and cls_names:
            class_label = str(cls_names[0])
        elif isinstance(cls_names, str) and cls_names:
            class_label = cls_names
        else:
            class_label = DEFAULT_CLASS_LABELS.get(breed_id, "")

        mh = mh_map.get(name)
        max_hit_obj = dict(mh) if isinstance(mh, dict) and int(mh.get("amount", 0)) > 0 else None

        total_damage += c_dmg
        total_healing += c_heal
        total_armor += c_arm
        total_received += c_rec
        total_casts += c_casts
        crit_casts += c_crits

        raw_combatants.append({
            "name": name,
            "breed_id": breed_id,
            "class_name": class_label,
            "damage_total": c_dmg,
            "damage_share_pct": 0.0,  # preenchido abaixo
            "dpt": int(round(c_dmg / turns_active)) if turns_active > 0 else 0,
            "dps": round(c_dmg / duration_sec, 1) if duration_sec > 0 else 0.0,
            "turns_active": turns_active,
            "healing_total": c_heal,
            "armor_total": c_arm,
            "received_total": c_rec,
            "elements": c_elems,
            "element_pcts": c_elem_pcts,
            "element_badges": c_elem_badges,
            "origins": c_origins,
            "casts_total": c_casts,
            "casts_crit": c_crits,
            "crit_rate_pct": round((c_crits / c_casts) * 100.0, 1) if c_casts > 0 else 0.0,
            "max_hit": max_hit_obj,
            "summons": summons_by_owner.get(name, []),
            "skills_summary": skills_summary,
            "turns": turns_detail,
        })

    if total_damage == 0 and total_healing == 0 and total_armor == 0:
        return None

    # Ordena combatentes por dano decrescente e calcula participação %
    raw_combatants.sort(key=lambda c: (-c["damage_total"], -c["healing_total"], -c["armor_total"], c["name"].lower()))
    for c in raw_combatants:
        c["damage_share_pct"] = round((c["damage_total"] / total_damage) * 100.0, 1) if total_damage > 0 else 0.0

    # Maior impacto global (entre aliados)
    max_hit_global = None
    for c in raw_combatants:
        mh = c.get("max_hit")
        if mh and (max_hit_global is None or mh["amount"] > max_hit_global["amount"]):
            max_hit_global = {"char": c["name"], **mh}

    # Série turno a turno para gráfico Burst vs Acumulado
    turn_series = []
    running_total = 0
    for t_idx in range(1, max_turn_seen + 1):
        by_c = turn_totals_by_char.get(t_idx, {})
        t_sum = sum(by_c.values())
        running_total += t_sum
        turn_series.append({
            "turn": t_idx,
            "total_damage": t_sum,
            "cumulative_damage": running_total,
            "by_char": by_c,
        })

    total_turns = max(1, max_turn_seen)
    meta_out = {
        "schema_version": HISTORY_SCHEMA_VERSION,
        "fight_id": fight_id,
        "started_at": started_at,
        "ended_at": ended_at,
        "duration_sec": round(duration_sec, 1),
        "fight_type": fight_type,
        "title": title,
        "enemies": enemies_list,
        "total_turns": total_turns,
        "total_damage": total_damage,
        "total_healing": total_healing,
        "total_armor": total_armor,
        "total_received": total_received,
        "dpt": int(round(total_damage / total_turns)) if total_turns > 0 else 0,
        "dps": round(total_damage / duration_sec, 1) if duration_sec > 0 else 0.0,
        "crit_casts": crit_casts,
        "total_casts": total_casts,
        "crit_rate_pct": round((crit_casts / total_casts) * 100.0, 1) if total_casts > 0 else 0.0,
        "max_hit_global": max_hit_global,
    }

    return {
        "meta": meta_out,
        "combatants": raw_combatants,
        "turn_series": turn_series,
    }


class CombatHistoryStore:
    """Repositório SQLite thread-safe para histórico de combates (até 100 lutas não fixadas)."""

    def __init__(self, db_path: str, max_unpinned: int = MAX_UNPINNED_FIGHTS):
        self.db_path = os.path.abspath(db_path)
        self.max_unpinned = max(10, int(max_unpinned))
        self._lock = threading.Lock()
        parent = os.path.dirname(self.db_path)
        if parent:
            os.makedirs(parent, exist_ok=True)
        self._init_db()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self.db_path, timeout=10.0)
        try:
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            yield conn
            conn.commit()
        except Exception:
            try:
                conn.rollback()
            except Exception:
                pass
            raise
        finally:
            conn.close()

    def _init_db(self):
        with self._lock:
            with self._connect() as conn:
                conn.execute(
                    """
                    CREATE TABLE IF NOT EXISTS combates (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        fight_id TEXT,
                        started_at TEXT NOT NULL,
                        ended_at TEXT,
                        duration_sec REAL NOT NULL DEFAULT 0,
                        fight_type TEXT NOT NULL DEFAULT 'PvM',
                        title TEXT NOT NULL,
                        custom_title TEXT,
                        pinned INTEGER NOT NULL DEFAULT 0,
                        total_damage INTEGER NOT NULL DEFAULT 0,
                        total_healing INTEGER NOT NULL DEFAULT 0,
                        total_armor INTEGER NOT NULL DEFAULT 0,
                        total_turns INTEGER NOT NULL DEFAULT 0,
                        max_hit_amount INTEGER NOT NULL DEFAULT 0,
                        max_hit_char TEXT,
                        max_hit_spell TEXT,
                        max_hit_target TEXT,
                        crit_casts INTEGER NOT NULL DEFAULT 0,
                        total_casts INTEGER NOT NULL DEFAULT 0,
                        allies_text TEXT NOT NULL DEFAULT '',
                        enemies_text TEXT NOT NULL DEFAULT '',
                        payload_json TEXT NOT NULL
                    )
                    """
                )
                conn.execute("CREATE INDEX IF NOT EXISTS idx_combates_started ON combates(started_at DESC, id DESC)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_combates_pinned ON combates(pinned DESC, id DESC)")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_combates_type ON combates(fight_type)")
                conn.commit()

    def save_record(self, record: dict, pinned: bool = False, custom_title: str = None) -> int | None:
        if not isinstance(record, dict) or "meta" not in record or "combatants" not in record:
            return None
        meta = record["meta"]
        combatants = record["combatants"]
        mh = meta.get("max_hit_global") or {}
        allies_text = ", ".join(c["name"] for c in combatants if c.get("name"))
        enemies_text = ", ".join(meta.get("enemies") or ())
        payload_str = json.dumps(record, ensure_ascii=False, separators=(",", ":"))

        with self._lock:
            with self._connect() as conn:
                # Evita duplicar exatamente o mesmo combate (mesmo fight_id + total_damage + total_turns)
                fid = meta.get("fight_id")
                if fid:
                    dup = conn.execute(
                        "SELECT id FROM combates WHERE fight_id = ? AND total_damage = ? AND total_turns = ? ORDER BY id DESC LIMIT 1",
                        (fid, int(meta.get("total_damage", 0)), int(meta.get("total_turns", 0))),
                    ).fetchone()
                    if dup is not None:
                        return int(dup["id"])

                cur = conn.execute(
                    """
                    INSERT INTO combates (
                        fight_id, started_at, ended_at, duration_sec, fight_type,
                        title, custom_title, pinned, total_damage, total_healing,
                        total_armor, total_turns, max_hit_amount, max_hit_char,
                        max_hit_spell, max_hit_target, crit_casts, total_casts,
                        allies_text, enemies_text, payload_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        fid,
                        meta.get("started_at") or time.strftime("%Y-%m-%d %H:%M:%S"),
                        meta.get("ended_at"),
                        float(meta.get("duration_sec", 0.0)),
                        meta.get("fight_type", "PvM"),
                        meta.get("title", "Combate"),
                        custom_title,
                        1 if pinned else 0,
                        int(meta.get("total_damage", 0)),
                        int(meta.get("total_healing", 0)),
                        int(meta.get("total_armor", 0)),
                        int(meta.get("total_turns", 0)),
                        int(mh.get("amount", 0) or 0),
                        mh.get("char"),
                        mh.get("spell"),
                        mh.get("target"),
                        int(meta.get("crit_casts", 0)),
                        int(meta.get("total_casts", 0)),
                        allies_text,
                        enemies_text,
                        payload_str,
                    ),
                )
                new_id = int(cur.lastrowid)
                self._prune_unpinned_locked(conn)
                conn.commit()
                return new_id

    def save_fight_from_snapshot(
        self,
        snap: dict,
        active_roster=None,
        class_map: dict = None,
        special_summon_names=None,
        included_chars=None,
    ) -> int | None:
        record = build_combat_record_from_snapshot(
            snap,
            active_roster=active_roster,
            class_map=class_map,
            special_summon_names=special_summon_names,
            included_chars=included_chars,
        )
        if record is None:
            return None
        return self.save_record(record)

    def _prune_unpinned_locked(self, conn: sqlite3.Connection):
        row = conn.execute("SELECT COUNT(*) AS cnt FROM combates WHERE pinned = 0").fetchone()
        cnt = int(row["cnt"]) if row else 0
        excess = cnt - self.max_unpinned
        if excess > 0:
            conn.execute(
                """
                DELETE FROM combates
                WHERE id IN (
                    SELECT id FROM combates
                    WHERE pinned = 0
                    ORDER BY id ASC
                    LIMIT ?
                )
                """,
                (excess,),
            )

    def list_fights(
        self,
        search: str = "",
        fight_type: str = None,
        pinned_only: bool = False,
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict]:
        clauses = []
        params = []
        if pinned_only:
            clauses.append("pinned = 1")
        if fight_type in ("PvM", "PvP"):
            clauses.append("fight_type = ?")
            params.append(fight_type)
        q = (search or "").strip()
        if q:
            like = f"%{q}%"
            clauses.append("(title LIKE ? OR IFNULL(custom_title, '') LIKE ? OR allies_text LIKE ? OR enemies_text LIKE ?)")
            params.extend([like, like, like, like])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT id, fight_id, started_at, ended_at, duration_sec, fight_type,
                   title, custom_title, pinned, total_damage, total_healing,
                   total_armor, total_turns, max_hit_amount, max_hit_char,
                   max_hit_spell, crit_casts, total_casts, allies_text, enemies_text
            FROM combates
            {where_sql}
            ORDER BY pinned DESC, id DESC
            LIMIT ? OFFSET ?
        """
        params.extend([max(1, int(limit)), max(0, int(offset))])

        with self._lock:
            with self._connect() as conn:
                rows = conn.execute(sql, params).fetchall()
                result = []
                for r in rows:
                    item = dict(r)
                    item["pinned"] = bool(item["pinned"])
                    item["display_title"] = item["custom_title"] or item["title"]
                    item["allies"] = [a.strip() for a in (item["allies_text"] or "").split(",") if a.strip()]
                    item["boss_kind"] = classify_boss_kind(
                        title=item.get("title") or "",
                        enemies_text=item.get("enemies_text") or "",
                    )
                    result.append(item)
                return result

    def get_fight(self, combat_id: int) -> dict | None:
        with self._lock:
            with self._connect() as conn:
                row = conn.execute("SELECT * FROM combates WHERE id = ?", (int(combat_id),)).fetchone()
                if row is None:
                    return None
                payload = json.loads(row["payload_json"])
                meta = payload.get("meta") or {}
                boss_kind = classify_boss_kind(
                    title=row["title"] or "",
                    enemies_text=row["enemies_text"] or "",
                    enemies=meta.get("enemies"),
                )
                return {
                    "id": int(row["id"]),
                    "pinned": bool(row["pinned"]),
                    "custom_title": row["custom_title"],
                    "display_title": row["custom_title"] or row["title"],
                    "boss_kind": boss_kind,
                    **payload,
                }

    def count_fights(self) -> int:
        with self._lock:
            with self._connect() as conn:
                row = conn.execute("SELECT COUNT(*) AS cnt FROM combates").fetchone()
                return int(row["cnt"]) if row else 0

    def set_pinned(self, combat_id: int, pinned: bool) -> bool:
        with self._lock:
            with self._connect() as conn:
                cur = conn.execute("UPDATE combates SET pinned = ? WHERE id = ?", (1 if pinned else 0, int(combat_id)))
                if not pinned and cur.rowcount > 0:
                    self._prune_unpinned_locked(conn)
                conn.commit()
                return cur.rowcount > 0

    def rename_fight(self, combat_id: int, new_title: str) -> bool:
        cleaned = (new_title or "").strip() or None
        with self._lock:
            with self._connect() as conn:
                cur = conn.execute("UPDATE combates SET custom_title = ? WHERE id = ?", (cleaned, int(combat_id)))
                conn.commit()
                return cur.rowcount > 0

    def delete_fight(self, combat_id: int) -> bool:
        with self._lock:
            with self._connect() as conn:
                cur = conn.execute("DELETE FROM combates WHERE id = ?", (int(combat_id),))
                conn.commit()
                return cur.rowcount > 0

    def delete_fights(self, combat_ids: list) -> int:
        clean_ids = []
        for cid in (combat_ids or ()):
            try:
                clean_ids.append(int(cid))
            except (TypeError, ValueError):
                continue
        if not clean_ids:
            return 0
        placeholders = ",".join("?" for _ in clean_ids)
        with self._lock:
            with self._connect() as conn:
                cur = conn.execute(f"DELETE FROM combates WHERE id IN ({placeholders})", clean_ids)
                conn.commit()
                return int(cur.rowcount or 0)

    def export_json_payload(self) -> dict:
        with self._lock:
            with self._connect() as conn:
                rows = conn.execute("SELECT * FROM combates ORDER BY id ASC").fetchall()
                items = []
                for r in rows:
                    items.append({
                        "pinned": bool(r["pinned"]),
                        "custom_title": r["custom_title"],
                        "record": json.loads(r["payload_json"]),
                    })
        return {
            "schema_version": HISTORY_SCHEMA_VERSION,
            "exported_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "fights": items,
        }

    def export_json(self, dest_path: str) -> int:
        data = self.export_json_payload()
        payload = json.dumps(data, ensure_ascii=False, indent=2)
        abs_dest = os.path.abspath(dest_path)
        tmp = os.path.join(os.path.dirname(abs_dest), f"~temp_{os.path.basename(abs_dest)}")
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(payload)
        os.replace(tmp, abs_dest)
        return len(data["fights"])

    def import_json_payload(self, data: dict) -> int:
        fights = data.get("fights") if isinstance(data, dict) else None
        if not isinstance(fights, list):
            return 0
        imported = 0
        for item in fights:
            if not isinstance(item, dict) or not isinstance(item.get("record"), dict):
                continue
            saved_id = self.save_record(
                item["record"],
                pinned=bool(item.get("pinned", False)),
                custom_title=item.get("custom_title"),
            )
            if saved_id is not None:
                imported += 1
        return imported

    def import_json(self, src_path: str) -> int:
        with open(src_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return self.import_json_payload(data)
