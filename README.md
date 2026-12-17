# Deduplication and automatic pre-filters of the systematic review

Scripts used to merge the records of six sources, remove duplicates and apply the automatic pre-filters before title screening. The scripts are the ones executed in the review, with the internal comments removed and the logic unchanged. Identifiers and messages are in Portuguese, and codes such as `D-61` refer to entries of the review's decision log.

## Files

| File | Content |
|---|---|
| `scripts/build_pool.py` | Deduplication and pre-filters (main script) |
| `scripts/validar_controle.py` | Boolean search-string evaluator, imported by `build_pool.py` |
| `scripts/importar_bases.py` | Converts CSV and BibTeX database exports to the input format |
| `scripts/search_sol_sbc.py` | Collects the records of SOL/SBC, which offers no export |
| `search/queries/queries.json` | Search strings and their blocks |
| `screening/prefilter_decisions.csv` | Decision of the pre-filters for each unique record, with the reason |


## How to run

You need Python 3 and nothing else: the scripts use only the standard library. You also need your own exports from the databases, because the ones used in the review cannot be redistributed.

**Step 1. Download this repository and open a terminal in its folder.** Keep the folders as they are, because the scripts look for the files by their position.

**Step 2. Put your exports in `search/raw/`**, named `<source>_<query>.csv` or `.bib`, for example `scopus_QF.csv`. The accepted sources and columns are in [`search/raw/README.md`](search/raw/README.md).

**Step 3. Convert the exports:**

```bash
python3 scripts/importar_bases.py
```

**Step 4 (optional). Collect the records of SOL/SBC**, which needs an internet connection. The review obtained 161 records; the portal may return others today.

```bash
python3 scripts/search_sol_sbc.py
```

**Step 5. Remove the duplicates and apply the pre-filters:**

```bash
python3 scripts/build_pool.py
```

**Step 6. Read the results:**

| File | Content |
|---|---|
| `screening/pool_triagem.csv` | One row per unique record. The column `pre_filtro` gives the reason for removal and is empty when the record goes on to title screening |
| `search/relatorio_busca.md` | Counts per source, duplicates, and removals per rule |

To start again with other exports, delete `screening/pool_triagem.csv` and the `manual_*.json` files in `search/raw/` first. The script keeps the decisions already recorded in that table, and it stops if it cannot match them to the new records.

## The pre-filters

Keyword rules, with no machine learning, applied to the **title and the abstract**, in this order. The first rule that matches gives the reason. The complete patterns are in `PADRAO_NAO_ARTIGO`, `CLUSTERS_FORA_ESCOPO`, `P_NEGOCIO` and `WORKFLOW_BPM`, at the top of `build_pool.py`.

## What is not included

The database exports and the abstracts are not redistributed, because they are licensed by the publishers. Each record is identified by its title and, when available, its DOI.
