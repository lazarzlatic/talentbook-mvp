# Public data snapshots

The build environment has no network access to the sources, so importers read these files.
All rows imported from them are shared (organization_id NULL), carry data_source and source_ref,
and have no metrics or ratings. Investigator names are never imported.

| Folder | Source | Downloaded | Importer |
|---|---|---|---|
| `mkb10/` | MKB-10, Batut, [data.gov.rs](https://data.gov.rs/sr/datasets/medjunarodna-klasifikatsija-bolesti-mkb-10/) | 4. 12. 2026 | `python -m app.importers.mkb10` |
| `alims/` | ALIMS, agendas of the Clinical Trials Committee ("Dnevni red za sednicu Komisije za klinička ispitivanja"): 07.05.2025, 06.10.2025, 15.01.2026, 04.02.2026 | 4. 12. 2026 | `python -m app.importers.alims` |
| `ctgov/` | ClinicalTrials.gov, all studies with a location in Serbia (search `country=Serbia`, JSON, all fields) | 4. 12. 2026 | `python -m app.importers.ctgov` |

To refresh: download newer files into the same folder and run the importer (or `python -m app.seed --reset`).
