"""
Suíte automatizada de smoke tests para CI e Release do Wakfu Damage Meter.
Valida:
  1. Sintaxe Python (Wakfu Damage Meter.py e modo_monoconta.py)
  2. Integridade de avatares/ (19 classes) e skill_icons.json <-> icones_magias/
  3. Consistência entre APP_VERSION e mutex
  4. Motor FightState (turnos, skill_hits xN, active_turn_actor_seq, DoTs fora de turno, invocações)
  5. Modo Foco (manual estrito, Modo Heróis, inspeção manual temporária, recordes por Herói e renderização 720p-4K)
"""

import importlib.util
import json
import os
import py_compile
import sys

REPO_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, REPO_DIR)


def test_syntax():
    import ast, builtins
    builtin_names = set(dir(builtins)) | {"__file__", "__name__", "__package__", "__doc__", "__spec__"}
    for fname in ("Wakfu Damage Meter.py", "modo_monoconta.py", "janela_configuracoes.py", "historico_combates.py", "dashboard_combates.py"):
        fpath = os.path.join(REPO_DIR, fname)
        py_compile.compile(fpath, doraise=True)
        with open(fpath, "r", encoding="utf-8") as f:
            tree = ast.parse(f.read(), filename=fpath)
        defs = set(builtin_names)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                defs.add(node.name)
            elif isinstance(node, ast.Import):
                for a in node.names:
                    defs.add(a.asname or a.name.split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                for a in node.names:
                    defs.add(a.asname or a.name)
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for t in targets:
                    for sub in ast.walk(t):
                        if isinstance(sub, ast.Name):
                            defs.add(sub.id)
            elif isinstance(node, (ast.For, ast.With, ast.ExceptHandler, ast.comprehension)):
                for sub in ast.walk(node):
                    if isinstance(sub, ast.Name) and isinstance(sub.ctx, ast.Store):
                        defs.add(sub.id)
                if isinstance(node, ast.ExceptHandler) and node.name:
                    defs.add(node.name)
            elif isinstance(node, ast.arg):
                defs.add(node.arg)
        undef = [(n.lineno, n.id) for n in ast.walk(tree) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load) and n.id not in defs]
        assert not undef, f"Nomes indefinidos em {fname}: {undef[:5]}"
    print("[PASS] 1. Sintaxe Python + auditoria AST (0 nomes indefinidos) OK")


def test_assets_and_icons():
    icons_dir = os.path.join(REPO_DIR, "icones_magias")
    avatares_dir = os.path.join(REPO_DIR, "avatares")
    mapping_path = os.path.join(REPO_DIR, "skill_icons.json")

    assert os.path.isdir(icons_dir), "Pasta icones_magias/ ausente"
    assert os.path.isdir(avatares_dir), "Pasta avatares/ ausente"
    assert os.path.isfile(mapping_path), "Arquivo skill_icons.json ausente"
    assert os.path.isfile(os.path.join(REPO_DIR, "icone.ico")), "Arquivo icone.ico ausente"

    avatares = [f for f in os.listdir(avatares_dir) if f.lower().endswith(".png")]
    assert len(avatares) >= 19, f"Esperado >= 19 avatares, encontrado {len(avatares)}"

    with open(mapping_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    missing = []
    for k, v in data.items():
        if k == "_class_overrides" and isinstance(v, dict):
            for _sk, ov_map in v.items():
                if isinstance(ov_map, dict):
                    for _breed, fname in ov_map.items():
                        if not os.path.isfile(os.path.join(icons_dir, fname)):
                            missing.append(f"_class_overrides:{fname}")
        elif not k.startswith("_") and isinstance(v, str):
            if not os.path.isfile(os.path.join(icons_dir, v)):
                missing.append(f"{k}:{v}")

    assert not missing, f"Ícones referenciados no skill_icons.json ausentes: {missing[:10]}"
    print(f"[PASS] 2. Assets OK ({len(avatares)} avatares, skill_icons.json íntegro)")


def load_main_module():
    spec = importlib.util.spec_from_file_location("wdm_main", os.path.join(REPO_DIR, "Wakfu Damage Meter.py"))
    wdm = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wdm)
    return wdm


def test_version_and_mutex(wdm):
    ver = str(wdm.APP_VERSION).strip()
    assert ver, "APP_VERSION vazio"
    expected_mutex = f"WakfuDamageMeter_Mutex_{ver.replace('.', '_')}"
    with open(os.path.join(REPO_DIR, "Wakfu Damage Meter.py"), "r", encoding="utf-8") as f:
        src = f.read()
    assert expected_mutex in src, f"Mutex esperado '{expected_mutex}' não encontrado em Wakfu Damage Meter.py"
    print(f"[PASS] 3. Versão ({ver}) e mutex ({expected_mutex}) consistentes")


def test_fight_state(wdm):
    fs = wdm.FightState()
    fs.process_line("INFO - CREATION DU COMBAT", suppress_callbacks=True)
    fs.process_line("INFO [_FL_] fightId=101 HeroA breed : 4 [1234] isControlledByAI=false", suppress_callbacks=True)
    fs.process_line("INFO [_FL_] fightId=101 HeroB breed : 1 [1235] isControlledByAI=false", suppress_callbacks=True)
    fs.process_line("INFO [_FL_] fightId=101 Aleatorio breed : 8 [1237] isControlledByAI=false", suppress_callbacks=True)
    fs.process_line("INFO [_FL_] fightId=101 Boss breed : 999 [2001] isControlledByAI=true", suppress_callbacks=True)

    # Buff 0-dano dispara active_turn_actor imediatamente
    fs.process_line("[Registro de Lutas] HeroA lança Invisibilidade.", suppress_callbacks=True)
    s1 = fs.snapshot()
    assert s1["active_turn_actor"] == "HeroA"
    assert s1["active_turn_actor_seq"] >= 1

    # Feitiço com linha extra de Armadura conta apenas x1
    fs.process_line("[Registro de Lutas] HeroA lança Golpe Enérgico.", suppress_callbacks=True)
    fs.process_line("[Registro de Lutas] Boss: -8.000 PV (Ar)", suppress_callbacks=True)
    fs.process_line("[Registro de Lutas] Boss: -4.000 PV (Ar) (Armadura)", suppress_callbacks=True)
    fs.process_line("[Registro de Lutas] Boss: Hemorragia (Nv. 50)", suppress_callbacks=True)
    fs.process_line("[Registro de Lutas] 10 segundos adiados para o turno seguinte.", suppress_callbacks=True)
    s2 = fs.snapshot()
    assert s2["damage"]["HeroA"][1] == 12000
    assert s2["skill_hits"]["HeroA"][1]["Golpe Enérgico"] == 1
    seq_a = s2["active_turn_actor_seq"]

    # Turno inimigo + DoT fora de turno NÃO alteram active_turn_actor_seq
    fs.process_line("[Registro de Lutas] Boss lança Patada.", suppress_callbacks=True)
    fs.process_line("[Registro de Lutas] HeroA: -500 PV (Terra)", suppress_callbacks=True)
    fs.process_line("[Registro de Lutas] Boss: -1.000 PV (Ar) (Hemorragia)", suppress_callbacks=True)
    s_enemy = fs.snapshot()
    assert s_enemy["active_turn_actor_seq"] == seq_a
    assert s_enemy["damage"]["HeroA"][1] == 13000

    # Dublê do Sram resolve para o dono HeroA
    fs.process_line("[Registro de Lutas] Dublê lança Golpe Enérgico.", suppress_callbacks=True)
    fs.process_line("[Registro de Lutas] Boss: -2.000 PV (Ar)", suppress_callbacks=True)
    s_dbl = fs.snapshot()
    assert s_dbl["active_turn_actor"] == "HeroA"
    assert s_dbl["damage"]["HeroA"][1] == 15000

    # Fim de combate limpa active_turn_actor mantendo seq monotônico
    fs.process_line("INFO [FIGHT] End fight 101", suppress_callbacks=True)
    s_end = fs.snapshot()
    assert s_end["active_turn_actor"] is None
    assert s_end["fight_ended"] is True

    # Regressão BUG-001: Multi-client (2 clientes escrevendo no mesmo wakfu.log) NÃO dobra dano/hits
    fs_mc = wdm.FightState()
    fs_mc.process_line("INFO 13:20:16,581 - CREATION DU COMBAT", suppress_callbacks=True)
    fs_mc.process_line("INFO 13:20:16,581 - [_FL_] fightId=555 ElioA breed : 18 [101] isControlledByAI=false", suppress_callbacks=True)
    fs_mc.process_line("INFO 13:20:16,581 - [_FL_] fightId=555 MobX breed : 4325 [999] isControlledByAI=true", suppress_callbacks=True)
    fs_mc.process_line("INFO 13:20:16,747 - CREATION DU COMBAT", suppress_callbacks=True)
    fs_mc.process_line("INFO 13:20:16,748 - [_FL_] fightId=555 ElioA breed : 18 [101] isControlledByAI=false", suppress_callbacks=True)
    fs_mc.process_line("INFO 13:20:16,748 - [_FL_] fightId=555 MobX breed : 4325 [999] isControlledByAI=true", suppress_callbacks=True)
    fs_mc.process_line("INFO 13:20:20,100 - [Registro de Lutas] ElioA lança Surra. (Crítico)", suppress_callbacks=True)
    fs_mc.process_line("INFO 13:20:20,180 - [Registro de Lutas] ElioA lança Surra. (Crítico)", suppress_callbacks=True)
    # 2 alvos idênticos em AoE nos 2 clientes (4 linhas -> deve contar exatamente 2 hits = 14.000!)
    fs_mc.process_line("INFO 13:20:20,400 - [Registro de Lutas] MobX: -7.000 PV (Terra)", suppress_callbacks=True)
    fs_mc.process_line("INFO 13:20:20,400 - [Registro de Lutas] MobX: -7.000 PV (Terra)", suppress_callbacks=True)
    fs_mc.process_line("INFO 13:20:20,490 - [Registro de Lutas] MobX: -7.000 PV (Terra)", suppress_callbacks=True)
    fs_mc.process_line("INFO 13:20:20,490 - [Registro de Lutas] MobX: -7.000 PV (Terra)", suppress_callbacks=True)
    fs_mc.process_line("INFO 13:20:21,000 - [Registro de Lutas] 3 segundos adiados para o turno seguinte.", suppress_callbacks=True)
    fs_mc.process_line("INFO 13:20:21,110 - [Registro de Lutas] 2 segundos adiados para o turno seguinte.", suppress_callbacks=True)
    s_mc = fs_mc.snapshot()
    assert s_mc["damage"]["ElioA"][1] == 14000, f"Multi-client duplicou dano: {s_mc['damage']}"
    assert s_mc["skill_hits"]["ElioA"][1]["Surra"] == 1, f"Multi-client duplicou hits: {s_mc['skill_hits']}"

    # Regressão BUG-002: Hemofilia pós-TURN_END_RE (Sram) e Glifo Hidrólise pós-turno (Beléfone)
    fs_post = wdm.FightState()
    fs_post.process_line("INFO - CREATION DU COMBAT", suppress_callbacks=True)
    fs_post.process_line("INFO [_FL_] fightId=556 SramA breed : 4 [201] isControlledByAI=false", suppress_callbacks=True)
    fs_post.process_line("INFO [_FL_] fightId=556 BelA breed : 20 [202] isControlledByAI=false", suppress_callbacks=True)
    fs_post.process_line("INFO [_FL_] fightId=556 EcaA breed : 6 [203] isControlledByAI=false", suppress_callbacks=True)
    fs_post.process_line("INFO [_FL_] fightId=556 BossP breed : 999 [901] isControlledByAI=true", suppress_callbacks=True)
    fs_post.process_line("[Registro de Lutas] SramA lança Golpe Enérgico.", suppress_callbacks=True)
    fs_post.process_line("[Registro de Lutas] BossP: Hemorragia (Nv. 30)", suppress_callbacks=True)
    fs_post.process_line("[Registro de Lutas] 40 segundos adiados para o turno seguinte.", suppress_callbacks=True)
    fs_post.process_line("[Registro de Lutas] BossP: Hemofilia (Nív. 32)", suppress_callbacks=True)
    fs_post.process_line("[Registro de Lutas] BossP: -197 PV (Luz) (Fogo) (Hemofilia)", suppress_callbacks=True)
    fs_post.process_line("[Registro de Lutas] EcaA: Invoca um Miaw Negro", suppress_callbacks=True)
    fs_post.process_line("[Registro de Lutas] Miaw Negro lança Lambiaw.", suppress_callbacks=True)
    fs_post.process_line("[Registro de Lutas] BossP: -412 PV (Luz) (Fogo) (Hemofilia)", suppress_callbacks=True)
    fs_post.process_line("[Registro de Lutas] BelA lança Hidrólise.", suppress_callbacks=True)
    fs_post.process_line("[Registro de Lutas] BelA: Coloca o Glifo Hidrólise", suppress_callbacks=True)
    fs_post.process_line("[Registro de Lutas] BossP: -16.000 PV (Água)", suppress_callbacks=True)
    fs_post.process_line("[Registro de Lutas] 55 segundos adiados para o turno seguinte.", suppress_callbacks=True)
    fs_post.process_line("[Registro de Lutas] BossP: -12.000 PV (Água)", suppress_callbacks=True)
    s_post = fs_post.snapshot()
    assert s_post["damage"]["SramA"][1] == 609, f"Hemofilia perdida/roubada: {s_post['damage']}"
    assert "Lambiaw" not in (s_post["skill_damage"].get("EcaA", {}).get(1, {})), "Hemofilia vazou como Lambiaw!"
    assert s_post["damage"]["BelA"][1] == 28000, f"Dano pós-turno do Beléfone perdido: {s_post['damage']}"

    # Regressão BUG-003: self.received incrementa version mesmo quando caster is None
    ver_before_rec = fs_post.version
    fs_post.process_line("[Registro de Lutas] BelA: -4.000 PV (Neutro)", suppress_callbacks=True)
    assert fs_post.version > ver_before_rec, "received fora de turno deve incrementar version"

    # Regressão BUG-004: Rolha de Poço / inimigos spawnados via 'Invoca' permanecem inimigos
    fs_dum = wdm.FightState()
    fs_dum.process_line("INFO - CREATION DU COMBAT", suppress_callbacks=True)
    fs_dum.process_line("INFO [_FL_] fightId=557 Rolha de Poço breed : 2335 [801] isControlledByAI=true", suppress_callbacks=True)
    fs_dum.process_line("INFO [_FL_] fightId=557 BelB breed : 20 [802] isControlledByAI=false", suppress_callbacks=True)
    fs_dum.process_line("[Registro de Lutas] BelB lança Invocação.", suppress_callbacks=True)
    fs_dum.process_line("[Registro de Lutas] BelB: Invoca um Rolha de Poço", suppress_callbacks=True)
    fs_dum.process_line("[Registro de Lutas] BelB lança Hidrólise.", suppress_callbacks=True)
    fs_dum.process_line("[Registro de Lutas] Rolha de Poço: -35.000 PV (Água)", suppress_callbacks=True)
    s_dum = fs_dum.snapshot()
    assert s_dum["damage"]["BelB"][1] == 35000, f"Dano em Rolha de Poço descartado: {s_dum['damage']}"
    assert "Rolha de Poço" not in s_dum["summon_owner"], "Rolha de Poço não deve entrar em summon_owner"

    # Regressão BUG-012: cura/armadura passiva com tag externa (Geologia Avançada, Revigorada, Égide da Fonte)
    # NÃO entra no denominador de Crítico (casts_total), enquanto cura/armadura direta continua contando
    fs_cc = wdm.FightState()
    fs_cc.process_line("INFO - CREATION DU COMBAT", suppress_callbacks=True)
    fs_cc.process_line("INFO [_FL_] fightId=558 HupperEdge breed : 19 [401] isControlledByAI=false", suppress_callbacks=True)
    fs_cc.process_line("INFO [_FL_] fightId=558 BossCC breed : 999 [903] isControlledByAI=true", suppress_callbacks=True)
    fs_cc.process_line("[Registro de Lutas] HupperEdge lança Flecha de Luz. (Crítico)", suppress_callbacks=True)
    fs_cc.process_line("[Registro de Lutas] BossCC: -10.000 PV (Luz)", suppress_callbacks=True)
    fs_cc.process_line("[Registro de Lutas] HupperEdge lança Lâmina Solar. (Crítico)", suppress_callbacks=True)
    fs_cc.process_line("[Registro de Lutas] BossCC: -12.000 PV (Fogo)", suppress_callbacks=True)
    fs_cc.process_line("[Registro de Lutas] HupperEdge lança Escavadura.", suppress_callbacks=True)
    fs_cc.process_line("[Registro de Lutas] HupperEdge: +703 PV (Neutro) (Geologia Avançada)", suppress_callbacks=True)
    fs_cc.process_line("[Registro de Lutas] HupperEdge lança Coração de Fogo.", suppress_callbacks=True)
    fs_cc.process_line("[Registro de Lutas] HupperEdge: +500 PV (Luz) (Revigorada)", suppress_callbacks=True)
    fs_cc.process_line("[Registro de Lutas] HupperEdge lança Quadramento.", suppress_callbacks=True)
    fs_cc.process_line("[Registro de Lutas] HupperEdge: 409 Armadura (Égide da Fonte)", suppress_callbacks=True)
    s_cc = fs_cc.snapshot()
    assert s_cc["casts_crit"]["HupperEdge"] == 2 and s_cc["casts_total"]["HupperEdge"] == 2, (
        f"BUG-012: passivas inflaram casts_total: {s_cc['casts_crit']} / {s_cc['casts_total']}"
    )
    fs_cc.process_line("[Registro de Lutas] HupperEdge lança Pulgarzinho.", suppress_callbacks=True)
    fs_cc.process_line("[Registro de Lutas] HupperEdge: +1.200 PV (Água) (Primeiro Ricochete)", suppress_callbacks=True)
    fs_cc.process_line("[Registro de Lutas] HupperEdge lança Escudo Direto.", suppress_callbacks=True)
    fs_cc.process_line("[Registro de Lutas] HupperEdge: 900 Armadura", suppress_callbacks=True)
    s_cc2 = fs_cc.snapshot()
    assert s_cc2["casts_total"]["HupperEdge"] == 4, (
        f"BUG-012: cura/armadura direta deixou de contar: {s_cc2['casts_total']}"
    )

    # Regressão BUG-017: feitiço em área de outro aliado (ex.: Laguna da Beléfone) que aplica estado
    # em Bomba do Ladino / Dublê do Sram / Duplo do Zobal NÃO pode roubar current_caster nem o dano
    fs_lag = wdm.FightState()
    fs_lag.process_line("INFO - CREATION DU COMBAT", suppress_callbacks=True)
    fs_lag.process_line("INFO [_FL_] fightId=559 HeroBel breed : 20 [410] isControlledByAI=false", suppress_callbacks=True)
    fs_lag.process_line("INFO [_FL_] fightId=559 HeroRoub breed : 13 [411] isControlledByAI=false", suppress_callbacks=True)
    fs_lag.process_line("INFO [_FL_] fightId=559 HeroSram breed : 4 [412] isControlledByAI=false", suppress_callbacks=True)
    fs_lag.process_line("INFO [_FL_] fightId=559 BossLag breed : 999 [904] isControlledByAI=true", suppress_callbacks=True)
    fs_lag.process_line("[Registro de Lutas] HeroBel lança Laguna. (Crítico)", suppress_callbacks=True)
    fs_lag.process_line("[Registro de Lutas] HeroBel: +0 PV (Água)", suppress_callbacks=True)
    fs_lag.process_line("[Registro de Lutas] HeroBel: Laguna (Nív. 1)", suppress_callbacks=True)
    fs_lag.process_line("[Registro de Lutas] Bomba Ofuscante: +0 PV (Água)", suppress_callbacks=True)
    fs_lag.process_line("[Registro de Lutas] Bomba Ofuscante: Laguna (Nív. 1)", suppress_callbacks=True)
    fs_lag.process_line("[Registro de Lutas] Dublê: Laguna (Nív. 1)", suppress_callbacks=True)
    fs_lag.process_line("[Registro de Lutas] BossLag: -2.964 PV  (Água)", suppress_callbacks=True)
    s_lag = fs_lag.snapshot()
    assert sum(s_lag["damage"].get("HeroBel", {}).values()) == 2964, (
        f"BUG-017: dano de Laguna deveria ir para Beléfone: {s_lag['damage']}"
    )
    assert sum(s_lag["damage"].get("HeroRoub", {}).values()) == 0, (
        f"BUG-017: Ladino não deve receber dano de Laguna: {s_lag['damage']}"
    )
    assert sum(s_lag["damage"].get("HeroSram", {}).values()) == 0, (
        f"BUG-017: Sram não deve receber dano de Laguna: {s_lag['damage']}"
    )
    assert s_lag["origin_damage"]["HeroBel"]["direto"] == 2964 and s_lag["origin_damage"]["HeroBel"]["invocacoes"] == 0, (
        f"BUG-017: origem de Laguna deve ser direto da Beléfone: {s_lag['origin_damage']}"
    )
    assert s_lag["summon_owner"].get("Bomba Ofuscante") == "HeroRoub", (
        f"BUG-017: Bomba Ofuscante deve continuar vinculada ao Ladino: {s_lag['summon_owner']}"
    )

    print("[PASS] 4. Motor FightState + regressões BUG-001..004, BUG-012 e BUG-017 OK")


def test_modo_foco(wdm):
    import tkinter as tk
    import modo_monoconta as mm

    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError as exc:
        print(f"[SKIP] 5. Ambiente sem display gráfico para Tkinter ({exc})")
        return

    try:
        overlay = mm.MonoAccountOverlay(
            root=root,
            base_dir=REPO_DIR,
            initial_records={"HeroA": 10000, "HeroB": 5000},
            initial_auto_switch=False,
            initial_hero_chars=set()
        )

        fs = wdm.FightState()
        fs.process_line("INFO - CREATION DU COMBAT", suppress_callbacks=True)
        fs.process_line("INFO [_FL_] fightId=202 HeroA breed : 4 [1234] isControlledByAI=false", suppress_callbacks=True)
        fs.process_line("INFO [_FL_] fightId=202 HeroB breed : 1 [1235] isControlledByAI=false", suppress_callbacks=True)
        fs.process_line("INFO [_FL_] fightId=202 HeroC breed : 9 [1236] isControlledByAI=false", suppress_callbacks=True)
        fs.process_line("INFO [_FL_] fightId=202 Aleatorio breed : 8 [1237] isControlledByAI=false", suppress_callbacks=True)
        fs.process_line("INFO [_FL_] fightId=202 Boss breed : 999 [2002] isControlledByAI=true", suppress_callbacks=True)

        # Manual estrito nunca troca sozinho
        overlay.set_target_char("HeroB")
        fs.process_line("[Registro de Lutas] HeroA lança Golpe Enérgico.", suppress_callbacks=True)
        fs.process_line("[Registro de Lutas] Boss: -12.000 PV (Ar)", suppress_callbacks=True)
        fs.process_line("[Registro de Lutas] 5 segundos adiados para o turno seguinte.", suppress_callbacks=True)
        overlay.update_from_snapshot(fs.snapshot())
        assert overlay.active_char == "HeroB"

        # Modo AUTO com lista vazia acompanha automaticamente o aliado ativo (sem puxar inimigos IA)
        overlay.set_auto_switch(True)
        overlay.set_hero_chars(set())
        overlay.update_from_snapshot(fs.snapshot())
        assert overlay.active_char == "HeroA"
        assert overlay._fight_baseline_record == 10000
        assert overlay.records_by_char.get("HeroA") == 12000

        # Inimigo IA não sequestra o painel mesmo no modo AUTO sem filtro
        fs.process_line("[Registro de Lutas] Boss lança Pancada.", suppress_callbacks=True)
        fs.process_line("[Registro de Lutas] HeroA: -500 PV (Terra)", suppress_callbacks=True)
        overlay.update_from_snapshot(fs.snapshot())
        assert overlay.active_char == "HeroA"

        # Modo Heróis com filtro ativo (3 personagens marcados)
        overlay.set_hero_chars({"HeroA", "HeroB", "HeroC"})
        overlay._last_seen_turn_actor_seq = 0
        overlay.on_new_fight_start()
        overlay.update_from_snapshot(fs.snapshot())
        assert overlay.active_char == "HeroA"
        assert overlay._fight_baseline_record == 12000

        # Aleatório não sequestra o painel
        fs.process_line("[Registro de Lutas] Aleatorio lança Flecha Flamejante.", suppress_callbacks=True)
        fs.process_line("[Registro de Lutas] Boss: -25.000 PV (Fogo)", suppress_callbacks=True)
        overlay.update_from_snapshot(fs.snapshot())
        assert overlay.active_char == "HeroA"

        # HeroB age -> troca para HeroB
        fs.process_line("[Registro de Lutas] HeroB lança Espada Celeste.", suppress_callbacks=True)
        fs.process_line("[Registro de Lutas] Boss: -3.000 PV (Ar)", suppress_callbacks=True)
        fs.process_line("[Registro de Lutas] 5 segundos adiados para o turno seguinte.", suppress_callbacks=True)
        overlay.update_from_snapshot(fs.snapshot())
        assert overlay.active_char == "HeroB"
        assert overlay._fight_baseline_record == 5000

        # HeroC age (1ª luta, baseline 0) -> troca para HeroC
        fs.process_line("[Registro de Lutas] HeroC lança Martelo.", suppress_callbacks=True)
        fs.process_line("[Registro de Lutas] Boss: -2.500 PV (Água)", suppress_callbacks=True)
        fs.process_line("[Registro de Lutas] 5 segundos adiados para o turno seguinte.", suppress_callbacks=True)
        overlay.update_from_snapshot(fs.snapshot())
        assert overlay.active_char == "HeroC"

        # Inspeção manual temporária não desliga AUTO
        overlay.set_target_char("HeroB")
        overlay.update_from_snapshot(fs.snapshot())
        assert overlay.active_char == "HeroB"
        assert overlay.auto_switch_enabled is True

        # HeroA T2 -> volta para HeroA preservando T1 e baseline 12000
        fs.process_line("[Registro de Lutas] HeroA lança Sangria Mortal.", suppress_callbacks=True)
        fs.process_line("[Registro de Lutas] Boss: -4.000 PV (Água)", suppress_callbacks=True)
        overlay.update_from_snapshot(fs.snapshot())
        assert overlay.active_char == "HeroA"
        assert overlay._turn_order == [2, 1]
        assert overlay._fight_baseline_record == 12000

        # Fim de luta oculta cards, aplica fade 45% e salva recorde de HeroC
        fs.process_line("INFO [FIGHT] End fight 202", suppress_callbacks=True)
        overlay.update_from_snapshot(fs.snapshot())
        assert overlay._turn_order == []
        assert overlay._target_alpha == mm.MONO_IDLE_FADE_ALPHA
        assert overlay.records_by_char.get("HeroC") == 2500

        # Renderização RGBA sem erro em 720p, 1080p, 1440p e 4K
        for sw, sh in [(1280, 720), (1920, 1080), (2560, 1440), (3840, 2160)]:
            overlay._init_scaled_metrics(sw, sh)
            for ct in (False, True):
                overlay.clickthrough = ct
                img = overlay.compose_frame()
                assert img.mode == "RGBA" and img.size[0] == overlay.win_width

        # Validação da Barra Vertical Flutuante de Equipe (v1.7.3.0)
        rail = overlay.party_rail
        assert rail is not None
        # Acoplamento com Modo Automático + sobrescrita independente
        overlay.set_auto_switch(False)
        assert overlay.party_rail_enabled is False and rail.enabled is False
        overlay.set_auto_switch(True)
        assert overlay.party_rail_enabled is True and rail.enabled is True
        overlay.set_party_rail_enabled(False)
        assert overlay.auto_switch_enabled is True and rail.enabled is False
        overlay.set_party_rail_enabled(True)
        assert rail.enabled is True

        # Ranking decrescente + troca simultânea de posição quando HeroB ultrapassa HeroA
        rail.set_parent_visible(True)
        rail.update_party([("HeroA", 30000, "4"), ("HeroB", 18000, "18"), ("HeroC", 9000, "20")], is_combat=True, focused_char="HeroA")
        assert rail._reveal_target == 1.0
        assert rail._anim_after_id is not None, "Regressão BUG-RAIL-01: timer de animação da barra vertical não agendou!"
        y0 = rail._card_target_y["HeroA"]
        y1 = rail._card_target_y["HeroB"]
        assert y0 < y1
        rail._card_cur_y["HeroA"] = y0
        rail._card_cur_y["HeroB"] = y1
        rail._reveal_progress = 1.0

        # HeroB ultrapassa HeroA -> alvos invertem para troca simultânea deslizante
        rail.update_party([("HeroB", 42000, "18"), ("HeroA", 30000, "4"), ("HeroC", 9000, "20")], is_combat=True, focused_char="HeroB")
        assert rail._card_target_y["HeroB"] == y0
        assert rail._card_target_y["HeroA"] == y1
        assert rail._card_cur_y["HeroB"] > rail._card_target_y["HeroB"]  # subindo
        assert rail._card_cur_y["HeroA"] < rail._card_target_y["HeroA"]  # descendo

        # Render RGBA 32-bit com fundo 100% transparente (opacidade 0%) em 720p-4K
        for sw, sh in [(1280, 720), (1920, 1080), (2560, 1440), (3840, 2160)]:
            overlay._init_scaled_metrics(sw, sh)
            rf = rail.compose_frame()
            assert rf.mode == "RGBA" and rf.size == (rail.rail_w, rail.rail_h)
            assert rf.getpixel((0, 0))[3] == 0, "Fundo da barra vertical deve ter opacidade 0%"

        # Fim de combate dispara recolhimento suave (reveal_target -> 0.0) e nova luta limpa fantasmas
        rail.update_party([], is_combat=False, focused_char="HeroB")
        assert rail._reveal_target == 0.0
        rail.on_new_fight_start()
        assert rail._render_entries == [], "Regressão BUG-RAIL-02: on_new_fight_start deve limpar _render_entries!"

        # Escalas independentes (75%..150%, passo 5%) para Modo Foco (direita) e Barra Lateral (esquerda)
        assert mm.clamp_scale_percent(60) == 75
        assert mm.clamp_scale_percent(77) == 75
        assert mm.clamp_scale_percent(78) == 80
        assert mm.clamp_scale_percent(113) == 115
        assert mm.clamp_scale_percent(180) == 150
        overlay._init_scaled_metrics(1920, 1080)
        w_foco_100 = overlay.win_width
        w_rail_100 = rail.rail_w
        overlay.set_scale_percent(125)
        assert overlay.user_scale_percent == 125 and overlay.win_width > w_foco_100
        assert rail.rail_w == w_rail_100, "Escala do Modo Foco não deve alterar a Barra Lateral!"
        overlay.set_party_rail_scale_percent(80)
        assert overlay.party_rail_scale_percent == 80 and rail.rail_w < w_rail_100
        assert overlay.user_scale_percent == 125, "Escala da Barra Lateral não deve alterar o Modo Foco!"
        overlay.set_scale_percent(100)
        overlay.set_party_rail_scale_percent(100)

        overlay.cleanup()
        print("[PASS] 5. Modo Foco + Heróis + Barra Vertical de Equipe (720p-4K) OK")
    finally:
        root.destroy()


def test_janela_configuracoes():
    import threading
    import tkinter as tk
    from types import SimpleNamespace
    import janela_configuracoes as jc

    # Testa normalização de captura de atalhos (sem depender de display)
    assert jc._format_tk_key_event(SimpleNamespace(keysym="F12", state=0x0004)) == "ctrl+f12"
    assert jc._format_tk_key_event(SimpleNamespace(keysym="k", state=0x0004 | 0x0001)) == "ctrl+shift+k"
    assert jc._format_tk_key_event(SimpleNamespace(keysym="Control_L", state=0x0004)) is None
    assert jc._format_tk_key_event(SimpleNamespace(keysym="Escape", state=0)) is None

    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError as exc:
        print(f"[SKIP] 6. Ambiente sem display gráfico para janela_configuracoes ({exc})")
        return

    try:
        class _StubState:
            def snapshot(self):
                return {"summon_owner": {}, "is_ai_controlled": {}, "character_class": {}}

        class _StubApp:
            def __init__(self, r):
                self.root = r
                self.settings_window = None
                self._last_state_hash = None
                self._popup_menu_open = False
                self._settings_dropdown_win = None
                self._settings_sync_mode_fn = None
                self._settings_sync_mono_heroes_fn = None
                self._settings_mono_char_var = None
                self.level_dialog_window = None
                self.pending_fight_queue = []
                self._history_lock = threading.Lock()
                self.combat_history = {}
                self.state = _StubState()
                self.mono_overlay = object()
                self.display_mode = "classic"
                self.mono_target_char = "HeroA"
                self.mono_auto_switch = True
                self.mono_hero_chars = {"HeroA", "HeroB"}
                self.classic_opacity_percent = 70
                self.opacity_var = tk.IntVar(value=70)
                self.hotkey_var = tk.StringVar(value="ctrl+f12")
                self.log_path_var = tk.StringVar(value="C:\\Logs")
                self.roster = {"Sombra"}
                self.included_chars = {"Sombra"}

            def _get_mono_selectable_chars(self):
                return (["HeroA", "HeroB"], ["Sombra"])

            def _set_display_mode(self, m):
                self.display_mode = m

            def _on_mono_target_char_changed(self, n):
                self.mono_target_char = n

            def _on_mono_auto_switch_changed(self, e):
                self.mono_auto_switch = e

            def _on_mono_hero_chars_changed(self, s):
                self.mono_hero_chars = set(s)

            def _on_opacity_change(self, v):
                self.classic_opacity_percent = int(v)

            def _update_custom_hotkey(self):
                pass

            def _choose_path(self, _tw):
                pass

            def _save_config(self):
                pass

            def _open_dashboard(self):
                pass

            def _set_taskbar_visibility(self, _w, show=False):
                pass

        stub = _StubApp(root)
        jc.open_settings_window(stub, app_version="1.7.2.0", class_map={4: "Sram"}, special_summon_names=set())
        tw = stub.settings_window
        assert tw is not None and tw.winfo_exists()
        tw.update()
        assert callable(stub._settings_sync_mode_fn)
        assert callable(stub._settings_sync_mono_heroes_fn)
        stub._settings_sync_mode_fn("monoconta")
        tw.update()
        stub._settings_sync_mode_fn("classic")
        tw.update()
        stub._settings_sync_mono_heroes_fn()
        tw.update()
        tw.destroy()
        root.update()
        # Garante que traces de RoundedInput foram desconectados após fechar a janela
        stub.hotkey_var.set("alt+f10")
        stub.log_path_var.set("C:\\Outro")
        root.update()
        print("[PASS] 6. Janela de Configurações (v1.7.2.0) + hooks + captura de atalho OK")
    finally:
        root.destroy()


def test_historico_combates(wdm):
    import tempfile
    import historico_combates as hc

    fs = wdm.FightState()
    fs.process_line("INFO 14:00:00,000 - CREATION DU COMBAT", suppress_callbacks=True)
    fs.process_line("INFO 14:00:00,100 - [_FL_] fightId=7777 HeroSram breed : 4 [101] isControlledByAI=false", suppress_callbacks=True)
    fs.process_line("INFO 14:00:00,100 - [_FL_] fightId=7777 HeroRoub breed : 13 [102] isControlledByAI=false", suppress_callbacks=True)
    fs.process_line("INFO 14:00:00,100 - [_FL_] fightId=7777 HeroSteam breed : 16 [103] isControlledByAI=false", suppress_callbacks=True)
    fs.process_line("INFO 14:00:00,100 - [_FL_] fightId=7777 Tortumulto breed : 4500 [901] isControlledByAI=true", suppress_callbacks=True)

    # Direto (Crítico + split Armadura -> Max Hit combinado = 12.000)
    fs.process_line("INFO 14:00:05,000 - [Registro de Lutas] HeroSram lança Golpe Enérgico. (Crítico)", suppress_callbacks=True)
    fs.process_line("INFO 14:00:05,050 - [Registro de Lutas] Tortumulto: -8.000 PV (Ar)", suppress_callbacks=True)
    fs.process_line("INFO 14:00:05,060 - [Registro de Lutas] Tortumulto: -4.000 PV (Ar) (Armadura)", suppress_callbacks=True)
    # Indireto (DoT Hemorragia)
    fs.process_line("INFO 14:00:05,100 - [Registro de Lutas] Tortumulto: Hemorragia (Nv. 40)", suppress_callbacks=True)
    fs.process_line("INFO 14:00:10,000 - [Registro de Lutas] Tortumulto: -3.000 PV (Luz) (Fogo) (Hemorragia)", suppress_callbacks=True)
    # Invocação / Clone (Dublê do Sram)
    fs.process_line("INFO 14:00:12,000 - [Registro de Lutas] Dublê lança Golpe Enérgico.", suppress_callbacks=True)
    fs.process_line("INFO 14:00:12,050 - [Registro de Lutas] Tortumulto: -5.000 PV (Ar)", suppress_callbacks=True)
    # Bomba do Ladino -> dano INDIRETO; Torre do Steamer -> dano INDIRETO; chefe NÃO entra no ranking!
    fs.process_line("INFO 14:00:20,000 - [Registro de Lutas] HeroRoub lança Bomba Imolante.", suppress_callbacks=True)
    fs.process_line("INFO 14:00:21,000 - [Registro de Lutas] Tortumulto: -10.000 PV (Fogo) (Bomba Imolante)", suppress_callbacks=True)
    fs.process_line("INFO 14:00:22,000 - [Registro de Lutas] HeroSteam: Invoca uma Torre", suppress_callbacks=True)
    fs.process_line("INFO 14:00:22,100 - [Registro de Lutas] Torre lança Disparo de Stasis.", suppress_callbacks=True)
    fs.process_line("INFO 14:00:22,150 - [Registro de Lutas] Tortumulto: -6.000 PV (Stasis)", suppress_callbacks=True)
    fs.process_line("INFO 14:00:25,000 - [Registro de Lutas] Tortumulto lança Esmagar.", suppress_callbacks=True)
    fs.process_line("INFO 14:00:25,050 - [Registro de Lutas] HeroSram: -2.000 PV (Terra)", suppress_callbacks=True)
    fs.process_line("INFO 14:01:30,000 - [FIGHT] End fight with id 7777", suppress_callbacks=True)

    snap = fs.snapshot()
    # Valida invariantes no FightState (Hemorragia com (Luz) (Fogo) contabiliza em Luz)
    assert snap["element_damage"]["HeroSram"] == {"Ar": 17000, "Luz": 3000}, f"Elementos incorretos: {snap['element_damage']}"
    assert snap["origin_damage"]["HeroSram"] == {"direto": 12000, "invocacoes": 5000, "indireto": 3000}, f"Origens incorretas: {snap['origin_damage']}"
    assert snap["origin_damage"]["HeroRoub"]["indireto"] == 10000 and snap["origin_damage"]["HeroRoub"]["invocacoes"] == 0
    assert snap["origin_damage"]["HeroSteam"]["indireto"] == 6000 and snap["origin_damage"]["HeroSteam"]["invocacoes"] == 0
    assert snap["casts_total"]["HeroSram"] == 2 and snap["casts_crit"]["HeroSram"] == 1
    assert snap["max_hit_by_char"]["HeroSram"]["amount"] == 12000
    assert snap["max_hit_by_char"]["HeroSram"]["crit"] is True
    assert snap["fight_meta"]["duration_sec"] == 90.0
    assert snap["fight_meta"]["fight_type"] == "PvM"
    assert snap["fight_meta"]["main_enemy"] == "Tortumulto"

    # Valida limite padrão de retenção (100 lutas não fixadas) e porcentagens por elemento somando 100%
    assert hc.MAX_UNPINNED_FIGHTS == 100, f"Limite padrão esperado 100, encontrado {hc.MAX_UNPINNED_FIGHTS}"
    pct_check, badges_check = hc.compute_element_percentages({"Fogo": 631, "Terra": 288, "Ar": 81})
    assert sum(pct_check.values()) == 100 and pct_check == {"Fogo": 63, "Terra": 29, "Ar": 8}
    assert [b["element"] for b in badges_check] == ["Fogo", "Terra", "Ar"]

    # Valida SQLite CRUD, retenção de 100 lutas não fixadas + preservação de fixadas e Export/Import JSON
    with tempfile.TemporaryDirectory() as tmpd:
        db_path = os.path.join(tmpd, "test_combates.db")
        store = hc.CombatHistoryStore(db_path)
        cid = store.save_fight_from_snapshot(snap, class_map=wdm.CLASS_MAP, special_summon_names=wdm.SPECIAL_SUMMON_NAMES)
        assert cid is not None and cid >= 1

        # Duplicata do mesmo fight_id não insere 2x
        cid_dup = store.save_fight_from_snapshot(snap, class_map=wdm.CLASS_MAP, special_summon_names=wdm.SPECIAL_SUMMON_NAMES)
        assert cid_dup == cid and store.count_fights() == 1

        full = store.get_fight(cid)
        assert full["display_title"] == "Tortumulto"
        assert full["meta"]["total_damage"] == 36000
        names_db = [c["name"] for c in full["combatants"]]
        assert names_db == ["HeroSram", "HeroRoub", "HeroSteam"], f"Monstro inimigo vazou ou ordem errada: {names_db}"
        assert "Tortumulto" not in names_db and "Torre" not in names_db
        sram_db = full["combatants"][0]
        assert sram_db["element_pcts"] == {"Ar": 85, "Luz": 15}
        assert sum(sram_db["element_pcts"].values()) == 100
        assert [b["pct"] for b in sram_db["element_badges"]] == [85, 15]

        # Fixar, renomear e buscar
        assert store.set_pinned(cid, True) is True
        assert store.rename_fight(cid, "Calabouço Tortumulto S21") is True
        listed = store.list_fights(search="S21", pinned_only=True)
        assert len(listed) == 1 and listed[0]["display_title"] == "Calabouço Tortumulto S21"

        # Testa limite automático de 100 lutas não fixadas preservando a luta fixada + poda em set_pinned(False) (BUG-008)
        base_rec = hc.build_combat_record_from_snapshot(snap, class_map=wdm.CLASS_MAP, special_summon_names=wdm.SPECIAL_SUMMON_NAMES)
        for i in range(1, 106):
            rec_i = json.loads(json.dumps(base_rec))
            rec_i["meta"]["fight_id"] = f"ret_{i}"
            store.save_record(rec_i, pinned=False)
        assert store.count_fights() == 101, f"Esperado 100 não fixadas + 1 fixada = 101, encontrado {store.count_fights()}"
        assert len(store.list_fights(pinned_only=True)) == 1
        # BUG-008: desafixar uma luta quando já existem 100 não fixadas deve podar imediatamente para 100
        assert store.set_pinned(cid, False) is True
        assert store.count_fights() == 100, f"BUG-008: set_pinned(False) deixou {store.count_fights()} lutas (>100)!"
        # Re-fixa a luta mais recente para validar export/import com fixadas
        latest_id = store.list_fights(limit=1)[0]["id"]
        assert store.set_pinned(latest_id, True) is True
        assert store.rename_fight(latest_id, "Calabouço Tortumulto S21") is True

        # Exportar e reimportar em banco limpo (mesma contagem exata)
        exp_path = os.path.join(tmpd, "backup.json")
        assert store.export_json(exp_path) == 100
        store2 = hc.CombatHistoryStore(os.path.join(tmpd, "reimport.db"))
        assert store2.import_json(exp_path) == 100
        assert store2.count_fights() == 100
        r2 = store2.list_fights(pinned_only=True)
        assert len(r2) == 1 and r2[0]["display_title"] == "Calabouço Tortumulto S21"

    # Valida regras empíricas do Guia de Danos Indiretos 1.93 (exceções diretas vs mecanismos/efeitos indiretos)
    fs_g = wdm.FightState()
    fs_g.process_line("INFO 14:10:00,000 - CREATION DU COMBAT", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:00,100 - [_FL_] fightId=8888 HeroCra breed : 9 [201] isControlledByAI=false", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:00,100 - [_FL_] fightId=8888 HeroXel breed : 5 [202] isControlledByAI=false", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:00,100 - [_FL_] fightId=8888 HeroSteam2 breed : 16 [203] isControlledByAI=false", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:00,100 - [_FL_] fightId=8888 HeroRoub2 breed : 13 [204] isControlledByAI=false", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:00,100 - [_FL_] fightId=8888 MobG breed : 4500 [999] isControlledByAI=true", suppress_callbacks=True)
    # Cra: Baliza de Destruição (p. 66) -> DIRETO
    fs_g.process_line("INFO 14:10:01,000 - [Registro de Lutas] HeroCra lança Flecha Ardente.", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:01,050 - [Registro de Lutas] MobG: -2.000 PV (Fogo) (Baliza de Destruição)", suppress_callbacks=True)
    # Xelor: Distorção (p. 6) -> DIRETO; Engrenagem (p. 59) -> INDIRETO
    fs_g.process_line("INFO 14:10:02,000 - [Registro de Lutas] HeroXel lança Desincronização.", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:02,050 - [Registro de Lutas] MobG: -1.500 PV (Luz) (Fogo) (Distorção)", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:02,100 - [Registro de Lutas] MobG: -3.500 PV (Luz) (Fogo) (Engrenagem)", suppress_callbacks=True)
    # Steamer: Passiva Ativação lançando Torre direto (p. 67) -> DIRETO; Torre disparando Tiro de Alinhamento (p. 54) -> INDIRETO
    fs_g.process_line("INFO 14:10:03,000 - [Registro de Lutas] HeroSteam2 lança Torre.", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:03,050 - [Registro de Lutas] MobG: -1.000 PV (Fogo)", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:03,100 - [Registro de Lutas] HeroSteam2: Invoca uma Torre", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:03,200 - [Registro de Lutas] Torre lança Tiro de Alinhamento.", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:03,250 - [Registro de Lutas] MobG: -4.000 PV (Stasis)", suppress_callbacks=True)
    # Ladino: Adaga Bumerangue (direto) + Retorno da Adaga (p. 43 -> INDIRETO)
    fs_g.process_line("INFO 14:10:04,000 - [Registro de Lutas] HeroRoub2 lança Adaga Bumerangue.", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:04,050 - [Registro de Lutas] MobG: -3.000 PV (Terra)", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:04,060 - [Registro de Lutas] MobG: -800 PV (Terra) (Retorno da Adaga)", suppress_callbacks=True)
    # Beléfone (Guia 1.94/1.94.1): Hidrólise (direto) + Drosera (direto) + Chuvarada (direto + colisão indireto)
    # + Gãodra (INDIRETO) + Lúmen (INDIRETO Luz) + Glifo Hidrólise pós-turno (INDIRETO)
    fs_g.process_line("INFO 14:10:04,500 - [_FL_] fightId=8888 HeroBel breed : 20 [205] isControlledByAI=false", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:05,000 - [Registro de Lutas] HeroBel lança Gãodra.", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:05,100 - [Registro de Lutas] HeroBel: Gãodra (Nív. 200)", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:05,150 - [Registro de Lutas] HeroBel lança Lúmen.", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:05,160 - [Registro de Lutas] MobG: Lúmen (Nív. 200)", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:05,180 - [Registro de Lutas] HeroBel lança Drosera.", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:05,185 - [Registro de Lutas] MobG: -5.000 PV (Água)", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:05,190 - [Registro de Lutas] HeroBel lança Chuvarada.", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:05,192 - [Registro de Lutas] MobG: -3.000 PV (Água)", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:05,195 - [Registro de Lutas] MobG: -1.500 PV (Neutro) (Danos de colisão)", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:05,200 - [Registro de Lutas] HeroBel lança Hidrólise.", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:05,210 - [Registro de Lutas] HeroBel: Coloca o Glifo Hidrólise", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:05,220 - [Registro de Lutas] MobG: -17.000 PV (Água)", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:05,230 - [Registro de Lutas] MobG: -7.000 PV (Água) (Gãodra)", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:05,900 - [Registro de Lutas] 60 segundos adiados para o turno seguinte.", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:06,000 - [Registro de Lutas] MobG: -12.000 PV (Água)", suppress_callbacks=True)
    fs_g.process_line("INFO 14:10:06,050 - [Registro de Lutas] MobG: -4.500 PV (Luz) (Água) (Lúmen)", suppress_callbacks=True)
    sg = fs_g.snapshot()
    assert sg["origin_damage"]["HeroCra"] == {"direto": 2000, "invocacoes": 0, "indireto": 0}, f"Cra Baliza deve ser direto: {sg['origin_damage']['HeroCra']}"
    assert sg["origin_damage"]["HeroXel"] == {"direto": 1500, "invocacoes": 0, "indireto": 3500}, f"Xelor Distorção/Engrenagem incorreto: {sg['origin_damage']['HeroXel']}"
    assert sg["origin_damage"]["HeroSteam2"] == {"direto": 1000, "invocacoes": 0, "indireto": 4000}, f"Steamer Ativação/Torre incorreto: {sg['origin_damage']['HeroSteam2']}"
    assert sg["origin_damage"]["HeroRoub2"] == {"direto": 3000, "invocacoes": 0, "indireto": 800}, f"Ladino Retorno da Adaga incorreto: {sg['origin_damage']['HeroRoub2']}"
    assert sg["origin_damage"]["HeroBel"] == {"direto": 25000, "invocacoes": 0, "indireto": 25000}, f"Beléfone 1.94 incorreto: {sg['origin_damage']['HeroBel']}"
    assert sg["skill_damage"]["HeroBel"][1].get("Lúmen") == 4500, f"Lúmen não atribuído ao Beléfone: {sg['skill_damage']['HeroBel']}"
    # Regressão BUG-009 / Luz cromática: qualquer golpe logado com (Luz) (<elem base>) contabiliza em Luz
    assert sg["element_damage"]["HeroBel"].get("Luz") == 4500, f"BUG-009: Lúmen deve contar em Luz: {sg['element_damage']['HeroBel']}"
    assert sg["element_damage"]["HeroXel"].get("Luz") == 5000, f"Xelor (Luz) (Fogo) deve contar em Luz: {sg['element_damage']['HeroXel']}"
    assert sg["element_damage"]["HeroXel"].get("Fogo", 0) == 0, f"Xelor não deve inventar dano de Fogo em golpes (Luz) (Fogo): {sg['element_damage']['HeroXel']}"

    # Regressão Kilorf + Eniripsa:
    # (1) Força Sábia disparada no início do turno do inimigo logo após TURN_END_RE do Eniripsa
    #     NUNCA deve ser roubada pelo Eniripsa (nem na 1ª ocorrência, nem em reaplicações).
    # (2) Dano cromático (Luz) (Terra) de Canino/Força Sábia/Contra-Ataque contabiliza em Luz (Terra == 0).
    # (3) Ícone de Fratura usa override por classe: Kilorf (15) -> sp_6269.png, Zobal (14) -> sp_3303.png.
    fs_ki = wdm.FightState()
    fs_ki.process_line("INFO 15:20:00,000 - CREATION DU COMBAT", suppress_callbacks=True)
    fs_ki.process_line("INFO 15:20:00,100 - [_FL_] fightId=9996 HeroEni breed : 7 [401] isControlledByAI=false", suppress_callbacks=True)
    fs_ki.process_line("INFO 15:20:00,100 - [_FL_] fightId=9996 HeroKilorf breed : 15 [402] isControlledByAI=false", suppress_callbacks=True)
    fs_ki.process_line("INFO 15:20:00,100 - [_FL_] fightId=9996 MobBlop breed : 4778 [950] isControlledByAI=true", suppress_callbacks=True)
    # Turno 1 Eniripsa termina sem dar dano; imediatamente no início do turno do inimigo dispara Força Sábia (1ª vez)
    fs_ki.process_line("INFO 15:20:01,000 - [Registro de Lutas] HeroEni lança Revitalização.", suppress_callbacks=True)
    fs_ki.process_line("INFO 15:20:01,500 - [Registro de Lutas] 60 segundos adiados para o turno seguinte.", suppress_callbacks=True)
    fs_ki.process_line("INFO 15:20:02,000 - [Registro de Lutas] MobBlop: Força Sábia (+31 Nv.)", suppress_callbacks=True)
    fs_ki.process_line("INFO 15:20:02,010 - [Registro de Lutas] MobBlop: -1.058 PV (Luz) (Terra) (Canino)", suppress_callbacks=True)
    fs_ki.process_line("INFO 15:20:02,020 - [Registro de Lutas] MobBlop: -669 PV (Luz) (Terra) (Força Sábia)", suppress_callbacks=True)
    # Kilorf usa Quebra-Osso (Ar -> aplica Fratura) e Cutilada (Água)
    fs_ki.process_line("INFO 15:20:05,000 - [Registro de Lutas] HeroKilorf lança Quebra-Osso.", suppress_callbacks=True)
    fs_ki.process_line("INFO 15:20:05,010 - [Registro de Lutas] MobBlop: Fratura (Nív. 45)", suppress_callbacks=True)
    fs_ki.process_line("INFO 15:20:05,500 - [Registro de Lutas] HeroKilorf lança Cutilada.", suppress_callbacks=True)
    fs_ki.process_line("INFO 15:20:05,510 - [Registro de Lutas] MobBlop: -700 PV (Água)", suppress_callbacks=True)
    fs_ki.process_line("INFO 15:20:06,000 - [Registro de Lutas] 50 segundos adiados para o turno seguinte.", suppress_callbacks=True)
    # Eniripsa joga de novo e encerra turno -> reaplicação de Força Sábia + Fratura no turno do inimigo
    fs_ki.process_line("INFO 15:20:07,000 - [Registro de Lutas] HeroEni lança Repulsão.", suppress_callbacks=True)
    fs_ki.process_line("INFO 15:20:07,500 - [Registro de Lutas] 70 segundos adiados para o turno seguinte.", suppress_callbacks=True)
    fs_ki.process_line("INFO 15:20:08,000 - [Registro de Lutas] MobBlop: Força Sábia (+31 Nv.)", suppress_callbacks=True)
    fs_ki.process_line("INFO 15:20:08,010 - [Registro de Lutas] MobBlop: -1.358 PV (Luz) (Terra) (Força Sábia)", suppress_callbacks=True)
    fs_ki.process_line("INFO 15:20:08,020 - [Registro de Lutas] MobBlop: -600 PV (Ar) (Fratura)", suppress_callbacks=True)
    # Bônus de turno Braseiro -> Conflagração (não pertence à build do personagem e DEVE ser descartado
    # mesmo após TURN_END_RE, sem virar skill nem contaminar dano/casts/elementos)
    fs_ki.process_line("INFO 15:20:09,000 - [Registro de Lutas] HeroKilorf lança Braseiro.", suppress_callbacks=True)
    fs_ki.process_line("INFO 15:20:09,010 - [Registro de Lutas] MobBlop: Conflagração (Nív. 155)", suppress_callbacks=True)
    fs_ki.process_line("INFO 15:20:09,500 - [Registro de Lutas] 55 segundos adiados para o turno seguinte.", suppress_callbacks=True)
    fs_ki.process_line("INFO 15:20:10,000 - [Registro de Lutas] MobBlop: -1.095 PV (Luz) (Terra)", suppress_callbacks=True)
    ski = fs_ki.snapshot()
    assert sum((ski["damage"].get("HeroEni") or {}).values()) == 0, f"Eniripsa roubou Força Sábia do Kilorf: {ski['damage']}"
    assert sum((ski["damage"].get("HeroKilorf") or {}).values()) == 4385, f"Dano do Kilorf incorreto (Conflagração vazou?): {ski['damage']}"
    assert ski["element_damage"]["HeroKilorf"] == {"Luz": 3085, "Água": 700, "Ar": 600}, f"Elementos do Kilorf incorretos: {ski['element_damage']}"
    assert ski["element_damage"]["HeroKilorf"].get("Terra", 0) == 0, "Dano (Luz) (Terra) não deve contar como Terra!"
    all_ki_skills = {sk for t in ski["skill_damage"].get("HeroKilorf", {}).values() for sk in t}
    assert "Conflagração" not in all_ki_skills and "Braseiro" not in all_ki_skills and "Efeito Indireto" not in all_ki_skills, f"Bônus de turno vazou para skills: {all_ki_skills}"
    assert ski["casts_total"].get("HeroKilorf") == 1, f"Apenas Cutilada (com dano direto) deve contar em casts_total: {ski['casts_total']}"

    # Regressão: Skills ativas/utilitárias que não causam crítico (ex: Huppermago com 100% CC)
    # não devem entrar no denominador de casts_total e derrubar a taxa de crítico.
    fs_hup = wdm.FightState()
    fs_hup.process_line("INFO 16:00:00,000 - CREATION DU COMBAT", suppress_callbacks=True)
    fs_hup.process_line("INFO 16:00:00,010 - [_FL_] fightId=55555 HeroHupper breed : 16 [90001] isControlledByAI=false", suppress_callbacks=True)
    fs_hup.process_line("INFO 16:00:00,020 - [_FL_] fightId=55555 MobAlvo breed : 999 [90002] isControlledByAI=true", suppress_callbacks=True)
    # Skills ativas sem crítico (não causam dano/cura/armadura)
    fs_hup.process_line("INFO 16:00:01,000 - [Registro de Lutas] HeroHupper lança Coração de Fogo.", suppress_callbacks=True)
    fs_hup.process_line("INFO 16:00:01,010 - [Registro de Lutas] HeroHupper: Coração de Fogo (Nív. 1)", suppress_callbacks=True)
    fs_hup.process_line("INFO 16:00:01,100 - [Registro de Lutas] HeroHupper lança Quadramento.", suppress_callbacks=True)
    fs_hup.process_line("INFO 16:00:01,200 - [Registro de Lutas] HeroHupper lança Princípio Valere.", suppress_callbacks=True)
    # Skills de dano com 100% CC
    fs_hup.process_line("INFO 16:00:02,000 - [Registro de Lutas] HeroHupper lança Flecha de Luz. (Crítico)", suppress_callbacks=True)
    fs_hup.process_line("INFO 16:00:02,010 - [Registro de Lutas] MobAlvo: -2.500 PV (Luz) (Fogo)", suppress_callbacks=True)
    fs_hup.process_line("INFO 16:00:02,500 - [Registro de Lutas] HeroHupper lança Raio Crepuscular. (Crítico)", suppress_callbacks=True)
    fs_hup.process_line("INFO 16:00:02,510 - [Registro de Lutas] MobAlvo: -3.200 PV (Luz) (Fogo)", suppress_callbacks=True)
    shup = fs_hup.snapshot()
    assert shup["casts_total"].get("HeroHupper") == 2, f"Skills ativas do Huppermago não devem contar em casts_total: {shup['casts_total']}"
    assert shup["casts_crit"].get("HeroHupper") == 2, f"Críticos do Huppermago incorretos: {shup['casts_crit']}"
    # Se lançar uma skill de dano sem crítico, ela DEVE contar no denominador (2/3 = 66.7%)
    fs_hup.process_line("INFO 16:00:03,000 - [Registro de Lutas] HeroHupper lança Flecha de Luz.", suppress_callbacks=True)
    fs_hup.process_line("INFO 16:00:03,010 - [Registro de Lutas] MobAlvo: -1.800 PV (Luz) (Fogo)", suppress_callbacks=True)
    shup2 = fs_hup.snapshot()
    assert shup2["casts_total"].get("HeroHupper") == 3, f"Skill de dano sem crítico deve contar em casts_total: {shup2['casts_total']}"
    assert shup2["casts_crit"].get("HeroHupper") == 2, f"Críticos não devem mudar em hit normal: {shup2['casts_crit']}"

    import modo_monoconta as _mm_ic
    _ic_mgr = _mm_ic.SkillIconManager(REPO_DIR)
    assert os.path.basename(_ic_mgr.find_icon_path("Fratura", breed_id="15") or "") == "sp_6269.png", "Fratura (Kilorf) deve usar sp_6269.png"
    assert os.path.basename(_ic_mgr.find_icon_path("Fratura", breed_id="14") or "") == "sp_3303.png", "Fratura (Zobal) deve usar sp_3303.png"

    # Regressão BUG-005 (Glifo Hidrólise não roubado por outro aliado) + BUG-006 (ícone Intoxicado) + BUG-007 (main_enemy prioriza chefe inicial sobre Rocha) + BUG-011 (Glifo Nogdra)
    with open(os.path.join(REPO_DIR, "skill_icons.json"), "r", encoding="utf-8") as f:
        sicons = json.load(f)
    assert sicons.get("Intoxicado") == "st_poison_air.png", "BUG-006: ícone de Intoxicado ausente!"
    assert sicons.get("Glifo Hidrólise") == "sp_8649.png", "Ícone de Glifo Hidrólise ausente!"
    assert sicons.get("Glifo Nogdra") == "sp_8649.png", "BUG-011: ícone de Glifo Nogdra ausente!"

    fs_reg = wdm.FightState()
    fs_reg.process_line("INFO 15:00:00,000 - CREATION DU COMBAT", suppress_callbacks=True)
    fs_reg.process_line("INFO 15:00:00,100 - [_FL_] fightId=9999 ChefeBoss breed : 4324 [901] isControlledByAI=true", suppress_callbacks=True)
    fs_reg.process_line("INFO 15:00:00,100 - [_FL_] fightId=9999 BelDono breed : 20 [301] isControlledByAI=false", suppress_callbacks=True)
    fs_reg.process_line("INFO 15:00:00,100 - [_FL_] fightId=9999 BelOutro breed : 20 [302] isControlledByAI=false", suppress_callbacks=True)
    # Chefe age e spawna mecânica Rocha durante o combate (depois de combat_phase_started)
    fs_reg.process_line("INFO 15:00:01,000 - [Registro de Lutas] ChefeBoss lança Colapso.", suppress_callbacks=True)
    fs_reg.process_line("INFO 15:00:01,050 - [_FL_] fightId=9999 Rocha breed : 5875 [902] isControlledByAI=true", suppress_callbacks=True)
    # BelDono bate mais na Rocha (mecânica) e menos no ChefeBoss, e coloca Glifo Hidrólise
    fs_reg.process_line("INFO 15:00:02,000 - [Registro de Lutas] BelDono lança Hidrólise.", suppress_callbacks=True)
    fs_reg.process_line("INFO 15:00:02,010 - [Registro de Lutas] BelDono: Coloca o Glifo Hidrólise", suppress_callbacks=True)
    fs_reg.process_line("INFO 15:00:02,020 - [Registro de Lutas] Rocha: -50.000 PV (Água)", suppress_callbacks=True)
    fs_reg.process_line("INFO 15:00:02,030 - [Registro de Lutas] ChefeBoss: -15.000 PV (Água)", suppress_callbacks=True)
    fs_reg.process_line("INFO 15:00:02,500 - [Registro de Lutas] 50 segundos adiados para o turno seguinte.", suppress_callbacks=True)
    # BelOutro (SEM glifo) joga e encerra o turno -> Glifo Hidrólise do BelDono dispara sem tag
    fs_reg.process_line("INFO 15:00:03,000 - [Registro de Lutas] BelOutro lança Aurora.", suppress_callbacks=True)
    fs_reg.process_line("INFO 15:00:03,500 - [Registro de Lutas] 60 segundos adiados para o turno seguinte.", suppress_callbacks=True)
    fs_reg.process_line("INFO 15:00:03,600 - [Registro de Lutas] ChefeBoss: -10.500 PV (Água)", suppress_callbacks=True)
    s_reg = fs_reg.snapshot()
    assert sum((s_reg["damage"].get("BelOutro") or {}).values()) == 0, f"BUG-005: BelOutro roubou glifo do BelDono: {s_reg['damage']}"
    assert sum((s_reg["damage"].get("BelDono") or {}).values()) == 75500, f"BUG-005: BelDono perdeu glifo: {s_reg['damage']}"
    assert "Efeito Indireto" not in (s_reg["skill_damage"].get("BelOutro", {}).get(1, {})), "BUG-005: skill fantasma Efeito Indireto gerada!"
    assert s_reg["fight_meta"]["main_enemy"] == "ChefeBoss", f"BUG-007: título incorreto '{s_reg['fight_meta']['main_enemy']}' em vez de 'ChefeBoss'"

    # Regressão título de Chefe: adds repetidos com mais dano somado NUNCA roubam o título do Chefe
    fs_boss = wdm.FightState()
    fs_boss.process_line("INFO 15:10:00,000 - CREATION DU COMBAT", suppress_callbacks=True)
    fs_boss.process_line("INFO 15:10:00,100 - [_FL_] fightId=9998 HeroT breed : 8 [310] isControlledByAI=false", suppress_callbacks=True)
    fs_boss.process_line("INFO 15:10:00,100 - [_FL_] fightId=9998 MobComum breed : 4221 [911] isControlledByAI=true", suppress_callbacks=True)
    fs_boss.process_line("INFO 15:10:00,100 - [_FL_] fightId=9998 MobComum breed : 4221 [912] isControlledByAI=true", suppress_callbacks=True)
    fs_boss.process_line("INFO 15:10:00,100 - [_FL_] fightId=9998 MobComum breed : 4221 [913] isControlledByAI=true", suppress_callbacks=True)
    fs_boss.process_line("INFO 15:10:00,100 - [_FL_] fightId=9998 Missiz Frizz breed : 4300 [914] isControlledByAI=true", suppress_callbacks=True)
    fs_boss.process_line("INFO 15:10:01,000 - [Registro de Lutas] HeroT lança Espada Celeste.", suppress_callbacks=True)
    fs_boss.process_line("INFO 15:10:01,010 - [Registro de Lutas] MobComum: -54.000 PV (Ar)", suppress_callbacks=True)
    fs_boss.process_line("INFO 15:10:01,020 - [Registro de Lutas] Missiz Frizz: -30.000 PV (Ar)", suppress_callbacks=True)
    sb = fs_boss.snapshot()
    assert sb["fight_meta"]["main_enemy"] == "Missiz Frizz", f"Adds roubaram título do Chefe: {sb['fight_meta']}"
    assert hc.classify_boss_kind(title=sb["fight_meta"]["main_enemy"]) == "dungeon"

    # Regressão dano por exemplar: 1 chefe novo fora do catálogo (35k/un) vence 3 mobs repetidos (45k / 3 = 15k/un)
    fs_u = wdm.FightState()
    fs_u.process_line("INFO 15:15:00,000 - CREATION DU COMBAT", suppress_callbacks=True)
    fs_u.process_line("INFO 15:15:00,100 - [_FL_] fightId=9997 HeroT breed : 8 [310] isControlledByAI=false", suppress_callbacks=True)
    fs_u.process_line("INFO 15:15:00,100 - [_FL_] fightId=9997 MobSala breed : 4221 [921] isControlledByAI=true", suppress_callbacks=True)
    fs_u.process_line("INFO 15:15:00,100 - [_FL_] fightId=9997 MobSala breed : 4221 [922] isControlledByAI=true", suppress_callbacks=True)
    fs_u.process_line("INFO 15:15:00,100 - [_FL_] fightId=9997 MobSala breed : 4221 [923] isControlledByAI=true", suppress_callbacks=True)
    fs_u.process_line("INFO 15:15:00,100 - [_FL_] fightId=9997 ChefeInedito breed : 9999 [924] isControlledByAI=true", suppress_callbacks=True)
    fs_u.process_line("INFO 15:15:01,000 - [Registro de Lutas] HeroT lança Espada Celeste.", suppress_callbacks=True)
    fs_u.process_line("INFO 15:15:01,010 - [Registro de Lutas] MobSala: -45.000 PV (Ar)", suppress_callbacks=True)
    fs_u.process_line("INFO 15:15:01,020 - [Registro de Lutas] ChefeInedito: -35.000 PV (Ar)", suppress_callbacks=True)
    su = fs_u.snapshot()
    assert su["fight_meta"]["main_enemy"] == "ChefeInedito", f"Mobs repetidos venceram chefe único: {su['fight_meta']}"

    print("[PASS] 7. Motor Etapa 1 (Elementos %/Origens Guia 1.93/BUG-005..008) + SQLite historico_combates (limite 100) OK")


def test_dashboard_combates(wdm):
    import tempfile
    import urllib.request
    import historico_combates as hc
    import dashboard_combates as dc

    # Valida filtro de Rolha de Poço e monstros ignorados
    rec_dummy = {"meta": {"title": "Rolha de Poço", "enemies": ["Rolha de Poço"]}}
    rec_boss = {"meta": {"title": "Sor'Hon, Senhor da Chama", "enemies": ["Sor'Hon, Senhor da Chama"]}}
    assert hc.should_ignore_record(rec_dummy, ignore_training_dummy=True) is True
    assert hc.should_ignore_record(rec_dummy, ignore_training_dummy=False) is False
    assert hc.should_ignore_record(rec_boss, ignore_training_dummy=True) is False
    assert hc.should_ignore_record(rec_boss, ignore_training_dummy=False, ignored_monsters=["sor'hon, senhor da chama"]) is True

    # Valida servidor HTTP loopback + endpoints completos do Dashboard v2.0
    fs = wdm.FightState()
    fs.process_line("INFO 16:00:00,000 - CREATION DU COMBAT", suppress_callbacks=True)
    fs.process_line("INFO 16:00:00,100 - [_FL_] fightId=9101 HeroL breed : 13 [101] isControlledByAI=false", suppress_callbacks=True)
    fs.process_line("INFO 16:00:00,100 - [_FL_] fightId=9101 BossZ breed : 4500 [901] isControlledByAI=true", suppress_callbacks=True)
    fs.process_line("INFO 16:00:02,000 - [Registro de Lutas] HeroL lança Bomba Imolante. (Crítico)", suppress_callbacks=True)
    fs.process_line("INFO 16:00:02,050 - [Registro de Lutas] BossZ: -15.000 PV (Fogo) (Bomba Imolante)", suppress_callbacks=True)
    fs.process_line("INFO 16:00:20,000 - [FIGHT] End fight with id 9101", suppress_callbacks=True)
    snap = fs.snapshot()

    with tempfile.TemporaryDirectory() as tmpd:
        db_path = os.path.join(tmpd, "dash.db")
        cfg_path = os.path.join(tmpd, "cfg.json")
        srv = dc.DashboardServer(base_dir=REPO_DIR, db_path=db_path, config_path=cfg_path)
        cid1 = srv.store.save_fight_from_snapshot(snap, class_map=wdm.CLASS_MAP, special_summon_names=wdm.SPECIAL_SUMMON_NAMES)
        rec2 = hc.build_combat_record_from_snapshot(snap, class_map=wdm.CLASS_MAP, special_summon_names=wdm.SPECIAL_SUMMON_NAMES)
        rec2["meta"]["fight_id"] = "9102"
        cid2 = srv.store.save_record(rec2)
        assert cid1 and cid2 and srv.store.count_fights() == 2

        port = srv.start()
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        try:
            base = f"http://127.0.0.1:{port}"
            html = opener.open(f"{base}/", timeout=5).read().decode("utf-8")
            assert "wdm-solid" in html and "Ignorar Rolha de Poço" in html and "swSelectMode" in html
            assert "Exportar JSON" not in html and "Importar JSON" not in html
            assert "btnBarOrigin" in html and "btnBarElements" in html and "smoothCurvePath" in html
            assert "btnCollab" in html and "twitch.tv/dasnevespt" in html and "youtube.com/@Raikyuwakfu" in html
            assert "livepix.gg/nemesisrafa" in html and "buymeacoffee.com/nemesisrafa" in html and "support-popover" in html

            # Classificação offline PT-BR de Chefe de Calabouço / Chefe Supremo (BUG-010: sem falsos positivos em compostos)
            assert hc.classify_boss_kind("Sor'Hon, Senhor da Chama") == "dungeon"
            assert hc.classify_boss_kind("Smagador Real") == "dungeon"
            assert hc.classify_boss_kind("Sombra") == "dungeon"
            assert hc.classify_boss_kind("Nogord, o Lagartalado") == "ultimate"
            assert hc.classify_boss_kind("Ogrest") == "ultimate"
            assert hc.classify_boss_kind("Nox") == "ultimate"
            assert hc.classify_boss_kind("Kali") == "ultimate"
            assert hc.classify_boss_kind("Rolha de Poço") is None
            assert hc.classify_boss_kind("Smagador") is None
            assert hc.classify_boss_kind("Sombra do Mal") is None
            assert hc.classify_boss_kind("Espírito de Baleia") is None

            listed = json.loads(opener.open(f"{base}/api/fights", timeout=5).read().decode("utf-8"))
            assert listed["total_count"] == 2 and len(listed["fights"]) == 2

            detail = json.loads(opener.open(f"{base}/api/fight/{cid1}", timeout=5).read().decode("utf-8"))
            assert detail["display_title"] == "BossZ" and detail["combatants"][0]["element_pcts"] == {"Fogo": 100}

            # Prefs (Ignorar Rolha de Poço + monstros ignorados)
            req_p = urllib.request.Request(
                f"{base}/api/prefs",
                data=json.dumps({"ignore_training_dummy": True, "ignored_monsters": ["Papatudo"]}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            saved_p = json.loads(opener.open(req_p, timeout=5).read().decode("utf-8"))
            assert saved_p["ignore_training_dummy"] is True and saved_p["ignored_monsters"] == ["Papatudo"]
            assert hc.load_dashboard_prefs(cfg_path) == saved_p

            # Assets (avatar real + ícone real de feitiço + ícones oficiais de Chefe)
            av_bytes = opener.open(f"{base}/assets/avatar/13", timeout=5).read()
            assert av_bytes[:4] == b"\x89PNG"
            sk_bytes = opener.open(f"{base}/assets/skill?breed=13&name=Bomba+Imolante", timeout=5).read()
            assert sk_bytes[:4] == b"\x89PNG"
            boss_d_bytes = opener.open(f"{base}/assets/boss/dungeon", timeout=5).read()
            assert boss_d_bytes[:4] == b"\x89PNG"
            boss_u_bytes = opener.open(f"{base}/assets/boss/ultimate", timeout=5).read()
            assert boss_u_bytes[:4] == b"\x89PNG"

            # Exclusão múltipla
            req_d = urllib.request.Request(
                f"{base}/api/fights/delete",
                data=json.dumps({"ids": [cid1, cid2]}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            del_res = json.loads(opener.open(req_d, timeout=5).read().decode("utf-8"))
            assert del_res["deleted"] == 2 and srv.store.count_fights() == 0
        finally:
            srv.stop()

    print("[PASS] 8. Dashboard v2.0 (HTTP local, filtros ignorados, seleção/exclusão múltipla e assets) OK")


def test_log_detection(wdm):
    import tempfile
    import time

    with tempfile.TemporaryDirectory() as tmp:
        old_zaap = os.path.join(tmp, "zaap", "gamesLogs", "wakfu", "logs")
        zaap2_parent = os.path.join(tmp, "zaap2", "repositories", "production", "wakfu", "main", "windows", "logs")
        zaap2_nested = os.path.join(zaap2_parent, "logs")
        os.makedirs(old_zaap, exist_ok=True)
        os.makedirs(zaap2_nested, exist_ok=True)

        old_log = os.path.join(old_zaap, "wakfu.log")
        new_log = os.path.join(zaap2_nested, "wakfu.log")
        with open(old_log, "w", encoding="utf-8") as f:
            f.write("old\n")
        os.utime(old_log, (time.time() - 3600, time.time() - 3600))
        with open(new_log, "w", encoding="utf-8") as f:
            f.write("new\n")

        # 1. Resolve subpasta logs/ automaticamente quando o usuário aponta para ...\windows\logs
        assert os.path.abspath(wdm.resolve_wakfu_log_file(zaap2_parent)) == os.path.abspath(new_log)
        # 2. Remove aspas de "Copiar como caminho" do Windows
        assert os.path.abspath(wdm.resolve_wakfu_log_file(f'  "{zaap2_nested}"  ')) == os.path.abspath(new_log)
        # 3. detect_default_log_path escolhe o wakfu.log mais recente (zaap2 sobre zaap antigo)
        detected = wdm.detect_default_log_path(extra_candidates=[old_zaap, zaap2_parent, zaap2_nested])
        assert os.path.abspath(detected) == os.path.abspath(zaap2_nested), f"Esperado {zaap2_nested}, obtido {detected}"

    print("[PASS] 9. Auto-detecção e resolução de logs (zaap / zaap2 / logs\\logs / aspas) OK")


def test_parte2_independent_scales_and_perf(wdm):
    import time
    import tkinter as tk
    import modo_monoconta as mm
    import janela_configuracoes as jc

    # Verifica constantes de Colaboradores na nova janela de Configurações
    collab_map = {c["name"]: c["url"] for c in jc.COLLABORATORS}
    assert collab_map.get("DasNevesPT") == "https://www.twitch.tv/dasnevespt"
    assert collab_map.get("Raikyu") == "https://www.youtube.com/@Raikyuwakfu"
    assert jc.WIN_W == 780 and jc.WIN_H == 560

    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError as exc:
        print(f"[SKIP] 10. Ambiente sem display gráfico ({exc})")
        return

    try:
        ov = mm.MonoAccountOverlay(
            root=root,
            base_dir=REPO_DIR,
            initial_records={"HeroA": 120000},
            initial_header_scale_percent=80,
            initial_cards_scale_percent=150,
            initial_party_rail_scale_percent=125,
        )
        assert ov.header_scale_percent == 80
        assert ov.cards_scale_percent == 150
        assert ov.party_rail_scale_percent == 125
        assert ov.cards_scale > ov.header_scale
        prog_w_80 = ov.prog_w
        card_max_150 = ov.card_max_w

        # Alterar escala do Topo para 150% NÃO deve alterar card_max_w dos Cards
        ov.set_header_scale_percent(150)
        assert ov.prog_w > prog_w_80
        assert ov.card_max_w == card_max_150

        # Render benchmark em 150% / 150% com combate ativo + contagem animada + delta flutuante
        fs = wdm.FightState()
        fs.process_line("INFO - CREATION DU COMBAT", suppress_callbacks=True)
        fs.process_line("INFO [_FL_] fightId=777 HeroA breed : 4 [1234] isControlledByAI=false", suppress_callbacks=True)
        fs.process_line("INFO [_FL_] fightId=777 Boss breed : 999 [2002] isControlledByAI=true", suppress_callbacks=True)
        ov.set_target_char("HeroA")
        for spell in ("Golpe Enérgico", "Emboscada", "Execução", "Traição", "Ataque Mortal"):
            fs.process_line(f"[Registro de Lutas] HeroA lança {spell}.", suppress_callbacks=True)
            fs.process_line("[Registro de Lutas] Boss: -18.500 PV (Ar)", suppress_callbacks=True)
        ov.update_from_snapshot(fs.snapshot())

        # Aquece 1 frame e mede média de 15 frames animados em 150%
        ov.compose_frame()
        t0 = time.perf_counter()
        for _ in range(15):
            ov._step_animations_dt(0.02)
            fr = ov.compose_frame()
            assert fr.mode == "RGBA" and fr.width >= ov.win_width
        avg_ms = ((time.perf_counter() - t0) / 15.0) * 1000.0
        assert avg_ms < 60.0, f"Render em 150% muito lento: {avg_ms:.2f}ms/frame"

        ov.cleanup()
        print(f"[PASS] 10. Parte 2 (escalas independentes até 150% + Colaboradores + perf {avg_ms:.1f}ms/frame) OK")
    finally:
        root.destroy()


def test_classic_turn_cards_overlay(wdm):
    import time
    import tkinter as tk
    import modo_monoconta as mm

    try:
        root = tk.Tk()
        root.withdraw()
    except tk.TclError as exc:
        print(f"[SKIP] 11. Ambiente sem display gráfico para ClassicTurnCardsOverlay ({exc})")
        return

    try:
        ov = mm.ClassicTurnCardsOverlay(
            root=root,
            base_dir=REPO_DIR,
            initial_enabled=False,
            initial_scale_percent=100,
        )
        ov.set_parent_classic_active(True)

        # 1. Desativado: sempre invisível mesmo em combate ou com Configurações aberta
        ov.set_settings_open(True)
        assert ov.visible is False
        ov.set_settings_open(False)

        # 2. Ativado fora de combate + Configurações fechada -> 100% invisível
        ov.set_enabled(True)
        fs = wdm.FightState()
        ov.update_from_snapshot(fs.snapshot())
        assert ov.visible is False, "Deve permanecer 100% invisível fora de combate com Configurações fechada"

        # 3. Configurações aberta fora de combate -> prévia arrastável visível com 2 cards
        ov.set_settings_open(True)
        assert ov.visible is True
        assert ov._is_preview_mode is True
        assert len(ov._turn_order) == 2
        fr_prev = ov.compose_frame()
        assert fr_prev.mode == "RGBA" and fr_prev.width == ov.win_width
        ov.set_settings_open(False)
        assert ov.visible is False, "Deve sumir imediatamente ao fechar Configurações fora de combate"

        # 4. Em combate: aparece automaticamente, mostra no máximo 2 turnos, auto-turno (Opção A) + clique no retrato
        fs.process_line("INFO - CREATION DU COMBAT", suppress_callbacks=True)
        fs.process_line("INFO [_FL_] fightId=808 HeroA breed : 4 [1234] isControlledByAI=false", suppress_callbacks=True)
        fs.process_line("INFO [_FL_] fightId=808 HeroB breed : 1 [1235] isControlledByAI=false", suppress_callbacks=True)
        fs.process_line("INFO [_FL_] fightId=808 Boss breed : 999 [2002] isControlledByAI=true", suppress_callbacks=True)

        # HeroA joga 3 turnos (deve exibir apenas os 2 mais recentes: T3 e T2!)
        for t_i, sp in enumerate(("Golpe Enérgico", "Emboscada", "Execução"), start=1):
            fs.process_line(f"[Registro de Lutas] HeroA lança {sp}.", suppress_callbacks=True)
            fs.process_line(f"[Registro de Lutas] Boss: -{10000 * t_i} PV (Ar)", suppress_callbacks=True)
            if t_i < 3:
                fs.process_line("[Registro de Lutas] 10 segundos adiados para o turno seguinte.", suppress_callbacks=True)

        roster_fn = lambda ctx, full_snap=None: {"HeroA", "HeroB"}
        ov.update_from_snapshot(fs.snapshot(), active_roster_fn=roster_fn)
        assert ov.visible is True
        assert ov.active_char == "HeroA"
        assert ov._turn_order == [3, 2], f"Esperado últimos 2 turnos [3, 2], encontrado {ov._turn_order}"

        # HeroB age -> troca automática imediata para HeroB
        fs.process_line("[Registro de Lutas] HeroB lança Fulgurância.", suppress_callbacks=True)
        fs.process_line("[Registro de Lutas] Boss: -25.000 PV (Fogo)", suppress_callbacks=True)
        ov.update_from_snapshot(fs.snapshot(), active_roster_fn=roster_fn)
        assert ov.active_char == "HeroB"
        assert ov._turn_order == [1]

        # Turno inimigo NÃO troca personagem ativo
        fs.process_line("[Registro de Lutas] Boss lança Esmagar.", suppress_callbacks=True)
        fs.process_line("[Registro de Lutas] HeroB: -500 PV (Terra)", suppress_callbacks=True)
        ov.update_from_snapshot(fs.snapshot(), active_roster_fn=roster_fn)
        assert ov.active_char == "HeroB"

        # Clique no retrato de HeroA -> inspeciona imediatamente sem apagar histórico
        ov.inspect_char("HeroA")
        assert ov.active_char == "HeroA"
        assert ov._turn_order == [3, 2]

        # Novo turno de HeroB -> retoma auto-troca e dispara animação +delta flutuante
        fs.process_line("[Registro de Lutas] 10 segundos adiados para o turno seguinte.", suppress_callbacks=True)
        fs.process_line("[Registro de Lutas] HeroB lança Punição.", suppress_callbacks=True)
        fs.process_line("[Registro de Lutas] Boss: -32.000 PV (Fogo)", suppress_callbacks=True)
        ov.update_from_snapshot(fs.snapshot(), active_roster_fn=roster_fn)
        assert ov.active_char == "HeroB"
        assert ov._turn_order == [2, 1]
        # Mais um hit no mesmo turno dispara +delta flutuante fora da caixa
        fs.process_line("[Registro de Lutas] HeroB lança Fulgurância.", suppress_callbacks=True)
        fs.process_line("[Registro de Lutas] Boss: -12.500 PV (Fogo)", suppress_callbacks=True)
        ov.update_from_snapshot(fs.snapshot(), active_roster_fn=roster_fn)
        assert ov._floating_delta_val == 12500 and ov._floating_delta_age == 0.0

        # Regressão BUG-013: trocar de aliado zera o +delta flutuante para não vazar para o outro personagem
        ov.inspect_char("HeroA")
        assert ov._floating_delta_val == 0 and ov._floating_delta_age >= ov._floating_delta_dur
        ov.inspect_char("HeroB")

        # Modo Separado ("split"): 2 janelas independentes (Turno Atual + Turno Anterior)
        ov.set_layout_mode("split")
        assert ov.visible is True and ov._prev_visible is True
        fr_cur_split = ov.compose_frame()
        fr_prev_split = ov.compose_prev_frame()
        assert fr_cur_split.mode == "RGBA" and fr_prev_split.mode == "RGBA"

        # Regressão BUG-015: set_topmost(False) rebaixa e lift_topmost() respeita clickthrough
        ov.set_topmost(False)
        assert ov._topmost_enabled is False
        ov.set_topmost(True)
        ov.set_clickthrough(True)
        ov.lift_topmost()
        ov.set_clickthrough(False)

        ov.set_layout_mode("current_only")
        assert ov.visible is True and ov._prev_visible is False
        fr_only = ov.compose_frame()
        assert fr_only.mode == "RGBA" and fr_only.height <= ov.single_card_max_h

        ov.set_layout_mode("grouped")
        assert ov.visible is True and ov._prev_visible is False

        # Regressão BUG-014: prévia no modo split após luta de apenas 1 turno ainda exibe ambas as janelas
        fs_1t = wdm.FightState()
        fs_1t.process_line("INFO - CREATION DU COMBAT", suppress_callbacks=True)
        fs_1t.process_line("INFO [_FL_] fightId=809 HeroSolo breed : 4 [1234] isControlledByAI=false", suppress_callbacks=True)
        fs_1t.process_line("INFO [_FL_] fightId=809 BossSolo breed : 999 [2002] isControlledByAI=true", suppress_callbacks=True)
        fs_1t.process_line("[Registro de Lutas] HeroSolo lança Golpe Enérgico.", suppress_callbacks=True)
        fs_1t.process_line("[Registro de Lutas] BossSolo: -9.000 PV (Ar)", suppress_callbacks=True)
        fs_1t.process_line("INFO [FIGHT] End fight 809", suppress_callbacks=True)
        ov.set_layout_mode("split")
        ov.set_settings_open(True)
        ov.update_from_snapshot(fs_1t.snapshot(), active_roster_fn=lambda ctx, full_snap=None: {"HeroSolo"})
        assert ov.visible is True and ov._prev_visible is True and len(ov._turn_order) == 2
        ov.set_settings_open(False)
        ov.set_layout_mode("grouped")
        ov.update_from_snapshot(fs.snapshot(), active_roster_fn=roster_fn)

        # Escala independente 75% -> 150% + benchmark de render
        ov.set_scale_percent(75)
        w_75 = ov.win_width
        ov.set_scale_percent(150)
        assert ov.win_width > w_75
        ov.compose_frame()
        t0 = time.perf_counter()
        for _ in range(15):
            ov._step_animations_dt(0.02)
            fr = ov.compose_frame()
            assert fr.mode == "RGBA" and fr.width == ov.win_width
        avg_ms = ((time.perf_counter() - t0) / 15.0) * 1000.0
        assert avg_ms < 60.0, f"Render ClassicTurnCards em 150% muito lento: {avg_ms:.2f}ms/frame"

        # Fim do combate -> 100% invisível novamente
        fs.process_line("INFO [FIGHT] End fight 808", suppress_callbacks=True)
        ov.update_from_snapshot(fs.snapshot(), active_roster_fn=roster_fn)
        assert ov.visible is False, "Deve sumir automaticamente ao encerrar o combate"

        # Modo Foco ativo -> garante ocultação mesmo se Configurações abrir
        ov.set_parent_classic_active(False)
        ov.set_settings_open(True)
        assert ov.visible is False

        ov.cleanup()
        print(f"[PASS] 11. Cards de 2 turnos no Modo Padrão v2.0.8.0 (Opção A + invisível fora de luta + 150% {avg_ms:.1f}ms/frame) OK")
    finally:
        root.destroy()


def main():
    test_syntax()
    test_assets_and_icons()
    wdm = load_main_module()
    test_version_and_mutex(wdm)
    test_fight_state(wdm)
    test_modo_foco(wdm)
    test_janela_configuracoes()
    test_historico_combates(wdm)
    test_dashboard_combates(wdm)
    test_log_detection(wdm)
    test_parte2_independent_scales_and_perf(wdm)
    test_classic_turn_cards_overlay(wdm)
    print("\nALL SMOKE TESTS PASSED!")


if __name__ == "__main__":
    main()
