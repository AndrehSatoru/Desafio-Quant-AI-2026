"""
Etapa 1 - Definicao do Universo de Ativos (Desafio Quant AI 2026)
=================================================================

Objetivo
--------
Construir um universo *point-in-time* (variavel no tempo) das acoes do
S&P 500 para a janela de analise, incluindo os ativos que SAIRAM/foram
deslistados durante o periodo. Isso elimina o vies de sobrevivencia: o
backtest com janela movel (Etapas 6-8) decide a elegibilidade de cada
ativo em cada data, e nao um filtro estatico "ter X anos de historico ate
hoje".

Por que mudou em relacao a versao anterior
------------------------------------------
A versao antiga partia da composicao ATUAL do S&P 500 e exigia >= 10 anos
de historico de precos. Isso embutia vies de sobrevivencia (so entravam
empresas que duraram 10 anos e que ainda estao no indice) e jogava fora
ativos negociaveis na epoca (ex.: IPO em 2019, com 1 ano de dados em 2020
ja seria operavel na janela movel). Num desenho point-in-time com janela
movel de estimacao, basta que o ativo:
    (a) fosse constituinte do S&P 500 na data t, e
    (b) tivesse >= 1 janela de estimacao de historico antes de t.
A condicao (a) e resolvida aqui (Etapa 1). A condicao (b) e a liquidez sao
checagens point-in-time aplicadas na coleta/backtest (Etapas 2 e 8), NAO
um filtro de admissao no universo.

Metodo de reconstrucao
----------------------
1. Baixa a composicao ATUAL (Wikipedia, tabela 1) e a tabela de MUDANCAS
   historicas (tabela 2: "Added"/"Removed" por data).
2. Rebobina as mudancas a partir do conjunto atual para obter a composicao
   exata em ANALYSIS_START.
3. Avanca cronologicamente pelas mudancas dentro da janela, abrindo e
   fechando intervalos de pertencimento por ticker.

Saidas geradas
--------------
- universo.csv                  -> deliverable: 1 linha por intervalo de
                                   pertencimento (Ticker, Setor, Subsetor,
                                   Data de entrada, Data de saida, flag atual)
- data/universo_intervalos.csv  -> mesmo conteudo, com metadados extras
- data/sp500_wikipedia_raw.csv  -> snapshot bruto da composicao (proveniencia)
- data/sp500_mudancas_raw.csv   -> mudancas historicas (entradas/saidas)
- NOTAS_ETAPA1.md               -> nota metodologica
"""

from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
import requests

# --------------------------------------------------------------------------- #
# Parametros configuraveis
# --------------------------------------------------------------------------- #
WIKI_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
ANALYSIS_START = pd.Timestamp("2015-01-01")   # inicio da janela de analise
ANALYSIS_END = pd.Timestamp("2026-05-31")     # fim da janela de analise

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(exist_ok=True)

# Datas de checagem da contagem de membros (sanity check: deve ficar ~500).
CHECK_DATES = [ANALYSIS_START, pd.Timestamp("2020-06-30"), ANALYSIS_END]


def log(msg: str) -> None:
    print(msg, flush=True)


def clean_ticker(value) -> str:
    """Normaliza um ticker; retorna '' para celulas vazias/NaN."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    t = str(value).strip().upper()
    if t in {"", "NAN", "NONE", "—", "-"}:
        return ""
    return t


# --------------------------------------------------------------------------- #
# 1. Baixar composicao atual + mudancas historicas (Wikipedia)
# --------------------------------------------------------------------------- #
def fetch_sp500_tables() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Retorna (composicao_atual, mudancas_historicas)."""
    headers = {"User-Agent": "Mozilla/5.0 (Quant-AI-2026 universe builder)"}
    resp = requests.get(WIKI_URL, headers=headers, timeout=60)
    resp.raise_for_status()
    tables = pd.read_html(io.StringIO(resp.text))

    constituents = tables[0].copy()
    changes = tables[1].copy() if len(tables) > 1 else pd.DataFrame()

    rename = {
        "Symbol": "Ticker",
        "Security": "Empresa",
        "GICS Sector": "Setor",
        "GICS Sub-Industry": "Subsetor",
        "Date added": "Data de entrada no indice",
    }
    constituents = constituents.rename(columns=rename)
    keep = ["Ticker", "Empresa", "Setor", "Subsetor", "Data de entrada no indice"]
    constituents = constituents[[c for c in keep if c in constituents.columns]].copy()
    constituents["Ticker"] = constituents["Ticker"].map(clean_ticker)
    constituents = (
        constituents[constituents["Ticker"] != ""]
        .drop_duplicates(subset="Ticker")
        .reset_index(drop=True)
    )
    return constituents, changes


def parse_changes(changes_raw: pd.DataFrame) -> pd.DataFrame:
    """Normaliza a tabela de mudancas para colunas: date, add, remove, reason."""
    if changes_raw.empty:
        return pd.DataFrame(columns=["date", "add", "remove", "reason"])

    df = changes_raw.copy()
    # A tabela vem com cabecalho de 2 niveis (Added->Ticker/Security, etc.).
    # Selecionamos por posicao: 0=Date, 1=Added Ticker, 3=Removed Ticker, 5=Reason.
    ncols = df.shape[1]
    df.columns = list(range(ncols))
    out = pd.DataFrame()
    out["date"] = pd.to_datetime(df[0].astype(str), errors="coerce")
    out["add"] = df[1].map(clean_ticker) if ncols > 1 else ""
    out["remove"] = df[3].map(clean_ticker) if ncols > 3 else ""
    out["reason"] = df[5].astype(str) if ncols > 5 else ""
    out = out.dropna(subset=["date"]).reset_index(drop=True)
    return out


# --------------------------------------------------------------------------- #
# 2. Reconstrucao point-in-time do pertencimento ao indice
# --------------------------------------------------------------------------- #
def membership_at(current_set: set[str], changes: pd.DataFrame, date: pd.Timestamp) -> set[str]:
    """Rebobina as mudancas para obter o conjunto de membros em `date`."""
    state = set(current_set)
    for _, r in changes.sort_values("date", ascending=False).iterrows():
        if r["date"] <= date:
            break
        # Desfaz a mudanca: quem foi adicionado depois de `date` nao era membro;
        # quem foi removido depois de `date` ainda era membro.
        if r["add"]:
            state.discard(r["add"])
        if r["remove"]:
            state.add(r["remove"])
    return state


def reconstruct_intervals(
    current: pd.DataFrame,
    changes: pd.DataFrame,
    start: pd.Timestamp,
    end: pd.Timestamp,
) -> list[dict]:
    """Constroi a lista de intervalos de pertencimento dentro de [start, end].

    Cada item: {ticker, inicio, fim (None=ainda membro em `end`), entrada_real}.
    """
    current_set = set(current["Ticker"])
    comp_entry = dict(zip(current["Ticker"], current["Data de entrada no indice"]))

    members_start = membership_at(current_set, changes, start)

    intervals: list[dict] = []
    open_iv: dict[str, dict] = {}

    pre_window = f"anterior a {start.date().isoformat()}"
    for t in members_start:
        entrada = comp_entry.get(t) if t in current_set else None
        entrada = entrada if isinstance(entrada, str) and entrada else pre_window
        open_iv[t] = {"inicio": start, "entrada_real": entrada}

    chg_in = changes[(changes["date"] > start) & (changes["date"] <= end)].sort_values("date")
    for _, r in chg_in.iterrows():
        d = r["date"]
        rt, at = r["remove"], r["add"]
        if rt and rt in open_iv:
            iv = open_iv.pop(rt)
            intervals.append(
                {"ticker": rt, "inicio": iv["inicio"], "fim": d, "entrada_real": iv["entrada_real"]}
            )
        if at and at not in open_iv:
            open_iv[at] = {"inicio": d, "entrada_real": d.date().isoformat()}

    for t, iv in open_iv.items():
        intervals.append(
            {"ticker": t, "inicio": iv["inicio"], "fim": None, "entrada_real": iv["entrada_real"]}
        )

    intervals.sort(key=lambda x: (x["ticker"], x["inicio"]))
    return intervals


# --------------------------------------------------------------------------- #
# 3. Montagem do deliverable
# --------------------------------------------------------------------------- #
def build_universe() -> None:
    log("[1/3] Baixando composicao atual + mudancas (Wikipedia)...")
    current, changes_raw = fetch_sp500_tables()
    current.to_csv(DATA_DIR / "sp500_wikipedia_raw.csv", index=False)
    if not changes_raw.empty:
        changes_raw.to_csv(DATA_DIR / "sp500_mudancas_raw.csv", index=False)
    changes = parse_changes(changes_raw)
    log(f"      {len(current)} constituintes atuais; {len(changes)} mudancas historicas.")

    log("[2/3] Reconstruindo pertencimento point-in-time...")
    intervals = reconstruct_intervals(current, changes, ANALYSIS_START, ANALYSIS_END)

    sec = dict(zip(current["Ticker"], current["Setor"]))
    sub = dict(zip(current["Ticker"], current["Subsetor"]))
    current_set = set(current["Ticker"])

    rows = []
    for iv in intervals:
        t = iv["ticker"]
        rows.append(
            {
                "Ticker": t,
                "Setor": sec.get(t, "N/D"),
                "Subsetor": sub.get(t, "N/D"),
                "Data de entrada no indice": iv["entrada_real"],
                "Data de saida do indice": iv["fim"].date().isoformat() if iv["fim"] else "N/A",
                "Inicio na janela": iv["inicio"].date().isoformat(),
                "Na composicao atual": "Sim" if t in current_set else "Nao",
            }
        )
    full = pd.DataFrame(rows)

    # Diagnostico completo.
    full.to_csv(DATA_DIR / "universo_intervalos.csv", index=False)

    # Deliverable universo.csv (colunas da especificacao + saida e flag).
    out_cols = [
        "Ticker", "Setor", "Subsetor",
        "Data de entrada no indice", "Data de saida do indice",
        "Na composicao atual",
    ]
    full[out_cols].to_csv(ROOT / "universo.csv", index=False)

    log("[3/3] Resumo")
    n_tickers = full["Ticker"].nunique()
    n_rows = len(full)
    n_saidas = int((full["Data de saida do indice"] != "N/A").sum())
    n_removidos = int((full["Na composicao atual"] == "Nao").sum())
    log(f"      Tickers distintos no periodo: {n_tickers}")
    log(f"      Intervalos de pertencimento : {n_rows}")
    log(f"      Intervalos encerrados (saidas no periodo): {n_saidas}")
    log(f"      Intervalos de nomes fora da composicao atual: {n_removidos}")

    # Sanity check: membros em cada data de checagem (~500 esperado).
    log("      Membros por data (sanity ~500):")
    for d in CHECK_DATES:
        n = len(membership_at(current_set, changes, d))
        log(f"        {d.date().isoformat()}: {n}")

    write_notes(full, current, changes, n_tickers, n_rows, n_saidas, n_removidos, current_set)
    log(f"\nArquivos gerados em: {ROOT}")


def write_notes(full, current, changes, n_tickers, n_rows, n_saidas, n_removidos, current_set) -> None:
    """Gera a nota metodologica (NOTAS_ETAPA1.md)."""
    membros_por_data = {
        d.date().isoformat(): len(membership_at(current_set, changes, d)) for d in CHECK_DATES
    }
    # Distribuicao setorial dos tickers distintos (1a ocorrencia por ticker).
    setores = (
        full.drop_duplicates("Ticker")["Setor"].value_counts()
        if "Setor" in full else pd.Series(dtype=int)
    )

    linhas = [
        "# Etapa 1 - Notas Metodologicas (Universo Point-in-Time)",
        "",
        f"- Fonte da composicao e mudancas: Wikipedia - *List of S&P 500 companies* ({WIKI_URL}).",
        f"- Janela de analise: **{ANALYSIS_START.date()} a {ANALYSIS_END.date()}**.",
        f"- Constituintes atuais (snapshot): **{len(current)}**.",
        f"- Mudancas historicas carregadas: **{len(changes)}**.",
        "",
        "## Abordagem",
        "O universo e **variavel no tempo (point-in-time)**: reconstruimos quais",
        "acoes eram constituintes do S&P 500 em cada momento da janela, incluindo",
        "as que **sairam ou foram deslistadas**. Isso elimina o vies de",
        "sobrevivencia. Nao ha filtro estatico de 'X anos de historico ate hoje'.",
        "",
        "A elegibilidade final de cada ativo em cada rebalanceamento e decidida no",
        "backtest (Etapas 6-8), exigindo apenas:",
        "1. ser constituinte na data t (resolvido aqui), e",
        "2. ter >= 1 janela de estimacao de historico antes de t (checagem point-in-time",
        "   na coleta/backtest).",
        "",
        "A **liquidez** tambem passa a ser checagem point-in-time na coleta (Etapa 2),",
        "e nao criterio de admissao no universo.",
        "",
        "## Reconstrucao",
        "1. Composicao atual (tabela 1 da Wikipedia) + mudancas (tabela 2).",
        "2. Rebobina-se as mudancas a partir do conjunto atual para obter a",
        "   composicao em cada data.",
        "3. Avanca-se cronologicamente abrindo/fechando intervalos de pertencimento.",
        "",
        "## Resultado",
        f"- Tickers distintos que pertenceram ao indice no periodo: **{n_tickers}**",
        f"- Intervalos de pertencimento (linhas em `universo.csv`): **{n_rows}**",
        f"- Saidas registradas dentro do periodo: **{n_saidas}**",
        f"- Nomes fora da composicao atual (capturados, antes invisiveis): **{n_removidos}**",
        "",
        "### Sanity check - membros por data (esperado ~500)",
    ]
    for d, n in membros_por_data.items():
        linhas.append(f"- {d}: {n}")

    linhas += ["", "## Distribuicao setorial (tickers distintos)"]
    for setor, qtd in setores.items():
        linhas.append(f"- {setor}: {qtd}")

    linhas += [
        "",
        "## Limitacoes conhecidas",
        "- Setor/Subsetor (GICS) de nomes ja removidos da composicao atual saem",
        "  como `N/D` (a tabela atual da Wikipedia nao os lista); podem ser",
        "  preenchidos na Etapa 2 a partir de outra fonte.",
        "- Mudancas de ticker/renomeacoes podem gerar pequeno ruido de identidade.",
        "- `Data de entrada no indice` aparece como 'anterior a "
        f"{ANALYSIS_START.date()}' quando o ativo ja era membro antes da janela.",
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
