# Etapa 2 - Notas Metodologicas (Coleta dos Dados)

- Janela de coleta: **2015-01-01 a 2026-05-31**.
- Fonte de precos/volume: Yahoo Finance (`yfinance`), preco **ajustado**.
- Indice de mercado: `^GSPC` (S&P 500).
- Taxa livre de risco: **Yahoo:^IRX** (3-Month T-Bill, % a.a.). Fonte primaria FRED `DTB3`; fallback `^IRX` (Yahoo) se o FRED estiver inacessivel.

## Cobertura
- Tickers no universo: **740**
- Acoes com dados baixados: **625**
- Acoes sem dados: **115** (ver `data/coleta_faltantes.csv`)
- Periodo efetivo das acoes: **2015-01-02 a 2026-05-29**
- Pregoes do indice: **2,868**
- Observacoes da taxa livre de risco: **2,867** (2015-01-02 a 2026-05-29)

## Entregaveis
- `data/stocks.parquet`    - formato longo: `Date, Ticker, adj_close, volume`
- `data/sp500.parquet`     - `Date, adj_close`
- `data/risk_free.parquet` - `Date, rf_annual_pct` (taxa anualizada em %, sem conversao)

## Observacoes e limitacoes
- A coleta inclui ativos **deslistados** do universo point-in-time, evitando
  vies de sobrevivencia. Alguns nomes antigos nao tem dados no Yahoo (ou tiveram
  o ticker reutilizado por outra empresa) e ficam registrados como faltantes.
- `adj_close` ja vem ajustado por proventos/splits (`auto_adjust=True`).
- A taxa esta em % ao ano; a conversao para base diaria ocorre na Etapa 4.
- Fonte da taxa nesta execucao: **Yahoo:^IRX**.

## Reproducao
```
python scripts/etapa2_coleta.py
```

## Ativos com historico curto (< 252 pregoes): 8
(Elegibilidade e point-in-time na Etapa 8; aqui e apenas diagnostico.)