Changelog — Wakfu Damage Meter

[1.7.0.0] - 2026-12-01

Adicionado

Modo Monoconta (modo_monoconta.py): Novo modo de exibição independente e desacoplado do motor de leitura, com renderização RGBA 32-bit e transparência real por pixel via Win32 UpdateLayeredWindow (com fallback para Canvas), escala responsiva automática (720p, 900p, 1080p, 1440p e 4K) e animações sob demanda (0% de uso de CPU em repouso).
Rastreamento detalhado de habilidades e alvos (FightState): Adicionado registro por turno de dano por feitiço (skill_damage), contagem de lançamentos/disparos (skill_hits) e dano por alvo (target_damage), alimentando o cabeçalho do Modo Monoconta ("Em 1 alvo · N alvos", delta flutuante e total acumulado).
Sistema de Recorde Pessoal (RECORDE A BATER): Mini-card no canto superior direito com meta individual por personagem salva localmente no wakfu_damage_meter_config.json, barra de progresso gradiente, percentual atingido e opção de zerar o recorde pelo menu de contexto.
Cards de Turno em Linha Única: Exibição dos até 3 turnos mais recentes (turno atual + 2 anteriores) com identificação visual por cor (T1–T5), resumo de dano do turno e maior dano em 1 alvo, ícones quadrados com moldura dourada em linha única horizontal sem quebra de linha, selo xN e dano compacto (ex.: 702K, 1.42M).
Pacote Oficial de Ícones Wakfu 1.94 PT-BR (skill_icons.json + icones_magias/): 960 ícones em PNG cobrindo todas as 19 classes jogáveis, inatos ativos, invocações, bombas, armadilhas, estados de dano indireto e sublimações, com suporte a _class_overrides por breed_id para desambiguar magias com o mesmo nome entre classes diferentes.
Ícone nativo na Bandeja do Sistema (Win32TrayIcon): Ícone dedicado na área de notificação do Windows via Win32 ctypes (zero dependências externas), com menu de botão direito (Configurações, Alternar Modo, Alternar Click-through e Fechar), duplo clique para abrir Configurações, restauração automática ao reiniciar o explorer.exe e remoção limpa ao encerrar.
Reconhecimento de Ataques com Arma e Sublimações Reflexivas (FightState): Adicionado suporte a ataques com arma (WEAPON_ATTACK_RE -> "Ataque com Arma") separados do último feitiço lançado e atribuição correta de danos reflexivos no turno inimigo (REFLECT_DAMAGE_TAGS: Casco, Represália, Espinhos, Contra-Ataque e Postura de Contra-ataque).

Alterado

Gerenciador de Atalho Global em 3 camadas (CustomHotkeyManager): Substituído o hook simples por Win32 RegisterHotKey nativo (com MOD_NOREPEAT) em thread dedicada + fallback por GetAsyncKeyState + fallback keyboard, com debounce de 300 ms, eliminando travamentos de tecla presa e falhas de click-through.
Exibição exclusiva na Bandeja do Sistema: Removido o botão do aplicativo da barra de tarefas do Windows tanto no Modo Padrão quanto no Modo Monoconta (WS_EX_TOOLWINDOW aplicado em todas as janelas), mantendo o controle centralizado ao lado do relógio.
Ocultação automática dos cards fora de combate no Modo Monoconta: Ao encerrar uma luta (ou ao abrir fora de combate com personagem já selecionado), os cards de skills são ocultados e a janela encolhe para exibir apenas o cabeçalho superior com fade de 45%. Ao iniciar nova luta, o contador zera, a opacidade volta para 100% e os cards reaparecem conforme os turnos acontecem.
Seleção manual e rápida de personagem no Modo Monoconta: Seleção de personagem monitorado tornada estritamente manual (sem troca automática no meio da luta), com troca rápida via menu de botão direito (👤 Personagem ▸) e dropdown ▼ nas Configurações separados entre "Em Combate" e "Outros Conhecidos".
Opacidade independente por modo: No Modo Monoconta, a opacidade é gerenciada automaticamente (100% em combate / 45% em repouso) sem sobrescrever nem afetar a opacidade configurada do Modo Padrão.
Menus flutuantes customizados (-topmost): Menu de botão direito do Modo Monoconta, submenu de personagens e dropdown ▼ das Configurações reescritos como janelas flutuantes próprias para permanecerem sempre acima do overlay e das Configurações sem conflitar com o loop de lift().
Padronização do arquivo principal: Script principal consolidado permanentemente como "Wakfu Damage Meter.py" para compilação direta via forja.bat.

Corrigido

Processo permanecendo aberto em segundo plano ao fechar: Registrado handler WM_DELETE_WINDOW em todas as janelas (Modo Padrão e Modo Monoconta) e blindado _quit_app() com try/finally + os._exit(0) e limpeza dos handles GDI e do ícone da bandeja.
Conflito Win32 64-bit entre threads (CustomHotkeyManager / Win32TrayIcon): Padronizados os ponteiros de estruturas Win32 para c_void_p e declarados argtypes/restype explícitos em todas as chamadas de handles 64-bit (GetMessageW, Shell_NotifyIconW, GetAncestor, GetParent, CreateRoundRectRgn, SetWindowRgn, CreateFileW, CreateMutexW, PostThreadMessageW e foco de janela), evitando perda do atalho global e truncamento de HWND/HRGN.
Unificação de linhas extras de dano no mesmo feitiço e contagem xN (FightState): Adicionados IGNORED_TAGS e IGNORED_TAG_PATTERNS_RE para impedir divisão indevida de dano em tags extras (Armadura, Colisão, Ricochete, Ponto Fraco, Runa Consumida, bônus posicionais etc.) preservando gatilhos independentes (INDEPENDENT_TRIGGER_TAGS como Ruptura Violenta, Hemorragia, bombas e armadilhas), além de contabilizar skill_hits apenas uma vez por lançamento direto (_cast_seq) para evitar selos x2/x3 falsos em um único cast.
Sobreposição de controles no cabeçalho e sincronização de Configurações: Botões de hover (⚙ / ✕) do Modo Monoconta reposicionados à esquerda do card "RECORDE A BATER" em cápsula própria; janela de Configurações sincronizada em tempo real ao alternar o modo pela Bandeja; eliminado flash escuro ao iniciar diretamente no Modo Monoconta.
Comparação de versão no Auto-Updater (_is_newer_version): Corrigido o tratamento de prefixos "v"/"V" na leitura de versão para evitar falso positivo de atualização quando a versão remota equivale à atual.

[1.6.0.54] - 2026-12-01

Alterado

Redesign Fiel do Modo Monoconta (modo_monoconta.py / MonoAccountOverlay): Reconstrução visual completa baseada no overlay de referência, adicionando mini-card "RECORDE A BATER" no canto superior direito, delta flutuante (+dano) acima do total acumulado, resumo "Em 1 alvo · N alvos", barra de progresso gradiente com alerta pulsante "RECORDE EM PERIGO / FALTAM APENAS X !" e "NOVO RECORDE !", cards de turno alinhados à direita com largura dinâmica e borda lateral luminosa na cor do badge (T1 dourado, T2 ciano, T3 violeta, T4 esmeralda, T5 coral), cabeçalho com "1 alvo : X" e linha horizontal única de ícones quadrados com moldura dourada, selo de acertos (×N) e dano compacto abaixo de cada ícone sem quebra de linha.

Adicionado

Rastreamento de Acertos e Alvo Único no Motor (FightState.skill_hits / FightState.target_damage): Contabilização passiva de quantidade de acertos por magia/turno e dano por alvo para alimentar o selo ×N e as métricas de alvo único do Modo Monoconta mantendo 100% de paridade no motor principal.

Persistência de Recordes Pessoais (mono_records em wakfu_damage_meter_config.json): Salvamento automático do maior dano por personagem em JSON local, com opção de zerar o recorde do personagem atual no menu de contexto do Modo Monoconta.

[1.6.0.53] - 2026-12-01

Adicionado

Modo Monoconta Isolado (modo_monoconta.py / MonoAccountOverlay / SkillIconManager): Novo overlay independente no canto superior direito (frameless, always-on-top, fundo transparente e click-through), exibindo o dano total acumulado do combate no topo e cards escuros arredondados empilhados por turno (mais recente no topo empurrando os antigos para baixo), com grade horizontal de ícones de magias (até 5 por linha), agrupamento de magias repetidas, ordenação dinâmica animada do maior para o menor dano, rolagem numérica suave e fade automático fora de combate mantendo o último resultado visível.

Mapeamento Local de Ícones em PT-BR (skill_icons.json / icones_magias/): Sistema 100% local baseado em JSON e pasta de imagens com recarga automática sem reiniciar o app, suporte a imagem padrão de fallback (_fallback) e geração procedural de reserva para habilidades não mapeadas.

Rastreamento por Magia no Motor (FightState.skill_damage): Estrutura agrupada por personagem, turno e habilidade em PT-BR alimentada diretamente pela leitura passiva existente (incluindo normalização de variantes com "!" e atribuição de danos indiretos/DoTs como Conflagração no turno correto).

Alternância de Modo nas Configurações (OverlayApp._open_settings / _set_display_mode): Seletor entre Modo Padrão (Equipe) e Modo Monoconta com escolha do personagem monitorado (Automático ou manual), menu de contexto rápido e persistência das preferências e posição em JSON.

[1.6.0.52] - 2026-11-30

Removido

Aba "Recebido" da Interface (TAB_COORDS / _on_canvas_click / _current_source): Remoção da aba de dano recebido do cabeçalho do overlay para simplificar a barra superior (Dano, Cura e Armadura), preservando integralmente o rastreamento interno no motor FightState para o funcionamento de mecânicas dependentes (como armadura reativa e Contra-Ataque).

Alterado

Rebalanceamento do Cabeçalho (_build_unified_ui / _update_bar / _on_canvas_click): Redistribuição simétrica das posições visuais e zonas de clique entre Dano, Cura, Armadura, Passado, Detalhes e os ícones de Configurações e Fechar.
----
[1.6.0.51] - 2026-11-30

Corrigido

Auto-Scroll no Painel de Detalhes (details_auto_scroll / _update_bar / _on_mousewheel): O painel de estatísticas por turno passa a rolar automaticamente para os 5 turnos mais recentes conforme o combate avança além do turno 5, pausando quando o usuário rola manualmente para cima e retomando automaticamente ao voltar ao fim da lista, trocar de personagem/aba ou iniciar uma nova luta.

Alinhamento de 5 Linhas e Corte de Bordas (DETAILS_ROW_HEIGHT = 28 / DETAILS_VISIBLE_ROWS = 5): Ajuste da janela visível para 140 px exatos (y = 65..205), passo de rolagem sincronizado com a altura da linha e descarte de linhas fora de [list_start_y, list_end_y] para evitar corte parcial no topo e no rodapé do painel.

[1.6.0.50] - 2026-11-30

Alterado

Aba Principal Renomeada para "Dano" (TAB_COORDS / mode_var / _on_canvas_click): Substituição do rótulo "Causado" por "Dano" na barra superior do overlay.

Ordenação Dinâmica por Ranking (_get_ranked_display_order / _update_bar / _on_canvas_click): Os cards de personagens passam a ser reordenados automaticamente em tempo real da esquerda para a direita em ordem decrescente de desempenho (1º colocado / MVP na extremidade esquerda, seguido pelo 2º, 3º e demais), com desempate alfabético estável e sincronização exata de clique para abertura do painel de Detalhes.

[1.6.0.49] - 2026-11-30

Adicionado

Opção para Desabilitar Planilha Excel e Janela Pós-Combate (Configurações / excel_enabled): Nova caixa de seleção "Gerar planilha Excel e abrir janela ao fim do combate" persistida em wakfu_damage_meter_config.json (ativa por padrão). Quando desmarcada, desativa a exibição do diálogo "Gravar Combate" ao término das lutas, bloqueia a geração do arquivo .xlsx e desabilita visualmente os controles da seção Excel nas Configurações.

[1.6.0.48] - 2026-11-30

Corrigido

Entrada em Nova Luta sem CREATION DU COMBAT (FightState.process_line): Detecção automática de novo combate via fightId inédito nas linhas [_FL_] quando o estado anterior já foi encerrado (fight_ended=True), evitando travamento ao entrar em combates de aliados em calabouços. O encerramento via "O combate terminou" também registra o current_fight_id em ended_fight_ids para bloquear reaberturas por linhas atrasadas.

Invocações Controladas pelo Jogador ([_FL_] e SUMMON_RE): Invocações com isControlledByAI=false e breed fora de CLASS_MAP criadas durante o turno do jogador (ex.: Osamodas, Sadida e Steamer) passam a ser vinculadas diretamente em summon_owner, e a guarda de SUMMON_RE protege exclusivamente clones de mesmo nome, whitelist e jogadores com classe confirmada em CLASS_MAP.

Colisão de Tag Elemental Stasis (IGNORED_TAGS): Inclusão de "Stasis" em IGNORED_TAGS, impedindo que a aplicação do estado Stasis (Nív. X) por um Steamer redirecione danos elementais (Stasis) de outros jogadores na mesma luta.

Atribuição de Cura Própria Pós-Turno Inimigo (PV_RE): Curas recebidas por aliados (como Poção de Kernuros) quando o current_caster está vazio ou ainda aponta para o inimigo do turno anterior passam a ser creditadas ao próprio alvo aliado resolvido, preservando curas de aliado em aliado e ignorando curas inimigas.

Contagem de Turnos em Rodadas Apenas com Flamejante (PV_RE): O primeiro disparo de efeitos próprios de início de turno (SELF_OWNED_EFFECTS) sem jogador ativo no turno passa a assumir active_turn_owner e consumir awaiting_new_turn_for, evitando o empilhamento de múltiplos turnos passados em um único índice no painel de Detalhes.

Isolamento de Dano Ambiental da Falha Dimensional (ENVIRONMENTAL_DAMAGE_TAGS): Danos com a tag Artefato de Stasis deixam de inflar o DPS do jogador ativo, mantendo intacta a contabilização na aba Recebido.

DoTs Sem Tag na Virada de Turno (UNTAGGED_TARGET_DOTS e LEAVE_BATTLE_RE): Rastreamento por alvo do estado Conflagração (Braseiro) para recuperar o dano cromático (Luz) disparado no início do turno inimigo após TURN_END_RE, com descarte de autodanos inimigos (Neutro) e limpeza automática da fila quando o alvo abandona a batalha.

Vazamento de Obstáculos Destrutíveis (OWNED_OBJECT_RE): Estruturas no formato [Dono] Objeto (como [Smagabola Sussurrado] Rocha) deixam de ser inseridas em received e characters, mantendo o dano causado pelos jogadores contra obstáculos inimigos.

Modo Manual do Excel com Dano Zero (_add_or_merge_fight_record e _load_history_db): Permissão para gravar, recarregar e exportar lutas em que os personagens marcados manualmente no Modo Manual tenham causado 0 de dano, mantendo o descarte de lutas vazias no Modo Automático.

Alterado

Controle de Memória de Combates Encerrados (MAX_ENDED_FIGHT_IDS = 500): Substituição do acúmulo ilimitado em ended_fight_ids por controle FIFO limitado aos 500 combates mais recentes.

Padronização Win32 no Foco Pós-Combate (_force_window_focus): Uso do auxiliar _get_top_hwnd com verificação de HWND válido no diálogo de gravação de combate.

[1.6.0.47] - 2026-11-30

Corrigido

Contabilização de Turnos em Fendas Dimensionais e Combates por Ondas (FightState.process_line): Restrição do vínculo direto de entidades [_FL_] em summon_owner apenas para clones da mesma classe controlados por IA (breed in CLASS_MAP), evitando que monstros de ondas subsequentes que entram no combate durante o turno do jogador sejam classificados como invocações aliadas e bloqueados pelo filtro de fogo amigo.

Dicionário de Bombas do Ladino (ROUBLARD_BOMBS): Inclusão dos nomes PT-BR Bomba Imolante e Bomba Ofuscante.

[1.6.0.46] - 2026-11-29

Corrigido

Congelamento em Lutas Longas (FightState e LogTailer): Correção na captura de current_fight_id para personagens já salvos em cache, impedindo que o encerramento de combates paralelos de outros jogadores congele o medidor, e implementação de leitura binária compartilhada (FILE_SHARE_DELETE) com detecção de rotação por identidade de arquivo no disco (st_ino) e buffer de linhas parciais para atravessar rollovers do wakfu.log sem perda de dados.

Continuidade do Loop de Atualização (_refresh_loop): Garantia de reagendamento contínuo da interface via bloco try...finally, evitando interrupção da atualização visual após exceções transitórias da API Win32.

[1.6.0.45] - 2026-11-29

Alterado

Identificação de Causadores de Dano por Combate (_select_excel_combat_chars): O cálculo de participação de dano passou a ser executado antes de salvar a luta na planilha, avaliando o desempenho dentro de cada combate individual em vez do total acumulado da aba.

Adicionado

Seleção Manual de Personagens na Planilha Excel: Nova opção nas Configurações ("Selecionar manualmente") com lista rolável de personagens e campo de inclusão que desativa a identificação automática e exporta exclusivamente os nomes marcados pelo usuário.

[1.6.0.44] - 2026-11-27

Corrigido

Visibilidade Única na Barra de Tarefas (_get_top_hwnd e _set_taskbar_visibility): Uso de GetAncestor(GA_ROOT) e transição Win32 completa (SW_HIDE -> SetWindowLongW -> SW_SHOWNA) para forçar 
o registro de self.root com WS_EX_APPWINDOW na barra de tarefas do Windows 11, combinando transient(self.root) 
e WS_EX_TOOLWINDOW em todas as camadas auxiliares e diálogos secundários para impedir tanto o desaparecimento quanto a duplicação de ícones.

[1.6.0.43] - 2026-11-27

Corrigido

Múltiplas Janelas na Barra de Tarefas (_set_taskbar_visibility): Aplicação da flag Win32 WS_EX_TOOLWINDOW (com remoção de WS_EX_APPWINDOW) nas camadas auxiliares do overlay (bg_window, details_root, details_bg) 
e nos diálogos secundários (Configurações, Gravar Combate e Auto-Updater), garantindo a exibição de apenas um único ícone do aplicativo na barra de tarefas mesmo após expandir Detalhes ou alternar o modo Click-Through.

[1.6.0.42] - 2026-11-27

Adicionado
Suporte à Classe Beléfone (CLASS_MAP): Registo oficial do ID interno AvatarBreed 20 para a classe Beléfone com reconhecimento automático do retrato Belefone.png na pasta avatares.

[1.6.0.42] - 2026-11-27

Adicionado Suporte à Classe Beléfone (CLASS_MAP): Registo oficial do ID interno AvatarBreed 20 para a classe Beléfone com reconhecimento automático do retrato Belefone.png na pasta avatares.

[1.6.0.40] - 2026-11-14 

Corrigido

Mapeamento Oficial de Classes (CLASS_MAP): Calibragem definitiva dos IDs internos (AvatarBreed) do motor do Wakfu para as classes Kilorf/Ouginak (15), Steamer (16), Eliotrope (17/18) e Huppermago (19). Corrige o problema em que o Eliotrope exibia o retrato do Huppermago e o Huppermago não tinha seu avatar carregado na interface.

Blindagem de Cache de Avatares (_get_avatar): Proibição do armazenamento em cache de avatares fallback (quadrados coloridos com a letra inicial). Garante que o retrato oficial da classe substitua imediatamente o ícone provisório assim que a classe do combatente for identificada no log.

Imunidade do Zobal ao Invocar Clones: Proteção completa na leitura de linhas [_FL_] e SUMMON_RE para impedir que jogadores reais cujo clone compartilha o mesmo nome do conjurador (ex: feitiço Carnaval do Zobal) sejam reclassificados como Inteligência Artificial (isControlledByAI=true) ou removidos da barra ativa durante o combate.

Alterado

Atualização de Schema de Configuração (CONFIG_SCHEMA_VERSION = 4): Limpeza automática de caches antigos de classes salvos no arquivo wakfu_damage_meter_config.json para evitar conflitos com IDs de versões anteriores.

[1.6.0.35 a 1.6.0.39] - Estabilidade, Foco Nativo e Gravação Atômica

Adicionado

Foco Nativo Automático no Pós-Combate: Integração com a API Win32 (AttachThreadInput e SetForegroundWindow) para contornar o bloqueio de foco do Windows. Ao encerrar uma luta, a janela de registro de nível ganha foco imediato na caixa de texto, permitindo digitar o nível e pressionar Enter diretamente.

Varredura Binária Rápida de Logs (_fast_binary_fl_scan): Leitura otimizada em blocos binários nos arquivos wakfu.log e backups rotacionados para identificar classes de personagens instantaneamente na abertura do aplicativo.

Alterado

Fluxo de Exportação 100% Automático: Remoção do botão de exportação manual nas Configurações, consolidando a gravação automática em segundo plano logo após o término de cada combate.

Salvamento Atômico de Planilhas Excel: A exportação para .xlsx passou a gravar primeiro em um arquivo temporário (~temp_Wakfu_Historico_De_Danos.xlsx) e realizar a substituição atômica via os.replace, prevenindo corrupção de arquivos.

Corrigido

Compatibilidade com OpenPyXL Recente: Remoção de chamadas obsoletas de largura de coluna que geravam AttributeError em versões novas da biblioteca openpyxl.

[1.6.0.30 a 1.6.0.34] - Motor FIFO e Padronização Gráfica OOXML

Adicionado

Fila FIFO de Histórico por Nível (MAX_FIGHTS_PER_LEVEL = 30): Limite automático que retém as 30 lutas mais recentes de cada faixa de nível, descartando registros antigos para manter a leitura dos gráficos limpa e evitar crescimento infinito de memória.

Injeção Direta de OOXML (DrawingML) nos Gráficos: Customização da árvore XML dos gráficos de Linha e de Barras no Excel (_inject_chart_font_xml), forçando tipografia Segoe UI Negrito em tamanhos legíveis (12pt a 15pt) e legendas centralizadas no topo, garantindo compatibilidade visual tanto no Microsoft Excel quanto no LibreOffice Calc.

Destaques Visuais na Planilha: Marcação automática em dourado para o maior dano de cada combate (MVP) e em verde para o recorde pessoal de cada personagem naquela faixa de nível.

[1.6.0.20 a 1.6.0.29] - Mecanismos de Classe, Isolamento de Fogo Amigo e Nova UI

Adicionado

Roteamento de Invocações (summon_owner): Vinculação automática do dano causado por Bombas do Ladino (ROUBLARD_BOMBS), Dublê do Sram (SRAM_DOUBLES), Clones do Zobal (ZOBAL_CLONES), glifos e efeitos próprios (Flamejante, Tetatoxina, Contra-Ataque) diretamente ao personagem conjurador.

Filtro de Fogo Amigo: Bloqueio matemático que impede que danos colaterais em área causados por aliados contra outros aliados ou invocações aliadas inflem o contador de Dano Causado.

Aba de Armadura, Modo Passado e Painel de Detalhes: Inclusão do rastreamento de Armadura concedida, botão Passado para consultar os dados consolidados da luta anterior e painel expansível com estatísticas turno a turno.

Sistema de Auto-Update: Verificação assíncrona de novas versões via GitHub com download e atualização automatizados.

Alterado

Interface Unificada em Cards: Redesenho da barra principal com cartões de personagens, retratos de classes e destaque dourado para o jogador de maior desempenho (MVP).

[1.3.0] - Motor Dinâmico de Autoria e Relatórios

Adicionado

Novo Motor Dinâmico de Autoria: Implementação de um sistema que lê o log em tempo real para atribuir corretamente o dano de Venenos, Glifos, Armadilhas e Estados ao personagem que os conjurou, corrigindo discrepâncias no cálculo de DPS.

Rastreador de Acertos Críticos: Adição de cartão estatístico na vista de Turnos para calcular a Taxa de Crítico exata por personagem durante o combate.

Exportação de Relatórios: Funcionalidade no menu superior para exportar resumos de combate em formato .txt, adaptando-se dinamicamente ao modo ativo (Dano, Cura ou Armadura) e detalhando Total, Média, Turno de Pico e Taxa de Crítico do grupo.

Alterado

Otimização do Executável: Isolamento da compilação do pacote em ambiente virtual, reduzindo drasticamente o tamanho final do arquivo para download.

Corrigido

Reset de Combate: O botão de Reiniciar Histórico passou a atuar como uma limpeza instantânea da interface e da memória, eliminando a necessidade de recarregar todo o arquivo de log anterior.

[1.2.9b] - Hotfix: Botão de Reset

Corrigido

Comportamento do Reset de Combate: Ajustado o botão "Reiniciar o Histórico do Combate". Anteriormente, acioná-lo forçava o aplicativo a reabrir o arquivo .log e reler todo o histórico de batalhas passadas desde a primeira linha. Passou a zerar os dados da interface e a memória da luta atual instantaneamente, aguardando apenas novos eventos.

[1.2.7b] - Hotfix: Botão de Salvar e Seleção Temporária

Adicionado

Botão de Salvar Permanente: Adicionado botão ao lado dos nomes na "Luta Atual" para promover um personagem permanentemente para a Biblioteca caso o jogador deseje.

Alterado

Comportamento de Seleção na Luta Atual: Marcar a caixa de seleção de um monstro ou NPC na "Luta Atual" deixou de movê-lo permanentemente para a Biblioteca, mantendo o rastreamento apenas até o início do próximo combate.

[1.2.7] - Biblioteca de Personagens (Party Roster)

Adicionado

Biblioteca de Personagens (Party Roster): Recurso voltado para jogadores com múltiplas contas ou composição variável, permitindo predefinir e salvar uma lista de nomes nas Configurações antes do combate começar.

Permanência de Nomes: Personagens desmarcados permanecem salvos na Biblioteca para facilitar a alternância entre lutas sem precisar aguardar uma nova ação no log.

Exclusão Manual: Adicionado botão para remover nomes indesejados definitivamente da Biblioteca, com destaque dourado para personagens cadastrados.

[1.2.6a] - Hotfix: Ordenação e Limpeza da Lista

Alterado

Ordenação Inteligente: A lista de seleção de personagens nas Configurações passou a se reorganizar dinamicamente, fixando os personagens salvos no topo em ordem alfabética e agrupando NPCs e monstros temporários na parte inferior.

Corrigido

Limpeza de Entidades Antigas: Resolvido o problema em que monstros de lutas anteriores não desapareciam da lista caso o executável antigo estivesse retido em cache.

[1.2.6] - Performance e Qualidade de Vida

Adicionado

Filtro Inteligente de Fim de Luta: Implementado o gatilho inicial para limpeza automática de NPCs e monstros desmarcados da luta anterior ao iniciar um novo combate.

Alterado

Otimização de Renderização (State Hash): O motor de interface recebeu uma assinatura de estado (_last_state_hash), garantindo que elementos gráficos e o ranking só sejam recalculados e redesenhados quando os dados do log ou da interface sofrerem alteração real, reduzindo drasticamente o consumo de CPU e GPU em momentos ociosos.

[1.2.4] - Hotfix: Caminho Dinâmico de Logs

Adicionado

Persistência de Caminho Customizado: Adicionada função para salvar no arquivo de configuração qualquer diretório de log personalizado escolhido pelo usuário.

Corrigido

Resolução Dinâmica do Diretório Padrão: O caminho padrão dos logs passou a ser resolvido via variável de ambiente (%APPDATA%), localizando a pasta correta independentemente do nome de usuário do Windows.

[1.2.3] - Release Candidate Final

Alterado

Automação de Build (build.py): Script de compilação aprimorado com limpeza automática de cache, empacotamento em modo --onedir para evitar falsos-positivos de antivírus e geração automatizada do arquivo .zip final.

Corrigido

Proteção na Classe ToolTip: Adicionada verificação de existência do widget antes da renderização para evitar falhas silenciosas ao fechar janelas.

[1.2.0 a 1.2.2] - Modo Mini-Overlay e Transparência Chroma Key

Adicionado

Modo Mini-Overlay (v1.2.0): Implementação de janela secundária (tk.Toplevel) dedicada ao modo compacto, com sincronização automática de atalhos (Click-through) e opacidade.

Alterado

Transparência Total via Chroma Key (v1.2.1 e v1.2.2): Aplicação de máscara de transparência (CHROMA_KEY) ao fundo e ao rodapé do Mini-Overlay, mantendo apenas os textos e as barras dinâmicas horizontais visíveis sobre o jogo.

[1.1.0 a 1.1.2] - Instância Única, Ícones e Ajustes de Z-Index

Adicionado

Controle de Instância Única (v1.1.0): Implementação de trava via Mutex da API do Windows (CreateMutexW) para impedir a abertura acidental de múltiplas instâncias do aplicativo.

Unificação de Ícones (v1.1.0): Renderização unificada do ícone na janela do Tkinter e na barra de tarefas do Windows.

Alterado

Atraso de Exibição em Tooltips (v1.1.2): Ajuste do tempo de exibição das dicas de botões para 1 segundo (1000ms), evitando poluição visual ao mover o cursor.

Corrigido

Sobreposição (Z-Index) de Tooltips (v1.1.1): Correção no motor de atualização para elevar a janela flutuante em sincronia com a interface principal.

[1.0.0] - Versão Base Consolidada

Adicionado

Motor de Leitura Passiva (LogTailer e FightState): Estabilização do parser de expressões regulares sobre o arquivo wakfu.log com identificação de turnos em tempo real e zero injeção de memória.

Interface e Controles de Overlay: Controle de opacidade, modo Click-through, seleção de diretório de logs e salvamento persistente de configurações em arquivo .json.
