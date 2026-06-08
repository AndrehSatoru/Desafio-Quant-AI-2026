# Desafio Quant AI 2026

Equipe:
- Andreh Satoru
- Giovanna Aguiar
- Ana Beatriz

## Visão Geral
A mudança para o mercado americano melhora significativamente o projeto. O CAPM foi desenvolvido originalmente para o mercado dos EUA e várias das críticas ao uso do Ibovespa desaparecem quando utilizamos o S&P 500 como proxy da carteira de mercado.

### Principais alterações
- Universo de ativos:
  - Antes: ações do Ibovespa
  - Agora: componentes do índice S&P 500
  - Motivos:
    - Maior liquidez
    - Mais observações
    - Menor concentração setorial
    - Ambiente mais próximo das premissas originais do CAPM

- Índice de Mercado:
  - Antes: Ibovespa (^BVSP)
  - Agora: S&P 500
    - Ticker: `^GSPC`
    - Alternativa para validação: ETF `SPY`

> Recomenda-se usar o índice `^GSPC` para a regressão e o ETF `SPY` apenas para validações.

- Taxa Livre de Risco:
  - Antes: CDI/Selic
  - Agora: Treasury Bills dos EUA
  - Fonte: Federal Reserve Economic Data (FRED)
  - Série recomendada: `DTB3` ou `TB3MS`

## Cronograma Revisado
A seguir está o plano de execução detalhado, com prazos, objetivos e entregáveis para cada etapa.

---

## Etapa 1 — Definição do Universo de Ativos
- Prazo: `08/06/2026 – 09/06/2026`
- Objetivo: definir o universo inicial de ações do S&P 500

### O que fazer
- Baixar a composição atual do S&P 500
- Criar o arquivo `universo.csv`

### Colunas esperadas
- `Ticker`
- `Setor`
- `Subsetor`
- `Data de entrada no índice`

### Critérios de seleção
- Excluir ADRs
- Excluir ativos sem histórico mínimo de 10 anos
- Excluir empresas com liquidez insuficiente

### Resultado esperado
- Universo final entre 400 e 500 ações

### Plano de execução detalhado
1. Identificar fonte confiável para a composição histórica do S&P 500.
   - Priorizar fornecedores que forneçam histórico de constituintes, não apenas a lista atual.
   - Ex: bancos de dados de mercado, repositórios de índices, serviços de dados financeiros com histórico, ou arquivos públicos de constituintes.
2. Construir o universo base a partir da composição histórica do índice.
   - Incluir companhias que fizeram parte do S&P 500 durante o período de análise, mesmo que tenham sido removidas ou deslistadas posteriormente.
   - Capturar `Ticker`, `Setor`, `Subsetor`, `Data de entrada no índice` e `Data de saída / deslistagem` quando disponíveis.
3. Montar o arquivo `universo.csv`.
   - Garantir colunas limpas e sem duplicatas.
   - Ajustar nomes de coluna para padrão consistente.
4. Filtrar ativos que não atendem aos critérios, mantendo a lógica de sobrevivência.
   - Remover ADRs e ETFs que não fazem parte do índice tradicional.
   - Para evitar viés de sobrevivência, não usar apenas a lista atual de componentes.
   - Verificar histórico de preço para pelo menos 10 anos sempre que possível, mas registrar os ativos que puderam ser usados apenas parcialmente devido a saídas ou deslistagens.
   - Avaliar liquidez usando volume médio diário ou dados de free-float disponíveis ao longo do período em que cada ativo esteve no índice.
5. Validar o universo resultante.
   - Confirmar se o universo inclui ativos que saíram ou foram deslistados e se suas exclusões estão documentadas.
   - Checar se o número de ações está entre 400 e 500 para o universo de trabalho final, considerando a seleção de períodos e critérios.
6. Documentar as decisões no arquivo `universo.csv` ou em uma nota adicional.
   - Registrar quais ativos foram removidos, quais entraram na amostra histórica e quais foram excluídos por falta de dados ou liquidez.
   - Incluir uma nota explicando como o viés de sobrevivência foi tratado.

### Checklist de entrega
- [x] Fonte histórica da composição do S&P 500 identificada
- [x] `universo.csv` criado com colunas corretas
- [x] Constituintes atuais e históricos considerados
- [x] Histórico mínimo de 10 anos verificado quando aplicável
- [x] Filtro de liquidez aplicado ao período relevante de cada ativo
- [x] Total final de ativos validado entre 400 e 500
- [x] Registro de exclusões e tratamento do viés de sobrevivência documentados

> **Status (08/06/2026):** universo final com **467 ativos** (503 constituintes − 36
> sem histórico de 10 anos). Reproduzir com `python scripts/etapa1_universo.py`.
> Detalhes em [NOTAS_ETAPA1.md](NOTAS_ETAPA1.md).

---

## Etapa 2 — Coleta dos Dados
- Prazo: `10/06/2026 – 12/06/2026`
- Objetivo: obter os dados históricos necessários para análise

### Dados necessários
- Ações:
  - `Date`
  - `Adjusted Close`
  - `Volume`
- Mercado:
  - `^GSPC`
- Taxa Livre de Risco:
  - FRED Series: `DTB3`

### Período sugerido
- `01/01/2015` até `31/05/2026`
- Total aproximado: 11 anos

### Entregáveis
- `stocks.parquet`
- `sp500.parquet`
- `risk_free.parquet`

---

## Etapa 3 — Limpeza e Validação dos Dados
- Prazo: `13/06/2026 – 14/06/2026`
- Objetivo: deixar a base pronta para análise e regressão

### Passos
1. Remover ativos com menos de 10 anos de histórico
2. Remover ativos com mais de 5% de observações faltantes
3. Sincronizar calendários para que todos os ativos tenham as mesmas datas
4. Verificar outliers extremos (por exemplo, retorno > ±40%) e investigar casos suspeitos

### Entregável
- `base_final.parquet`

---

## Etapa 4 — Cálculo dos Retornos
- Prazo: `15/06/2026`
- Objetivo: calcular os retornos diários das ações e do mercado

### Fórmula de retorno
```text
R_t = P_t / P_{t-1} - 1
```

### Calcular
- Retorno das ações
- Retorno do S&P 500

### Taxa livre de risco diária
```text
R_{f,d} = (1 + R_f)^{1/252} - 1
```

### Entregável
- `returns.parquet`

---

## Etapa 5 — Cálculo dos Excessos de Retorno
- Prazo: `16/06/2026`
- Objetivo: calcular os retornos excedentes para ativos e mercado

### Fórmulas
- Ativos: `R_i - R_f`
- Mercado: `R_m - R_f`

### Entregável
- `excess_returns.parquet`

---

## Etapa 6 — Estimação do CAPM
- Prazo: `17/06/2026 – 20/06/2026`
- Objetivo: estimar o CAPM para cada ativo usando regressão linear

### Detalhes
- Esta é a etapa mais importante do projeto
- Janela de estimação: 252 pregões
- Regressão:
```text
R_i - R_f = \alpha_i + \beta_i (R_m - R_f) + \epsilon_i
```
- Ferramenta sugerida: `statsmodels.OLS`



Variáveis extraídas
Para cada ação:
Alpha
Beta
P-valor Alpha
P-valor Beta
R²
Erro padrão


Entregável
capm_factors.parquet


ETAPA 7
GERAÇÃO DOS SINAIS
Prazo:
21/06/2026 – 22/06/2026
Filtro estatístico
Selecionar apenas:
[
p_{alpha}<0.10
]

Ranking
Ordenar:
Maior Alpha
↓
Menor Alpha


Carteira
Long:
Top 20%

Short:
Bottom 20%


Neutralização
Ajustar pesos para:
[
\beta_{carteira}\approx0
]
Isso é um diferencial importante para a banca.

Entregável
signals.parquet


ETAPA 8
BACKTEST
Prazo:
23/06/2026 – 27/06/2026
Metodologia
Rolling Window.

Exemplo
31/12/2020
Usar:
01/01/2020 a 31/12/2020

para estimar alpha.

Janeiro de 2021
Aplicar sinais.

Fevereiro de 2021
Reestimar.

Rebalanceamento
Mensal.

Custos
Assumir:
10 bps
=
0,10%

por operação.

Entregável
equity_curve.parquet


ETAPA 9
AVALIAÇÃO DE PERFORMANCE
Prazo:
28/06/2026 – 29/06/2026
Métricas
Retorno acumulado
Retorno anualizado
Volatilidade anualizada
Sharpe Ratio
Sortino Ratio
Maximum Drawdown
Information Ratio
Hit Ratio
Turnover

Benchmark
Comparar contra:
S&P 500
Carteira Equal Weight

Entregável
Dashboard completo.

ETAPA 10
TESTES DE ROBUSTEZ
Prazo:
30/06/2026 – 03/07/2026
Janela
126 dias
252 dias
504 dias
756 dias

Long/Short
10%
20%
30%

Rebalanceamento
Mensal
Trimestral
Semestral

Custos
0%
0,10%
0,20%
0,50%

Objetivo
Responder:
"O alpha continua existindo sob diferentes premissas?"

ETAPA 11
DIFERENCIAL QUANT AI
Prazo:
04/07/2026 – 07/07/2026
Esta etapa transforma o projeto de "CAPM tradicional" para "Quant AI".
Fluxo:
CAPM
↓
Alpha Histórico
↓
Features do Alpha
↓
Machine Learning
↓
Probabilidade de Persistência
↓
Carteira Long/Short

Features sugeridas
Alpha dos últimos 3 meses
Alpha dos últimos 6 meses
Volatilidade
Beta
R²
Momentum
Volume negociado
Modelos
Random Forest
XGBoost
LightGBM
A pergunta deixa de ser:
"Quem tem alpha?"
e passa a ser:
"Quais alphas têm maior probabilidade de continuar existindo?"
Essa formulação é muito mais próxima do que uma equipe de pesquisa quantitativa profissional faria e aumenta significativamente o potencial competitivo do projeto.
