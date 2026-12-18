# Onde a estrada é mais perigosa no Ceará

Reportagem de dados interativa sobre os acidentes nas rodovias federais (BRs) do Ceará, com os dados abertos da Polícia Rodoviária Federal de 2007 em diante.

## Como funciona

```
baixar_prf.py   → baixa os arquivos "agrupados por ocorrência" da PRF (Google Drive)
prf_pipeline.py → filtra o Ceará, cruza com malha e população do IBGE e gera dados.json
index.html      → a página (D3 + Three.js para o mapa 3D); lê o dados.json da mesma pasta
```

A página busca o `dados.json` sozinha. Para atualizar, basta gerar um `dados.json` novo: não é preciso mexer no HTML.

## Rodar na sua máquina

```
pip install -r requirements.txt
python baixar_prf.py --saida ./prf
python prf_pipeline.py --entrada ./prf --saida dados.json
python -m http.server 8000      # abra http://localhost:8000
```

Abrir o `index.html` direto do disco também funciona, mas aí a página usa a cópia dos dados que vem embutida nela.

## Publicar no GitHub Pages

1. Suba esta pasta para um repositório no GitHub.
2. Em **Settings → Pages**, escolha a branch `main` e a pasta `/ (root)`.
3. Em **Settings → Actions → General → Workflow permissions**, marque **Read and write permissions**.

## Atualização automática

O workflow `.github/workflows/atualizar.yml` roda todo dia 5 do mês: baixa os dados da PRF, gera o `dados.json` e faz commit se algo mudou. O GitHub Pages publica sozinho em seguida. Para rodar na hora: aba **Actions → Atualizar dados da PRF → Run workflow**.

Se o Google Drive limitar os downloads, o workflow falha sem estragar nada; é só rodar de novo mais tarde.

## Limites dos dados

- Só entram acidentes em rodovias federais registrados pela PRF.
- Trechos urbanos saem dos dados ao longo da série (Maracanaú desde 2023; Fortaleza quase sem registros a partir de setembro de 2025).
- As categorias de causa mudaram em 2017 e em 2021.
- A taxa por 100 mil habitantes usa a estimativa de população mais recente do IBGE para todos os anos.

Fontes: PRF (dados abertos de acidentes), IBGE (SIDRA 6579 e malha municipal via geodata-br).
