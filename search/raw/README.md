# Where to put the database exports

This folder is empty on purpose. The exports used in the review are not redistributed, because they contain abstracts licensed by the publishers. To run the scripts, put your own exports here.

## 1. Name the files

Use `<source>_<query>.csv` or `<source>_<query>.bib`, for example `scopus_QF.csv` or `acm_Q1.bib`.

- `<source>` must be one of: `scopus`, `ieee`, `acm`, `springer`, `scielo`, `wos`
- `<query>` is any label you choose for the search

## 2. Check the columns (CSV only)

| Field | Accepted column names, among others | Required |
|---|---|---|
| Title | `Title`, `Document Title`, `Item Title` | yes |
| Abstract | `Abstract` | no, but the pre-filters read it |
| DOI | `DOI`, `Item DOI` | no, but it improves the removal of duplicates |
| Year | `Year`, `Publication Year` | no |
| Authors | `Authors`, `Author` | no |
| Language | `Language` | no |

The full list is in `MAPA_COLUNAS`, in `scripts/importar_bases.py`.

## 3. Run

From the main folder of the repository:

```bash
python3 scripts/importar_bases.py
python3 scripts/build_pool.py
```

The result is written to `screening/pool_triagem.csv`. The [main README](../../README.md) explains the output and the rules.

Messages of the scripts that mention `LEIAME.md` or `COMO_IMPORTAR.md` refer to this file.
