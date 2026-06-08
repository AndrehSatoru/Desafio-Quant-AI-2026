"""
Etapa 2 - Coleta dos Dados (Desafio Quant AI 2026)
==================================================

Objetivo
--------
Baixar os dados historicos necessarios para a analise, a partir do universo
point-in-time da Etapa 1 (`universo.csv`), incluindo os ativos que sairam/foram
deslistados durante o periodo (essencial para nao reintroduzir vies de
sobrevivencia).

Dados coletados
---------------
1. Acoes  -> preco ajustado (Adjusted Close) e Volume, por ticker.
2. Mercado-> S&P 500 (`^GSPC`).
3. Taxa livre de risco -> FRED `DTB3` (3-Month Treasury Bill, Secondary Market
   Rate, base de desconto, % ao ano), via CSV publico do FRED (sem API key).

Periodo
-------
2015-01-01 a 2026-05-31 (janela de analise; ~11 anos).

Formato de saida
----------------
- data/stocks.parquet    -> formato longo: Date, Ticker, adj_close, volume
- data/sp500.parquet     -> Date, adj_close
- data/risk_free.parquet -> Date, dtb3  (taxa anualizada em %, sem conversao)

O formato longo e proposital: ativos deslistados tem janelas de datas
diferentes, e o formato longo lida com isso sem matrizes esparsas gigantes.
A conversao da taxa para base diaria fica para a Etapa 4.

Observacoes
-----------
- Tickers da Wikipedia usam '.', o Yahoo usa '-' (ex.: BRK.B -> BRK-B).
- Tickers que falham ou nao retornam dados sao registrados em
  data/coleta_faltantes.csv (esperado para alguns nomes antigos/deslistados).
"""

from __future__ import annotations

import io
import time
from pathlib import Path

import pandas as pd
import requests
import yfinance as yf

# --------------------------------------------------------------------------- #
# Parametros
# --------------------------------------------------------------------------- #
START = "2015-01-01"
END = "2026-05-31"
END_EXCL = "2026-06-01"            # yfinance trata `end` como exclusivo
MARKET_TICKER = "^GSPC"
FRED_SERIES = "DTB3"
DOWNLOAD_CHUNK = 80
MAX_RETRIES = 3

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)
UNIVERSO = ROOT / "universo.csv"


def log(msg: str) -> None:
    print(msg, flush=True)


def to_yf_symbol(ticker: str) -> str:
    return str(ticker).replace(".", "-").strip().upper()


# --------------------------------------------------------------------------- #
# 1. Tickers do universo (point-in-time)
# --------------------------------------------------------------------------- #
def load_universe_tickers() -> list[str]:
    if not UNIVERSO.exists():
        raise FileNotFoundError(
            f"{UNIVERSO} nao encontrado. Rode antes: python scripts/etapa1_universo.py"
        )
    df = pd.read_csv(UNIVERSO)
    tickers = sorted(df["Ticker"].dropna().astype(str).str.strip().str.upper().unique())
    return tickers


# --------------------------------------------------------------------------- #
# 2. Download de precos/volume (acoes + indice)
# --------------------------------------------------------------------------- #
def download_panel(yf_symbols: list[str]) -> tuple[pd.DataFrame, set[str]]:
    """Baixa Close ajustado e Volume. Retorna (df_longo, simbolos_sem_dados)."""
    frames: list[pd.DataFrame] = []
    obtidos: set[str] = set()

    for i in range(0, len(yf_symbols), DOWNLOAD_CHUNK):
        chunk = yf_symbols[i : i + DOWNLOAD_CHUNK]
        log(f"  baixando {i + 1}-{i + len(chunk)} de {len(yf_symbols)} ...")
        data = None
        for attempt in range(MAX_RETRIES):
            try:
                data = yf.download(
                    chunk,
                    start=START,
                    end=END_EXCL,
                    auto_adjust=True,
                    progress=False,
                    group_by="ticker",
                    threads=True,
                )
                break
            except Exception as exc:  # noqa: BLE001
                log(f"    tentativa {attempt + 1} falhou: {exc}")
                time.sleep(3)
        if data is None or data.empty:
            continue

        for sym in chunk:
            try:
                sub = data[sym][["Close", "Volume"]].copy() if len(chunk) > 1 else data[["Close", "Volume"]].copy()
            except (KeyError, TypeError):
                continue
            sub = sub.dropna(subset=["Close"])
            if sub.empty:
                continue
            # reset_index() poe a data como 1a coluna (nome varia: Date/Datetime).
            sub = sub.reset_index()
            sub.columns = ["Date", "adj_close", "volume"]
            sub["Ticker"] = sym
            frames.append(sub[["Date", "Ticker", "adj_close", "volume"]])
            obtidos.add(sym)
        time.sleep(1)

    faltantes = set(yf_symbols) - obtidos
    if not frames:
        return pd.DataFrame(columns=["Date", "Ticker", "adj_close", "volume"]), faltantes
    panel = pd.concat(frames, ignore_index=True)
    panel["Date"] = pd.to_datetime(panel["Date"]).dt.tz_localize(None)
    panel = panel.sort_values(["Ticker", "Date"]).reset_index(drop=True)
    return panel, faltantes


def download_market() -> pd.DataFrame:
    """Baixa o indice de mercado (single ticker). Retorna Date, adj_close."""
    data = yf.download(MARKET_TICKER, start=START, end=END_EXCL, auto_adjust=True, progress=False)
    close = data["Close"]
    if isinstance(close, pd.DataFrame):  # colunas em MultiIndex p/ ticker unico
        close = close.iloc[:, 0]
    mkt = close.dropna().reset_index()
    mkt.columns = ["Date", "adj_close"]
    mkt["Date"] = pd.to_datetime(mkt["Date"]).dt.tz_localize(None)
    return mkt.sort_values("Date").reset_index(drop=True)


# --------------------------------------------------------------------------- #
# 3. Taxa livre de risco
# --------------------------------------------------------------------------- #
# Fonte primaria: FRED `DTB3` (3-Month T-Bill, base de desconto, % a.a.).
# Fallback: `^IRX` (CBOE 13-Week T-Bill yield) via Yahoo - mesmo instrumento,
# usado quando o FRED esta inacessivel. Ambos em % ao ano, mesma escala.
def _risk_free_from_fred() -> pd.DataFrame:
    url = (
        f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={FRED_SERIES}"
        f"&cosd={START}&coed={END}"
    )
    resp = requests.get(url, timeout=20, headers={"User-Agent": "Quant-AI-2026"})
    resp.raise_for_status()
    raw = pd.read_csv(io.StringIO(resp.text))
    date_col, val_col = raw.columns[0], raw.columns[1]
    rf = raw.rename(columns={date_col: "Date", val_col: "rf_annual_pct"})
    rf["Date"] = pd.to_datetime(rf["Date"], errors="coerce")
    rf["rf_annual_pct"] = pd.to_numeric(rf["rf_annual_pct"], errors="coerce")  # "." -> NaN
    rf = rf.dropna(subset=["Date", "rf_annual_pct"]).sort_values("Date").reset_index(drop=True)
    return rf


def _risk_free_from_yahoo() -> pd.DataFrame:
    data = yf.download("^IRX", start=START, end=END_EXCL, auto_adjust=True, progress=False)
    close = data["Close"]
    if isinstance(close, pd.DataFrame):
        close = close.iloc[:, 0]
    rf = close.dropna().reset_index()
    rf.columns = ["Date", "rf_annual_pct"]
    rf["Date"] = pd.to_datetime(rf["Date"]).dt.tz_localize(None)
    return rf.sort_values("Date").reset_index(drop=True)


def download_risk_free() -> tuple[pd.DataFrame, str]:
    """Retorna (df[Date, rf_annual_pct], fonte). Tenta FRED; cai para ^IRX."""
    for attempt in range(MAX_RETRIES):
        try:
            rf = _risk_free_from_fred()
            if not rf.empty:
                return rf, f"FRED:{FRED_SERIES}"
        except Exception as exc:  # noqa: BLE001
            log(f"    FRED tentativa {attempt + 1} falhou: {type(exc).__name__}")
            time.sleep(2)
    log("    FRED inacessivel -> usando fallback ^IRX (Yahoo, 13-Week T-Bill).")
    return _risk_free_from_yahoo(), "Yahoo:^IRX"


# --------------------------------------------------------------------------- #
# 4. Orquestracao
# --------------------------------------------------------------------------- #
def collect() -> None:
    log("[1/4] Lendo universo point-in-time...")
    tickers = load_universe_tickers()
    yf_map = {to_yf_symbol(t): t for t in tickers}
    yf_symbols = sorted(yf_map)
    log(f"      {len(tickers)} tickers distintos no universo.")

    log("[2/4] Baixando precos/volume das acoes (Yahoo Finance)...")
    stocks, faltantes = download_panel(yf_symbols)
    # Volta ao ticker original (estilo Wikipedia) para casar com universo.csv.
    stocks["Ticker"] = stocks["Ticker"].map(yf_map).fillna(stocks["Ticker"])
    n_obtidos = stocks["Ticker"].nunique()
    stocks.to_parquet(DATA_DIR / "stocks.parquet", index=False)
    log(f"      acoes com dados: {n_obtidos} | sem dados: {len(faltantes)}")
    log(f"      observacoes (linhas): {len(stocks):,}")

    log("[3/4] Baixando indice de mercado (^GSPC)...")
    market = download_market()
    market.to_parquet(DATA_DIR / "sp500.parquet", index=False)
    log(f"      pregoes do indice: {len(market):,}")

    log("[4/4] Baixando taxa livre de risco...")
    rf, rf_fonte = download_risk_free()
    rf.to_parquet(DATA_DIR / "risk_free.parquet", index=False)
    log(f"      observacoes da taxa: {len(rf):,} | fonte: {rf_fonte}")

    # Registro de faltantes (esperado para nomes antigos/deslistados).
    if faltantes:
        falt_orig = sorted(yf_map.get(s, s) for s in faltantes)
        pd.DataFrame({"Ticker": falt_orig}).to_csv(
            DATA_DIR / "coleta_faltantes.csv", index=False
        )

    write_notes(tickers, stocks, market, rf, rf_fonte, faltantes, yf_map)
    log(f"\nArquivos gerados em: {DATA_DIR}")


def write_notes(tickers, stocks, market, rf, rf_fonte, faltantes, yf_map) -> None:
    n_total = len(tickers)
    n_ok = stocks["Ticker"].nunique()
    cobertura = (
        stocks.groupby("Ticker")["Date"].agg(["min", "max", "count"])
        if not stocks.empty else pd.DataFrame()
    )
    dt_ini = stocks["Date"].min() if not stocks.empty else None
    dt_fim = stocks["Date"].max() if not stocks.empty else None
    rf_ini = rf["Date"].min() if not rf.empty else None
    rf_fim = rf["Date"].max() if not rf.empty else None

    linhas = [
        "# Etapa 2 - Notas Metodologicas (Coleta dos Dados)",
        "",
        f"- Janela de coleta: **{START} a {END}**.",
        f"- Fonte de precos/volume: Yahoo Finance (`yfinance`), preco **ajustado**.",
        f"- Indice de mercado: `{MARKET_TICKER}` (S&P 500).",
        f"- Taxa livre de risco: **{rf_fonte}** (3-Month T-Bill, % a.a.). "
        f"Fonte primaria FRED `{FRED_SERIES}`; fallback `^IRX` (Yahoo) se o FRED "
        f"estiver inacessivel.",
        "",
        "## Cobertura",
        f"- Tickers no universo: **{n_total}**",
        f"- Acoes com dados baixados: **{n_ok}**",
        f"- Acoes sem dados: **{len(faltantes)}** (ver `data/coleta_faltantes.csv`)",
        f"- Periodo efetivo das acoes: **{dt_ini.date() if dt_ini is not None else 'N/D'} "
        f"a {dt_fim.date() if dt_fim is not None else 'N/D'}**",
        f"- Pregoes do indice: **{len(market):,}**",
        f"- Observacoes da taxa livre de risco: **{len(rf):,}** "
        f"({rf_ini.date() if rf_ini is not None else 'N/D'} a "
        f"{rf_fim.date() if rf_fim is not None else 'N/D'})",
        "",
        "## Entregaveis",
        "- `data/stocks.parquet`    - formato longo: `Date, Ticker, adj_close, volume`",
        "- `data/sp500.parquet`     - `Date, adj_close`",
        "- `data/risk_free.parquet` - `Date, rf_annual_pct` (taxa anualizada em %, sem conversao)",
        "",
        "## Observacoes e limitacoes",
        "- A coleta inclui ativos **deslistados** do universo point-in-time, evitando",
        "  vies de sobrevivencia. Alguns nomes antigos nao tem dados no Yahoo (ou tiveram",
        "  o ticker reutilizado por outra empresa) e ficam registrados como faltantes.",
        "- `adj_close` ja vem ajustado por proventos/splits (`auto_adjust=True`).",
        "- A taxa esta em % ao ano; a conversao para base diaria ocorre na Etapa 4.",
        f"- Fonte da taxa nesta execucao: **{rf_fonte}**.",
        "",
        "## Reproducao",
        "```",
        "python scripts/etapa2_coleta.py",
        "```",
    ]
    if not cobertura.empty:
        curtos = cobertura[cobertura["count"] < 252].sort_values("count")
        linhas += [
            "",
            f"## Ativos com historico curto (< 252 pregoes): {len(curtos)}",
            "(Elegibilidade e point-in-time na Etapa 8; aqui e apenas diagnostico.)",
        ]
    (ROOT / "NOTAS_ETAPA2.md").write_text("\n".join(linhas), encoding="utf-8")


if __name__ == "__main__":
    try:
        collect()
    except Exception as exc:  # noqa: BLE001
        log(f"ERRO: {exc}")
        raise
