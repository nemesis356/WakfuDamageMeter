# Dossiê Técnico — Wakfu Damage Meter (`v2.0.8.2`)

> **Finalidade deste documento:** Servir como fonte única de verdade (*handover* técnico) para continuidade do desenvolvimento em ambiente local. Preserva arquitetura, decisões de design, restrições rígidas, bugs críticos já solucionados e o estado exato do projeto.

---

## 1. Objetivo do Projeto e Funcionamento Atual (`v2.0.8.2`)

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
   * **Modo Padrão (Equipe):** Barra horizontal (`475×125`) com abas **Dano**, **Cura**, **Armadura**, botão **⏳ Passado** (consulta última luta) e **📊 Detalhes** (painel expansível `475×210` turno a turno com scroll). Exibe até 6 aliados com retratos por classe/nome e destaque dourado para o MVP. Inclui opcionalmente os **Cards Independentes de Skills por Turno** (`ClassicTurnCardsOverlay` em `modo_monoconta.py`), com 3 modos (*Só turno atual*, *2 turnos juntos*, *2 turnos separados*), seleção inteligente (auto-turno + clique no retrato), visual 100% limpo com `+dano` flutuante, escala própria (`75%–150%`) e ocultação total fora de combate.
   * **Modo Foco (Solo / Heróis — módulo `modo_monoconta.py`):** Overlay independente renderizado em **RGBA 32-bit** via Win32 `UpdateLayeredWindow` (`ULW_ALPHA`, com fallback Canvas), com escala responsiva automática baseada em `1920×1080` (`ui_scale` entre `0.65` e `2.25`, suportando 720p, 900p, 1080p, 1440p e 4K) e animações sob demanda (`~50 FPS` durante mudanças, `0% CPU` em repouso).
     * **Topo limpo em combate:** Linha flutuante `[AUTO]` + nome do personagem acima de um corredor dedicado (`26px`) para o delta flutuante (`+dano`, mesma fonte `ui_bold` do total), total acumulado, subtítulo `Dano`, linha `Em 1 alvo: X · N alvos`, barra de progresso gradiente e rodapé `% / Recorde` (sem caixa escura `RECORDE A BATER`, economizando ~28px verticais).
     * **Modo Só Skills (opcional):** Toggle `mono_skills_only` (botão direito do Modo Foco e Configurações) que oculta o topo em combate exibindo apenas os cards `T1`/`T2`/`T3` (arrastáveis diretamente pelos cards) e micro-barra de controles no hover.
     * **Cards de Turno:** Até **3 turnos visíveis** (turno atual no topo + 2 anteriores), com cores temáticas (`T1` dourado, `T2` ciano, `T3` violeta, `T4` esmeralda, `T5` coral), cabeçalho `X dano` / `1 alvo : Y` e **linha única horizontal** de ícones quadrados com moldura dourada, selo `xN` e dano compacto (`702K`, `1.42M`).
     * **Comportamento fora de combate:** Os cards de skills somem automaticamente ao encerrar a luta (e os recordes de todos os Heróis monitorados que participaram são salvos), a janela encolhe para uma **pílula compacta 100% arredondada** (`396×46 px` em 1080p) em **45%** de opacidade (`[AUTO] · NOME · Recorde: 245K`, subindo para `95%` no hover com a cápsula vetorial de 3 ícones `[Barras Dashboard | ⚙ | ✕]`). Ao iniciar nova luta (`CREATION DU COMBAT` ou novo `fightId`), o contador zera, a opacidade volta para **100%** e os cards reaparecem conforme os golpes entram.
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
| `Wakfu Damage Meter.py` | Script principal (**nome fixo obrigatório**). Contém `FightState` (calibrado para Guias 1.93 + Beléfone 1.94/1.94.1), `LogTailer`, `CustomHotkeyManager`, `Win32TrayIcon`, `OverlayApp` (Modo Padrão escalável `75%–150%` + integração de `ClassicTurnCardsOverlay`, Auto-Updater 100% silencioso sem janela de CMD e orquestração do Modo Foco com 3 escalas independentes, Configurações, Atualização e Dashboard `--dashboard`). `APP_VERSION = "2.0.8.2"`. |
| `modo_monoconta.py` | Módulo visual isolado do Modo Foco e dos Cards de Skills do Modo Padrão (mantido com nome interno `modo_monoconta.py` para compatibilidade com `forja.bat` e configs). Contém `_Win32LayeredPresenter`, `SkillIconManager`, `_FontCache`, `VerticalPartyRailOverlay`, `MonoAccountOverlay` e `ClassicTurnCardsOverlay` (cards independentes do Modo Padrão em `current_only`/`grouped`/`split`, visual 100% limpo com `+dano` flutuante, animações 50 FPS / `0% CPU` em repouso, ~`2.3 ms/frame` em `150%`). **Zero** lógica de leitura de log ou parsing. |
| `janela_atualizacao.py` | Módulo isolado da janela de atualização automática 100% arredondada no estilo Obsidiana & Ouro (Pillow 4× anti-serrilhado, botões e pílulas arredondados com destaque luminoso, 5 estados: `available`, `downloading`, `extracting`, `applying`, `error`, e barras conectoras progressivas `Baixar ━━━ Extrair ━━━ Aplicar` em dourado → verde esmeralda). |
| `janela_configuracoes.py` | Módulo isolado da janela de Configurações com barra lateral (`780×560`, 4 cantos arredondados via Pillow 4× + `-transparentcolor`, 6 abas em 2 blocos: *Exibição*, *Aparência e Escalas*, *Companheiros* \| *Atalhos e Log*, *Dashboard*, *Colaboradores*, cards `RoundedCard` 12px 4× anti-aliased, ícones vetoriais 4× suaves, pontos de status coral/verde, card *Modo ativo*, 3 sliders independentes `75%–150%` com debounce `16ms` + *Restaurar 100%*, botão dourado metálico `Abrir ↗` e cards clicáveis de Colaboradores). |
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
* **Idioma (Multilíngue engavetado propositalmente — ver `docs/adr_006_*`):** Motor e interface calibrados exclusivamente para **PT-BR**. **Lembrete obrigatório:** caso o usuário volte a sugerir transformar o app em multilíngue, lembrá-lo primeiro dos motivos pelos quais decidiu engavetar a ideia: (1) manutenção multiplicada a cada patch/rework do Wakfu sem jogar nos outros idiomas; (2) alto risco de degradar a precisão cirúrgica atual (`IGNORED_TAGS`, `INDEPENDENT_TRIGGER_TAGS`, `ALWAYS_INDIRECT_TAGS`, taxa de crítico e 960 ícones nas 19 classes); e (3) falta de logs reais em EN/FR/ES para validar. Só reconsiderar no futuro se houver colaboradores ativos jogando nos outros idiomas para validar logs e traduções.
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
13. **Atualizador 100% silencioso (`v2.0.5.2`):** NUNCA combinar `CREATE_NO_WINDOW` (`0x08000000`) com `DETACHED_PROCESS` (`0x00000008`) no Windows — são mutuamente exclusivos e fazem a janela do CMD aparecer. Usar apenas `CREATE_NO_WINDOW` + `STARTUPINFO(STARTF_USESHOWWINDOW, SW_HIDE)` + `DEVNULL`, e `ping 127.0.0.1 -n 3 > NUL` no lugar de `timeout` (que exige console anexado).
14. **Bug de alpha-composite nos cards do Modo Foco (`v2.0.5.3`):** Em Pillow, `card_clipped.paste(left_strip, (0, 0), mask=card_mask)` sobrescrevia o fundo escuro inteiro do card com a transparência de `left_strip`. Corrigido recortando `left_strip` e `border_img` em imagens separadas e compondo com `Image.alpha_composite()`.

---

## 5. Pendências Atuais e Exatamente Onde Paramos

### Estado Atual (`v2.0.8.2` — pronto para publicação)
* **Versão atual (`v2.0.8.2`):**
  * **Correção da Taxa de Crítico (`BUG-012` em `Wakfu Damage Meter.py`):** skills utilitárias que disparam cura/armadura passiva com tag externa (`Geologia Avançada`, `Revigorada`, `Égide da Fonte`, `Bolsa de Enutrof`) não inflam mais o denominador `casts_total` (16/16 bugs do `.qa_lab` corrigidos).
  * **Ícones vetoriais 4× no menu de contexto do Modo Foco (`modo_monoconta.py`):** todos os ícones do menu de botão direito desenhados em Pillow 4× (`LANCZOS`) com cache em memória + ícone de barras douradas para **Dashboard**.
  * **Opacidade mínima de `0%` no Modo Padrão (`Wakfu Damage Meter.py` + `janela_configuracoes.py`):** slider *Opacidade do fundo* de `0%` a `100%`.
  * **Cards Independentes de Skills por Turno no Modo Padrão (`ClassicTurnCardsOverlay` em `modo_monoconta.py` + `Wakfu Damage Meter.py` + `janela_configuracoes.py`):**
    * Ativação opcional (`classic_turn_cards_enabled`, `false` por padrão) na aba *Exibição* do Modo Padrão com seletor de 3 modos (`classic_turn_cards_layout`): **`Só turno atual`** (`current_only`), **`2 turnos juntos`** (`grouped`) e **`2 turnos separados`** (`split`, 2 janelas arrastáveis independentes com `classic_turns_x/y` e `classic_turn2_x/y`).
    * Visual 100% limpo acima dos cards (sem cabeçalho nem pílulas amarelas), animação flutuante `+dano` fora da caixa acima do total do turno atual, seleção inteligente (Opção A: auto-turno por `active_turn_actor_seq` + clique em qualquer retrato sem forçar abertura de `Detalhes`), 100% invisível fora de combate (prévia arrastável enquanto Configurações estiver aberta), escala própria `classic_turns_scale_percent` (`75%–150%`, passo `5%`) + *Restaurar 100%*, `click-through` e `topmost` sincronizados, e `BUG-013`–`BUG-016` corrigidos com regressões (`11/11` smoke tests, `2.3 ms/frame` em `150%`).
  * **Mutex global (`WakfuDamageMeter_SingleInstance_Mutex`):** evita instâncias duplicadas entre versões diferentes.
  * **Dashboard Pós-Combate (`dashboard_combates.py`):** menu suspenso **`Colaboradores ▾`** no topo acompanhado por 2 ícones monocromáticos sem borda (**LivePix** e **Buy Me a Coffee**) com popover escuro flutuante no hover explicando que o app é 100% gratuito, sem anúncios e o apoio é totalmente opcional; rodapé legal limpo apenas com o aviso de não-afiliação Ankama.
  * **Correção de troca de modo nas Configurações (`janela_configuracoes.py`):** corrigido bug que empilhava os sliders do Modo Padrão e do Modo Foco em *Aparência e Escalas* ao trocar o modo estando na aba *Exibição* (`pack_forget()` incondicional + `winfo_manager()`).
  * **Escalas independentes até `150%` + otimizações no Modo Foco (`modo_monoconta.py` + `Wakfu Damage Meter.py`):** 3 escalas independentes (`mono_header_scale_percent`, `mono_cards_scale_percent`, `mono_party_rail_scale_percent`, `75%–150%`, passo `5%`) com ancoragem à direita, blur `½×`, template compartilhado de moldura + LRU de PNG em `SkillIconManager`, LRU `OrderedDict` de textos + sprite único do `+delta`, gradientes em C e alocação condicional de `cards_layer` (`~2.0 ms/frame` em `150%`, `0% CPU` em repouso).
  * **Nova janela de Configurações com barra lateral (`janela_configuracoes.py`):** layout `780×560 px` em 6 abas com cards `RoundedCard` e ícones vetoriais 4× em Pillow, aba *Dashboard* refinada (`Abrir ↗` dourado metálico + *Versão instalada*), indicadores discretos de log/atualização e aba *Colaboradores* (**DasNevesPT** e **Raikyu**).
  * **Dashboard Pós-Combate (`dashboard_combates.py`):** adicionado menu suspenso **`Colaboradores ▾`** no topo e links ultra-discretos de apoio voluntário opcional (**LivePix** e **Buy Me a Coffee**) no rodapé legal; mantém gráfico *Evolução por turno* (6 turnos deslizantes, legenda `Dano`, visibilidade salva por personagem e rótulos dinâmicos).
  * **Auto-detecção de log (Ankama Launcher `zaap` + `zaap2` + Steam) (`Wakfu Damage Meter.py` + `janela_configuracoes.py`):** descobre automaticamente `zaap`, `zaap2` (`repositories\...\logs\logs`) e Steam, escolhendo o `wakfu.log` mais recente e migrando automaticamente caso o `zaap` antigo esteja desatualizado.
  * **Janela de Atualização (`janela_atualizacao.py`) + Updater silencioso (`Wakfu Damage Meter.py`):** visual 100% arredondado Obsidiana & Ouro em Pillow 4× com barras conectoras dourado→esmeralda entre etapas, e execução de `atualizador_ninja.bat` totalmente oculta (zero janela de CMD).
  * **Modo Foco (`modo_monoconta.py` + `janela_configuracoes.py`):** cabeçalho limpo sem a caixa escura `RECORDE A BATER` (`396×406px` em 1080p, corredor de `26px` para o delta `+28.600` em `ui_bold` tamanho `+1`); pílula compacta unificada fora de combate (`396×46px` em `45%` de opacidade exibindo `[AUTO] · NOME · Recorde: 245K`, subindo para `95%` no hover); novo toggle opcional **Modo Só Skills (sem topo)** no botão direito e nas Configurações (`396×294px`, arraste direto pelos cards); e cápsula de controles 100% arredondada (`76×22px`) com ícone vetorial 4× de barras crescentes douradas para a Dashboard + engrenagem + `✕`.
* **Diretrizes da Ankama (`.agents/rules/ankama-guidelines.md`):** 100% conformes e obrigatórias antes de qualquer nova funcionalidade ou release.
* **Push no Windows:** `git push` via PowerShell falha com `schannel: SEC_E_UNTRUSTED_ROOT` (nunca desativar SSL) — sempre orientar o usuário a fazer o push pelo **GitHub Desktop**, e ao finalizar qualquer atualização sempre deixar a árvore de trabalho **100% limpa** (alterações commitadas) e na branch `develop` para que o GitHub Desktop nunca bloqueie a troca de branch.
* **Regra de Passagem de Bastão (25 requisições):** Ao atingir **20 requisições**, avisar o usuário para ir fechando o ciclo; ao chegar em **25 requisições** (ou ao concluir uma feature/release completa), preparar proativamente o terreno para continuar em um próximo chat (`contexto_do_projeto.md` atualizado, estado do Git limpo e resumo/prompt de retomada).

### Pendências Futuras
* Quando o usuário fornecer o ícone oficial do jogo de **Arquimonstro**, salvar como `icones_magias/ui_boss_archmonster.png` e adicionar o catálogo PT-BR em `historico_combates.py` (`classify_boss_kind` e `/assets/boss/archmonster` já estão preparados).