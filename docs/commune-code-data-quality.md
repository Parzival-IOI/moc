---
tags: [data-quality, geo, moc-registry]
date: 2026-08-14
project: moc-registry
status: implemented
---

# Commune-Code Data Quality: Repair Strategy

Part of the thesis Streamlit dashboard (`app/`, not tracked in this vault's
other notes since it's a downstream analysis layer over the registry). Fix
lives in `app/lib/commune_repair.py`. Related: [[thesis-project-ideas]]
(idea #18, data quality audit) and [[database-schema]] (companies table
geography fields).

## What's broken

For 38,387 / 108,064 company rows (~35%), `companies.commune_code` does not
contain the expected 6-digit administrative code. Instead it contains the
Khmer commune **name** as free text — and the same Khmer string is
duplicated into `commune_name_en` and `commune_name_kh` too, so all three
geography-name fields end up identical and useless for their normal purpose:

```
commune_code    commune_name_en   commune_name_kh
ទួលស្វាយព្រៃ១    ទួលស្វាយព្រៃ១      ទួលស្វាយព្រៃ១
```

`province_code` and `district_code` are unaffected and remain valid 2- and
4-digit codes on these same rows. This was confirmed by direct inspection of
the source data (`data/moc.db`), not introduced by the fetcher — it's an
MOC API response quirk, upstream of this codebase's control.

## Why it matters

The dashboard's commune-level choropleth (Geographic Concentration page)
joins on `"KH" + commune_code` against the GeoJSON's `ADM3_PCODE`. Without a
fix, over a third of companies would silently vanish from that map with no
indication why — exactly the kind of missingness idea #18 in
[[thesis-project-ideas]] calls out as worth quantifying rather than ignoring.

## Repair strategy: unambiguous within-district name matching

Some other company row, in the *same district*, legitimately has that same
commune and a well-formed code — because not every row for a given commune
was corrupted, and Cambodia's commune names are effectively unique within a
district. So: normalize the Khmer commune name (strip whitespace and the
"ទី" ordinal marker, so "ទួលទំពូង១" and "ទួលទំពូងទី ១" collapse to the same
key — otherwise a large chunk of otherwise-recoverable rows are missed on
formatting alone), then look up `(district_code, normalized_name)` against
every row that *does* have a valid 6-digit code.

The lookup is built **only from unambiguous pairs** — if a normalized name
maps to more than one distinct code within a district (87 such cases found
nationally, e.g. two differently-spelled communes collapsing to the same
normalized string), that pair is dropped from the lookup entirely rather
than guessing which code is correct. A wrong silent assignment would be
worse than an honestly-excluded row on a data-quality-sensitive dashboard.

Deliberately **not attempted**: fuzzy/phonetic matching of the corrupted
Khmer name against the GeoJSON's `ADM3_EN` (English) names. Two blockers:
the GeoJSON has no Khmer name field to match against directly, and a
Khmer→Latin transliteration table is a genuine linguistics problem (Khmer
romanization isn't a simple per-character mapping) — building one accurate
enough to trust silently was out of scope. This mirrors the same caveat the
thesis doc raises for the bilingual name-matching idea itself.

## Results

| Status | Rows | Note |
|---|---|---|
| Originally valid | 67,727 | untouched |
| Recovered | 8,860 | ~23% of the 38,387 malformed rows |
| Unresolved | 31,477 | no matching commune anywhere in the dataset; excluded from the map |

The recovered codes are used everywhere the commune-level join key is built
(`app/lib/geo.add_commune_key`); the app surfaces the exact split on both
the Home page and the Geographic Concentration page rather than reporting a
single opaque "N rows excluded" figure.

## Future work

The 31,477 unresolved rows have no valid code anywhere in this dataset to
borrow from — closing that gap further would need an external authoritative
gazetteer (e.g. an official Khmer commune name → P-code list) to match
against, which this repo does not currently have. Worth a line in the
thesis methodology chapter as a known limitation rather than silently
dropped.
