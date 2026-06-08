# Etapa 1 - Notas Metodologicas (Universo Point-in-Time)

- Fonte da composicao e mudancas: Wikipedia - *List of S&P 500 companies* (https://en.wikipedia.org/wiki/List_of_S%26P_500_companies).
- Janela de analise: **2015-01-01 a 2026-05-31**.
- Constituintes atuais (snapshot): **503**.
- Mudancas historicas carregadas: **399**.

## Abordagem
O universo e **variavel no tempo (point-in-time)**: reconstruimos quais
acoes eram constituintes do S&P 500 em cada momento da janela, incluindo
as que **sairam ou foram deslistadas**. Isso elimina o vies de
sobrevivencia. Nao ha filtro estatico de 'X anos de historico ate hoje'.

A elegibilidade final de cada ativo em cada rebalanceamento e decidida no
backtest (Etapas 6-8), exigindo apenas:
1. ser constituinte na data t (resolvido aqui), e
2. ter >= 1 janela de estimacao de historico antes de t (checagem point-in-time
   na coleta/backtest).

A **liquidez** tambem passa a ser checagem point-in-time na coleta (Etapa 2),
e nao criterio de admissao no universo.

## Reconstrucao
1. Composicao atual (tabela 1 da Wikipedia) + mudancas (tabela 2).
2. Rebobina-se as mudancas a partir do conjunto atual para obter a
   composicao em cada data.
3. Avanca-se cronologicamente abrindo/fechando intervalos de pertencimento.

## Resultado
- Tickers distintos que pertenceram ao indice no periodo: **740**
- Intervalos de pertencimento (linhas em `universo.csv`): **748**
- Saidas registradas dentro do periodo: **241**
- Nomes fora da composicao atual (capturados, antes invisiveis): **238**

### Sanity check - membros por data (esperado ~500)
- 2015-01-01: 506
- 2020-06-30: 506
- 2026-05-31: 503

## Distribuicao setorial (tickers distintos)
- N/D: 238
- Industrials: 79
- Financials: 76
- Information Technology: 72
- Health Care: 59
- Consumer Discretionary: 48
- Consumer Staples: 36
- Utilities: 31
- Real Estate: 31
- Materials: 26
- Communication Services: 23
- Energy: 21

## Limitacoes conhecidas
- Setor/Subsetor (GICS) de nomes ja removidos da composicao atual saem
  como `N/D` (a tabela atual da Wikipedia nao os lista); podem ser
  preenchidos na Etapa 2 a partir de outra fonte.
- Mudancas de ticker/renomeacoes podem gerar pequeno ruido de identidade.
- `Data de entrada no indice` aparece como 'anterior a 2015-01-01' quando o ativo ja era membro antes da janela.

## Reproducao
```
python scripts/etapa1_universo.py
```