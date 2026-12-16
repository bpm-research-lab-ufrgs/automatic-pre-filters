import argparse
import csv
import json
import os
import re
import sys
import unicodedata

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
QUERIES = os.path.join(ROOT, "search", "queries", "queries.json")
CONTROLE = os.path.join(ROOT, "search", "queries", "estudos_controle.json")
POOL = os.path.join(ROOT, "screening", "pool_triagem.csv")


def tokenizar(s):
    padrao = r'"[^"]*"|\(|\)|\bAND\b|\bOR\b|\bNOT\b|[^\s()]+'
    return re.findall(padrao, s)


class Parser:
    def __init__(self, tokens):
        self.t, self.i = tokens, 0

    def olhar(self):
        return self.t[self.i] if self.i < len(self.t) else None

    def consumir(self):
        tok = self.olhar()
        self.i += 1
        return tok

    def expr(self):
        no = self.termo()
        while self.olhar() == "OR":
            self.consumir()
            no = ("or", no, self.termo())
        return no

    def termo(self):
        no = self.fator()
        while self.olhar() == "AND":
            self.consumir()
            no = ("and", no, self.fator())
        return no

    def fator(self):
        tok = self.olhar()
        if tok == "NOT":
            self.consumir()
            return ("not", self.fator())
        if tok == "(":
            self.consumir()
            no = self.expr()
            if self.olhar() == ")":
                self.consumir()
            return no
        return ("termo", self.consumir().strip('"'))


def normalizar(texto):
    t = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    return " " + re.sub(r"[^a-z0-9*]+", " ", t.lower()).strip() + " "


def casa(termo, texto):
    partes = [re.escape(p).replace(r"\*", r"[a-z0-9]*") for p in normalizar(termo).split()]
    if not partes:
        return False
    return re.search(r"(?<![a-z0-9])" + r"\s+".join(partes) + r"(?![a-z0-9])", texto) is not None


def avaliar(no, texto):
    tipo = no[0]
    if tipo == "termo":
        return casa(no[1], texto)
    if tipo == "not":
        return not avaliar(no[1], texto)
    if tipo == "and":
        return avaliar(no[1], texto) and avaliar(no[2], texto)
    return avaliar(no[1], texto) or avaliar(no[2], texto)


def avalia_string(string, texto_bruto):
    return avaliar(Parser(tokenizar(string)).expr(), normalizar(texto_bruto))


def recupera(string, estudo):
    return avalia_string(string, " ".join([estudo["titulo"], estudo.get("resumo", ""),
                                           estudo.get("palavras_chave", "")]))


def modo_strings():
    queries = json.load(open(QUERIES))["queries"]
    estudos = [e for e in json.load(open(CONTROLE))["estudos"]
               if e.get("texto_completo_disponivel")]

    if not estudos:
        print("Nenhum estudo de controle com resumo disponivel.")
        return 1

    print(f"Testando {len(queries)} strings contra {len(estudos)} estudo(s) de controle\n")
    falhas = 0
    for e in estudos:
        achado_por = [q["id"] for q in queries if recupera(q["string"], e)]
        marca = "OK  " if achado_por else "FALHA"
        print(f"[{marca}] {e['id']} ({e['grau']}) {e['titulo'][:60]}")
        if achado_por:
            print(f"         recuperado por: {', '.join(achado_por)}")
        else:
            falhas += 1
            print(f"         NAO recuperado por nenhuma string — revise a estrategia")
        print()

    nao_testaveis = [e for e in json.load(open(CONTROLE))["estudos"]
                     if not e.get("texto_completo_disponivel")]
    if nao_testaveis:
        print(f"{len(nao_testaveis)} estudo(s) de controle sem resumo local: "
              f"{', '.join(e['id'] for e in nao_testaveis)}")
        print("Estes so podem ser verificados com 'validar_controle.py pool', "
              "depois de importar as exportacoes das bases.")
    return 1 if falhas else 0


def chave_titulo(t):
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", t.lower())


def modo_pool():
    if not os.path.exists(POOL):
        print("screening/pool_triagem.csv nao existe. Importe as exportacoes primeiro:")
        print("  python3 scripts/importar_bases.py && python3 scripts/build_pool.py")
        return 1

    with open(POOL, encoding="utf-8-sig") as fh:
        pool = list(csv.DictReader(fh))
    por_doi = {(r["doi"] or "").lower().replace("https://doi.org/", "").strip(): r
               for r in pool if r["doi"].strip()}
    por_titulo = {chave_titulo(r["titulo"]): r for r in pool}

    estudos = json.load(open(CONTROLE))["estudos"]
    queries = json.load(open(QUERIES))["queries"]

    achados, por_ic03, defeitos = 0, [], []
    print(f"Sensibilidade da busca: {len(estudos)} estudos de controle vs. "
          f"{len(pool)} registros no pool\n")
    for e in estudos:
        doi = (e.get("doi") or "").lower().strip()
        r = por_doi.get(doi) or por_titulo.get(chave_titulo(e["titulo"]))
        if r:
            achados += 1
            print(f"[OK      ] {e['id']} {e['titulo'][:56]}")
            print(f"            via {r['queries']}")
            continue
        alcancado = (any(recupera(q["string"], e) for q in queries)
                     if e.get("texto_completo_disponivel") else None)
        if alcancado is False:
            defeitos.append(e)
            print(f"[DEFEITO ] {e['id']} {e['titulo'][:56]}")
            print(f"            a string nao alcanca este estudo")
        else:
            por_ic03.append(e)
            print(f"[IC-03{'?' if alcancado is None else ' '}  ] {e['id']} {e['titulo'][:56]}")
            print(f"            esperado em: {e.get('base_esperada','?')}")

    print(f"\nRecuperados: {achados}/{len(estudos)} ({achados/len(estudos):.0%})")
    if defeitos:
        print(f"\n>> {len(defeitos)} DEFEITO(S) DE BUSCA — a string nao alcanca estes estudos.")
        print("   Corrija as strings ANTES de iniciar a triagem e registre em")
        print("   protocol/decisoes_protocolo.md.")
    if por_ic03:
        print(f"\n>> {len(por_ic03)} ausente(s) atribuivel(is) ao criterio IC-03 (acesso")
        print("   aberto, D-12) ou a cobertura da base. Se 'validar_controle.py strings'")
        print("   passa, a ausencia aqui e CUSTO DA RESTRICAO DE ACESSO — reporte o")
        print("   numero como resultado nas ameacas a validade, nao como erro.")
        print(f"   Custo do IC-03 sobre o conjunto de controle: {len(por_ic03)}/{len(estudos)}"
              f" ({len(por_ic03)/len(estudos):.0%})")
    return 0


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("modo", choices=["strings", "pool"])
    sys.exit(modo_strings() if ap.parse_args().modo == "strings" else modo_pool())
