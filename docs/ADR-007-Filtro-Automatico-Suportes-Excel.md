# ADR-007: Filtro por Combate e Seleção Manual na Exportação Excel

## Contexto
Avaliar a participação de dano somando todas as lutas acumuladas de uma aba fazia com que causadores de dano que participassem de poucas lutas naquela faixa de nível caíssem abaixo do corte percentual e fossem ocultados, além de registrar suportes antes da filtragem. Também havia a necessidade de permitir que o usuário escolhesse manualmente quais personagens devem constar no relatório.

## Decisão
1. **Avaliação pré-gravação por combate (`_select_excel_combat_chars`):** Ao encerrar uma luta, o aplicativo calcula o dano total e a média daquele combate antes de salvar no histórico da planilha, filtrando os causadores de dano com participação igual ou superior a `EXCEL_MIN_DAMAGE_SHARE` (10%) naquela luta específica.
2. **Sobrescrita Manual (`excel_manual_mode` e `excel_manual_chars`):** Adicionada nas Configurações a opção de seleção manual persistida em `wakfu_damage_meter_config.json`. Quando ativada, desabilita a detecção automática e exporta exclusivamente os personagens marcados pelo usuário.

## Consequência
* **Positiva:** Causadores de dano que participam de poucas lutas em uma faixa de nível são preservados corretamente, suportes são filtrados antes mesmo de entrar na planilha no modo automático, e o usuário tem controle manual total quando desejar.
* **Negativa (Trade-off):** No modo manual ativo, personagens recém-adicionados ao grupo só aparecem na planilha se forem marcados na lista das Configurações.