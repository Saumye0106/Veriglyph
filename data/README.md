# Data pipeline

Raw public downloads stay in `data/raw/` (git-ignored). The scripts reduce them to small,
de-identified reference files; the generator then builds the fictional demo set.
Nothing here contains real company names, addresses, UDIs or lot codes (AGENTS.md rule 6).

| Source | Script | Output | What is kept |
|---|---|---|---|
| ISO 15223-1 SVGs (Wikimedia manifest) | `scripts/data/build_symbol_registry.py` | `data/rules/symbols.yaml` | id, file, licence, artist. Names/clauses unconfirmed are `TODO(verify)` |
| FDA 510(k) `pmnlstmn.txt` | `scripts/data/load_510k.py` | `data/synthetic/ref/product_codes.json` | product code, review panel, counts |
| openFDA device enforcement JSON | `scripts/data/filter_recalls.py` | `data/eval/recall_patterns.json` | labeling-related reasons only, no firm/UDI/lot |
| AccessGUDID XML | `scripts/data/gudid_profile.py` then `load_gudid.py` | `data/synthetic/ref/gudid_profile.json` | attribute distributions only |
| (all of the above) | `scripts/data/generate_synthetic.py` | `data/synthetic/`, `data/eval/` | fictional product, 54 labels, GS1 DataMatrix PNGs, 27 seeded defects |

## Run order

```
python3 -I scripts/data/build_symbol_registry.py data/raw/symbols/manifest.json data/rules/symbols.yaml
python3 -I scripts/data/load_510k.py data/raw/pmnlstmn.txt data/synthetic/ref/product_codes.json
python3 -I scripts/data/filter_recalls.py data/raw/enforcement data/eval/recall_patterns.json
python3 -I scripts/data/gudid_profile.py data/raw/gudid_full_release_*.xml      # read the output, fix gudid_fields.json
python3 -I scripts/data/load_gudid.py data/raw/gudid_full_release_*.xml data/synthetic/ref/gudid_profile.json --keyword catheter
python3 -I scripts/data/generate_synthetic.py . --pmn data/synthetic/ref/product_codes.json \
        --product-code <CODE> --gudid data/synthetic/ref/gudid_profile.json --recalls data/eval/recall_patterns.json
cd backend && python3 -m pytest
```

`--product-code` must be a real 510(k) product code you have confirmed fits a catheter set; it
defaults to `TODO(verify)`. The generator refuses a code that is not in the 510(k) list.

## Licences

- 69 of 74 symbols are public domain. The 5 CC BY-SA 4.0 ones (Date of manufacture, Do not reuse,
  Do not use if package is damaged, Manufacturer, Use-by-date) need attribution and share-alike if
  they are copied or rendered into label artwork. All 5 are in the required-symbol set.
- openFDA and GUDID are US government data; see the terms in each file's metadata.

## Ground truth

`data/eval/ground_truth.json` is the evaluation answer key. App code must never read it;
`backend/tests/` does, as the first evaluation of the hard checks.
