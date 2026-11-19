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

Paths below match the downloads as named on the team's machines (all under `data/raw/`).
On Windows use `python` and backslashes.

```
python3 -I scripts/data/build_symbol_registry.py data/raw/iso-15223-1-symbols/manifest.json data/rules/symbols.yaml
python3 -I scripts/data/load_510k.py data/raw/pmnlstmn/pmnlstmn.txt data/synthetic/ref/product_codes.json
python3 -I scripts/data/filter_recalls.py data/raw/device-enforcement-0001-of-0001.json data/eval/recall_patterns.json
python3 -I scripts/data/gudid_profile.py data/raw/gudid_full_release_20261001      # profiles Part 1; read it, fix gudid_fields.json
python3 -I scripts/data/load_gudid.py data/raw/gudid_full_release_20261001 data/synthetic/ref/gudid_profile.json --parts 1-30
python3 -I scripts/data/generate_synthetic.py . --pmn data/synthetic/ref/product_codes.json \
        --product-code <CODE> --gudid data/synthetic/ref/gudid_profile.json --recalls data/eval/recall_patterns.json
cd backend && python3 -m pytest
```

GUDID ships as 210 part files of about 100 MB each. `--parts 1-20` samples the first 20; drop it to
read all of them (slow). `pmnlstmn.txt` is only the most recent month; the full 1996-to-now list is
`PMN96CUR.zip` on the FDA 510(k) downloads page and gives much better product-code coverage.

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

## Large dataset (for building and evaluating at scale)

```
python3 -I scripts/data/generate_large.py .  [--families 40] [--seed 777] [--images]
```

Writes database-shaped CSV tables to `data/synthetic/large/` (git-ignored, about 23 MB, regenerates
in about 2 seconds, deterministic) plus `load.sql` (`\copy` statements in foreign-key order) and a
`manifest.json` with row counts and hashes. Load order follows `docs/DATABASE.md`.

| Item | Default |
|---|---|
| Product families / variants | 40 / ~180 (4 fictional manufacturers, 8 device types) |
| Markets / languages | 5 (US, EU, JP, CN, KR) / 10 (en, de, fr, es, it, pt, nl, ja, zh, ko) |
| Labels | ~5,400 (variant x market-language x 3 packaging levels) |
| Label elements / source links | ~69k / ~83k (about 2% of elements have no link) |
| Seeded defects | ~10% of labels, 9 types, at least 28 of each |
| Change events | 400, ten types, each with a known impacted-label set |

Answer keys (never read them from app code):
- `data/eval/ground_truth_large.json`: which labels carry which defect (committed).
- `data/eval/impact_truth_large.json`: per change event, the labels truly affected and the subset
  reachable by following `element_source_link` rows (git-ignored, 17 MB, regenerated).
  Link traversal alone finds about 98.6% of the truly affected labels. The gap is deliberate:
  unlinked elements, and labels carrying superseded approved wording, are what the
  `llm_suggested` impact path is for.

Variant-level master facts (GTINs per packaging level, shelf life, storage, latex status) are
stored in `product_field` with keys like `SYN-003-01.shelf_life_months`.
`backend/tests/test_large_dataset.py` rebuilds every label from the tables only and checks the hard
checks against the answer key, foreign keys, the impact truth and determinism.

Limits: the 4 added translations (it, pt, nl, ko) and the other wording are our own and have had no
native-speaker review. Device classes and rule clauses are `TODO(verify)`. GUDID and 510(k) values do
not yet shape the master data (see above).

## One consolidated JSON (all sources in one place)

```
python3 -I scripts/data/build_master_dataset.py . --families 60 \
    --pmn data/synthetic/ref/product_codes.json --recalls data/eval/recall_patterns.json \
    --gudid data/synthetic/ref/gudid_profile.json
```

Writes `data/synthetic/master/veriglyph_master_dataset.json` (git-ignored; 60 families gives about
8,000 labels, 100k elements, 2 million lines, 85 MB pretty-printed; use `--compact` for a small file
or raise `--families` for more) and `veriglyph_answer_keys.json` beside it.

The document nests: `sources` > `reference` (markets, languages, rules, approved texts, the 74-symbol
registry with licences) > `products` > `variants` > `labels` > `elements`, each element carrying its
resolved `source_links`, then `change_events`. The `sources` block states for each input whether it was
applied or not supplied. When you pass the real outputs:
- the 510(k) list picks a product code per device type by device-name keyword (the evidence is stored beside it);
- the openFDA recalls weight how often each defect type is seeded;
- GUDID sets the share of variants that contain latex.

The answer keys are a **second file on purpose**. If the labels and their own answers sat in one file, the
checker could read the answers and every accuracy number would be meaningless.

### Re-running with your real outputs (do this after `git pull`)

```
python -I scripts\data\load_510k.py data\raw\pmnlstmn\pmnlstmn.txt data\synthetic\ref\product_codes.json
python -I scripts\data\load_gudid.py data\raw\gudid_full_release_20261001 data\synthetic\ref\gudid_profile.json --parts 1-30
python -I scripts\data\build_master_dataset.py . --families 100 --events 1000 --recalls data\eval\recall_patterns.json --gudid data\synthetic\ref\gudid_profile.json --pmn data\synthetic\ref\product_codes.json
```

Run `load_gudid.py` WITHOUT `--keyword`: product codes for every device type come from one pass, and the
latex share should describe all devices, not just catheters. Thirty parts is about 750,000 devices;
all 210 is about 5.2 million and takes a long time.

`filter_recalls.py` was tightened after looking at real output: the old "symbol or warning" category was
mostly sterile-barrier seal failures (packaging defects, not labeling). `data/eval/recall_patterns.json`
was re-categorised in place with the new rules (4,611 -> 2,671 records). Re-run it on the raw file when you
can, because the tighter rules may also admit some records the old rules missed.

**Recall text removed.** The `reason_for_recall` text named real firms and products, so `recall_patterns.json` now keeps
only recall number, class, product type, date and the matched categories. The generators only ever read the categories.
`filter_recalls.py` still reads the reason text to categorise, and no longer writes it.
