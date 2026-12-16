import csv
import glob
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAWDIR = os.path.join(ROOT, "search", "raw")
BASES = ("scopus", "ieee", "acm", "springer", "scielo", "wos")

MAPA_COLUNAS = {
    "titulo": ["title", "document title", "item title", "article title", "titulo", "título"],
    "autores": ["authors", "author", "author full names", "autores", "creator"],
    "ano": ["year", "publication year", "publication_year", "ano", "date", "cover date"],
    "veiculo": ["source title", "publication title", "journal", "publication_title",
                "book title", "journal volume", "revista", "container-title"],
    "doi": ["doi", "item doi", "digital object identifier"],
    "abstract": ["abstract", "resumo", "description"],
    "idioma": ["language", "language of original document", "idioma"],
    "tipo": ["document type", "content type", "item type", "type", "tipo"],
    "editora": ["publisher", "editora"],
}

MAPA_IDIOMA = {"english": "en", "portuguese": "pt", "português": "pt", "portugues": "pt",
               "en": "en", "pt": "pt", "eng": "en", "por": "pt"}


def achar(cabecalhos, campo):
    baixo = {h.lower().strip(): h for h in cabecalhos if h}
    for alias in MAPA_COLUNAS[campo]:
        if alias in baixo:
            return baixo[alias]
    return None


def norm_idioma(v):
    return MAPA_IDIOMA.get((v or "").strip().lower(), None)


def ler_csv(caminho):
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            with open(caminho, encoding=enc, newline="") as fh:
                linhas = list(csv.DictReader(fh))
            if linhas:
                return linhas, list(linhas[0].keys())
        except UnicodeDecodeError:
            continue
    return [], []


def de_csv(caminho):
    linhas, cab = ler_csv(caminho)
    if not linhas:
        print(f"  ! vazio ou ilegivel: {os.path.basename(caminho)}")
        return []

    col = {c: achar(cab, c) for c in MAPA_COLUNAS}
    if not col["titulo"]:
        print(f"  ! cabecalho de titulo nao reconhecido em {os.path.basename(caminho)}")
        print(f"    colunas encontradas: {cab[:15]}")
        print(f"    adicione a variante correta em MAPA_COLUNAS['titulo']")
        return []

    out = []
    for r in linhas:
        g = lambda c: (r.get(col[c]) or "").strip() if col[c] else ""
        ano = re.search(r"(19|20)\d{2}", g("ano"))
        out.append({
            "titulo": g("titulo"), "autores": g("autores"),
            "ano": int(ano.group(0)) if ano else None,
            "veiculo": g("veiculo"), "doi": g("doi"), "abstract": g("abstract"),
            "idioma": norm_idioma(g("idioma")), "tipo": g("tipo") or "article",
            "editora": g("editora"),
        })
    return out


def de_bibtex(caminho):
    txt = open(caminho, encoding="utf-8", errors="replace").read()
    out = []
    for bloco in re.split(r"\n@", txt)[0 if txt.startswith("@") else 1:]:
        def campo(nome):
            m = re.search(rf"\b{nome}\s*=\s*[{{\"](.+?)[}}\"]\s*,?\s*\n", bloco, re.S | re.I)
            return re.sub(r"[{}]|\s+", lambda x: " " if x.group().isspace() else "",
                          m.group(1)).strip() if m else ""
        titulo = campo("title")
        if not titulo:
            continue
        ano = re.search(r"(19|20)\d{2}", campo("year"))
        out.append({
            "titulo": titulo, "autores": campo("author"),
            "ano": int(ano.group(0)) if ano else None,
            "veiculo": campo("journal") or campo("booktitle") or campo("series"),
            "doi": campo("doi"), "abstract": campo("abstract"),
            "idioma": None, "tipo": "article", "editora": campo("publisher"),
        })
    return out


def main():
    arquivos = [f for f in glob.glob(os.path.join(RAWDIR, "*"))
                if re.match(rf"^({'|'.join(BASES)})_", os.path.basename(f).lower())
                and f.lower().endswith((".csv", ".bib", ".bibtex"))]

    if not arquivos:
        print("Nenhuma exportacao manual encontrada em search/raw/.")
        print(f"Esperado: <base>_<query>.csv ou .bib, com base em {BASES}")
        print("Ver search/COMO_IMPORTAR.md")
        return 0

    total = 0
    for f in sorted(arquivos):
        nome = os.path.basename(f)
        base, query = nome.rsplit(".", 1)[0].split("_", 1)
        print(f"{nome}:")
        regs = de_bibtex(f) if f.lower().endswith((".bib", ".bibtex")) else de_csv(f)
        regs = [r for r in regs if r["titulo"]]
        if not regs:
            continue
        dest = os.path.join(RAWDIR, f"manual_{base}_{query}.json")
        json.dump({"fonte": base.upper(), "query": query, "total": len(regs), "results": regs},
                  open(dest, "w"), ensure_ascii=False)
        print(f"  {len(regs)} registros -> {os.path.basename(dest)}")
        total += len(regs)

    print(f"\ntotal importado: {total}")
    print("Agora rode: python3 scripts/build_pool.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
