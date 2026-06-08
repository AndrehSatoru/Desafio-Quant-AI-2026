# Etapa 1 - Notas Metodologicas (Definicao do Universo)

- Fonte da composicao: Wikipedia - *List of S&P 500 companies* (https://en.wikipedia.org/wiki/List_of_S%26P_500_companies).
- Fonte de precos/volume: Yahoo Finance (`yfinance`).
- Data de referencia (ultima cotacao disponivel): **2026-06-08**.
- Periodo de historico baixado: a partir de 2014-01-01.

## Criterios aplicados
1. **Excluir ADRs.** O S&P 500 exige domicilio nos EUA, portanto ADRs nao integram o indice por construcao. Mantida lista de seguranca (`KNOWN_ADRS`), atualmente vazia.
2. **Historico minimo de 5 anos.** Exigido `anos_historico >= 10` e `n_obs >= 2500` pregoes.
3. **Liquidez minima.** Exigido volume financeiro diario medio (`Close*Volume`) `>= US$ 5,000,000`.

## Resultado
- Candidatos (constituintes atuais): **503**
- Universo final aprovado: **467**
- Excluidos: **36**
  - historico < 10 anos: 36

## Distribuicao setorial do universo final
- Financials: 74
- Industrials: 70
- Information Technology: 65
- Health Care: 56
- Consumer Discretionary: 45
- Consumer Staples: 35
- Utilities: 29
- Real Estate: 29
- Materials: 24
- Energy: 20
- Communication Services: 20

## Tratamento do vies de sobrevivencia
O deliverable `universo.csv` parte da composicao **atual** do S&P 500, o que,
isoladamente, embute vies de sobrevivencia (empresas removidas/deslistadas
no passado nao aparecem). Para mitigar e documentar:

- A tabela de **mudancas historicas** do indice foi salva em
  `data/sp500_mudancas_raw.csv` (entradas e saidas com datas), permitindo
  reconstruir constituintes passados nas etapas seguintes.
- A coluna **`Data de saida`** ja existe no schema (preenchida com `N/A` para
  os ativos atuais) para receber ativos historicos quando incorporados.
- Todas as exclusoes ficam registradas em `data/universo_excluidos.csv` com o
  respectivo motivo, e o diagnostico completo (metricas por ativo) em
  `data/universo_diagnostico.csv`.

> Recomendacao para a Etapa 2: ao baixar precos, incluir tambem os ativos
> removidos do indice durante o periodo de analise (a partir de
> `sp500_mudancas_raw.csv`) e preencher `Data de saida`, eliminando o vies.

## Reproducao
```
python scripts/etapa1_universo.py
```