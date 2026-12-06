# Wakfu Damage Meter (`v2.0.0.7`)

O **Wakfu Damage Meter** é um aplicativo de sobreposição (*overlay*) e análise pós-combate leve, desenvolvido para o MMORPG **Wakfu** em Português (PT-BR). Ele acompanha em tempo real **Dano Causado**, **Cura**, **Armadura**, **Dano Sofrido**, **Elementos (%)**, **Origem do Dano** (*Direto, Invocações e Indireto*) e **Críticos**, centralizando todo o histórico e as análises pós-combate na **Dashboard Interativa** em SQLite.

A ferramenta opera de maneira **100% passiva** através da leitura dos arquivos de registro de texto (`.log`) gerados localmente pelo próprio cliente do jogo. Não há qualquer injeção de memória, interceptação de pacotes de rede, alteração de arquivos do cliente ou automação de comandos.

---

## Funcionalidades Principais

### 1. Dashboard Interativa Pós-Combate (`v2.0`)
Histórico completo salvo localmente em **SQLite** (`historico_combates.db`, retendo automaticamente as últimas **100 lutas** + combates **fixados** indefinidamente). Executa em **processo isolado sob demanda** (`0% RAM` quando fechada), abre como janela limpa intitulada **`Dashboard`** e encerra automaticamente junto com o aplicativo principal.

* **Acesso em 1 clique:** disponível no cabeçalho do **Modo Padrão**, na cápsula de hover (`Dashboard | ⚙ | ✕`) e menu do **Modo Foco**, e no menu da **Bandeja do Sistema**.
* **Resumo tático e Ranking completo:** exibe *Dano do grupo*, *Cura e armadura*, *Maior golpe*, *Turnos e críticos*, distribuição elemental somando `100%` com destaque no elemento dominante e alternador **`Origem | Elementos`** (alternando as barras em 1 clique entre *Direto / Invocações / Indireto* e as cores dos elementos).
* **Evolução por turno em Telemetria:** gráfico de **Área + Linha Dourada** comparando a equipe e o personagem selecionado turno a turno (com destaque do turno de pico `T# ★` e alternância **Por turno / Acumulado**), acompanhado do inspetor detalhado de **Feitiços** e **Alvos** com ícones oficiais.
* **Ícones oficiais de Chefes & Organização:** identifica automaticamente **Chefes de Calabouço** e **Chefes Supremos** com os ícones oficiais do jogo, e oferece busca rápida, filtros (*Todos / Fixadas / PvM / PvP*), switch **`Ignorar Rolha de Poço`**, lista de **`Monstros ignorados`**, renomeação, fixação e exclusão múltipla com confirmação.

<p align="center">
  <img src="docs/images/dashboard_combates.png" alt="Dashboard Interativa Pós-Combate (v2.0) — Wakfu Damage Meter" width="840">
</p>

---

### 2. Dois Modos de Overlay em Tempo Real + Barra Lateral de Equipe

* **Modo Padrão (Equipe):** Barra horizontal escalável (`75%–150%`) para até **6 aliados simultâneos**, com abas **Dano**, **Cura**, **Armadura**, acesso em 1 clique à **`Dashboard`**, consulta ao combate anterior (**Passado**), destaque dourado no MVP e painel expansível **Detalhes** turno a turno.

  <p align="center">
    <img src="docs/images/modo_padrao.png" alt="Modo Padrão (Equipe) — Wakfu Damage Meter" width="640">
  </p>

* **Modo Foco (Solo / Heróis):** Overlay independente em **RGBA 32-bit** (transparência real por pixel no Windows) com escala independente (`75%–150%`). Exibe o total acumulado com delta flutuante, resumo **Em 1 alvo · N alvos**, **Recorde a Bater** individual com barra de progresso e os cards dos **até 3 últimos turnos** em linha única com ícones oficiais, contagem de lançamentos (`xN`) e dano compacto. Fora de combate, os cards se ocultam automaticamente deixando apenas o cabeçalho discreto.
* **Troca Automática por Turno (Heróis):** alterna o painel automaticamente na primeira ação direta do aliado que estiver jogando o turno (ignorando monstros e DoTs fora de turno), já funcionando de imediato sem precisar cadastrar nada; caso queira filtrar apenas seus personagens em grupos maiores, basta marcá-los em **Heróis Monitorados** — preservando histórico e recorde individual de cada Herói com selo `AUTO` e inspeção manual temporária.

  <p align="center">
    <img src="docs/images/modo_foco.png" alt="Modo Foco (Solo / Heróis) — Wakfu Damage Meter" width="460">
  </p>

* **Barra Lateral Flutuante de Equipe (`VerticalPartyRailOverlay`):** aba vertical com **fundo 100% transparente** à esquerda da tela (escala própria `75%–150%`, `0% CPU` em repouso), exibindo os aliados ordenados por dano com troca deslizante animada, moldura dourada no `#1 MVP`, traço lateral dourado no aliado focado e clique direto para focar qualquer personagem — além da cápsula de hover no topo do Modo Foco com acesso imediato à **`Dashboard`**.

  <p align="center">
    <img src="docs/images/barra_lateral_equipe.png" alt="Barra Lateral de Equipe e Acesso Rápido à Dashboard — Wakfu Damage Meter" width="700">
  </p>

---

### 3. Configurações Minimalista Clean (`v2.0`)
Interface escura em 2 colunas sem abas nem rolagem externa, com cantos perfeitamente arredondados e controles customizados: alternância rápida entre **Modo Padrão** e **Modo Foco**, chips clicáveis de **Heróis Monitorados**, sliders dourados de **escala independente (`75%–150%`, passo de `5%`)**, **captura interativa de atalho de Click-through** (padrão `Ctrl+F12`), gerenciamento de **Companheiros (IA)** e acesso direto à **Dashboard**.

<p align="center">
  <img src="docs/images/configuracoes.png" alt="Configurações Minimalista Clean — Wakfu Damage Meter" width="680">
</p>

---

### 4. Motor de Combate Calibrado & Recursos Extras

* **Precisão validada nas 19 classes (Wakfu 1.93 / Beléfone 1.94–1.94.1):**
  * **Origem do Dano:** separação rigorosa entre **Direto**, **Invocações** (summons e clones com turno próprio) e **Indireto** (venenos, glifos, armadilhas, bombas do Ladino, torres do Steamer, mecanismos do Xelor, colisões, sublimações e mecânicas da **Beléfone 1.94**: *Hidrólise* direto + *Glifo Hidrólise / Nogdra* indireto, *Lúmen* 100% indireto de **Luz** e *Gãodra* 100% indireto reativo).
  * **Suporte Multi-Client:** detecta automaticamente múltiplos clientes do Wakfu gravando no mesmo `wakfu.log` e deduplica eventos sem dobrar dano ou hits.
  * **Unificação de linhas extras:** agrupa dano complementar (*Armadura*, *Ricochete*, etc.) no feitiço principal, ignora fogo amigo e preserva o título real do Chefe mesmo quando obstáculos/invocações entram no combate.
* **Pacote Oficial de Ícones (Wakfu 1.94 PT-BR):** mais de **960 ícones em PNG** cobrindo as 19 classes jogáveis, inatos, invocações, bombas, armadilhas, estados indiretos, sublimações e os **ícones oficiais de Chefe de Calabouço e Chefe Supremo**, com desambiguação por classe (`_class_overrides`).
* **Bandeja do Sistema, Click-Through e Auto-Updater:** execução limpa exclusivamente na área de notificação do Windows (sem poluir a barra de tarefas), atalho global de Click-through configurável e verificação automática de novas versões ao iniciar.

---

## Requisitos de Uso

* **Sistema Operacional:** Windows 10 / 11.
* **Idioma do Jogo:** o cliente do Wakfu deve estar configurado em **Português (PT-BR)**, pois o motor de leitura interpreta os eventos de combate com base nos registros neste idioma.

---

## Instalação e Execução

### Para Usuários (Executável)

1. Baixe a versão mais recente na seção **Releases** deste repositório.
2. Extraia o conteúdo do arquivo `.zip` em uma pasta de sua preferência.
3. Execute o arquivo `Wakfu Damage Meter.exe`. O aplicativo ficará acessível pelo ícone na **bandeja do sistema** (ao lado do relógio) — clique com o botão direito no ícone da bandeja ou no overlay para abrir as **Configurações**, abrir a **Dashboard**, alternar entre **Modo Padrão** e **Modo Foco**, escolher o personagem monitorado ou ativar a **Troca Automática (Heróis)**.
4. Caso o seu jogo não esteja instalado no diretório padrão do Ankama Launcher (`%APPDATA%\zaap\gamesLogs\wakfu\logs`), abra as Configurações e selecione a pasta onde se encontra o arquivo `wakfu.log`.

---

## Estrutura do Projeto

* `Wakfu Damage Meter.py` — Script principal contendo o motor de combate (`FightState`), leitura passiva (`LogTailer`), Modo Padrão escalável, Bandeja do Sistema, Click-through, auto-updater e orquestração geral.
* `modo_monoconta.py` — Módulo visual isolado do **Modo Foco (Solo / Heróis)** e da **Barra Lateral Flutuante de Equipe** (renderização RGBA 32-bit via Win32, escala independente `75%–150%`, cards por turno, troca automática de Heróis e recordes).
* `janela_configuracoes.py` — Janela dedicada de **Configurações Minimalista Clean** (layout em 2 colunas, escalas independentes, Heróis Monitorados e captura interativa de atalho).
* `historico_combates.py` — Persistência local em **SQLite** (`historico_combates.db`), cálculo de elementos em `%`, filtros de monstros ignorados e catálogo offline PT-BR de Chefes de Calabouço e Chefes Supremos.
* `dashboard_combates.py` — **Dashboard Interativa Pós-Combate** em processo isolado sob demanda (`--dashboard`) com servidor HTTP loopback local.
* `skill_icons.json` — Mapeamento em PT-BR das habilidades, estados, invocações e sublimações para os ícones locais (incluindo overrides por classe).
* `icones_magias/` — Diretório com os 960+ ícones de habilidades, estados e chefes do Wakfu (obtidos via [Vertylo/wakassets](https://github.com/Vertylo/wakassets)).
* `avatares/` — Retratos das 19 classes jogáveis utilizados nos overlays e na Dashboard.
* `forja.bat` — Script local de compilação e empacotamento (`.exe` + `.zip`) via PyInstaller.
* `tests/` e `.github/workflows/` — Suíte de smoke tests (incluindo auditoria AST e regressões) e pipelines de CI e Release/Deploy automático no GitHub Actions.
* `docs/` — Documentação técnica (`PRD.md`, `ADRs/`, `GITFLOW_E_DEPLOY.md`) e ilustrações do README (`docs/images/`).
* `CHANGELOG.md` e `requirements.txt` — Histórico de versões e dependências Python (`Pillow`, `keyboard`, `pyinstaller`).

---

## Créditos e Distribuição

* **Desenvolvedor:** Nemesis (`@NemesisRafa-26`)
* **Distribuição Oficial:** Exclusivamente via **GitHub Releases** neste repositório.

---

## Aviso Legal e Licença

> **WAKFU** é um MMORPG publicado pela **Ankama**. **"Wakfu Damage Meter"** é uma ferramenta **não oficial**, gratuita e sem qualquer vínculo, patrocínio ou afiliação com a Ankama.

* **Licença do Código-Fonte:** o código-fonte deste projeto é disponibilizado sob a licença **GNU GPLv3** (veja o arquivo [`LICENSE`](LICENSE)).
* **Propriedade Intelectual de Terceiros:** a licença GPLv3 aplica-se **exclusivamente ao código-fonte** do aplicativo. Todos os ícones, retratos de classes, nomes, elementos visuais e marcas registradas relacionadas ao jogo **Wakfu** são propriedade exclusiva da **Ankama Games** e **não** estão cobertos pela licença GPLv3. Os recursos gráficos de habilidades e estados utilizados para identificação visual foram obtidos a partir do repositório comunitário [Vertylo/wakassets](https://github.com/Vertylo/wakassets) (não extraídos diretamente do cliente do jogo) e são utilizados exclusivamente sem fins lucrativos.

---

<sub>Este projeto é 100% gratuito, de código aberto e sem qualquer recurso pago ou exclusivo. Caso queira oferecer um apoio totalmente voluntário e opcional ao desenvolvedor independente, isso pode ser feito via <a href="https://buymeacoffee.com/nemesisrafa" target="_blank">Buy Me a Coffee</a>.</sub>
