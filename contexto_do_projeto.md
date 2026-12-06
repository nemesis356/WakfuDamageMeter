# Dossiê Técnico — Wakfu Damage Meter (`v2.0.0.7`)

> **Finalidade deste documento:** Servir como fonte única de verdade (*handover* técnico) para continuidade do desenvolvimento em ambiente local. Preserva arquitetura, decisões de design, restrições rígidas, bugs críticos já solucionados e o estado exato do projeto.

---

## 1. Objetivo do Projeto e Funcionamento Atual (`v2.0.0.7`)

O **Wakfu Damage Meter** é um aplicativo overlay para Windows (Python + Tkinter + Pillow + Win32 `ctypes`) que monitora o combate do jogo **Wakfu** em tempo real de forma **100% passiva**, lendo exclusivamente os arquivos de log de texto gerados pelo cliente oficial (`wakfu.log`) em **Português (PT-BR)**.

### Como o sistema funciona hoje

1. **Coleta Passiva (`LogTailer` em `Wakfu Damage Meter.py`):**
   * Lê `%APPDATA%\zaap\gamesLogs\wakfu\logs\wakfu.log` (ou pasta customizada) usando `CreateFileW` com `FILE_SHARE_READ | FILE_SHARE_WRITE | FILE_SHARE_DELETE` para nunca travar a escrita do jogo.
   * Redireciona automaticamente caso o usuário aponte para `wakfu_chat.log` ou `wakfu_animation.log`.
   * Faz varredura binária rápida de `[_FL_]` em logs rotacionados para descobrir classes (`breed_id`) e status de IA (`isControlledByAI`) antes da luta atual, e recupera automaticamente em caso de rotação/truncamento do arquivo.
2. **Motor de Combate (`FightState` em `Wakfu Damage Meter.py`):**
   * Mantém estado thread-safe (`self.lock`) de `damage`, `skill_damage`, `skill_hits`, `target_damage`, `received`, `healing`, `armor`, `character_class`, `is_ai_controlled`, `summon_owner`, `current_combatants` e `last_fight_data`.
   * Entrega snapshots imutáveis (`snapshot()`) para as interfaces consumirem sem acoplamento.
3. **Dois Modos de Exibição:**
   * **Modo Padrão (Equipe):** Barra horizontal (`475×125`) com abas **Dano**, **Cura**, **Armadura**, botão **⏳ Passado** (consulta última luta) e **📊 Detalhes** (painel expansível `475×210` turno a turno com scroll). Exibe até 6 aliados com retratos por classe/nome e destaque dourado para o MVP.
   * **Modo Foco (Solo / Heróis — módulo `modo_monoconta.py`):** Overlay independente renderizado em **RGBA 32-bit** via Win32 `UpdateLayeredWindow` (`ULW_ALPHA`, com fallback Canvas), com escala responsiva automática baseada em `1920×1080` (`ui_scale` entre `0.65` e `2.25`, suportando 720p, 900p, 1080p, 1440p e 4K) e animações sob demanda (`~50 FPS` durante mudanças, `0% CPU` em repouso).
     * **Topo:** Mini-card `RECORDE A BATER` (persistido por personagem no JSON, com baseline independente por Herói na luta e selo discreto `AUTO` quando a troca automática está ligada), delta flutuante (`+dano`), total acumulado, subtítulo `Dano`, linha `Em 1 alvo: X · N alvos`, barra de progresso gradiente e rodapé `% / Recorde`.
     * **Cards de Turno:** Até **3 turnos visíveis** (turno atual no topo + 2 anteriores), com cores temáticas (`T1` dourado, `T2` ciano, `T3` violeta, `T4` esmeralda, `T5` coral), cabeçalho `X dano` / `1 alvo : Y` e **linha única horizontal** de ícones quadrados com moldura dourada, selo `xN` e dano compacto (`702K`, `1.42M`).
     * **Comportamento fora de combate:** Os cards de skills somem automaticamente ao encerrar a luta (e os recordes de todos os Heróis monitorados que participaram são salvos), a janela encolhe para a altura compacta do topo (`cards_start_y + shadow_pad`, `176 px` em 1080p) e aplica fade de **45%**. Ao iniciar nova luta (`CREATION DU COMBAT` ou novo `fightId`), o contador zera, a opacidade volta para **100%** e os cards reaparecem conforme os golpes entram.
     * **Seleção de personagem e Modo Heróis:** Por padrão (`mono_auto_switch = false`), a seleção continua **estritamente manual** (menu de botão direito `👤 Personagem ▸` ou dropdown `▼` nas Configurações). Com **Troca Automática por Turno (Heróis)** ativada (`mono_auto_switch = true`), o painel alterna na primeira ação direta (`active_turn_actor_seq`) de qualquer Herói marcado em `mono_hero_chars` (ignorando DoTs/armadilhas fora de turno, inimigos e jogadores aleatórios), mantendo intacto o histórico de turnos de cada Herói durante toda a luta e permitindo inspeção manual temporária via `👤 Personagem ▸` sem desligar o `AUTO`.
4. **Bandeja do Sistema (`Win32TrayIcon`) e Click-Through (`CustomHotkeyManager`):**
   * O app **não aparece na barra de tarefas** (`WS_EX_TOOLWINDOW` em todas as janelas). Vive exclusivamente na área de notificação ao lado do relógio.
   * Duplo clique na bandeja abre Configurações; botão direito oferece *Configurações*, *Alternar Modo (Padrão / Foco)*, *Alternar Click-through* e *Fechar*.
   * Atalho global padrão `ctrl+f12` ativa/desativa click-through (`WS_EX_TRANSPARENT`) em ambos os modos.
5. **Dashboard Pós-Combate (`dashboard_combates.py` + `historico_combates.py`):**
   * Substitui integralmente a antiga geração de planilhas Excel (`openpyxl` removido do projeto). Todos os combates são salvos automaticamente em SQLite (`historico_combates.db`, retendo até 100 lutas não fixadas + fixadas ilimitadas) e analisados sob demanda na Dashboard (`0% RAM` quando fechada).
6. **Auto-Updater:**
   * Consulta `https://raw.githubusercontent.com/nemesis356/wakfu-overlay-updater/refs/heads/main/versao.txt` ao iniciar. Se houver versão maior, baixa o `.zip` de `download_url`, extrai e executa `atualizador_ninja.bat` para sobrescrever os arquivos e reiniciar `Wakfu Damage Meter.exe`.

---

## 2. Estrutura Atual de Arquivos e Papel de Cada Um

| Arquivo / Pasta | Papel no Projeto |
| :--- | :--- |
| `Wakfu Damage Meter.py` | Script principal (**nome fixo obrigatório**). Contém `FightState` (calibrado para Guias 1.93 + Beléfone 1.94/1.94.1), `LogTailer`, `CustomHotkeyManager`, `Win32TrayIcon`, `OverlayApp` (Modo Padrão escalável 75%–150%, Auto-Updater e orquestração do Modo Foco, Configurações e Dashboard `--dashboard`). `APP_VERSION = "2.0.0.6"`. |
| `modo_monoconta.py` | Módulo visual isolado do Modo Foco (Solo / Heróis — mantido com nome interno `modo_monoconta.py` para compatibilidade com `forja.bat` e configs). Contém `_Win32LayeredPresenter`, `SkillIconManager`, `_FontCache`, `VerticalPartyRailOverlay` (aba vertical flutuante de equipe com fundo 0%, entrada deslizante e troca simultânea de ranking) e `MonoAccountOverlay`. **Zero** lógica de leitura de log ou parsing. |
| `janela_configuracoes.py` | Módulo isolado da janela de Configurações Minimalista Clean (`884×692`, 4 cantos arredondados via Pillow 4× + `-transparentcolor`, layout em 2 colunas sem caixas aninhadas, controle segmentado, switches em pílula, sliders dourados adaptativos `75%–150%` passo `5%`, chips de Heróis, listas recuadas com scrollbar discreta e captura interativa de atalho). |
| `historico_combates.py` | Módulo SQLite nativo (`historico_combates.db`, modo WAL, 0 dependências externas) para histórico rico de combates da Etapa 1 do Dashboard (`v2.0.0.0`): salva apenas aliados + summons/clones sob o dono (até 100 lutas não fixadas + fixadas ilimitadas), calcula porcentagens inteiras por elemento por personagem somando 100% (`element_pcts` / `element_badges`), filtro de Rolha de Poço e monstros ignorados, exclusão em lote, busca, fixar, renomear e exportar/importar JSON. |
| `dashboard_combates.py` | Módulo do Dashboard interativo pós-combate (`v2.0.0.0`), executado em processo isolado sob demanda (`--dashboard`) com servidor loopback local (`127.0.0.1:0`) e janela nativa em modo aplicativo (`--app=`) que libera 100% da RAM ao fechar. Estética Obsidian & Ouro com monograma `WDM` dourado sólido, switch `Ignorar Rolha de Poço`, modal `Monstros ignorados`, switch discreto de seleção/exclusão múltipla com confirmação, ranking com % por elemento e barras `Direto/Invocações/Indireto`, gráficos `Por turno / Acumulado` e inspeção de `Feitiços / Alvos` com ícones reais. |
| `skill_icons.json` | Mapeamento oficial Wakfu 1.94 PT-BR (~1.350+ chaves + 14 regras em `_class_overrides`) ligando nomes de magias, inatos, invocações, bombas, armadilhas, estados indiretos e sublimações aos PNGs em `icones_magias/`. |
| `icones_magias/` | Pasta com **960 PNGs** oficiais (`890` `sp_*.png` + `70` `st_*.png`) + `LEIA-ME.txt`. |
| `avatares/` | Retratos das 19 classes (e retratos customizados por nome de personagem) usados no Modo Padrão. |
| `icone.ico` | Ícone do executável, das janelas e da Bandeja do Sistema. |
| `forja.bat` | Script de build com PyInstaller (`--onedir --windowed`). Limpa versões antigas em `dist/`, compila com `--paths "." --hidden-import modo_monoconta --hidden-import janela_configuracoes --hidden-import historico_combates --hidden-import dashboard_combates --hidden-import PIL.ImageFilter --hidden-import PIL.ImageFont`, copia `avatares/`, `icones_magias/`, `skill_icons.json` e `icone.ico` para `dist\Wakfu Damage Meter\` e gera `dist\Wakfu Damage Meter_v<APP_VERSION>.zip`. |
| `wakfu_damage_meter_config.json` | Configurações persistidas em runtime (`schema_version: 4`, `display_mode`, `mono_target_char`, `mono_auto_switch`, `mono_hero_chars`, `mono_x/y`, `mono_records`, `included_characters`, `roster`, `opacity_percent`, `classic/mono/rail_scale_percent`, `dashboard_ignore_training_dummy`, `dashboard_ignored_monsters`, `log_path`, `hotkey`, `known_classes`, `known_ai`). |
| `requirements.txt` | Dependências Python: `Pillow`, `keyboard` (e `pyinstaller` para build; `openpyxl` removido). |
| `README.md` / `CHANGELOG.md` / `docs/` | Documentação do repositório GitHub (`PRD.md`, `ADRs/`, `GITFLOW_E_DEPLOY.md`). |
| `.github/workflows/` + `tests/` | CI automático (`ci.yml` + `tests/test_smoke.py`) e Deploy Automático (`release.yml`: compila no Windows, publica GitHub Release e atualiza `wakfu-overlay-updater/versao.txt` via Secret `UPDATER_REPO_TOKEN`). |

---

## 3. Regras Rígidas e Preferências Técnicas

### Segurança e Escopo
* **Leitura 100% passiva:** NUNCA ler memória do processo do Wakfu, injetar DLL ou interceptar pacotes de rede. Apenas leitura de `.log`.
* **Idioma:** Motor calibrado exclusivamente para logs em **PT-BR**.
* **Distribuição:** Exclusivamente via **GitHub Releases** (o projeto **não** usa mais itch.io).

### Nomenclatura, Versionamento (`vX.Y.Z.W`) e Empacotamento
* **Política oficial de versionamento (`vX.Y.Z.W`):**
  * **`X`:** Grande progresso / mudança estrutural completa no projeto, ou quando `Y` ultrapassar `9`.
  * **`Y`:** Implementação de novas funcionalidades de alta relevância (ex.: Modo Foco), ou quando `Z` ultrapassar `99`.
  * **`Z`:** Implementação menor que o usuário consegue ver ou sentir usando o app (vai de `0` até `99`), ou quando `W` ultrapassar `99`. Ao ultrapassar `99`, volta para `0` e incrementa `Y`.
  * **`W`:** Qualquer correção de bugs (vai de `0` até `99`). Ao ultrapassar `99`, volta para `0` e incrementa `Z`.
* **Nome fixo do script principal:** Entregar SEMPRE como `Wakfu Damage Meter.py` (nunca `Wakfu_Damage_Meter_v1.x.x.py`). A versão fica apenas em `APP_VERSION`, no mutex (`WakfuDamageMeter_Mutex_2_0_0_1`) e no nome do `.zip`.
* **Estrutura do `.zip` da release:** O `atualizador_ninja.bat` espera `Wakfu Damage Meter\*` na raiz do `.zip` (exatamente o que o `forja.bat` gera ao compactar `dist\Wakfu Damage Meter`).

### Arquitetura e UI
* **Desacoplamento estrito:** `modo_monoconta.py` NUNCA deve ler logs ou conter regex de combate; consome apenas `snapshot()`.
* **Seleção manual preservada + Modo Heróis opcional:** Quando `mono_auto_switch` está desligado (padrão), `_pick_monitored_char` é **estritamente manual** (sem alvo exibe `SELECIONE` e `Clique direito → Personagem`). Quando `mono_auto_switch` está ligado: se `mono_hero_chars` estiver **vazia**, acompanha automaticamente qualquer aliado jogador (`isControlledByAI=false` / `active_roster`) na 1ª ação direta do turno (nunca puxa inimigos IA ou DoTs fora de turno; antes de qualquer luta exibe `AGUARDANDO`); se `mono_hero_chars` estiver **preenchida**, atua como filtro estrito alternando apenas entre os Heróis marcados.
* **Preservação do histórico durante a luta:** Ao alternar entre Heróis, NUNCA apagar nem esconder o histórico de turnos de nenhum personagem; os cards só se ocultam quando o combate realmente termina.
* **Linha única de ícones no Monoconta:** Os ícones de skills de um turno NUNCA quebram para uma segunda linha; reduzem proporcionalmente de tamanho (`icon_base_size` até `icon_min_size`) para caber em uma única linha horizontal.
* **Máximo de 3 turnos visíveis** (`MONO_MAX_VISIBLE_TURNS = 3`) e **ocultação total dos cards fora de combate**.
* **Opacidade independente:** Modo Monoconta usa `100%` em combate e `45%` fora de combate; NUNCA sobrescrever `classic_opacity_percent` do Modo Padrão.
* **Sem botão na barra de tarefas:** Todas as janelas devem manter `WS_EX_TOOLWINDOW` (`show=False` em `_set_taskbar_visibility`). Controle centralizado na Bandeja do Sistema.
* **NUNCA usar `.transient()`** nas janelas filhas/popups (causa bugs de visibilidade/foco com janelas `overrideredirect(True)`).
* **NUNCA usar `tk.Menu` ou `tk.Menubutton` nativos** em cima de janelas `UpdateLayeredWindow` ou com loop de `lift()`: usar `Toplevel` customizado `-topmost=True` e pausar o `lift()` via `any_popup_open`.
* **Ícones de UI no Pillow:** NUNCA depender de glifos Unicode de fonte (`⚙`, `✕`, `🔒`) no `ImageDraw.text()` com `segoeuib.ttf` (o Pillow não faz font fallback e desenha quadrados vazios). Desenhar ícones de controle vetorialmente com supersampling 4× (`_get_hover_controls_pil`, cadeado vetorial).
* **Sem cache de avatar fallback:** `_get_avatar()` NUNCA deve salvar no cache o quadrado colorido com letra inicial, para que o retrato real carregue imediatamente assim que a classe for descoberta.

### Win32 / Python / Persistência
* **Zero dependências externas para a Bandeja:** Manter `Win32TrayIcon` em `ctypes` puro (não introduzir `pystray` ou similares).
* **Segurança Win32 64-bit:** Toda função Win32 chamada via `ctypes` deve declarar `argtypes` e `restype` explicitamente usando `ctypes.c_void_p` para handles (`HWND`, `HRGN`, `HANDLE`, `HICON`, `HMENU`) e para ponteiros de structs compartilhadas entre threads (como `GetMessageW` e `Shell_NotifyIconW`). **NUNCA** usar `ctypes.POINTER(_StructLocal)` em funções compartilhadas por mais de uma thread.
* **Escrita atômica:** Sempre gravar JSONs e Excel em arquivo temporário `~temp_*` seguido de `os.replace()`.
* **Encerramento blindado:** Toda janela deve registrar `protocol("WM_DELETE_WINDOW", self._quit_app)`, e `_quit_app()` deve rodar em `try ... finally: os._exit(0)` após limpar `tray_icon`, `tailer`, `hotkey_manager` e `mono_overlay.cleanup()`.

---

## 4. Decisões Importantes e Bugs Críticos Já Resolvidos

### Motor de Combate (`FightState`)
1. **IDs de Classe (AvatarBreed):** `18 = Eliotrope`, `19 = Huppermago`, `20 = Beléfone`, `15 = Kilorf`, `16 = Steamer`. Proteção completa para clones do Zobal (`14`), Dublê do Sram (`4`) e Bombas do Ladino (`13`), atribuindo o dano ao dono sem poluir o roster.
2. **Unificação de linhas extras de dano (todas as 19 classes):**
   * *Bug:* Feitiços com linha extra (ex.: `Golpe Enérgico` do Sram gerando `-12.399 PV (Ar)` + `-4.969 PV (Ar) (Armadura)`) criavam skills falsas como `"Armadura"`.
   * *Solução:* Criados `IGNORED_TAGS`, `IGNORED_TAG_PATTERNS_RE` (também filtrados em `STATUS_APPLY_RE` para impedir `Ponto Fraco` de sequestrar `tag_owner`) e `INDEPENDENT_TRIGGER_TAGS` (apenas sublimações de dano ativo, DoTs/venenos, armadilhas, bombas, glifos e marcas separam ícone próprio durante um cast ativo).
3. **Contagem `xN` inflada (`_cast_seq`):**
   * *Bug:* Um único `Golpe Enérgico` com linha extra de Armadura ou AoE em múltiplos alvos marcava `x2`/`x3`.
   * *Solução:* `skill_hits` agora incrementa **1 vez por lançamento direto** usando `(caster, turn, skill_name, self._cast_seq)` em `_counted_cast_keys`, mantendo contagem por disparo apenas para gatilhos independentes.
4. **Sublimações reflexivas e Ataque com Arma:**
   * Adicionado `REFLECT_DAMAGE_TAGS` (`Contra-Ataque`, `Casco`, `Represália`, `Espinhos`, `Postura de Contra-ataque`) atribuindo o dano ao `last_damaged_ally` no turno inimigo.
   * Adicionado `WEAPON_ATTACK_RE` (`ataca com sua arma.`) separando dano de arma como `"Ataque com Arma"`.

### Ícones (`skill_icons.json` + `icones_magias/`)
5. **Auditoria das 19 classes (794 magias) na versão 1.94:**
   * Corrigidos **13 feitiços ativos** que exibiam ícones de passivos (Armadilhas II do Sram, Armadura Ardente do Sacrier, cartas de Tarô do Ecaflip, Portal Celeste do Eliotrope, Quadrante/Distorção do Xelor, Sobrecarga/Fumaça do Ladino).
   * Adicionadas **14 regras em `_class_overrides`** cobrindo todas as **7 colisões de nome entre classes**: *Barril* (Pandawa × Ladino), *Emboscada* (Sram × Steamer), *Entalhe* (Sacrier × Huppermago), *Execução* (Sram × Ladino), *Perseguição* (Zobal × Kilorf), *Pulsação* (Eliotrope × Huppermago) e *Rajada* (Iop × Cra).
   * Removida referência morta `_fallback: default.png` e adicionados aliases para invocações/clones/bombas.

### Interface, Win32 e Ciclo de Vida
6. **Crash na inicialização (`AttributeError: 'display_mode'`):** Ordem de criação de atributos no `OverlayApp.__init__` corrigida para inicializar `display_mode` e demais atributos antes de `_sync_windows()`.
7. **Menus quebrados / atrás da janela:** Substituídos `tk.Menu` (botão direito do Monoconta) e `tk.Menubutton` (`▼` nas Configurações) por `Toplevel` flutuantes customizados + pausa de `lift()` no `_refresh_loop` via `any_popup_open`.
8. **Processo zumbi ao fechar:** Adicionado `WM_DELETE_WINDOW` nas 5 janelas e `try/finally: os._exit(0)` no `_quit_app()`.
9. **Conflito Win32 64-bit entre threads (`CustomHotkeyManager` × `Win32TrayIcon`):** Ambas definiam `user32.GetMessageW.argtypes` com `POINTER(_MSG)` locais incompatíveis, causando `ctypes.ArgumentError` e travando o atalho global. Corrigido padronizando para `ctypes.c_void_p` em todas as assinaturas Win32.
10. **Ícones quadrados (`□ □`) no hover do Monoconta:** Substituídos glifos `⚙` e `✕` por desenho vetorial 4× supersampled em `_get_hover_controls_pil()`, posicionado à esquerda do card `RECORDE A BATER` sem sobreposição.
11. **Auto-Updater com prefixo `v`:** `_is_newer_version()` agora faz `.lstrip("vV")` antes de comparar semver.
12. **Build (`forja.bat`):** Adicionada limpeza prévia de `dist\Wakfu Damage Meter` e `dist\Wakfu Damage Meter_*.zip` para não acumular versões antigas, além dos `--hidden-import` necessários para o PyInstaller empacotar o `modo_monoconta.py` e Pillow.

---

## 5. Pendências Atuais e Exatamente Onde Paramamos

### Estado Atual
* **Versão pronta para Release (`main` / tag `v2.0.0.1`):** `v2.0.0.1` — **Remoção total de Excel/`openpyxl`** (métricas exclusivamente na **Dashboard Interativa**) + **Motor calibrado (Guias 1.93 + Beléfone 1.94/1.94.1)**.
  * **Motor + SQLite (`historico_combates.py`):** `FightState` enriquecido com Elementos por personagem (`element_pcts` / `element_badges` inteiros somando `100%`, incluindo `Lúmen` como `Luz`), Origem do Dano (`Direto`, `Invocações`, `Indireto`), Taxa de Crítico, Maior Impacto, Duração, PvM/PvP, catálogo offline PT-BR de Chefes de Calabouço e Chefes Supremos, e `BUG-001`..`BUG-011` 100% corrigidos e validados no Laboratório de Testes (`0` divergências Motor ↔ Dashboard).
  * **Dashboard Visual (`dashboard_combates.py`):** processo isolado sob demanda (`0% RAM` quando fechada, fecha junto com o app principal, janela limpa intitulada `Dashboard` priorizando Chrome → Brave → Edge), redesign autoral Obsidiana & Ouro (topo tático unificado, listas limpas sem cards aninhados, elemento dominante destacado + seletor `Origem | Elementos`, gráfico de Evolução por turno em Telemetria de Área + Linha Dourada, ícones oficiais `ui_boss_dungeon.png` e `ui_boss_ultimate.png`, filtros *Ignorar Rolha de Poço* / *Monstros ignorados* e exclusão múltipla), acessível em 1 clique via **`Dashboard`** em amarelo brilhante no Modo Padrão, no hover do Modo Foco (`Dashboard | ⚙ | ✕`) e na Bandeja do Sistema.
  * Validado com **`8/8`** testes em `tests/test_smoke.py` (incluindo auditoria AST nos 5 módulos Python, API HTTP loopback real do Dashboard e regressões `BUG-001`..`BUG-011`).

### Pendências Futuras (Pós-v2.0.0.0)
* Quando o usuário fornecer o ícone oficial do jogo de **Arquimonstro**, salvar como `icones_magias/ui_boss_archmonster.png` e adicionar o catálogo PT-BR em `historico_combates.py` (`classify_boss_kind` e `/assets/boss/archmonster` já estão preparados).