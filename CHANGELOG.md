# Changelog — Wakfu Damage Meter

> Histórico enxuto contendo apenas as versões e decisões técnicas que permanecem ativas na arquitetura atual (`v2.0.8.2`).

## [2.0.8.2] - 2026-12-08

### Corrigido
* **Taxa de Crítico em skills utilitárias com cura/armadura passiva (`BUG-012` em `Wakfu Damage Meter.py`):** os blocos de cura (`+PV`) e armadura (`Armadura`) em `FightState` agora só contabilizam o lançamento no denominador `casts_total` quando não há tag passiva/externa diferente de `last_cast_spell` (ex.: `Geologia Avançada`, `Revigorada`, `Égide da Fonte`, `Bolsa de Enutrof`), impedindo quedas artificiais na Taxa de Crítico (%) na Dashboard.

---

## [2.0.8.1] - 2026-12-08

### Melhorado
* **Ícones vetoriais 4× no menu de botão direito do Modo Foco (`modo_monoconta.py`):** substituídos todos os glifos Unicode serrilhados do menu de contexto por ícones vetoriais desenhados em Pillow com supersampling 4× (`LANCZOS`) e cache em memória (incluindo ícone de barras douradas para **Dashboard**).
* **Opacidade mínima de `0%` no Modo Padrão (`Wakfu Damage Meter.py` + `janela_configuracoes.py`):** o slider *Opacidade do fundo (Modo Padrão)* agora vai de **`0%` a `100%`**, permitindo deixar o fundo da barra e do painel Detalhes 100% transparente.

---

## [2.0.8.0] - 2026-12-08

### Adicionado
* **Cards Independentes de Skills por Turno no Modo Padrão (`ClassicTurnCardsOverlay` em `modo_monoconta.py` + `Wakfu Damage Meter.py` + `janela_configuracoes.py`):**
  * Ativação opcional (`classic_turn_cards_enabled`, `false` por padrão) na aba **Exibição** do Modo Padrão, com seletor de 3 modos (`classic_turn_cards_layout`): **`Só turno atual`** (`current_only`), **`2 turnos juntos`** (`grouped`, bloco único arrastável) e **`2 turnos separados`** (`split`, 2 janelas independentes para arrastar turno atual e turno anterior livremente com posições próprias `classic_turns_x/y` e `classic_turn2_x/y`).
  * Visual 100% limpo acima dos cards (sem cabeçalho grande nem barras/pílulas fixas), reutilizando o motor RGBA 32-bit otimizado do Modo Foco (`UpdateLayeredWindow`, `WS_EX_TOOLWINDOW`, 50 FPS sob demanda / `0% CPU` em repouso, ~`2.3 ms/frame` em `150%`), com animação flutuante **`+dano`** dourada subindo fora da caixa logo acima do total do turno atual ao usar skills.
  * **Seleção inteligente (Opção A):** alterna automaticamente para o aliado que age no turno atual (`active_turn_actor_seq`, ignorando inimigos e DoTs fora de turno); clicar em qualquer retrato na barra do Modo Padrão inspeciona imediatamente os turnos daquele aliado sem apagar o histórico e sem forçar a abertura do painel `Detalhes`.
  * **100% invisível fora de combate:** desaparece completamente ao encerrar a luta (`0` pixels / `0% CPU`); aparece automaticamente ao entrar em combate **ou** enquanto a janela de **Configurações** estiver aberta (prévia arrastável para posicionar e testar a escala ao vivo).
  * **Escala independente (`classic_turns_scale_percent`, `75%–150%`, passo `5%`, marca `100%`):** novo slider dedicado na aba **Aparência e Escalas** do Modo Padrão + botão **Restaurar 100%**, além de sincronização completa com `click-through` global (`WS_EX_TRANSPARENT`) e `topmost` (cedendo foco à Dashboard).
* **Mutex global de instância única (`WakfuDamageMeter_SingleInstance_Mutex`):** impede que versões diferentes do aplicativo fiquem abertas simultaneamente.

### Corrigido
* **Isolamento e edge cases dos Cards de Skills (`BUG-013`–`BUG-016`):** zerado o `+dano` flutuante ao trocar de aliado em combate (`BUG-013`), garantidas 2 janelas arrastáveis na prévia do modo `Separados` mesmo após lutas de 1 turno (`BUG-014`), adicionado `win.lower()` em `set_topmost(False)` e guarda de `clickthrough` em `lift_topmost()` (`BUG-015`), removidos re-renders ociosos no hover (`BUG-016`) e corrigido o isolamento de `_apply_display_mode()` entre Modo Padrão e Modo Foco.

---

## [2.0.7.2] - 2026-12-08

### Melhorado
* **Ícones discretos de apoio com card descritivo no hover na Dashboard (`dashboard_combates.py`):** movidos os 2 ícones monocromáticos sem borda (**LivePix** e **Buy Me a Coffee**) para o lado esquerdo de **`Colaboradores ▾`** com divisória vertical sutil e popover escuro flutuante ao passar o mouse explicando que o app é 100% gratuito, sem anúncios e o apoio é totalmente opcional (mantendo o rodapé legal limpo apenas com o aviso de não-afiliação Ankama).

---

## [2.0.7.1] - 2026-12-07

### Corrigido
* **Sliders duplicados em *Aparência e Escalas* ao trocar de modo (`janela_configuracoes.py`):** substituída a checagem `winfo_ismapped()` por `pack_forget()` incondicional + `winfo_manager() != "pack"`, impedindo que os sliders do Modo Padrão e do Modo Foco ficassem empilhados ao alternar o modo na aba *Exibição*.

---

## [2.0.7.0] - 2026-12-07

### Adicionado
* **Escalas independentes até `150%` no Modo Foco (`modo_monoconta.py` + `Wakfu Damage Meter.py` + `janela_configuracoes.py`):** separação em 3 escalas independentes (`75%–150%`, passo `5%`): **Topo (contador de dano)** (`mono_header_scale_percent`), **Cards de skills por turno** (`mono_cards_scale_percent`) e **Barra Lateral da equipe** (`mono_party_rail_scale_percent`), com ancoragem preservada à direita, altura dinâmica sem corte do 3º card, botão **Restaurar 100%** e migração transparente de `mono_scale_percent`.
* **Nova janela de Configurações com barra lateral (`janela_configuracoes.py`):** redesign completo em `780×560 px` Obsidiana & Ouro com 6 abas (*Exibição*, *Aparência e Escalas*, *Companheiros* | *Atalhos e Log*, *Dashboard*, *Colaboradores*), cards `RoundedCard` 12px em Pillow 4× anti-aliased, ícones vetoriais 4× suaves na barra lateral, indicadores discretos de status (coral se `wakfu.log` ausente, verde se houver atualização disponível), card *Modo ativo* no rodapé da sidebar, aba *Dashboard* com botão dourado metálico sólido **`Abrir ↗`** e aba *Colaboradores* clicável (**DasNevesPT** na Twitch e **Raikyu** no YouTube).
* **Menu suspenso de Colaboradores e apoio voluntário discreto na Dashboard (`dashboard_combates.py`):** adicionado dropdown **`Colaboradores ▾`** no topo da Dashboard (DasNevesPT e Raikyu) e links ultra-discretos de apoio voluntário opcional (**LivePix** e **Buy Me a Coffee**) no rodapé legal, em total conformidade com as diretrizes da Ankama.

### Melhorado
* **Otimização de renderização do Modo Foco em `150%` (`modo_monoconta.py`):** blur em meia resolução (`½×`) nas auras/sombras, template compartilhado de moldura dourada + LRU de PNG bruto em `SkillIconManager`, cache LRU (`OrderedDict`) de textos + sprite único cacheado para o `+delta` flutuante, gradientes em C sem loops Python, alocação condicional de `cards_layer`, cache do fundo da pílula fora de combate e debounce de `16ms` nos sliders (~`2.0 ms/frame` em `150%` com animações ativas, `0% CPU` em repouso).

---

## [2.0.6.2] - 2026-12-07

### Adicionado
* **Suporte ao novo Ankama Launcher (`zaap2`) na auto-detecção (`Wakfu Damage Meter.py`):** `detect_default_log_path()` agora detecta automaticamente os logs em `%APPDATA%\zaap2\repositories\...\wakfu\...\logs\logs` (e `zaap2\gamesLogs\wakfu\logs`), migrando automaticamente do `zaap` antigo quando um `wakfu.log` mais recente é encontrado.
* **Indicador de status do log nas Configurações (`janela_configuracoes.py`):** o campo *Pasta do log (`wakfu.log`)* exibe feedback imediato (**`✓ wakfu.log encontrado`** ou **`✗ wakfu.log não encontrado`**).

### Corrigido
* **Resolução e aplicação imediata da pasta de log (`Wakfu Damage Meter.py` + `janela_configuracoes.py`):** `resolve_wakfu_log_file()` agora remove aspas/espaços colados do Windows e busca automaticamente na subpasta `logs\` quando o usuário aponta um nível acima (`...\windows\logs`); colar um caminho nas Configurações agora salva e recarrega o `LogTailer` também ao sair do campo (`<FocusOut>`) ou fechar a janela (sem depender apenas de `Enter`), e o `LogTailer` troca automaticamente de arquivo caso o caminho configurado mude em runtime.

---

## [2.0.6.1] - 2026-12-07

### Adicionado
* **Auto-detecção de `wakfu.log` para Steam e Ankama Launcher (`Wakfu Damage Meter.py`):** adicionado `detect_default_log_path()` com descoberta automática de bibliotecas Steam via Registro do Windows e `libraryfolders.vdf` (incluindo discos secundários), selecionando automaticamente o `wakfu.log` mais recentemente modificado entre Ankama Launcher e Steam, além de auto-recuperação no carregamento de config caso o caminho antigo não exista mais.

### Corrigido
* **Altura da janela de Configurações (`janela_configuracoes.py`):** aumentada `WIN_H` de `796` para `848` (`+52px`) para eliminar o corte vertical de `39px` na coluna esquerda, exibindo integralmente o campo de caminho do arquivo de log.

---

## [2.0.6.0] - 2026-12-07

### Adicionado
* **Modo "Só Skills" (ocultar topo de dano em combate) (`modo_monoconta.py` + `Wakfu Damage Meter.py` + `janela_configuracoes.py`):** nova opção persistida (`mono_skills_only`, desligada por padrão) acessível pelo menu de botão direito do Modo Foco (`▤ Modo Só Skills (sem topo)`) e como switch nas Configurações. Quando ativada, exibe apenas os cards de turno (`T1`/`T2`/`T3`) em combate (~32% menos pixels por frame), libera o arraste direto pelos cards e mostra a micro-barra de controles no hover sem deslocar os cards.

### Melhorado
* **Cabeçalho limpo no Modo Foco em combate (`modo_monoconta.py`):** removida a caixa escura `RECORDE A BATER` do topo (`396×406px` vs. `434px`), mantendo `[AUTO]` + nome do personagem flutuando limpos acima do total (`166.200`) com corredor vertical dedicado de `26px` para o delta flutuante (`+28.600`) subir sem encostar no cabeçalho; fonte do delta aumentada em `+1` (`self._s(11, 8)`) usando a mesma fonte `ui_bold` do número principal.
* **Pílula compacta unificada fora de combate (`modo_monoconta.py`):** ao encerrar a luta (tanto no Modo Foco padrão quanto no Modo Só Skills), o painel encolhe para uma pílula 100% arredondada (`396×46px`, `45%` de opacidade em repouso e `95%` no hover) exibindo `[AUTO] · NOME · Recorde: 245K` com alça de arraste e cadeado de click-through.
* **Cápsula de controles 100% arredondada com ícone vetorial do Dashboard (`modo_monoconta.py`):** substituído o texto `"Dashboard"` por um ícone vetorial 4× supersampled de barras crescentes douradas, harmonizado na mesma caixa óptica com a engrenagem (`⚙`) e o `✕` dentro de uma pílula simétrica Obsidiana & Ouro (`76×22px`).

---

## [2.0.5.4] - 2026-12-06

### Melhorado
* **Precisão visual nos danos compactos das magias (`modo_monoconta.py`):** `format_compact_damage` agora exibe 1 casa decimal para valores entre `10K` e `99.9K` (ex.: `11.8K` e `10.8K` em vez de arredondar para `12K` e `11K`), aproximando a soma visual das magias do total exato do turno.

---

## [2.0.5.3] - 2026-12-06

### Corrigido
* **Fundo dos cards de turno no Modo Foco (`modo_monoconta.py`):** corrigido o bug de composição (`paste` com máscara) que apagava o fundo escuro dos cards `T1`/`T2`/`T3`, restaurando o fundo Obsidiana sólido para contraste real dos números em 100%.

### Melhorado
* **Legibilidade e brilho dourado no Modo Foco sem alterar proporções ou fontes (`modo_monoconta.py`):**
  * Dano total em destaque (`166.200`) formatado com separação por ponto a cada 3 dígitos, brilho dourado luminoso, leve sheen metálico e sombra projetada destacada; dano total de cada turno (`95.804 dano`) em negrito reforçado (`Segoe UI Black` com fallback `Bold`), limpo (sem brilho) e separado por ponto;
  * Bordas das magias com brilho dourado luminoso reforçado (+30%, dupla camada de aura + reflexo fino no topo) e números de dano abaixo delas com brilho dourado moderado mantendo máxima nitidez sem desfoque;
  * Contorno escuro fino (`1px`) nos textos flutuantes (cabeçalho e barra lateral de equipe), linha `1 alvo : ...` em semibold branco-prata de alto contraste (`(236, 240, 248)`) com separador por ponto e cores mais claras no nome do personagem e rodapé;
  * Tags de turno (`T1`/`T2`/`T3`) mais compactas (`18×13`, expandindo para `22×13` em `T10+`), mantendo exatamente a mesma estrutura (`396×434px`) e as mesmas fontes originais;
  * Animações fluidas a cada spell usada (50 FPS sob demanda, 0% CPU em repouso): pulso elástico de escala no total principal (`166.200`), delta flutuante separado por ponto (`+28.600`) com pop, contagem animada individual por magia com pulso no ícone/dano que acabou de bater e pulso curto sincronizado no total do turno + contagem suave em `1 alvo`.

---

## [2.0.5.2] - 2026-12-06

### Corrigido
* **Atualizador 100% silencioso sem janela de CMD (`Wakfu Damage Meter.py`):** removida a combinação conflitante `CREATE_NO_WINDOW | DETACHED_PROCESS`, passando a usar `CREATE_NO_WINDOW` + `STARTUPINFO(SW_HIDE)` + `DEVNULL` e `ping` no lugar de `timeout`, eliminando completamente o aparecimento da janela do terminal ao aplicar atualizações.

---

## [2.0.5.1] - 2026-12-06

### Corrigido
* **Legenda da *Evolução por turno* (`dashboard_combates.py`):** corrigido o rótulo do marcador amarelo para exibir **`Dano`** em vez do nome do personagem (mantendo o nome no tooltip).

### Melhorado
* **Janela de 6 turnos no gráfico (`dashboard_combates.py`):** ajustado o limite simultâneo da *Evolução por turno* de 9 para **6 turnos** (com salto de 6 em 6 nas setas `«`/`»`) para maior espaçamento e legibilidade dos números e curvas.

---

## [2.0.5.0] - 2026-12-06

### Melhorado
* **Gráfico *Evolução por turno* ampliado e mais inteligente (`dashboard_combates.py`):** cabeçalho reorganizado em 2 linhas enxutas para maximizar a área útil do gráfico; seleção de métricas (`Equipe`, personagem, `Armadura`, `Vida`) agora é salva **por personagem** com **Equipe** desmarcada por padrão; rótulos numéricos passam a destacar **turno a turno** a métrica visível de maior valor naquele turno (permitindo acompanhar facilmente cura e armadura de suportes).
* **Janela de atualização 100% arredondada com destaques brilhantes (`janela_atualizacao.py`):** botões, pílula de versão, card de instalação automática, card de erro, botão de fechar e barra de progresso redesenhados em Pillow 4× anti-serrilhado no estilo Obsidiana & Ouro, com barras conectoras progressivas entre `Baixar ━━━ Extrair ━━━ Aplicar` que preenchem em dourado e acendem em verde esmeralda ao conectar cada etapa.

---

## [2.0.4.0] - 2026-12-06

### Melhorado
* **Janela deslizante de 9 turnos na Evolução por turno (`dashboard_combates.py`):** o gráfico agora exibe no máximo 9 turnos simultâneos, mantendo todos os números de dano sempre legíveis; ao passar de 9 turnos, os turnos mais antigos saem automaticamente pela esquerda para dar espaço aos novos, mantendo o histórico completo salvo e o modo **Acumulado** somando desde o Turno 1.
* **Navegação por turnos no gráfico (`dashboard_combates.py`):** adicionados controles discretos no cabeçalho (`«` `-9`, `‹` `-1`, intervalo `T4–T12`, `›` `+1`, `»` `+9`) exibidos apenas em combates com mais de 9 turnos.
* **Política de versionamento (`vX.Y.Z.W`):** `Z` (implementações pequenas) vai de `0` até `99` (assim como `W`), incrementando `Y` ao ultrapassar `99`.

---

## [2.0.3.0] - 2026-12-06

### Adicionado
* **Nova tela de atualização (`janela_atualizacao.py`):** interface unificada no padrão visual Obsidiana & Ouro do Dashboard, com placa dourada `WDM`, transição de versão, indicador de 3 etapas (`Baixar → Extrair → Aplicar`), barra de progresso em tempo real (porcentagem, MB transferidos e velocidade) e tela de erro limpa com opção de tentar novamente.

### Melhorado
* **Atualização sem janela de terminal (`Wakfu Damage Meter.py`):** substituído o antigo diálogo de confirmação e a janela de prompt (CMD) durante a aplicação dos arquivos por execução silenciosa com reinício automático do aplicativo.

---

## [2.0.2.0] - 2026-12-06

### Adicionado
* **Atalho global da Dashboard (`Wakfu Damage Meter.py` + `janela_configuracoes.py`):** adicionado atalho global padrão **`ctrl+f11`** para abrir/focar a Dashboard diretamente de qualquer janela, com campo configurável e botão **Capturar** logo abaixo do atalho de click-through nas Configurações.

### Melhorado
* **Descrição do Click-through (`janela_configuracoes.py`):** adicionada descrição curta e direta (*"Trava o painel para clicar através dele no jogo."*) abaixo do título do atalho de click-through.

---

## [2.0.1.0] - 2026-12-06

### Adicionado
* **Linhas de Armadura e Vida na Evolução por turno (`dashboard_combates.py`):** o gráfico *Evolução por turno* da Dashboard agora exibe também a **Armadura gerada** (linha verde) e a **Vida / Cura realizada** (linha azul) do personagem selecionado, tanto no modo **Por turno** quanto no modo **Acumulado** — funcionando inclusive para combates já salvos no histórico.
* **Legenda interativa no gráfico (`dashboard_combates.py`):** clicar em qualquer item da legenda (`Equipe`, personagem selecionado, `Armadura` ou `Vida`) liga ou desliga a respectiva linha e recalcula automaticamente a escala vertical do gráfico.

---

## [2.0.0.7] - 2026-12-06

### Corrigido
* **Taxa de golpe crítico na Dashboard (`Wakfu Damage Meter.py`):** skills ativas/utilitárias que não causam crítico (buffs, movimentação e geração de recursos, como `Coração de Fogo`, `Quadramento` e `Princípio Valere` do Huppermago) deixaram de ser contabilizadas no denominador `casts_total` quando não produzem efeito direto de dano, cura ou armadura, preservando a precisão da margem de crítico (ex.: 100% CC).

---

## [2.0.0.6] - 2026-12-05

### Corrigido
* **Atribuição de estados entre turnos (`Wakfu Damage Meter.py`):** protegidos os estados reaplicados no início do turno inimigo (ex.: `Força Sábia` do Kilorf) contra sequestro por `last_turn_owner` de outro aliado (ex.: Eniripsa encerrando o turno logo antes), adicionando também validação por classe exclusiva (`CLASS_EXCLUSIVE_TAGS` para Kilorf, Sram e Beléfone).
* **Classificação do elemento `Luz` (`Wakfu Damage Meter.py`):** golpes logados pelo Wakfu no formato `(Luz) (<elemento da maior maestria>)` (como `Canino`, `Força Sábia`, `Contra-Ataque`, `Flamejante`, `Propagação`, `Drosera`, `Lúmen`, `Hemofilia` e `Distorção`) agora contabilizam sempre em **`Luz`**, evitando reportar percentuais inexistentes de `Terra`/`Fogo` em builds que não usam esses elementos.
* **Descarte de dano de bônus de turno (`Wakfu Damage Meter.py`):** o bônus de turno **`Braseiro`** e o estado **`Conflagração`** (provenientes da Linha do Tempo do Wakfu, e não da build do personagem) agora são interceptados e descartados completamente, preservando a precisão do dano, dos elementos e da contagem de lançamentos/críticos da build.
* **Ícone de `Fratura` para Kilorf (`skill_icons.json`):** adicionado override por classe em `_class_overrides` separando `Fratura` do **Kilorf** (`15` → `sp_6269.png`, ícone de *Quebra-Osso*) de `Fratura` do **Zobal** (`14` → `sp_3303.png`).

---

## [2.0.0.5] - 2026-12-04

### Adicionado
* **Botão `Verificar atualizações` em Configurações (`janela_configuracoes.py`):** permite verificar e instalar novas versões a qualquer momento sem precisar fechar e reabrir o aplicativo, exibindo feedback imediato logo abaixo do botão.

### Melhorado
* **Auto-updater instantâneo sem cache CDN (`Wakfu Damage Meter.py`):** consulta primeiro a API em tempo real do GitHub (eliminando o atraso de 3 a 5 minutos do cache CDN após o lançamento), mantendo `raw.githubusercontent.com` como fallback automático e exibindo o diálogo de confirmação sempre acima da janela de Configurações.

---

## [2.0.0.4] - 2026-12-04

### Melhorado
* **Dashboard em tela maximizada (`dashboard_combates.py`):** a Dashboard agora abre maximizada (`--start-maximized` + `SW_MAXIMIZE` via Win32) em vez de janela reduzida; clicar em **Dashboard** novamente enquanto ela já está aberta traz a janela de volta ao foco maximizada.
* **Overlays por baixo da Dashboard (`Wakfu Damage Meter.py` + `modo_monoconta.py`):** enquanto a janela da Dashboard estiver em primeiro plano, o Modo Padrão, o Modo Foco, a Barra Lateral de Equipe e as Configurações rebaixam automaticamente (`-topmost=False`) para nunca cobrir os botões da Dashboard, retornando ao topo assim que você voltar ao jogo ou fechar a Dashboard.

### Corrigido
* **Seleção de título e ícones de Chefe (`Wakfu Damage Meter.py` + `historico_combates.py`):**
  * Chefes Supremos e Chefes de Calabouço agora têm prioridade absoluta no título do combate (adds repetidos somando mais dano nunca mais roubam o título do Chefe), com desempate inteligente por **dano médio por exemplar** (`dano / qtd_exemplares`) para proteger também chefes inéditos fora do catálogo.
  * Catálogo offline PT-BR de Chefes ampliado com mais de **45 novos chefes oficiais** até o Wakfu `1.94` (incluindo *Patife*, *Lin Shi*, *Mihmol*, *Telob*, *Potofeu*, *Chão Mole*, *Hagën-Glass*, *Piktus*, *Flaxhid*, *Viktoria Franz Kenstein*, *Koko, o Nutt*, *Scorpisoteio*, *Crustacérebro*, *Khaang*, *Convolvula* e *Ignemikhal*).

---

## [2.0.0.3] - 2026-12-04

### Melhorado
* **Troca Automática Inteligente no Modo Foco (`AUTO`):** quando a lista **Heróis Monitorados** está vazia, o modo `AUTO` agora reconhece e acompanha automaticamente qualquer aliado jogador que agir no turno (salvando o recorde individual de cada personagem e ignorando monstros/inimigos IA), já funcionando imediatamente sem configuração prévia. Ao marcar personagens em **Heróis Monitorados**, a lista passa a atuar como filtro estrito (ideal para grupos de 6 jogadores).
* **Feedback mais claro na interface:** substituído o alerta `SEM HERÓIS` por `AGUARDANDO` antes da primeira luta e atualizada a descrição do modo automático em **Configurações**.

---

## [2.0.0.2] - 2026-12-04

### Adicionado
* **Adequação às diretrizes da Ankama (Aviso de Não-Afiliação):** adicionado rodapé legível (`>= 10px`) na **Dashboard Interativa** (`dashboard_combates.py`), na janela de **Configurações** (`janela_configuracoes.py`) e no `README.md` declarando explicitamente que o *Wakfu Damage Meter* é uma ferramenta não oficial sem vínculo com a Ankama.

### Alterado
* **Licença e Propriedade Intelectual (`README.md` e `icones_magias/LEIA-ME.txt`):** esclarecido que a licença **GNU GPLv3** cobre exclusivamente o código-fonte, que todos os ícones e marcas do Wakfu pertencem à **Ankama Games**, e creditada a obtenção dos ícones via repositório comunitário `Vertylo/wakassets`.
* **Apoio voluntário discreto (`README.md`):** removido o banner do topo e movido o link de apoio opcional para nota discreta no rodapé, reforçando que o app é 100% gratuito e sem recursos pagos.

---

## [2.0.0.1] - 2026-12-03

### Removido
* **Geração de planilhas Excel (`.xlsx`) e dependência `openpyxl`:** removidos o diálogo de faixa de nível pós-combate, o arquivo legado `historico_danos.json`, a exportação `Wakfu_Historico_De_Danos.xlsx` e a biblioteca `openpyxl` do executável/pacote — tornando o app mais leve e centralizando 100% do histórico e métricas na **Dashboard Interativa (SQLite)**.

### Alterado
* **Janela de Configurações (`janela_configuracoes.py`):** seção antiga de Excel substituída pelo bloco limpo **Dashboard e histórico** com acesso direto em 1 clique (**Abrir Dashboard**) e lista ampliada de Companheiros (IA).

---

## [2.0.0.0] - 2026-12-03

### Adicionado
* **Dashboard Interativa Pós-Combate (`dashboard_combates.py` + `historico_combates.py`):**
  * **Histórico local persistente em SQLite (`historico_combates.db`):** salva automaticamente até **100 combates recentes** (e combates **fixados** indefinidamente), registrando apenas aliados e invocações/clones sob o dono correto.
  * **Processo isolado sob demanda (`0% RAM` quando fechada):** abre como janela nativa limpa intitulada **`Dashboard`** com ciclo de vida acoplado ao aplicativo principal (fecha automaticamente junto com o Wakfu Damage Meter).
  * **Acesso em 1 clique:** botão **`Dashboard`** em amarelo brilhante no cabeçalho do Modo Padrão, na cápsula de hover (`Dashboard | ⚙ | ✕`) e menu de contexto do Modo Foco, e em *Abrir Dashboard* na Bandeja do Sistema.
  * **Design autoral Obsidiana & Ouro:** faixa tática unificada no topo (*Dano do grupo*, *Cura e armadura*, *Maior golpe*, *Turnos e críticos*), **Ranking de combatentes** em linhas limpas com elemento dominante destacado e alternador **`Origem | Elementos`** (Direto / Invocações / Indireto ou proporção visual dos elementos em 1 clique), gráfico de **Evolução por turno em Telemetria (Área + Linha Dourada)** com turno de pico (`T# ★`) em modos *Por turno* e *Acumulado*, e inspeção de **Feitiços / Alvos** com ícones oficiais.
  * **Ícones oficiais de Chefe de Calabouço e Chefe Supremo:** identificação automática via catálogo offline PT-BR exibindo os ícones oficiais do jogo na lista lateral e no título do combate.
  * **Filtros inteligentes e organização do histórico:** switch **`Ignorar Rolha de Poço`**, modal de **`Monstros ignorados`**, busca instantânea, filtros *Todos / Fixadas / PvM / PvP*, renomeação, fixação e switch discreto **`Excluir`** para seleção e exclusão múltipla com janela de confirmação.
* **Motor de Combate Calibrado (Guias 1.93 + Beléfone 1.94/1.94.1):**
  * Classificação precisa de **Elementos em `%`** (Hamilton somando exatamente `100%` por personagem) e **Origem do Dano** (`Direto`, `Invocações` e `Indireto`) para todas as 19 classes — incluindo calibração completa da **Beléfone 1.94** (*Hidrólise* conjuração = Direto; *Glifo Hidrólise* / *Glifo Nogdra* = Indireto; *Lúmen* = 100% Indireto de Luz; *Gãodra* = 100% Indireto reativo; demais feitiços = Direto com Colisões = Indireto).

### Corrigido
* **`BUG-005` (Glifo Hidrólise pós-turno):** prioriza o dono real do glifo ativo (`last_glyph_owner`) evitando roubo de dano entre aliados e eliminando skills fantasmas `"Efeito Indireto"`.
* **`BUG-006` e `BUG-011` (Ícones):** adicionados mapeamentos oficiais de `"Intoxicado"` (`st_poison_air.png`), `"Glifo Hidrólise"`, `"Glifo de Hidrólise"`, `"Glifo Nogdra"` e `"Nogdra"` (`sp_8649.png`) em `skill_icons.json`.
* **`BUG-007` (Título automático de Chefe):** prioriza inimigos iniciais do combate (`initial_enemies`) para que invocações/obstáculos como `Rocha` não substituam o nome do Chefe no histórico.
* **`BUG-008` (Retenção ao desafixar):** `set_pinned(id, False)` executa a poda automática de 100 lutas não fixadas imediatamente.
* **`BUG-009` (`Lúmen` como `Luz`):** feitiços explicitamente de Luz logados no formato `(Luz) (<elemento base>)` agora contabilizam corretamente no elemento **`Luz`**.
* **`BUG-010` (Catálogo de Chefes):** nomes curtos (`Sombra`, `Nox`, `Kali`) exigem igualdade exata, eliminando falsos positivos em nomes compostos.

---

## [1.7.4.0] - 2026-12-03

### Adicionado
* **Escala independente de 75% a 150% (passo de 5%) para todas as janelas de overlay:**
  * **Modo Foco — direita (`mono_scale_percent`):** Redimensiona em tempo real o painel de recorde, total, barra de progresso, cards de turno e ícones das magias sem perda de nitidez, mantendo o alinhamento na borda direita.
  * **Barra Lateral de Equipe — esquerda (`mono_party_rail_scale_percent`):** Redimensiona de forma totalmente independente os cards dos aliados e o texto de dano da aba vertical esquerda.
  * **Modo Padrão (`classic_scale_percent`):** Redimensiona proporcionalmente a barra de equipe, retratos, abas, fontes, clique/hit-test, cantos arredondados Win32 e painel Detalhes.
* **Controles adaptativos nas Configurações (`janela_configuracoes.py`):** Sliders dourados customizados com passo exato de `5%` e marcação discreta em `100%` — no **Modo Foco** exibe os 2 sliders independentes (*Modo Foco · direita* e *Barra Lateral · esquerda*), e no **Modo Padrão** exibe *Opacidade* + *Tamanho do Modo Padrão*.
* **Auditoria AST permanente em `tests/test_smoke.py`:** Verifica automaticamente os 3 módulos Python contra nomes/constantes indefinidos em cada CI e Release, além de testes das 3 escalas independentes.

---

## [1.7.3.1] - 2026-12-03

### Corrigido
* **Timer de animação da Barra Vertical Flutuante (`VerticalPartyRailOverlay`):** Corrigido nome da constante de intervalo (`MONO_ANIM_INTERVAL_MS` no lugar de `MONO_ANIM_TICK_MS`), que impedia silenciosamente o agendamento da animação deslizante de entrada/troca/recolhimento em combate real.
* **Limpeza completa ao iniciar nova luta (`on_new_fight_start`):** Limpa `_render_entries`, cancela recolhimentos pendentes e zera `_reveal_progress` imediatamente ao iniciar novo combate, evitando qualquer card fantasma da luta anterior.
* **Assentamento rápido do contador de dano (0% CPU):** Ajustada a curva de interpolação (`k_num = 18.0`) com tolerância proporcional para finalizar a animação em ~320 ms mesmo em golpes acima de `1M`.

---

## [1.7.3.0] - 2026-12-02

### Adicionado
* **Barra Vertical Flutuante de Equipe no Modo Foco (`VerticalPartyRailOverlay` em `modo_monoconta.py`):** Nova aba vertical discreta no canto esquerdo da tela com **fundo 100% transparente (opacidade 0%)** em RGBA 32-bit (`UpdateLayeredWindow`), exibindo apenas os cards arredondados dos aliados do combate (até 6 aliados: jogadores humanos + Companheiros marcados) com sombra suave e dano tabulado abaixo, `#1 MVP` com moldura e dano dourados e traço vertical dourado indicando o aliado focado.
* **Animações suaves sob demanda (`0% CPU` em repouso):** Entrada deslizante escalonada **de cima para baixo** ao iniciar o combate / ativar, recolhimento suave **de baixo para cima** ao fim da luta (tela livre fora de combate) e **troca simultânea deslizante de posição** em ordem decrescente sempre que um aliado ultrapassa outro em dano (com quem sobe passando à frente).
* **Ativação inteligente e interação completa:** Liga/desliga automaticamente junto com a **Troca Automática (Heróis)** e oferece sobrescrita rápida pelo menu de botão direito do Modo Foco (`☰ Ranking Vertical (Equipe): ON/OFF`). Clicar em qualquer card foca aquele aliado no Modo Foco (sem desligar o `AUTO`), arrastar salva a posição no JSON e o overlay obedece automaticamente ao Click-through (`Ctrl+F12`).

---

## [1.7.2.0] - 2026-12-02

### Alterado
* **Redesign completo da janela de Configurações (`janela_configuracoes.py`):** Nova interface dedicada em estilo **Minimalista Clean**, janela frameless escura (`884×650`) com os **4 cantos perfeitamente arredondados** (máscara Pillow 4× supersampled + transparência nativa), barra de título escura arrastável com engrenagem e botão fechar vetoriais (sem barra branca do Windows e sem botão na barra de tarefas).
* **Layout amplo em 2 colunas sem abas nem rolagem externa:** Todas as opções visíveis de uma vez, separadas por linhas divisórias finas (`1 px`) sem caixas aninhadas, seguindo hierarquia tipográfica limpa de 3 níveis e contraste WCAG AA.
* **Controles modernos customizados:** Controle segmentado conectado para **Modo Padrão (Equipe)** / **Modo Foco (Solo / Heróis)**, switches modernos em pílula, slider dourado customizado de opacidade, chips clicáveis de Heróis Monitorados com adição inline (`+ Adicionar`) e listas escuras recuadas com checkboxes vetoriais e barra de rolagem discreta automática.

### Adicionado
* **Captura interativa de atalho de Click-through:** Botão **Capturar** ao lado do campo de atalho — clique e pressione diretamente a combinação no teclado (com `Esc` para cancelar e salvamento imediato), mantendo também a edição manual via texto + `Enter`.
* **Cobertura automatizada em `tests/test_smoke.py`:** Novo teste de fumaça validando sintaxe, normalização de captura de atalho, hooks externos de sincronização de modo/Heróis e limpeza segura de traces ao fechar a janela.

---

## [1.7.1.1] - 2026-12-02

### Corrigido
* **Deduplicação em sessões Multi-Client (`FightState` — `BUG-001`):** Detecta automaticamente quando 2 ou mais clientes do Wakfu escrevem simultaneamente no mesmo `wakfu.log` (via `CREATION DU COMBAT` duplicado em ≤ 2 s ou `(fightId, fighter_id)` repetido em `[_FL_]`) e deduplica linhas idênticas dentro de uma janela de `600 ms` com cota exata `(N - 1)`, eliminando a duplicação de `2×` em dano, cura, armadura e hits `xN` sem afetar hits AoE legítimos nem sessões single-client.
* **Dano e status pós-fim de turno (`FightState` — `BUG-002`):** Adicionada `"Hemofilia"` (Sram) em `INDEPENDENT_TRIGGER_TAGS` com preservação do dono do turno recém-encerrado (`last_turn_owner`) e vínculo de glifos (`last_placed_glyph` via `GLYPH_RE`), corrigindo 100% da perda/roubo de dano de `Hemofilia` (inclusive a skill fantasma `Lambiaw` no Ecaflip) e recuperando o dano de fim de turno sem tag do Beléfone (`Glifo Hidrólise`).
* **Inimigos spawnados via `Invoca` (`FightState` — `BUG-004`):** `SUMMON_RE` agora protege inimigos já conhecidos em `enemy_entities`, `Rolha de Poço` e invocações do feitiço de treino `"Invocação"`, impedindo que inimigos spawnados no meio da luta sejam rebaixados para `summon_owner` e descartados como fogo amigo.
* **Invalidação de versão em `self.received` (`FightState` — `BUG-003`):** Incrementa `self.version` e atualiza `self.last_update_ts` sempre que `self.received` for atualizado, mesmo quando `caster is None`.

---

## [1.7.1.0] - 2026-12-01

### Adicionado
* **Troca Automática por Turno (Heróis) no Modo Foco:** Opção ligável/desligável (desligada por padrão) que alterna o painel automaticamente na primeira ação direta (feitiço, buff, ataque com arma ou invocação) de qualquer Herói marcado, preservando intacto o histórico de turnos de cada personagem durante toda a luta.
* **Filtro Dedicado de Heróis Monitorados (`mono_hero_chars`):** Lista salva no `wakfu_damage_meter_config.json` para evitar troca indevida em turnos de inimigos ou jogadores aleatórios em grupos de 6; com a lista vazia, o modo não troca automaticamente e exibe aviso para marcar seus Heróis.
* **Acesso Rápido e Configurações Sincronizadas:** Toggle rápido (`⇄ Troca Automática (Heróis): ON/OFF`) e submenu com checkboxes (`★ Heróis Monitorados (N) ▸`, sem fechar ao marcar múltiplos Heróis) no menu de botão direito, sincronizados em tempo real com a seção expansível nas Configurações (que também permite adicionar nomes manualmente antes do combate).
* **Selo Discreto `AUTO` e Recordes Individuais por Herói:** Badge `AUTO` no canto superior esquerdo do mini-card `RECORDE A BATER` (sem sobrepor o cadeado de click-through), baselines independentes por personagem durante o combate e salvamento automático dos recordes de todos os Heróis monitorados ao fim da luta.
* **Inspeção Manual Temporária:** Com a troca automática ligada, selecionar manualmente outro personagem no menu `👤 Personagem ▸` exibe esse personagem para consulta sem desligar o `AUTO`, retomando a troca apenas na próxima ação direta nova de um Herói marcado (`active_turn_actor_seq`).

### Alterado
* **Renomeação na Interface para `Modo Foco`:** Exibido como **Modo Foco (Solo / Heróis)** nas Configurações e **Alternar Modo (Padrão / Foco)** na Bandeja do Sistema, mantendo internamente `modo_monoconta.py` e `"display_mode": "monoconta"` no JSON para 100% de retrocompatibilidade.
* **Janela de Configurações Rolável:** Conteúdo das Configurações organizado com rolagem vertical externa para comportar a lista de Heróis sem cortes mesmo em telas 720p.

---

## [1.7.0.0] - 2026-12-01

### Adicionado
* **Modo Monoconta (`modo_monoconta.py`):** Novo modo de exibição independente e desacoplado do motor de leitura, com renderização RGBA 32-bit via Win32 `UpdateLayeredWindow` (fallback para Canvas), escala responsiva automática (720p a 4K) e animações sob demanda (`0% CPU` em repouso).
* **Rastreamento de habilidades e alvos (`FightState`):** Registro por turno de `skill_damage`, `skill_hits` e `target_damage`, alimentando o cabeçalho do Modo Monoconta (`Em 1 alvo · N alvos`, delta flutuante e total acumulado).
* **Sistema de Recorde Pessoal (`RECORDE A BATER`):** Meta individual por personagem salva em `wakfu_damage_meter_config.json`, barra de progresso gradiente, percentual e opção de zerar o recorde pelo menu de contexto.
* **Cards de Turno em Linha Única:** Até 3 turnos visíveis (atual + 2 anteriores) com cores por turno (T1–T5), resumo de dano do turno e maior dano em 1 alvo, ícones quadrados com moldura dourada em linha única horizontal (sem quebra de linha), selo `xN` e dano compacto (`702K`, `1.42M`).
* **Pacote Oficial de Ícones Wakfu 1.94 PT-BR (`skill_icons.json` + `icones_magias/`):** 960 PNGs cobrindo as 19 classes, inatos ativos, invocações, bombas, armadilhas, estados indiretos e sublimações, com `_class_overrides` por `breed_id` para desambiguar nomes repetidos entre classes.
* **Ícone nativo na Bandeja do Sistema (`Win32TrayIcon`):** Implementado via Win32 `ctypes` (zero dependências externas), com menu de botão direito (*Configurações*, *Alternar Modo*, *Alternar Click-through* e *Fechar*), duplo clique para Configurações, restauração ao reiniciar `explorer.exe` e remoção limpa ao encerrar.
* **Ataques com Arma e Sublimações Reflexivas (`FightState`):** Suporte a `WEAPON_ATTACK_RE` (`Ataque com Arma`) separado do último feitiço e `REFLECT_DAMAGE_TAGS` (*Casco*, *Represália*, *Espinhos*, *Contra-Ataque* e *Postura de Contra-ataque*) no turno inimigo.

### Alterado
* **Gerenciador de Atalho Global em 3 camadas (`CustomHotkeyManager`):** Win32 `RegisterHotKey` (`MOD_NOREPEAT`) em thread dedicada + fallback `GetAsyncKeyState` + fallback `keyboard`, com debounce de `300 ms`.
* **Exibição exclusiva na Bandeja do Sistema:** Botão da barra de tarefas removido em ambos os modos (`WS_EX_TOOLWINDOW` em todas as janelas).
* **Ocultação automática fora de combate no Modo Monoconta:** Ao encerrar a luta, os cards de skills somem e a janela encolhe para o cabeçalho superior com fade de `45%`; ao iniciar nova luta, o contador zera, a opacidade volta para `100%` e os cards reaparecem.
* **Seleção estritamente manual no Modo Monoconta:** Removida qualquer troca automática de personagem; seleção rápida via menu de botão direito (`👤 Personagem ▸`) e dropdown `▼` nas Configurações.
* **Opacidade independente por modo:** Modo Monoconta gerencia sua própria opacidade (`100%` / `45%`) sem alterar `classic_opacity_percent` do Modo Padrão.
* **Menus flutuantes customizados (`-topmost`):** Menu de contexto, submenu de personagens e dropdown `▼` implementados com `Toplevel` próprio (sem `tk.Menu`/`tk.Menubutton`) e pausa automática de `lift()` enquanto abertos.
* **Ícones vetoriais no hover:** Botões de Configurações e Fechar no Modo Monoconta desenhados vetorialmente em 4× supersampling (sem depender de glifos de fonte) à esquerda do card de recorde.
* **Padronização do arquivo principal:** Script principal consolidado permanentemente como `Wakfu Damage Meter.py` para build via `forja.bat`.

### Corrigido
* **Processo zumbi ao fechar:** `WM_DELETE_WINDOW` registrado em todas as janelas e `_quit_app()` protegido com `try/finally: os._exit(0)` + limpeza de GDI e bandeja.
* **Conflito Win32 64-bit entre threads (`CustomHotkeyManager` / `Win32TrayIcon`):** Ponteiros de structs padronizados para `c_void_p` e `argtypes`/`restype` explícitos em todas as chamadas de handles 64-bit.
* **Unificação de linhas extras de dano e selo `xN` (`FightState`):** `IGNORED_TAGS` e `IGNORED_TAG_PATTERNS_RE` impedem divisão indevida de dano (Armadura, Colisão, Ricochete, Ponto Fraco, Runa Consumida etc.), preservando `INDEPENDENT_TRIGGER_TAGS` e contando `skill_hits` 1 vez por lançamento direto (`_cast_seq`).
* **Sincronização de Configurações e Auto-Updater:** Configurações sincronizam ao alternar modo pela Bandeja; `_is_newer_version` remove prefixos `v`/`V` antes da comparação semver.

---

## [1.6.0.48 a 1.6.0.52] - Motor de Combate e Modo Padrão

* **Cabeçalho do Modo Padrão:** Aba `Recebido` removida da UI (rastreamento mantido internamente no `FightState`); abas ativas padronizadas em **Dano**, **Cura** e **Armadura**, com ordenação dinâmica por ranking (MVP à esquerda) e auto-scroll de 5 linhas no painel de **Detalhes**.
* **Controle de Excel:** Opção `excel_enabled` nas Configurações para desativar diálogo pós-combate e geração de `.xlsx`; suporte a dano `0` no Modo Manual do Excel.
* **Estabilidade do Parser (`FightState`):**
  * Detecção de nova luta via `fightId` inédito em `[_FL_]` mesmo sem `CREATION DU COMBAT`; controle FIFO de `ended_fight_ids` (`MAX_ENDED_FIGHT_IDS = 500`).
  * Vínculo de invocações controladas pelo jogador (`isControlledByAI=false`, breed fora de `CLASS_MAP`) e proteção contra ondas de monstros em Fendas Dimensionais.
  * `Stasis` em `IGNORED_TAGS`, `Artefato de Stasis` em `ENVIRONMENTAL_DAMAGE_TAGS`, `Conflagração` em `UNTAGGED_TARGET_DOTS` com limpeza em `LEAVE_BATTLE_RE`, `Flamejante` em `SELF_OWNED_EFFECTS`, filtro de obstáculos `OWNED_OBJECT_RE` (`[Dono] Objeto`) e atribuição de cura própria pós-turno inimigo.

---

## [1.6.0.40 a 1.6.0.46] - Classes, Leitura Passiva e Excel

* **Mapeamento Oficial de Classes (`CLASS_MAP`):** IDs calibrados (`15` Kilorf, `16` Steamer, `18` Eliotrope, `19` Huppermago, `20` Beléfone), `CONFIG_SCHEMA_VERSION = 4`, proibição de cache em avatares fallback e imunidade a clones do Zobal (`14`), Dublê do Sram (`4`) e Bombas do Ladino (`13`).
* **Leitura Passiva Resiliente (`LogTailer`):** Abertura binária compartilhada (`FILE_SHARE_DELETE`), detecção de rotação por `st_ino`, buffer de linhas parciais, varredura binária rápida de `[_FL_]` e reagendamento garantido via `try...finally` no `_refresh_loop`.
* **Planilha Excel (`openpyxl`):** Limite FIFO de 30 lutas por nível (`MAX_FIGHTS_PER_LEVEL = 30`), gravação atômica (`~temp_*` + `os.replace`), modo automático (participação ≥ 10%) ou seleção manual, e gráficos OOXML com tipografia `Segoe UI`.