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
    py_compile.compile(os.path.join(REPO_DIR, "Wakfu Damage Meter.py"), doraise=True)
    py_compile.compile(os.path.join(REPO_DIR, "modo_monoconta.py"), doraise=True)
    print("[PASS] 1. Sintaxe Python OK")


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

    print("[PASS] 4. Motor FightState + regressões BUG-001..004 OK")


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

        # Modo Heróis com lista vazia não puxa aleatórios
        overlay.set_auto_switch(True)
        overlay.set_hero_chars(set())
        overlay.update_from_snapshot(fs.snapshot())
        assert overlay.active_char is None

        # Modo Heróis ativo com 3 personagens
        overlay.set_hero_chars({"HeroA", "HeroB", "HeroC"})
        overlay._last_seen_turn_actor_seq = 0
        overlay.on_new_fight_start()
        overlay.update_from_snapshot(fs.snapshot())
        assert overlay.active_char == "HeroA"
        assert overlay._fight_baseline_record == 10000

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

        # HeroA T2 -> volta para HeroA preservando T1 e baseline 10000
        fs.process_line("[Registro de Lutas] HeroA lança Sangria Mortal.", suppress_callbacks=True)
        fs.process_line("[Registro de Lutas] Boss: -4.000 PV (Água)", suppress_callbacks=True)
        overlay.update_from_snapshot(fs.snapshot())
        assert overlay.active_char == "HeroA"
        assert overlay._turn_order == [2, 1]
        assert overlay._fight_baseline_record == 10000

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

        overlay.cleanup()
        print("[PASS] 5. Modo Foco + Heróis + renderização 720p-4K OK")
    finally:
        root.destroy()


def main():
    test_syntax()
    test_assets_and_icons()
    wdm = load_main_module()
    test_version_and_mutex(wdm)
    test_fight_state(wdm)
    test_modo_foco(wdm)
    print("\nALL SMOKE TESTS PASSED!")


if __name__ == "__main__":
    main()
