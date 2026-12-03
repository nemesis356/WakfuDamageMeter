# Wakfu Damage Meter

O **Wakfu Damage Meter** é uma ferramenta de sobreposição (overlay) leve e em tempo real desenvolvida para o MMORPG Wakfu. O aplicativo monitora e contabiliza métricas de combate — incluindo Dano Causado, Dano Recebido, Cura e Armadura — além de gerar relatórios analíticos automatizados em formato Excel.

A ferramenta opera de maneira 100% passiva através da leitura dos arquivos de registro de texto (`.log`) gerados localmente pelo próprio cliente do jogo. Não há qualquer tipo de injeção de memória, interceptação de pacotes de rede ou automação de comandos, garantindo total conformidade e segurança para a conta do jogador.


<div align="center">
  <a href="https://buymeacoffee.com/nemesisrafa" target="_blank">
    <img src="https://cdn.buymeacoffee.com/buttons/v2/default-yellow.png" alt="Buy Me A Coffee" height="60" width="217">
  </a>
</div>

---

## Funcionalidades Principais

* **Dois Modos de Exibição (Padrão e Modo Foco):**
  * **Modo Padrão (Equipe):** Acompanhamento instantâneo de **Dano Causado**, **Cura** realizada e **Armadura** concedida para até 6 aliados simultâneos, com reconhecimento automático das classes, retratos e destaque visual para o MVP da categoria ativa, além do painel expansível **Detalhes** turno a turno.

    <p align="center">
      <img src="docs/images/modo_padrao.png" alt="Modo Padrão (Equipe) — Wakfu Damage Meter" width="640">
    </p>

  * **Modo Foco (Solo / Heróis):** Overlay independente com transparência real por pixel no Windows e escala responsiva automática (720p a 4K). Exibe o dano acumulado com delta flutuante, resumo **Em 1 alvo · N alvos**, sistema de **Recorde a Bater** individual salvo localmente com barra de progresso, e os cards dos **até 3 últimos turnos** com ícones em linha única, contagem de usos (`xN`) e dano compacto por habilidade. Fora de combate, os cards se ocultam automaticamente deixando apenas o cabeçalho com fade suave.
  * **Troca Automática por Turno (Heróis):** Opção ligável/desligável dentro do **Modo Foco** para quem joga com Heróis ou multiconta. Alterna automaticamente o painel na primeira ação direta de qualquer personagem marcado no filtro de **Heróis Monitorados** (ignorando inimigos, DoTs fora de turno e jogadores aleatórios em grupos de 6), preservando o histórico de turnos e o recorde individual de cada Herói durante toda a luta — com selo discreto `AUTO` e suporte a inspeção manual temporária.

    <p align="center">
      <img src="docs/images/modo_foco.png" alt="Modo Foco (Solo / Heróis) — Wakfu Damage Meter" width="460">
    </p>
* **Dashboard Interativa Pós-Combate (v2.0):** Histórico persistente em SQLite (últimas 100 lutas + lutas fixadas ilimitadas), executada sob demanda com `0% RAM` quando fechada e acesso em 1 clique pelo Modo Padrão, Modo Foco e Bandeja. Exibe **Dano do grupo**, **Cura e armadura**, **Maior golpe**, **Turnos e críticos**, **Ranking de combatentes** com distribuição elemental (`%`), seletor **`Origem | Elementos`** (Direto / Invocações / Indireto vs. elementos), gráfico de **Evolução por turno em Telemetria**, **Feitiços / Alvos** com ícones oficiais, **ícones oficiais de Chefe de Calabouço e Chefe Supremo**, filtros de *Ignorar Rolha de Poço* / *Monstros ignorados* e exclusão múltipla.
* **Pacote Oficial de Ícones (Wakfu 1.94 PT-BR):** 960+ ícones em PNG cobrindo todas as 19 classes jogáveis, feitiços inatos, invocações, bombas, armadilhas, estados de dano indireto, sublimações e símbolos oficiais de Chefe de Calabouço e Chefe Supremo, com suporte a desambiguação por classe (`_class_overrides`).
* **Tratamento Preciso de Mecânicas de Combate:** Atribuição inteligente de invocações e clones (Bombas do Ladino, Dublê do Sram, Clones do Zobal), danos indiretos (como Conflagração e Flamejante), sublimações reflexivas (Contra-Ataque, Casco, Represália e Espinhos) e ataques com arma diretamente ao personagem correto, unificando linhas extras de dano (Armadura, Colisão, Ricochete) no feitiço principal e ignorando fogo amigo.
* **Análise Detalhada por Turno (Modo Padrão):** Painel expansível com o histórico turno a turno de cada combatente, apresentando média por turno, valor total acumulado e proporção percentual de desempenho.
* **Histórico do Combate Anterior:** Alternância rápida (`Passado`) para consultar os dados consolidados da última luta encerrada sem interromper o monitoramento da sessão.
* **Exportação Automática para Excel:** Geração opcional de planilhas formatadas (`.xlsx`) divididas por faixa de nível, contendo histórico das últimas 30 lutas, destaques de recordes pessoais, gráficos comparativos nativos e escolha entre detecção automática ou seleção manual de personagens.
* **Bandeja do Sistema, Click-Through e Opacidade:** Execução limpa exclusivamente na área de notificação do Windows (ao lado do relógio, sem ocupar a barra de tarefas) com menu rápido para Configurações, alternância de modo, Click-Through e encerramento. Atalho global configurável (padrão `Ctrl+F12`) para tornar o overlay intangível aos cliques durante a luta, além de opacidade independente no Modo Padrão.
* **Atualizador Integrado:** Verificação automática de novas versões diretamente pelo aplicativo ao iniciar.

---

## Requisitos de Uso

* **Sistema Operacional:** Windows.
* **Idioma do Jogo:** O cliente do Wakfu deve estar configurado em **Português (PT-BR)**, pois o motor de leitura interpreta os eventos de combate com base nos registros neste idioma.

---

## Instalação e Execução

### Para Usuários (Executável)

1. Baixe a versão mais recente na seção **Releases** deste repositório.
2. Extraia o conteúdo do arquivo `.zip` em uma pasta de sua preferência.
3. Execute o arquivo `Wakfu Damage Meter.exe`. O aplicativo ficará acessível pelo ícone na **bandeja do sistema** (ao lado do relógio) — clique com o botão direito no ícone da bandeja ou no overlay para abrir as **Configurações**, alternar entre **Modo Padrão** e **Modo Foco**, escolher o personagem monitorado ou ativar a **Troca Automática (Heróis)**.
4. Caso o seu jogo não esteja instalado no diretório padrão do Ankama Launcher (`%APPDATA%\zaap\gamesLogs\wakfu\logs`), abra as Configurações do aplicativo e selecione a pasta onde se encontra o arquivo `wakfu.log`.

---

## Estrutura do Projeto

* `Wakfu Damage Meter.py` — Código-fonte principal contendo o Modo Padrão, bandeja do sistema, exportação Excel, atualizador integrado e o motor de leitura de combate (`FightState`).
* `modo_monoconta.py` — Módulo visual isolado do **Modo Foco (Solo / Heróis)** (renderização RGBA via Win32, escala responsiva, cards por turno, Barra Lateral de Equipe, troca automática de Heróis e sistema de recordes).
* `janela_configuracoes.py` — Interface dedicada de Configurações Minimalista Clean (escala independente `75%–150%`, atalhos e gestão de Heróis).
* `historico_combates.py` — Armazenamento local em SQLite (`historico_combates.db`), cálculo de porcentagens elementais, filtros de monstros ignorados e catálogo PT-BR de Chefes.
* `dashboard_combates.py` — Dashboard interativa pós-combate em processo isolado sob demanda (`--dashboard`) com servidor HTTP loopback local.
* `skill_icons.json` — Mapeamento em PT-BR das habilidades, estados, invocações e sublimações para os ícones locais (incluindo overrides por classe).
* `icones_magias/` — Diretório com os 960 ícones das habilidades do Wakfu utilizados no Modo Foco.
* `avatares/` — Diretório com os retratos das classes utilizados na interface do Modo Padrão.
* `forja.bat` — Script local de compilação e empacotamento (`.exe` + `.zip`) via PyInstaller.
* `tests/` e `.github/workflows/` — Suíte de smoke tests e pipelines de CI e Release/Deploy automático no GitHub Actions.
* `docs/` — Documentação técnica do projeto, incluindo o Documento de Requisitos de Produto (`PRD.md`), Registros de Decisão de Arquitetura (`ADRs/`) e o guia de GitFlow/Deploy (`GITFLOW_E_DEPLOY.md`).
* `requirements.txt` — Lista de bibliotecas Python necessárias para execução e compilação (`Pillow`, `keyboard`, `openpyxl`, `pyinstaller`).

---

## Créditos e Distribuição

* **Desenvolvedor:** Nemesis (`@NemesisRafa-26`)
* **Distribuição Oficial:** Exclusivamente via **GitHub Releases** neste repositório.
