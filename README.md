# Ireland Rent and Affordability Monitor

Data analyst portfolio project on new and existing tenancy rents in Ireland, and the share of average pay that rent takes.

The project reads the official RTB/ESRI Rent Index, cleans the tables in SQL, matches rent to CSO earnings, and publishes the result as a Tableau workbook and a website.

## Business question

What are new and existing tenancy rents in Ireland, and what share of pay does rent take?

## Sources

| Source | Use |
| --- | --- |
| [RTB/ESRI new tenancies, Q2 2026](https://rtb.ie/wp-content/uploads/2026/12/Online-tables-New-Tenancies_final.xlsx) | Standardised average rent for new tenancies |
| [RTB/ESRI existing tenancies, Q2 2026](https://rtb.ie/wp-content/uploads/2026/12/Online-tables-Existing-Tenancies_final.xlsx) | Standardised average rent for tenancies of at least one year |
| [CSO EHQ03](https://data.cso.ie/table/EHQ03) | Average weekly earnings, all employees |
| [CSO NDQ01](https://data.cso.ie/table/NDQ01) | National new dwelling completions |
| [CSO NDQ06](https://data.cso.ie/table/NDQ06) | Completions by local authority |
| [CSO RIQ02](https://data.cso.ie/table/RIQ02) | Later check on average monthly rent, currently to 2025 Q4 |

## Method

1. Download the source files with `scripts/download_data.py`.
2. Parse the RTB tables and clean them with `sql/01_clean.sql`.
3. Calculate affordability and the county comparison with `sql/02_analysis.sql`.
4. Export Tableau files to `data/tableau/` and the website extract to `web/data.js`.
5. Read the decision memo in `memo/decision-memo.md`.

Monthly earnings equal average weekly earnings times 52/12. Rent share equals the standardised average rent divided by that monthly figure. The comparison uses national earnings for every county, because EHQ03 is not published by county.

## Main result

In 2026 Q2 the national standardised average rent was €1,953 for a new tenancy, up 12.8% on the year, and €1,548 for an existing tenancy, up 4.3%. Dublin new tenancies were €2,449. Outside the Greater Dublin Area, new rents rose 17.9%.

A new national rent took 43.2% of average monthly earnings. A new Dublin rent took 54.2%.

CSO recorded 10,154 new dwelling completions in 2026 Q3. Completions are one quarter later than the rent figures.

## Products

- Public website: [https://anissatrilahitani.github.io/ireland-rent-affordability/](https://anissatrilahitani.github.io/ireland-rent-affordability/)
- Tableau workbook: `tableau/Ireland Rent and Affordability Monitor.twbx`
- Memo: `memo/decision-memo.md`

## Rebuild

```powershell
python -m pip install -r requirements.txt
python scripts/download_data.py
python scripts/build_analysis.py
python scripts/build_tableau_workbook.py
```

The public site is the contents of `web/`, published with GitHub Pages.

Open `tableau/Ireland Rent and Affordability Monitor.twbx` in Tableau Public. The packaged workbook contains four charts and the dashboard.

## Limits

A standardised average rent is not one listing. The new-tenancy index does not track the same homes. Affordability using average earnings is not a household budget.
