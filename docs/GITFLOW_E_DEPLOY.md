# GitFlow e Deploy Automático — Wakfu Damage Meter

Este projeto utiliza **GitFlow** combinado com **GitHub Actions** (`windows-latest`) para validar testes, compilar o executável, gerar o `.zip`, criar a GitHub Release pública e atualizar automaticamente o `versao.txt` em `nemesis356/wakfu-overlay-updater`.

---

## 1. Estrutura de Branches (GitFlow)

| Branch | Papel | Regra |
| :--- | :--- | :--- |
| `main` | **Produção (estável)** | Sempre contém a última versão pronta para os jogadores. Cada tag `vX.Y.Z.W` na `main` dispara o deploy automático. |
| `develop` | **Desenvolvimento contínuo** | Base para novas funcionalidades. Recebe merges das branches `feature/*` e valida via CI (`ci.yml`). |
| `feature/<nome>` | **Nova funcionalidade** | Nasce de `develop` → volta para `develop` (ex.: `feature/modo-heroes`). |
| `hotfix/<nome>` | **Correção urgente em produção** | Nasce de `main` → volta para `main` **e** `develop` (ex.: `hotfix/corrige-parser`). |

---

## 2. Configuração Única no GitHub (Fazer 1 Vez Só)

Para que o workflow de Release em `WakfuDamageMeter` consiga atualizar automaticamente o arquivo `versao.txt` no outro repositório (`nemesis356/wakfu-overlay-updater`), cadastre **1 token** nas configurações do GitHub:

1. Acesse **GitHub → Settings (sua conta) → Developer settings → Personal access tokens → Fine-grained tokens → Generate new token**.
2. Preencha:
   * **Token name:** `wakfu-updater-deploy`
   * **Expiration:** `90 days` ou `1 year` (lembre de renovar quando vencer)
   * **Repository access:** *Only select repositories* → selecione **`nemesis356/wakfu-overlay-updater`**
   * **Repository permissions → Contents:** **`Read and write`** (apenas isso!)
3. Clique em **Generate token** e copie o valor gerado.
4. Agora abra o repositório **`nemesis356/WakfuDamageMeter` → Settings → Secrets and variables → Actions → New repository secret**:
   * **Name:** `UPDATER_REPO_TOKEN`
   * **Secret:** *(cole o token copiado)*
   * Clique em **Add secret**.

Pronto! Você nunca mais precisa editar o `versao.txt` manualmente.

---

## 3. Como Lançar uma Versão Nova (Dia a Dia)

Quando uma versão estiver testada e pronta na `develop`:

### Opção A — Pedindo no chat ("cria uma release nova")
1. Diga aqui no chat: **"cria uma release nova `X.Y.Z.W`"** (ex.: `1.7.1.0`).
2. O assistente atualiza `APP_VERSION`, o mutex, o `CHANGELOG.md`, roda `tests/test_smoke.py`, faz merge de `develop` → `main` e cria a tag `vX.Y.Z.W`.
3. Você abre o **GitHub Desktop**, seleciona a branch `main` e clica em **Push origin** (com a tag incluída).
4. Em **~5 a 8 minutos**, o GitHub Actions (`Release & Deploy Automático`) conclui tudo sozinho:
   * Roda os smoke tests no Windows.
   * Compila `Wakfu Damage Meter.exe` via PyInstaller (mesmos parâmetros do `forja.bat`).
   * Empacota `Wakfu_Damage_Meter_vX.Y.Z.W.zip` (com `Wakfu Damage Meter\*` na raiz interna e sem espaços no nome do asset, evitando 404).
   * Valida integridade do `.zip`.
   * Cria a **GitHub Release** pública com as notas extraídas do `CHANGELOG.md`.
   * Atualiza `nemesis356/wakfu-overlay-updater/versao.txt` com a URL exata da Release.
   * O aviso de atualização já aparece automaticamente no aplicativo dos jogadores!

### Opção B — Disparando manualmente pelo navegador (GitHub Actions)
1. Com a `main` já atualizada no GitHub, vá em **Actions → Release & Deploy Automático → Run workflow**.
2. Deixe `dry_run` desmarcado para publicar (ou marque `dry_run = true` se quiser apenas testar a compilação e baixar o `.zip` nos Artifacts sem publicar nada).

---

## 4. Workflows Incluídos

* `.github/workflows/ci.yml` — Executa `tests/test_smoke.py` em `windows-latest` a cada push/PR em `main`, `develop`, `feature/*`, `hotfix/*` e `release/*`.
* `.github/workflows/release.yml` — Pipeline completo de build, validação do `.zip`, publicação da Release e atualização automática do `wakfu-overlay-updater/versao.txt`.
* `tests/test_smoke.py` — Suíte de validação de sintaxe, integridade dos 960 ícones/19 avatares, consistência de versão/mutex, `FightState` e Modo Foco/Heróis.
