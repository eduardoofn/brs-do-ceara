"""
Pipeline: acidentes da PRF (datatran, agrupados por ocorrência) -> dados.json para a página
"Onde a estrada é mais perigosa no Ceará".

Uso:
    pip install pandas requests gdown
    python baixar_prf.py --saida ./prf            # baixa todos os anos
    python prf_pipeline.py --entrada ./prf --saida dados.json

Na pasta de entrada ficam os datatranAAAA.zip (ou .csv). O script baixa sozinho a malha e a
população dos municípios, a não ser que você passe arquivos locais com --malha e --pop.
"""
import argparse
import glob
import json
import os
import re
import unicodedata

import pandas as pd
import requests

UF = "CE"
MALHA_URL = "https://raw.githubusercontent.com/tbrugz/geodata-br/master/geojson/geojs-23-mun.json"
# Estimativas de população (IBGE/SIDRA, tabela 6579), municípios do Ceará, último ano disponível
POP_URL = "https://apisidra.ibge.gov.br/values/t/6579/n6/in%20n3%2023/v/9324/p/last%201"
DIAS = ["segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo"]
BRS_PRINCIPAIS = ["BR-116", "BR-222", "BR-020", "BR-304", "BR-402", "BR-230", "BR-226", "BR-122", "BR-403"]
# grafias diferentes entre PRF e a malha do IBGE
APELIDOS = {"ITAPAJE": "ITAPAGE"}


def norm(s) -> str:
    s = unicodedata.normalize("NFD", str(s)).encode("ascii", "ignore").decode()
    return " ".join(s.upper().replace("-", " ").replace("'", " ").split())


def ler_arquivo(caminho: str) -> pd.DataFrame:
    for enc in ("latin-1", "utf-8"):
        try:
            df = pd.read_csv(caminho, sep=";", encoding=enc, decimal=",", low_memory=False, dtype=str)
            break
        except UnicodeDecodeError:
            continue
    df.columns = [norm(c).lower().replace(" ", "_") for c in df.columns]
    return df


def ler_prf(pasta: str) -> pd.DataFrame:
    arquivos = sorted(glob.glob(os.path.join(pasta, "**", "datatran*.zip"), recursive=True)
                      + glob.glob(os.path.join(pasta, "**", "datatran*.csv"), recursive=True))
    if not arquivos:
        raise SystemExit(f"Nenhum arquivo datatran*.zip ou datatran*.csv em {pasta}")
    partes, vistos = [], set()
    for a in arquivos:
        ano_arq = re.search(r"(\d{4})", os.path.basename(a))
        chave = ano_arq.group(1) if ano_arq else a
        if chave in vistos:  # mesmo ano em .zip e .csv: usa um só
            continue
        vistos.add(chave)
        df = ler_arquivo(a)
        falta = {"data_inversa", "uf", "br", "km", "municipio", "mortos"} - set(df.columns)
        if falta:
            print(f"{os.path.basename(a)}: colunas ausentes {sorted(falta)}, arquivo ignorado")
            continue
        df = df[df["uf"].str.strip() == UF].copy()
        for c in ["latitude", "longitude", "feridos", "causa_acidente", "tipo_acidente", "fase_dia", "horario", "dia_semana"]:
            if c not in df.columns:
                df[c] = None
        print(f"{os.path.basename(a)}: {len(df):,} acidentes no {UF}".replace(",", "."))
        partes.append(df)
    df = pd.concat(partes, ignore_index=True)

    # datas: anos recentes vêm como AAAA-MM-DD; anos antigos como DD/MM/AAAA ou DD/MM/AA
    d = df["data_inversa"].astype(str).str.strip()
    data = pd.to_datetime(d, errors="coerce", format="%Y-%m-%d")
    for fmt in ("%d/%m/%Y", "%d/%m/%y"):
        data = data.fillna(pd.to_datetime(d, errors="coerce", format=fmt))
    df["data"] = data
    df = df.dropna(subset=["data"])
    df["ano"] = df["data"].dt.year
    df["mes"] = df["data"].dt.month
    df["hora"] = pd.to_numeric(df["horario"].astype(str).str[:2], errors="coerce")
    dia = df["dia_semana"].map(lambda x: norm(x).lower())
    df["dia"] = dia.map(lambda x: next((i for i, n in enumerate(DIAS) if x.startswith(n)), None))
    df["dia"] = df["dia"].fillna(df["data"].dt.dayofweek)  # se o texto vier estranho, usa a própria data
    for c in ["mortos", "feridos", "km", "latitude", "longitude", "br"]:
        df[c] = pd.to_numeric(df[c].astype(str).str.replace(",", ".").str.strip(), errors="coerce")
    df["mortos"] = df["mortos"].fillna(0).astype(int)
    df["feridos"] = df["feridos"].fillna(0).astype(int)
    df["mun_norm"] = df["municipio"].map(norm).replace(APELIDOS)
    for c in ["causa_acidente", "tipo_acidente", "fase_dia"]:
        df[c] = df[c].astype(str).str.strip()
    return df


def dist(a, b):
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


def resumo(df: pd.DataFrame, muns: dict) -> dict:
    """Tudo que a página mostra para um recorte (um ano ou a série)."""
    fatais = df[df["mortos"] > 0]
    trechos = {}
    base = df.dropna(subset=["br", "km"]).query("br > 0").copy()
    base["trecho"] = (base["km"] // 10 * 10).astype(int)
    for br, g in base.groupby("br"):
        nome = f"BR-{int(br):03d}"
        if nome not in BRS_PRINCIPAIS:
            continue
        s = g.groupby("trecho")["mortos"].sum()
        a = g.groupby("trecho").size()
        mun = g.groupby("trecho")["id"].agg(lambda x: muns.get(x.mode().iat[0], "") if x.notna().any() else "")
        trechos[nome] = [[k, int(s.get(k, 0)), int(a.get(k, 0)), mun.get(k, "")] for k in range(0, int(s.index.max()) + 10, 10)]
    hm = df.dropna(subset=["hora"]).groupby(["dia", "hora"])["mortos"].sum()
    heatmap = [[int(hm.get((d, h), 0)) for h in range(24)] for d in range(7)]
    c = fatais["causa_acidente"].value_counts(normalize=True) * 100
    top = c.head(7)
    return {
        "totais": {"ac": int(len(df)), "mo": int(df["mortos"].sum()), "fe": int(df["feridos"].sum()),
                   "dias": int((df["data"].max() - df["data"].min()).days) + 1},
        "acidentes_fatais": int(len(fatais)),
        "meses": [int((df["mes"] == m).sum()) for m in range(1, 13)],
        "trechos": trechos,
        "heatmap": heatmap,
        "horas": [int(sum(r[h] for r in heatmap)) for h in range(24)],
        "dias": [int(sum(r)) for r in heatmap],
        "causas": [[k, round(v, 1)] for k, v in top.items()] + ([["Outras", round(100 - top.sum(), 1)]] if len(c) > 7 else []),
        "tipos": [[k, int(v)] for k, v in fatais["tipo_acidente"].value_counts().head(6).items()],
        "fases": {k: int(v) for k, v in fatais.groupby("fase_dia")["mortos"].sum().items()},
    }


def tracados(df: pd.DataFrame) -> dict:
    """Traçado aproximado de cada BR: mediana das coordenadas a cada 5 km."""
    out = {}
    geo = df[df["latitude"].between(-8.2, -2.4) & df["longitude"].between(-41.6, -37.0)].dropna(subset=["br", "km"]).query("br > 0").copy()
    geo["k5"] = geo["km"] // 5 * 5
    for br, g in geo.groupby("br"):
        t = g.groupby("k5")[["longitude", "latitude"]].median().sort_index()
        p = [[round(r.longitude, 4), round(r.latitude, 4)] for r in t.itertuples()]
        # remove "picos": ponto que salta longe e o seguinte volta (coordenada errada no registro)
        p = [q for i, q in enumerate(p) if not (0 < i < len(p) - 1 and dist(p[i - 1], q) > 0.12
                                                 and dist(q, p[i + 1]) > 0.12 and dist(p[i - 1], p[i + 1]) < 0.12)]
        if len(p) >= 2:
            out[f"BR-{int(br):03d}"] = p
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--entrada", default="./prf")
    ap.add_argument("--saida", default="dados.json")
    ap.add_argument("--malha", help="GeoJSON local dos municípios (opcional; senão baixa)")
    ap.add_argument("--pop", help="arquivo local 'codigo;populacao' (opcional; senão baixa do SIDRA)")
    ap.add_argument("--ano-ref", type=int, help="ano em destaque na página (padrão: o ano mais recente, mesmo em andamento)")
    args = ap.parse_args()

    df = ler_prf(args.entrada)

    malha = json.load(open(args.malha, encoding="utf-8")) if args.malha else requests.get(MALHA_URL, timeout=60).json()
    muns = {f["properties"]["id"]: f["properties"]["name"] for f in malha["features"]}
    por_nome = {norm(n): i for i, n in muns.items()}
    if args.pop:
        pop = {l.split(";")[0]: int(l.split(";")[1]) for l in open(args.pop) if ";" in l}
    else:
        pop = {r["D1C"]: int(r["V"]) for r in requests.get(POP_URL, timeout=60).json()[1:] if r["V"].isdigit()}

    df["id"] = df["mun_norm"].map(por_nome)
    sem = df.loc[df["id"].isna(), "municipio"].value_counts()
    if len(sem):
        print("Atenção, municípios sem correspondência na malha (adicione em APELIDOS):", dict(sem.head(15)))

    anos = sorted(int(a) for a in df["ano"].unique())
    completos = [a for a in anos if df.loc[df["ano"] == a, "data"].max().month == 12 and df.loc[df["ano"] == a, "data"].max().day >= 25]
    ref = args.ano_ref or anos[-1]
    dref = df[df["ano"] == ref]

    municipios = {}
    for mid, nome in muns.items():
        g, gr = df[df["id"] == mid], dref[dref["id"] == mid]
        mo, p = int(gr["mortos"].sum()), pop.get(mid)
        municipios[mid] = {
            "nome": nome, "pop": p,
            "br": bool(len(gr)), "ac": int(len(gr)), "mo": mo, "fe": int(gr["feridos"].sum()),
            "tx": round(mo / p * 1e5, 1) if (p and len(gr)) else None,
            "meses": [int((gr["mes"] == m).sum()) for m in range(1, 13)],
            "brs": sorted(int(b) for b in gr["br"].dropna().unique() if b > 0),
            "ac_anos": [int((g["ano"] == a).sum()) for a in anos],
            "mo_anos": [int(g.loc[g["ano"] == a, "mortos"].sum()) for a in anos],
        }

    pts = df[df["ano"] >= 2017].dropna(subset=["latitude", "longitude"])  # coordenadas confiáveis a partir de 2017
    pts = pts[pts["latitude"].between(-8.2, -2.4) & pts["longitude"].between(-41.6, -37.0)]

    saida = {
        "fonte": "PRF, dados abertos de acidentes (agrupados por ocorrência); população: IBGE/SIDRA 6579",
        "ano_ref": ref,
        "anos": anos,
        "anos_completos": completos,
        "periodo": [str(dref["data"].min().date()), str(dref["data"].max().date())],
        **resumo(dref, muns),
        "municipios": municipios,
        "pontos": [[round(r.longitude, 4), round(r.latitude, 4), int(r.mortos > 0), int(r.ano)] for r in pts.itertuples()],
        "tracados": tracados(df[df["ano"] >= ref - 3]),  # últimos anos com coordenadas, traçado mais estável
        "serie": [{"ano": a, "ac": int((df["ano"] == a).sum()), "mo": int(df.loc[df["ano"] == a, "mortos"].sum()),
                   "fe": int(df.loc[df["ano"] == a, "feridos"].sum()), "completo": a in completos} for a in anos],
        "por_ano": {str(a): resumo(df[df["ano"] == a], muns) for a in anos},
    }
    with open(args.saida, "w", encoding="utf-8") as f:
        json.dump(saida, f, ensure_ascii=False, separators=(",", ":"))
    print(f"\nOK: {args.saida} ({os.path.getsize(args.saida) / 1e6:.1f} MB)")
    print(f"Anos: {anos[0]}–{anos[-1]} · ano em destaque: {ref}")
    for s in saida["serie"]:
        print(f"  {s['ano']}: {s['ac']:>6,} acidentes · {s['mo']:>4} mortes{'' if s['completo'] else '  (parcial)'}".replace(",", "."))


if __name__ == "__main__":
    main()
