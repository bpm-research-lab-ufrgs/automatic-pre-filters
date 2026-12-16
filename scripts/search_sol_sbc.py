import html
import json
import os
import re
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "search", "raw", "sol_sbc.json")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120 Safari/537.36"

EVENTOS = [
    "sbsi",
    "sbes",
    "sbqs",
    "sbbd",
    "wsis",
    "wtdsi",
    "webmedia",
    "sbrc",
    "eniac",
    "bracis",
]

TERMOS = [
    '"processo de negócio"',
    '"processos de negócio"',
    '"gestão de processos de negócio"',
    '"gestão de processos"',
    '"modelo de processo"',
    '"business process"',
    'BPMN',
    '"flexibilidade de processos"',
    '"processo flexível"',
    '"variabilidade de processos"',
    '"process flexibility"',
    '"adaptação de processos"',
    '"adaptação dinâmica"',
    '"mineração de processos"',
    '"process mining"',
    '"automação robótica de processos"',
    '"resiliência organizacional"',
    '"continuidade de negócios"',
    '"gestão de desastres"',
    '"sustentabilidade de processos"',
    '"processos sustentáveis"',
    '"Green BPM"',
    '"economia circular"',
    '"pegada de carbono"',
    '"desempenho ambiental"',
    '"eficiência energética"',
    '"sustainability"',
    '"green process"',
]


def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "pt-BR,pt;q=0.9"})
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            return r.read().decode("utf-8", "replace")
    except Exception as e:
        print(f"    erro: {e}")
        return ""


def parse(pagina, evento):
    itens = []
    blocos = re.split(r'class="obj_article_summary"', pagina)[1:]
    for b in blocos:
        m = re.search(r'href="(https://sol\.sbc\.org\.br/index\.php/[^/]+/article/view/\d+)"[^>]*>\s*(.*?)\s*</a>',
                      b, re.S)
        if not m:
            continue
        titulo = html.unescape(re.sub(r"<[^>]+>", " ", m.group(2)))
        titulo = re.sub(r"\s+", " ", titulo).strip()
        ano = ""
        ma = re.search(r"\b(19|20)\d{2}\b", b)
        if ma:
            ano = ma.group(0)
        if titulo:
            itens.append({"url": m.group(1), "titulo": titulo, "ano": ano, "evento": evento})
    return itens


def main():
    achados, vistos, eventos_ok = [], set(), []
    for ev in EVENTOS:
        teste = get(f"https://sol.sbc.org.br/index.php/{ev}/search/search?query=teste")
        if "obj_article_summary" not in teste and "search" not in teste.lower():
            print(f"{ev}: indisponivel, pulando")
            continue
        eventos_ok.append(ev)
        n_ev = 0
        for t in TERMOS:
            url = (f"https://sol.sbc.org.br/index.php/{ev}/search/search?query="
                   + urllib.parse.quote(t))
            for it in parse(get(url), ev):
                if it["url"] in vistos:
                    continue
                vistos.add(it["url"])
                it["termo"] = t
                achados.append(it)
                n_ev += 1
            time.sleep(0.6)
        print(f"{ev}: {n_ev} registros novos")

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump({"fonte": "SOL/SBC", "eventos_consultados": eventos_ok,
               "termos": TERMOS, "total": len(achados), "results": achados},
              open(OUT, "w"), ensure_ascii=False, indent=1)
    print(f"\ntotal: {len(achados)} -> {OUT}")


if __name__ == "__main__":
    main()
