import csv
import glob
import json
import os
import re
import sys
import unicodedata
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from validar_controle import avalia_string

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAWDIR = os.path.join(ROOT, "search", "raw")
QUERIES = os.path.join(ROOT, "search", "queries", "queries.json")
OUT_CSV = os.path.join(ROOT, "screening", "pool_triagem.csv")
OUT_REL = os.path.join(ROOT, "search", "relatorio_busca.md")

IDIOMAS_ACEITOS = {"en", "pt", None, ""}

PADRAO_NAO_ARTIGO = re.compile(
    r"^(editorial|preface|foreword|introduction to the special|keynote|erratum|corrigendum|"
    r"message from the|welcome (message|from)|table of contents|front matter|back matter|"
    r"proceedings of|list of reviewers|author index|subject index)\b", re.I)

CLUSTERS_FORA_ESCOPO = {
    "bioinformatica": r"bioinformatic|genom|sequencing (data|read)|rna-seq|proteom|"
                      r"molecular dynamic|phylogen|\bgene expression\b",
    "sensoriamento-remoto": r"remote sensing|photogrammetr|satellite imag|\buav\b|"
                            r"point cloud|\blidar\b|hyperspectral",
    "workflow-cientifico": r"scientific workflow|workflow scheduling|grid computing|"
                           r"high.performance computing|task scheduling|\bhpc\b|"
                           r"virtual machine placement",
    "infraestrutura-fisica": r"power grid|smart grid|water distribution network|"
                             r"wireless sensor network",
}

P_NEGOCIO = ('("business process*" OR "process model*" OR "process management" '
             'OR BPMN OR BPM OR "process-aware information system*" OR choreograph*)')
WORKFLOW_BPM = ('("workflow management*" OR "workflow system*" OR "workflow model*" '
                'OR "workflow engine*" OR "workflow pattern*" OR "business workflow*" '
                'OR "workflow flexibilit*" OR "workflow adapt*")')


def normalizar_titulo(t):
    if not t:
        return ""
    t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", t.lower())


def normalizar_titulo_match(t):
    return normalizar_titulo(re.sub(r"\[.*?\]", " ", t or ""))


def normalizar_resumo(a):
    if not a:
        return ""
    a = re.sub(r"^\s*abstract\b[:.\s]*", "", a, flags=re.I)
    a = unicodedata.normalize("NFKD", a).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "", a.lower())


def indexar_com_doi(brutos):
    tit, res = defaultdict(set), defaultdict(set)
    for _, r in brutos:
        if not r["_doi"]:
            continue
        t = normalizar_titulo_match(r["titulo"])
        if len(t) > 24:
            tit[t].add(r["_doi"])
        a = normalizar_resumo(r.get("abstract"))
        if len(a) > 80:
            res[a].add(r["_doi"])
    amb = sum(1 for d in (tit, res) for v in d.values() if len(v) > 1)
    return ({k: next(iter(v)) for k, v in tit.items() if len(v) == 1},
            {k: next(iter(v)) for k, v in res.items() if len(v) == 1},
            amb)


def chave_de(r, idx_tit, idx_res, apelidos=None):
    if r["_doi"]:
        return r["_doi"]
    t = normalizar_titulo_match(r["titulo"])
    if len(t) > 24 and t in idx_tit:
        return idx_tit[t]
    a = normalizar_resumo(r.get("abstract"))
    if len(a) > 80 and a in idx_res:
        return idx_res[a]
    k = "t:" + normalizar_titulo(r["titulo"])
    ap = apelidos or {}
    return ap.get(k) or ap.get(k[:60]) or k


def carregar_blocos():
    d = json.load(open(QUERIES))
    return d["_blocos"], d.get("_vistas_analiticas", {})


def main():
    blocos, _ = carregar_blocos()
    registros, hits = {}, defaultdict(set)
    por_fonte, total_bruto = {}, 0

    brutos = []
    for f in sorted(glob.glob(os.path.join(RAWDIR, "manual_*.json"))):
        d = json.load(open(f))
        rotulo = f"{d['fonte']}/{d['query']}"
        por_fonte[rotulo] = len(d["results"])
        total_bruto += len(d["results"])
        for r in d["results"]:
            doi = (r.get("doi") or "").lower().replace("https://doi.org/", "").strip()
            brutos.append((rotulo, {
                "_doi": doi,
                "titulo": r["titulo"], "ano": r.get("ano"), "autores": r.get("autores", ""),
                "veiculo": r.get("veiculo", ""), "editora": r.get("editora") or d["fonte"],
                "tipo": r.get("tipo") or "article", "idioma": r.get("idioma"),
                "doi": f"https://doi.org/{doi}" if doi else "",
                "abstract": r.get("abstract", ""), "url": "",
            }))

    fsol = os.path.join(RAWDIR, "sol_sbc.json")
    if os.path.exists(fsol):
        d = json.load(open(fsol))
        por_fonte["SOL-SBC"] = len(d["results"])
        total_bruto += len(d["results"])
        for r in d["results"]:
            brutos.append(("SOL-SBC", {
                "_doi": "",
                "titulo": r["titulo"], "ano": int(r["ano"]) if r.get("ano") else None,
                "autores": "", "veiculo": f"SBC / {r['evento'].upper()}",
                "editora": "Sociedade Brasileira de Computacao", "tipo": "article",
                "idioma": "pt", "doi": "", "abstract": "", "url": r["url"],
            }))

    idx_tit, idx_res, n_ambiguas = indexar_com_doi(brutos)

    anteriores, apelidos = {}, {}
    COLS_DEC = ("decisao_t1", "criterio_t1", "decisao_t2", "criterio_t2",
                "decisao_t3", "criterio_t3", "rq_atendida")

    def _avanco(r):
        return (3 if (r.get("decisao_t3") or "").strip()
                else 2 if (r.get("decisao_t2") or "").strip()
                else 1 if (r.get("decisao_t1") or "").strip() else 0)

    n_migrados = []
    ids_por_chave = defaultdict(set)
    if os.path.exists(OUT_CSV):
        with open(OUT_CSV, encoding="utf-8-sig") as fh:
            antigas = list(csv.DictReader(fh))
        for r in antigas:
            for antigo in re.findall(r"id antigo '([^']+)'", r.get("notas") or ""):
                apelidos[antigo] = r.get("id") or ""
        for r in antigas:
            if not any(r.get(c, "").strip() for c in COLS_DEC):
                continue
            r["_doi"] = (r.get("doi") or "").lower() \
                .replace("https://doi.org/", "").strip()
            k = chave_de(r, idx_tit, idx_res, apelidos)
            if (r.get("id") or "") and r["id"] != k:
                apelidos[r["id"]] = k
            if r.get("id"):
                ids_por_chave[k].add(r["id"])
            if k in anteriores:
                perde, fica = sorted((anteriores[k], r), key=_avanco)
                proc = (perde.get("criterio_t3") or perde.get("criterio_t2")
                        or perde.get("criterio_t1") or "").strip()
                if proc:
                    marca = ("*** PROCEDENCIA DE REGISTRO FUNDIDO (D-61), id antigo "
                             "'%s': %s" % ((perde.get("id") or "?")[:60], proc))
                    fica = dict(fica, notas=((fica.get("notas") or "") + " " + marca).strip())
                anteriores[k] = fica
                n_migrados.append((k, (perde.get("id") or "?")[:60],
                                   (fica.get("id") or "?")[:60]))
            else:
                anteriores[k] = r
    for k, ids in ids_por_chave.items():
        if k not in anteriores:
            continue
        ja = anteriores[k].get("notas") or ""
        faltam = [i for i in sorted(ids)
                  if i not in (k, k[:60]) and ("id antigo '%s'" % i) not in ja]
        if faltam:
            marca = ("*** IDS ANTIGOS FUNDIDOS NESTA CHAVE (D-61): "
                     + "; ".join("id antigo '%s'" % i for i in faltam))
            anteriores[k] = dict(anteriores[k], notas=(ja + " " + marca).strip())

    if n_migrados:
        print("migracao de decisoes (D-61): %d linha(s) antiga(s) fundida(s); "
              "criterio da absorvida preservado em notas" % len(n_migrados))

    n_fundidos = 0
    for rotulo, r in brutos:
        chave = chave_de(r, idx_tit, idx_res, apelidos)
        if chave in ("t:", ""):
            continue
        hits[chave].add(rotulo)
        if chave in registros:
            if r["_doi"] and not registros[chave].get("_doi"):
                abst = registros[chave].get("abstract") or r.get("abstract", "")
                registros[chave] = dict(r, abstract=abst)
            if not r["_doi"]:
                n_fundidos += 1
        else:
            registros[chave] = r
    if n_fundidos or n_ambiguas:
        print(f"deduplicacao de 2 sinais (D-61): {n_fundidos} registro(s) sem DOI "
              f"fundido(s) em registro com DOI; {n_ambiguas} chave(s) ambigua(s) "
              f"preservada(s) separada(s) por seguranca")

    if not registros:
        print("Nenhum registro em search/raw/. Rode scripts/importar_bases.py primeiro.")
        print("Ver search/raw/LEIAME.md")
        return

    n_unicos = len(registros)

    linhas, excluidos = [], Counter()
    for chave, r in registros.items():
        titulo = r["titulo"] or ""
        abstract = r.get("abstract") or ""
        ant = anteriores.get(chave, {})
        if len(abstract) < 100 and len((ant.get("abstract") or "")) >= 100:
            abstract = ant["abstract"]
        texto = f"{titulo} {abstract}"

        marcados = [n.split("_")[0] for n, expr in
                    (("P", blocos["P_processo"]), ("F", blocos["F_flexibilidade"]),
                     ("M", blocos["M_metricas"]), ("MEC", blocos["MEC_mecanismo"]),
                     ("R", blocos["R_desastre_climatico"]), ("S", blocos["S_sustentabilidade"]))
                    if avalia_string(expr, texto)]
        rqs = []
        if "R" in marcados:
            rqs.append("RQ1")
        if "F" in marcados and "M" in marcados:
            rqs.append("RQ2a")
        if "S" in marcados and "M" in marcados:
            rqs.append("RQ2b")
        if "F" in marcados and "MEC" in marcados:
            rqs.append("RQ3")
        if "F" in marcados and "R" in marcados:
            rqs.append("RQ4")

        motivo = ""
        if r.get("idioma") not in IDIOMAS_ACEITOS:
            motivo = "EC-01 idioma"
        elif PADRAO_NAO_ARTIGO.match(titulo.strip()):
            motivo = "EC-03 editorial/prefacio"
        else:
            baixo = texto.lower()
            for nome, pat in CLUSTERS_FORA_ESCOPO.items():
                if re.search(pat, baixo):
                    motivo = f"EC-04 fora de escopo ({nome})"
                    break
            if not motivo and "workflow" in baixo \
                    and not avalia_string(P_NEGOCIO, texto) \
                    and not avalia_string(WORKFLOW_BPM, texto):
                motivo = "EC-04 fora de escopo (workflow generico)"
        if motivo:
            excluidos[motivo.split(" ")[0] + (" " + motivo.split("(")[-1].rstrip(")")
                                              if "(" in motivo else "")] += 1

        alerta = "resumo nao recuperado - buscar manualmente" if len(abstract) < 100 else ""
        prioridade = len(marcados) + 2 * len(rqs) + (2 if "F" in marcados else 0)

        linhas.append({
            "id": chave[:60],
            "prioridade": prioridade,
            "blocos": "+".join(marcados),
            "rqs": "+".join(rqs),
            "queries": "+".join(sorted(hits[chave])),
            "titulo": titulo,
            "ano": r.get("ano"),
            "autores": r.get("autores", ""),
            "veiculo": r.get("veiculo", ""),
            "editora": r.get("editora", ""),
            "tipo": r.get("tipo", ""),
            "idioma": r.get("idioma"),
            "doi": r.get("doi", ""),
            "url": r.get("url", ""),
            "abstract": abstract[:2500],
            "pre_filtro": motivo,
            "decisao_t1": ant.get("decisao_t1") or ("EXCLUIDO" if motivo else ""),
            "criterio_t1": ant.get("criterio_t1") or motivo,
            "decisao_t2": ant.get("decisao_t2", ""),
            "criterio_t2": ant.get("criterio_t2", ""),
            "decisao_t3": ant.get("decisao_t3", ""),
            "criterio_t3": ant.get("criterio_t3", ""),
            "rq_atendida": ant.get("rq_atendida", ""),
            "notas": ant.get("notas") or alerta,
        })

    linhas.sort(key=lambda x: (bool(x["pre_filtro"]), -x["prioridade"], x["titulo"]))

    usadas = {chave_de(dict(l, _doi=(l.get("doi") or "").lower()
                            .replace("https://doi.org/", "").strip()), idx_tit, idx_res)
              for l in linhas}
    orfas = {k: v for k, v in anteriores.items() if k not in usadas}
    print("decisoes antigas: %d reencontradas, %d orfas" % (len(anteriores) - len(orfas),
                                                            len(orfas)))
    if orfas:
        print("\n🔴 ABORTADO: %d decisao(oes) ja tomada(s) NAO foi(ram) reencontrada(s) na "
              "reconstrucao." % len(orfas))
        print("Gravar agora as perderia em silencio. As primeiras 15:")
        for k, v in list(orfas.items())[:15]:
            print("   %-46s t1=%-9s t2=%-9s t3=%-9s %s"
                  % (k[:46], v.get("decisao_t1") or "-", v.get("decisao_t2") or "-",
                     v.get("decisao_t3") or "-", (v.get("titulo") or "")[:34]))
        print("\nCausas provaveis: arquivo de search/raw/ removido ou substituido; "
              "titulo alterado na fonte; chave de identidade mudada sem migracao.")
        print("Para gravar mesmo assim, ciente da perda: --aceitar-orfas")
        if "--aceitar-orfas" not in sys.argv:
            return

    if "--ensaio" in sys.argv:
        print("\n--ensaio: NADA foi gravado.")
        print("   registros unicos que a reconstrucao daria : %d" % n_unicos)
        print("   duplicatas removidas                      : %d" % (total_bruto - n_unicos))
        if os.path.exists(OUT_CSV):
            with open(OUT_CSV, encoding="utf-8-sig") as fh:
                atual = sum(1 for _ in csv.DictReader(fh))
            print("   registros no pool ATUAL                   : %d  (diferenca: %+d)"
                  % (atual, n_unicos - atual))
        return

    os.makedirs(os.path.dirname(OUT_CSV), exist_ok=True)
    with open(OUT_CSV, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(linhas[0].keys()))
        w.writeheader()
        w.writerows(linhas)

    n_pre = sum(excluidos.values())
    restantes = n_unicos - n_pre
    vistas = Counter()
    for l in linhas:
        if l["pre_filtro"]:
            continue
        for rq in (l["rqs"].split("+") if l["rqs"] else []):
            vistas[rq] += 1

    with open(OUT_REL, "w", encoding="utf-8") as fh:
        fh.write("# Relatorio da busca\n\n")
        fh.write("Gerado por `scripts/build_pool.py`. Execucoes: `search/log_execucao.md`.\n\n")
        fh.write("## Registros por base e query\n\n| Fonte | Registros |\n|---|---|\n")
        for k, v in sorted(por_fonte.items()):
            fh.write(f"| {k} | {v} |\n")
        fh.write(f"| **Total bruto** | **{total_bruto}** |\n")
        fh.write("\n## Numeros para o PRISMA\n\n")
        fh.write(f"- Identificados: **{total_bruto}**\n")
        fh.write(f"- Duplicatas removidas: **{total_bruto - n_unicos}**\n")
        fh.write(f"- Registros unicos: **{n_unicos}**\n")
        fh.write(f"- Pre-excluidos automaticamente: **{n_pre}**\n")
        for k, v in excluidos.most_common():
            fh.write(f"  - {k}: {v}\n")
        fh.write(f"- **Para triagem manual (estagio 1, titulo): {restantes}**\n")
        fh.write("\n## Vistas analiticas (calculadas sobre titulo+resumo)\n\n")
        fh.write("Registros nao pre-excluidos que satisfazem cada recorte por RQ.\n\n")
        fh.write("| Vista | Condicao | Registros |\n|---|---|---|\n")
        for rq, cond in (("RQ1", "bloco R"), ("RQ2a", "F e M"), ("RQ2b", "S e M"),
                         ("RQ3", "F e MEC"), ("RQ4", "F e R")):
            fh.write(f"| {rq} | {cond} | {vistas[rq]} |\n")
        fh.write("\n## Cobertura por editora\n\n| Editora | Registros |\n|---|---|\n")
        for e, n in Counter(l["editora"] for l in linhas if l["editora"]).most_common(15):
            fh.write(f"| {e} | {n} |\n")
        fh.write("\n> Sensibilidade da busca: `python3 scripts/validar_controle.py pool`\n")

    print(f"unicos={n_unicos}  duplicatas={total_bruto-n_unicos}  pre-excluidos={n_pre}")
    print(f"para triagem (estagio 1): {restantes}")
    print(f"-> {OUT_CSV}\n-> {OUT_REL}")


if __name__ == "__main__":
    main()
