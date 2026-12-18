"""
Baixa todos os arquivos de acidentes da PRF "agrupados por ocorrência" (datatranAAAA.zip).

Uso:
    pip install requests gdown
    python baixar_prf.py --saida ./prf

Como funciona: lê a página de dados abertos da PRF, encontra os links do Google Drive,
baixa cada um e guarda só os arquivos datatran*.zip. Arquivos já baixados são pulados,
então pode rodar de novo se a conexão cair no meio.
"""
import argparse
import os
import re

import gdown
import requests

PAGINA = "https://www.gov.br/prf/pt-br/acesso-a-informacao/dados-abertos/dados-abertos-acidentes"


LINK = re.compile(r"drive\.google\.com/(?:file/d/|open\?id=|uc\?id=)([A-Za-z0-9_-]{20,})")


def ids_do_drive(html: str) -> list[tuple[str, str]]:
    """Devolve [(ano, id)] só dos arquivos 'Agrupados por ocorrência'.
    Cada linha da página tem o texto 'Acidentes AAAA (Agrupados por ...)' seguido do link."""
    texto = re.sub(r"\s+", " ", html)
    rotulos = list(re.finditer(r"Acidentes\s+(\d{4})\s*\(Agrupados por ([^)]+)\)", texto, re.I))
    achados = []
    for k, r in enumerate(rotulos):
        if not r.group(2).lower().startswith("ocorr"):
            continue
        fim = rotulos[k + 1].start() if k + 1 < len(rotulos) else len(texto)
        m = LINK.search(texto, r.end(), fim)
        if m:
            achados.append((r.group(1), m.group(1)))
    if not achados:  # a página mudou de formato: baixa tudo e filtra pelo nome do arquivo
        achados = [("?", i) for i in dict.fromkeys(LINK.findall(texto))]
    return list(dict.fromkeys(achados))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--saida", default="./prf")
    ap.add_argument("--recentes", type=int, default=2,
                    help="rebaixa sempre os N anos mais recentes, que a PRF ainda atualiza (padrão: 2)")
    args = ap.parse_args()
    os.makedirs(args.saida, exist_ok=True)

    html = requests.get(PAGINA, timeout=60, headers={"User-Agent": "Mozilla/5.0"}).text
    ids = ids_do_drive(html)
    print(f"{len(ids)} arquivos 'agrupados por ocorrência' encontrados: {', '.join(a for a, _ in ids)}")

    feitos_txt = os.path.join(args.saida, ".ids_baixados.txt")
    feitos = set(open(feitos_txt).read().split()) if os.path.exists(feitos_txt) else set()

    anos_num = sorted({int(a) for a, _ in ids if a.isdigit()})
    recentes = set(anos_num[-args.recentes:]) if args.recentes else set()
    for n, (ano, fid) in enumerate(ids, 1):
        if fid in feitos and not (ano.isdigit() and int(ano) in recentes):
            continue
        print(f"[{n}/{len(ids)}] {ano} · {fid}")
        try:
            caminho = gdown.download(id=fid, output=args.saida + os.sep, quiet=True)
        except Exception as e:  # link quebrado ou limite do Drive
            print("   falhou:", e)
            continue
        if not caminho:
            print("   falhou: o Drive não devolveu o arquivo")
            continue
        nome = os.path.basename(caminho)
        if nome.lower().startswith("datatran"):
            print("   ok:", nome)
        else:
            os.remove(caminho)  # outros arquivos da página (por pessoa, todas as causas...)
            print("   ignorado:", nome)
        if fid not in feitos:
            feitos.add(fid)
            with open(feitos_txt, "a") as f:
                f.write(fid + "\n")

    finais = sorted(f for f in os.listdir(args.saida) if f.lower().startswith("datatran"))
    print(f"\nPronto: {len(finais)} arquivos datatran em {args.saida}")
    for f in finais:
        print("  ", f)


if __name__ == "__main__":
    main()
