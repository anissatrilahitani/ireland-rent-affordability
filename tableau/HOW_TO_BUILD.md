# Tableau Public

The packaged workbook is already built:

`tableau/Ireland Rent and Affordability Monitor.twbx`

1. Open that file in Tableau Public.
2. Check the four charts on the dashboard `Ireland Rent and Affordability Monitor`.
3. Use File → Save to Tableau Public As...
4. Sign in with your own Tableau Public account.
5. Save the workbook as `Ireland Rent and Affordability Monitor`.
6. Copy the public link after Tableau finishes publishing.

Do not publish a practice workbook with a default name. The public title should be the rent monitor.

To rebuild the workbook after the analysis changes:

```powershell
python scripts/build_analysis.py
python scripts/build_tableau_workbook.py
```
