# Desafio Quant AI 2026

**Detector de alpha pela Security Market Line (SML)** — estimar o CAPM de cada ação do
S&P 500, medir o desvio em relação à SML (o alpha de Jensen) e gerar uma carteira
long/short a partir desse sinal, validada fora da amostra.

**Equipe:** Andreh Satoru · Giovanna Aguiar · Ana Beatriz

## Índice

- [O Projeto](#o-projeto)
- [Decisões de Desenho](#decisões-de-desenho)
- [Pipeline (visão geral)](#pipeline-visão-geral)
- [Etapas detalhadas](#etapas-detalhadas)

---

## O Projeto

### Resumo

Estimar o beta de cada ativo (regressão dos retornos do ativo contra o índice de mercado),
calcular o retorno esperado pelo CAPM e compará-lo com o retorno realizado. Ativos **acima**
da SML estão "baratos" (alpha positivo → comprar); **abaixo**, "caros" (vender). O robô gera
sinais de long/short a partir desse desvio.

É um ótimo primeiro projeto porque força o domínio da estimação de beta, da escolha da taxa
livre de risco e das janelas de tempo.

### Fundamentação teórica

A **Security Market Line (SML)** é a reta que o CAPM prevê para o retorno esperado em função
do beta. Todo ativo deveria cair exatamente sobre ela. Quando um ativo aparece acima ou
abaixo da reta, essa distância vertical é o **alpha de Jensen** — exatamente o sinal de
arbitragem que o robô vai explorar.

O CAPM diz que o retorno esperado de um ativo é:

```text
E(R_i) = R_f + β_i · (E(R_m) − R_f)
```

O truque do projeto é reescrever isso em forma de regressão, usando **excessos de retorno**
(retorno menos a taxa livre de risco):

```text
R_i − R_f = α_i + β_i · (R_m − R_f) + ε_i
```

Rodando essa regressão linear (mínimos quadrados) dos retornos do ativo contra os do mercado,
obtemos duas coisas de uma vez:

- O coeficiente angular é o **beta (β)** → o risco sistemático.
- O intercepto é o **alpha de Jensen (α)** → quanto o ativo rende além do que o beta justifica.

A leitura do sinal é direta:

- **α > 0** → ativo acima da SML (rende mais que o "justo") → candidato a **compra**.
- **α < 0** → ativo abaixo da SML (rende menos que deveria) → candidato a **venda/short**.
- **α = 0** → equilíbrio teórico.

### Passo a passo do robô

1. **Coleta de dados** — preços dos ativos, do índice de mercado e da taxa livre de risco;
   calcular os retornos e subtrair a taxa livre de risco para obter os excessos.
2. **Regressão por ativo** — regredir o excesso de retorno do ativo contra o excesso do
   mercado. Extrair α, β e — crucial — o **p-valor do alpha**.
3. **Geração de sinais** — não basta α ser positivo; ele precisa ser **significativo**. A
   maioria dos alphas não passa no teste de significância, e ignorar isso é a forma mais
   rápida de transformar ruído em "estratégia".

### O erro fatal a evitar: vieses de backtest

Dois vieses irmãos destroem qualquer resultado e são o foco metodológico do projeto:

- **Look-ahead bias** — estimar o alpha e gerar o sinal na **mesma** janela de dados é
  "prever o passado". O alpha medido de 2022 a 2024 não diz quase nada sobre o de 2025.
- **Viés de sobrevivência** — usar só as empresas que ainda estão no índice hoje infla
  artificialmente o retorno (as que quebraram/saíram somem da amostra).

O antídoto está embutido no desenho: **universo point-in-time** (Etapa 1) + **janela móvel**
de estimação (Etapa 8) + **validação out-of-sample** com 2026 reservado como *holdout*. Se o
alpha **persiste** fora da amostra, há algo real; se evapora — o resultado mais comum —
descobre-se na prática por que vencer o mercado é difícil. Esse teste é, de longe, a parte
mais valiosa do aprendizado.

---

## Decisões de Desenho

### Mercado: S&P 500 + US Treasury

O CAPM foi desenvolvido para o mercado dos EUA, e várias críticas ao uso do Ibovespa
desaparecem quando usamos o S&P 500 como proxy da carteira de mercado (mais liquidez, mais
observações, menor concentração setorial, ambiente mais próximo das premissas do modelo).

| Componente | Antes | Agora |
| --- | --- | --- |
| Universo | Ações do Ibovespa | Componentes do S&P 500 |
| Índice de mercado | Ibovespa (`^BVSP`) | S&P 500 — `^GSPC` (regressão), `SPY` só p/ validação |
| Taxa livre de risco | CDI/Selic | US Treasury Bills (FRED: `DTB3` ou `TB3MS`) |

> Usar `^GSPC` para a regressão e o ETF `SPY` apenas para validações.

### Frequência dos dados

Dados **diários** dão mais pontos e robustez estatística, mas captam mais
microestrutura/ruído; o CAPM "clássico" foi pensado para dados **mensais**, mais limpos mas
que demoram anos para formar amostra decente. Vale testar os dois e comparar os betas.

### Universo point-in-time (sem filtro de sobrevivência)

A elegibilidade de cada ativo é decidida **em cada data**, não por um filtro estático de
"ter X anos de histórico até hoje". Detalhes na [Etapa 1](#etapa-1--definição-do-universo-de-ativos-point-in-time).

### Validação: janela móvel + holdout de 2026

A janela móvel evita look-ahead *dentro* do backtest. Além disso, o ano de **2026 é
reservado como holdout** — tunamos a estratégia (tamanho de janela, top X%, threshold de
p-valor) só em 2016–2025 e olhamos 2026 **uma única vez, no fim**, como proxy de produção.

### Filtro de significância (p-valor)

É o que separa um projeto sério de um gerador de ruído. Sem ele, "compra-se" e "vende-se"
papéis cujo alpha é estatisticamente indistinguível de zero.

---

## Pipeline (visão geral)

| Etapa | Período | Objetivo | Entregável |
| --- | --- | --- | --- |
| 1. Universo (point-in-time) | 08–09/06 | Pertencimento ao índice ao longo do tempo | `universo.csv` |
| 2. Coleta de dados | 10–12/06 | Preços, índice e taxa livre de risco | `stocks/sp500/risk_free.parquet` |
| 3. Limpeza e validação | 13–14/06 | Base pronta para regressão | `base_final.parquet` |
| 4. Cálculo dos retornos | 15/06 | Retornos diários | `returns.parquet` |
| 5. Excessos de retorno | 16/06 | Retornos excedentes | `excess_returns.parquet` |
| 6. Estimação do CAPM | 17–20/06 | α, β e estatísticas por ativo | `capm_factors.parquet` |
| 7. Geração de sinais | 21–22/06 | Carteira long/short neutra em beta | `signals.parquet` |
| 8. Backtest | 23–27/06 | Curva de capital com custos | `equity_curve.parquet` |
| 9. Avaliação de performance | 28–29/06 | Métricas vs benchmarks | Dashboard |
| 10. Testes de robustez | 30/06–03/07 | "O alpha sobrevive a outras premissas?" | Relatório |
| 11. Diferencial Quant AI | 04–07/07 | ML para persistência do alpha | Modelo + carteira |

---

## Etapas detalhadas

### Etapa 1 — Definição do Universo de Ativos (Point-in-Time)

- **Prazo:** `08/06/2026 – 09/06/2026`
- **Objetivo:** reconstruir, ao longo do tempo, quais ações pertenceram ao S&P 500 na janela
  de análise — **incluindo as que saíram ou foram deslistadas** — eliminando o viés de
  sobrevivência.

**Decisão de desenho — universo variável no tempo, sem filtro estático.** O backtest usa
janela móvel; logo, a admissão no universo **não** deve exigir "ter X anos de histórico até
hoje" (isso seria, ele próprio, um filtro de sobrevivência). Separamos as responsabilidades:

- **Etapa 1 (aqui):** reconstrói o *pertencimento ao índice* em cada data.
- **Etapas 2/8 (point-in-time):** decidem a elegibilidade em cada rebalanceamento, exigindo
  que o ativo (a) fosse constituinte naquela data **e** (b) tivesse ≥ 1 janela de estimação
  de histórico antes dela. A **liquidez** também é checada aqui, não como filtro de admissão.

**Colunas do `universo.csv`:**

- `Ticker`
- `Setor` / `Subsetor` (GICS; `N/D` para nomes já removidos da composição atual)
- `Data de entrada no índice` (`anterior a 2015-01-01` se já era membro antes da janela)
- `Data de saída do índice` (`N/A` se ainda era membro no fim da janela)
- `Na composição atual` (`Sim`/`Não`)

> Uma linha por **intervalo de pertencimento**: um ativo que entrou e saiu (ou reentrou)
> aparece em mais de uma linha.

**Método de reconstrução:**

1. Baixar a composição **atual** (Wikipedia, tabela 1) e a tabela de **mudanças históricas**
   (tabela 2: `Added`/`Removed` por data) → salvas em `data/` para proveniência.
2. **Rebobinar** as mudanças a partir do conjunto atual para obter a composição em qualquer data.
3. **Avançar** cronologicamente abrindo/fechando os intervalos de pertencimento por ticker.

**Validação:**

- *Sanity check*: nº de membros em cada data deve ficar ~500 (com classes duplas como
  GOOG/GOOGL, ~503–506 é esperado).
- O universo deve conter nomes deslistados no período (ex.: AET, ALXN, ABMD, AAL).

**Checklist de entrega:**

- [x] Fonte de composição **e de mudanças históricas** identificada
- [x] `universo.csv` point-in-time com intervalos de pertencimento
- [x] Nomes removidos/deslistados capturados (viés de sobrevivência eliminado)
- [x] *Sanity check* de membros por data (~500) validado
- [x] Filtro estático de histórico/liquidez **movido** para checagem point-in-time (Etapas 2/8)
- [x] Limitações documentadas (GICS `N/D` para removidos; renomeações)

> **Status (08/06/2026):** universo point-in-time com **740 tickers distintos** e **748
> intervalos** em `2015-01-01 → 2026-05-31`, dos quais **238** são nomes fora da composição
> atual (antes invisíveis). Membros por data: ~503–506. Reproduzir com
> `python scripts/etapa1_universo.py`. Detalhes em [NOTAS_ETAPA1.md](NOTAS_ETAPA1.md).

---

### Etapa 2 — Coleta dos Dados

- **Prazo:** `10/06/2026 – 12/06/2026`
- **Objetivo:** obter os dados históricos necessários para análise.

**Dados necessários:**

- Ações: `Date`, `Adjusted Close`, `Volume` (incluindo os nomes deslistados do universo)
- Mercado: `^GSPC`
- Taxa livre de risco: FRED `DTB3` (fallback: `^IRX` via Yahoo — 13-Week T-Bill, mesmo instrumento)

**Período sugerido:** `01/01/2015` até `31/05/2026` (~11 anos).

**Fontes e formato:**

- Preços/volume via `yfinance` (preço **ajustado**, `auto_adjust=True`).
- Taxa livre de risco: tenta o FRED `DTB3`; se inacessível, cai para `^IRX` (Yahoo). Ambos em % ao ano.
- Saída em **formato longo** (ativos deslistados têm janelas de datas diferentes).

**Entregáveis (em `data/`):**

- `stocks.parquet` — `Date, Ticker, adj_close, volume`
- `sp500.parquet` — `Date, adj_close`
- `risk_free.parquet` — `Date, rf_annual_pct`

**Limitação importante — disponibilidade de dados de deslistados.** O universo é
livre de viés de sobrevivência (Etapa 1), mas o **Yahoo purga boa parte dos tickers
adquiridos/deslistados** (ex.: ATVI, TWTR, ABMD, ALXN). Dos 740 tickers, **625 (84,5%)
têm dados** e **115 ficaram sem** — registrados em
[data/coleta_faltantes.csv](data/coleta_faltantes.csv). Isso reintroduz uma versão *mais
branda* do viés de sobrevivência pela fonte de dados. Mitigação futura: usar uma base
paga (CRSP) ou outra fonte gratuita (Stooq) para preencher os faltantes.

> **Status (08/06/2026):** **625/740** ações coletadas (**1.678.826** linhas), índice
> `^GSPC` com **2.868** pregões, taxa livre de risco com **2.867** observações via
> **`^IRX`** (FRED bloqueado no ambiente). Reproduzir com
> `python scripts/etapa2_coleta.py`. Detalhes em [NOTAS_ETAPA2.md](NOTAS_ETAPA2.md).

---

### Etapa 3 — Limpeza e Validação dos Dados

- **Prazo:** `13/06/2026 – 14/06/2026`
- **Objetivo:** deixar a base pronta para análise e regressão.

**Passos:**

1. Garantir, para cada ativo e data, histórico suficiente para a janela de estimação
   (checagem **point-in-time** — não exigir 10 anos completos até hoje, o que reintroduziria
   viés de sobrevivência).
2. Remover ativos com mais de 5% de observações faltantes **no período em que pertenceram ao
   índice**.
3. Sincronizar calendários para alinhar as datas entre ativos e mercado.
4. Verificar outliers extremos (ex.: retorno > ±40%) e investigar casos suspeitos.

**Entregável:** `base_final.parquet`.

---

### Etapa 4 — Cálculo dos Retornos

- **Prazo:** `15/06/2026`
- **Objetivo:** calcular os retornos diários das ações e do mercado.

```text
R_t = P_t / P_{t-1} − 1
```

Calcular o retorno das ações e do S&P 500. Taxa livre de risco em base diária:

```text
R_{f,d} = (1 + R_f)^(1/252) − 1
```

**Entregável:** `returns.parquet`.

---

### Etapa 5 — Cálculo dos Excessos de Retorno

- **Prazo:** `16/06/2026`
- **Objetivo:** calcular os retornos excedentes para ativos e mercado.

- Ativos: `R_i − R_f`
- Mercado: `R_m − R_f`

**Entregável:** `excess_returns.parquet`.

---

### Etapa 6 — Estimação do CAPM

- **Prazo:** `17/06/2026 – 20/06/2026`
- **Objetivo:** estimar o CAPM para cada ativo via regressão linear. **É a etapa mais
  importante do projeto.**

- Janela de estimação: **252 pregões** (baseline; varia na Etapa 10).
- Ferramenta sugerida: `statsmodels.OLS`.

```text
R_i − R_f = α_i + β_i · (R_m − R_f) + ε_i
```

**Variáveis extraídas por ação:** Alpha, Beta, p-valor do Alpha, p-valor do Beta, R²,
erro padrão.

**Entregável:** `capm_factors.parquet`.

---

### Etapa 7 — Geração dos Sinais

- **Prazo:** `21/06/2026 – 22/06/2026`

- **Filtro estatístico:** selecionar apenas `p_alpha < 0.10`.
- **Ranking:** ordenar do maior para o menor alpha.
- **Carteira:** Long no **top 20%**, Short no **bottom 20%**.
- **Neutralização:** ajustar pesos para `β_carteira ≈ 0` — diferencial importante para a banca.

**Entregável:** `signals.parquet`.

---

### Etapa 8 — Backtest

- **Prazo:** `23/06/2026 – 27/06/2026`
- **Metodologia:** *rolling window*.

**Exemplo:** em `31/12/2020`, usar `01/01/2020 – 31/12/2020` para estimar o alpha; aplicar os
sinais em janeiro/2021; reestimar em fevereiro/2021; e assim por diante.

- **Rebalanceamento:** mensal.
- **Custos:** 10 bps (`0,10%`) por operação.
- **Holdout:** reservar **2026** como out-of-sample final, tocado uma única vez no fim.

**Entregável:** `equity_curve.parquet`.

---

### Etapa 9 — Avaliação de Performance

- **Prazo:** `28/06/2026 – 29/06/2026`

**Métricas:** retorno acumulado, retorno anualizado, volatilidade anualizada, Sharpe,
Sortino, Maximum Drawdown, Information Ratio, Hit Ratio, Turnover.

**Benchmark:** S&P 500 e carteira *equal weight*.

**Entregável:** dashboard completo.

---

### Etapa 10 — Testes de Robustez

- **Prazo:** `30/06/2026 – 03/07/2026`
- **Objetivo:** responder *"o alpha continua existindo sob diferentes premissas?"*.

Varrer combinações de:

- **Janela:** 126 / 252 / 504 / 756 dias
- **Long/Short:** 10% / 20% / 30%
- **Rebalanceamento:** mensal / trimestral / semestral
- **Custos:** 0% / 0,10% / 0,20% / 0,50%

---

### Etapa 11 — Diferencial Quant AI

- **Prazo:** `04/07/2026 – 07/07/2026`

Esta etapa transforma o projeto de "CAPM tradicional" em "Quant AI". O fluxo passa a ser:

```text
CAPM → Alpha histórico → Features do alpha → Machine Learning
     → Probabilidade de persistência → Carteira long/short
```

- **Features sugeridas:** alpha dos últimos 3 e 6 meses, volatilidade, beta, R², momentum,
  volume negociado.
- **Modelos:** Random Forest, XGBoost, LightGBM.

A pergunta deixa de ser *"quem tem alpha?"* e passa a ser *"quais alphas têm maior
probabilidade de continuar existindo?"* — formulação muito mais próxima do que uma equipe de
pesquisa quantitativa profissional faria, e que aumenta o potencial competitivo do projeto.
