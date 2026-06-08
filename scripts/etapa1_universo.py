"""
Etapa 1 - Definicao do Universo de Ativos (Desafio Quant AI 2026)
=================================================================

Objetivo
--------
Construir o universo inicial de acoes do S&P 500 e gerar o arquivo
`universo.csv` com as colunas:
    - Ticker
    - Setor          (GICS Sector)
    - Subsetor       (GICS Sub-Industry)
    - Data de entrada no indice
    - Data de saida  (preenchida apenas para constituintes que sairam/foram
                      deslistados; "N/A" para os atuais)

Criterios de selecao aplicados
------------------------------
1. Excluir ADRs.
2. Excluir ativos sem historico minimo de 10 anos de precos (universo de 10 anos).
3. Excluir empresas com liquidez insuficiente (volume financeiro diario medio).

Fontes de dados
---------------
- Composicao atual do S&P 500: Wikipedia ("List of S&P 500 companies"),
  que traz Ticker, Setor (GICS Sector), Subsetor (GICS Sub-Industry) e a
  data de entrada no indice ("Date added").
- Mudancas recentes (entradas/saidas): segunda tabela da mesma pagina, usada
  para documentar o tratamento de vies de sobrevivencia.
- Historico de precos/volume: Yahoo Finance via `yfinance`, usado para checar
  o historico minimo de 5 anos e a liquidez.

Saidas geradas
--------------
- universo.csv                  -> deliverable da Etapa 1 (ativos aprovados)
- data/universo_diagnostico.csv -> todos os candidatos com metricas e motivo
- data/universo_excluidos.csv   -> apenas os excluidos, com o motivo
- data/sp500_wikipedia_raw.csv  -> snapshot bruto da composicao (proveniencia)
- data/sp500_mudancas_raw.csv   -> mudancas historicas (entradas/saidas)
- NOTAS_ETAPA1.md               -> nota metodologica e tratamento do vies
"""

from __future__ import annotations

import io
import sys
import time
from pathlib import Path

import pandas as pd
import requests
import yfinance as yf

# --------------------------------------------------------------------------- #
# Parametros configuraveis
# --------------------------------------------------------------------------- #
WIKI_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
HIST_START = "2014-01-01"          # margem para checar 10 anos de historico
MIN_YEARS = 10.0                   # historico minimo exigido (anos) - universo de 10 anos
MIN_TRADING_DAYS = 10 * 250        # ~10 anos de pregoes (checagem secundaria)
MIN_ADV_USD = 5_000_000.0          # liquidez minima: volume financeiro diario medio (USD)
DOWNLOAD_CHUNK = 100               # tickers por lote no download do yfinance

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)

# ADRs conhecidos (salvaguarda). O S&P 500 exige domicilio nos EUA, entao na
# pratica ADRs nao integram o indice; a lista fica como rede de seguranca e
# pode ser ampliada se a fonte mudar.
KNOWN_ADRS: set[str] = set()


def log(msg: str) -> None:
    print(msg, flush=True)


# --------------------------------------------------------------------------- #
# 1. Baixar composicao do S&P 500 (Wikipedia)
# --------------------------------------------------------------------------- #
def fetch_sp500_composition() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Retorna (composicao_atual, mudancas_historicas)."""
    headers = {"User-Agent": "Mozilla/5.0 (Quant-AI-2026 universe builder)"}
    resp = requests.get(WIKI_URL, headers=headers, timeout=60)
    resp.raise_for_status()
    tables = pd.read_html(io.StringIO(resp.text))

    # A 1a tabela e a composicao atual; a 2a sao as mudancas (added/removed).
    constituents = tables[0].copy()
    changes = tables[1].copy() if len(tables) > 1 else pd.DataFrame()

    # Normaliza nomes de coluna da composicao atual.
    rename = {
        "Symbol": "Ticker",
        "Security": "Empresa",
        "GICS Sector": "Setor",
        "GICS Sub-Industry": "Subsetor",
        "Date added": "Data de entrada no indice",
    }
    constituents = constituents.rename(columns=rename)
    keep = ["Ticker", "Empresa", "Setor", "Subsetor", "Data de entrada no indice"]
    keep = [c for c in keep if c in constituents.columns]
    constituents = constituents[keep].copy()

    # Limpeza basica.
    constituents["Ticker"] = (
        constituents["Ticker"].astype(str).str.strip().str.upper()
    )
    constituents = constituents.drop_duplicates(subset="Ticker").reset_index(drop=True)

    return constituents, changes


def to_yf_symbol(ticker: str) -> str:
    """Wikipedia usa 'BRK.B'; o Yahoo Finance usa 'BRK-B'."""
    return ticker.replace(".", "-").strip().upper()


# --------------------------------------------------------------------------- #
# 2. Baixar historico de precos/volume e calcular metricas
# --------------------------------------------------------------------------- #
def download_prices(yf_symbols: list[str]) -> pd.DataFrame:
    """Baixa Close (ajustado) e Volume; retorna painel concatenado por ticker."""
    frames: list[pd.DataFrame] = []
    for i in range(0, len(yf_symbols), DOWNLOAD_CHUNK):
        chunk = yf_symbols[i : i + DOWNLOAD_CHUNK]
        log(f"  baixando precos {i + 1}-{i + len(chunk)} de {len(yf_symbols)} ...")
        for attempt in range(3):
            try:
                data = yf.download(
                    chunk,
                    start=HIST_START,
                    auto_adjust=True,
                    progress=False,
                    group_by="ticker",
                    threads=True,
                )
                break
            except Exception as exc:  # noqa: BLE001
                log(f"    tentativa {attempt + 1} falhou: {exc}")
                time.sleep(3)
        else:
            log(f"    lote {i} pulado apos 3 tentativas")
            continue

        # Reorganiza para formato longo: (ticker, Date, Close, Volume).
        for sym in chunk:
            try:
                sub = data[sym][["Close", "Volume"]].copy()
            except (KeyError, TypeError):
                continue
            sub = sub.dropna(how="all")
            if sub.empty:
                continue
            sub["yf_symbol"] = sym
            frames.append(sub)
        time.sleep(1)

    if not frames:
        return pd.DataFrame()
    return pd.concat(frames)


def compute_metrics(prices: pd.DataFrame) -> pd.DataFrame:
    """Calcula, por ticker: 1a/ultima data, anos, n_obs e volume financeiro medio."""
    rows = []
    if prices.empty:
        return pd.DataFrame(
            columns=[
                "yf_symbol", "primeira_data", "ultima_data",
                "anos_historico", "n_obs", "adv_usd",
            ]
        )
    for sym, g in prices.groupby("yf_symbol"):
        g = g.dropna(subset=["Close"])
        if g.empty:
            continue
        first = g.index.min()
        last = g.index.max()
        years = (last - first).days / 365.25
        n_obs = int(g["Close"].notna().sum())
        adv = float((g["Close"] * g["Volume"]).mean())
        rows.append(
            {
                "yf_symbol": sym,
                "primeira_data": first.date().isoformat(),
                "ultima_data": last.date().isoformat(),
                "anos_historico": round(years, 2),
                "n_obs": n_obs,
                "adv_usd": adv,
            }
        )
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------- #
# 3. Aplicar filtros e montar o universo
# --------------------------------------------------------------------------- #
def build_universe() -> None:
    log("[1/4] Baixando composicao do S&P 500 (Wikipedia)...")
    constituents, changes = fetch_sp500_composition()
    constituents.to_csv(DATA_DIR / "sp500_wikipedia_raw.csv", index=False)
    if not changes.empty:
        changes.to_csv(DATA_DIR / "sp500_mudancas_raw.csv", index=False)
    log(f"      {len(constituents)} constituintes atuais coletados.")

    constituents["yf_symbol"] = constituents["Ticker"].map(to_yf_symbol)

    log("[2/4] Baixando historico de precos/volume (Yahoo Finance)...")
    prices = download_prices(constituents["yf_symbol"].tolist())
    metrics = compute_metrics(prices)
    log(f"      metricas calculadas para {len(metrics)} ativos.")

    df = constituents.merge(metrics, on="yf_symbol", how="left")

    log("[3/4] Aplicando criterios de selecao...")
    # Referencia de data = ultima data disponivel no painel (robusto a quando roda).
    ref_end = pd.to_datetime(df["ultima_data"]).max()

    def reason(row) -> str:
        motivos = []
        if row["Ticker"] in KNOWN_ADRS:
            motivos.append("ADR")
        if pd.isna(row.get("n_obs")) or pd.isna(row.get("anos_historico")):
            motivos.append("sem dados de preco")
            return "; ".join(motivos)
        if row["anos_historico"] < MIN_YEARS or row["n_obs"] < MIN_TRADING_DAYS:
            motivos.append(f"historico < {MIN_YEARS:.0f} anos")
        if pd.isna(row.get("adv_usd")) or row["adv_usd"] < MIN_ADV_USD:
            motivos.append("liquidez insuficiente")
        return "; ".join(motivos)

    df["motivo_exclusao"] = df.apply(reason, axis=1)
    df["aprovado"] = df["motivo_exclusao"].eq("")
    df["Data de saida"] = "N/A"  # composicao atual: ativos ainda no indice

    # Diagnostico completo (todos os candidatos).
    diag_cols = [
        "Ticker", "Empresa", "Setor", "Subsetor",
        "Data de entrada no indice", "Data de saida",
        "yf_symbol", "primeira_data", "ultima_data",
        "anos_historico", "n_obs", "adv_usd",
        "aprovado", "motivo_exclusao",
    ]
    diag = df[[c for c in diag_cols if c in df.columns]].copy()
    diag.to_csv(DATA_DIR / "universo_diagnostico.csv", index=False)

    excluidos = diag[~diag["aprovado"]].copy()
    excluidos.to_csv(DATA_DIR / "universo_excluidos.csv", index=False)

    # Deliverable: universo.csv (apenas aprovados, colunas da especificacao).
    universo = df[df["aprovado"]].copy()
    out_cols = [
        "Ticker", "Setor", "Subsetor",
        "Data de entrada no indice", "Data de saida",
    ]
    universo = universo[out_cols].sort_values("Ticker").reset_index(drop=True)
    universo.to_csv(ROOT / "universo.csv", index=False)

    log("[4/4] Resumo")
    log(f"      Candidatos (S&P 500 atual): {len(df)}")
    log(f"      Aprovados (universo final): {len(universo)}")
    log(f"      Excluidos: {len(excluidos)}")
    if not excluidos.empty:
        by_reason = (
            excluidos["motivo_exclusao"].value_counts().to_dict()
        )
        for motivo, qtd in by_reason.items():
            log(f"        - {motivo}: {qtd}")
    log(f"      Data de referencia (ultima cotacao): {ref_end.date() if pd.notna(ref_end) else 'N/D'}")

    # Validacao do tamanho do universo (esperado 400-500).
    if 400 <= len(universo) <= 500:
        log("      OK: universo dentro do intervalo esperado (400-500).")
    else:
        log("      ATENCAO: universo FORA do intervalo 400-500 - revisar criterios.")

    write_notes(df, universo, excluidos, ref_end, changes)
    log(f"\nArquivos gerados em: {ROOT}")


def write_notes(df, universo, excluidos, ref_end, changes) -> None:
    """Gera a nota metodologica (NOTAS_ETAPA1.md)."""
    n_total = len(df)
    n_aprov = len(universo)
    n_excl = len(excluidos)
    ref = ref_end.date().isoformat() if pd.notna(ref_end) else "N/D"
    by_reason = excluidos["motivo_exclusao"].value_counts().to_dict() if n_excl else {}
    setores = (
        universo["Setor"].value_counts() if "Setor" in universo else pd.Series(dtype=int)
    )

    linhas = [
        "# Etapa 1 - Notas Metodologicas (Definicao do Universo)",
        "",
        f"- Fonte da composicao: Wikipedia - *List of S&P 500 companies* ({WIKI_URL}).",
        "- Fonte de precos/volume: Yahoo Finance (`yfinance`).",
        f"- Data de referencia (ultima cotacao disponivel): **{ref}**.",
        f"- Periodo de historico baixado: a partir de {HIST_START}.",
        "",
        "## Criterios aplicados",
        f"1. **Excluir ADRs.** O S&P 500 exige domicilio nos EUA, portanto ADRs nao "
        f"integram o indice por construcao. Mantida lista de seguranca "
        f"(`KNOWN_ADRS`), atualmente vazia.",
        f"2. **Historico minimo de 5 anos.** Exigido `anos_historico >= {MIN_YEARS:.0f}` "
        f"e `n_obs >= {MIN_TRADING_DAYS}` pregoes.",
        f"3. **Liquidez minima.** Exigido volume financeiro diario medio "
        f"(`Close*Volume`) `>= US$ {MIN_ADV_USD:,.0f}`.",
        "",
        "## Resultado",
        f"- Candidatos (constituintes atuais): **{n_total}**",
        f"- Universo final aprovado: **{n_aprov}**",
        f"- Excluidos: **{n_excl}**",
    ]
    for motivo, qtd in by_reason.items():
        linhas.append(f"  - {motivo}: {qtd}")
    linhas += [
        "",
        "## Distribuicao setorial do universo final",
    ]
    for setor, qtd in setores.items():
        linhas.append(f"- {setor}: {qtd}")

    linhas += [
        "",
        "## Tratamento do vies de sobrevivencia",
        "O deliverable `universo.csv` parte da composicao **atual** do S&P 500, o que,",
        "isoladamente, embute vies de sobrevivencia (empresas removidas/deslistadas",
        "no passado nao aparecem). Para mitigar e documentar:",
        "",
        "- A tabela de **mudancas historicas** do indice foi salva em",
        "  `data/sp500_mudancas_raw.csv` (entradas e saidas com datas), permitindo",
        "  reconstruir constituintes passados nas etapas seguintes.",
        "- A coluna **`Data de saida`** ja existe no schema (preenchida com `N/A` para",
        "  os ativos atuais) para receber ativos historicos quando incorporados.",
        "- Todas as exclusoes ficam registradas em `data/universo_excluidos.csv` com o",
        "  respectivo motivo, e o diagnostico completo (metricas por ativo) em",
        "  `data/universo_diagnostico.csv`.",
        "",
        "> Recomendacao para a Etapa 2: ao baixar precos, incluir tambem os ativos",
        "> removidos do indice durante o periodo de analise (a partir de",
        "> `sp500_mudancas_raw.csv`) e preencher `Data de saida`, eliminando o vies.",
        "",
        "## Reproducao",
        "```",
        "python scripts/etapa1_universo.py",
        "```",
    ]
    (ROOT / "NOTAS_ETAPA1.md").write_text("\n".join(linhas), encoding="utf-8")


if __name__ == "__main__":
    try:
        build_universe()
    except Exception as exc:  # noqa: BLE001
        log(f"ERRO: {exc}")
        raise
