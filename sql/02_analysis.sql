-- Affordability, county comparison and the latest snapshot.

CREATE OR REPLACE TABLE national_affordability AS
SELECT
    r.tenancy_type,
    r.quarter,
    r.standardised_rent_eur,
    r.yoy_pct,
    e.weekly_earnings_eur,
    e.monthly_earnings_eur,
    r.standardised_rent_eur / e.monthly_earnings_eur AS rent_share
FROM rent_national r
JOIN earnings e USING (quarter);

CREATE OR REPLACE TABLE county_latest AS
WITH latest AS (
    SELECT MAX(quarter) AS quarter
    FROM rent_county
    WHERE tenancy_type = 'new'
)
SELECT
    n.county,
    n.quarter,
    n.standardised_rent_eur AS new_rent_eur,
    n.yoy_pct AS new_yoy_pct,
    x.standardised_rent_eur AS existing_rent_eur,
    x.yoy_pct AS existing_yoy_pct,
    n.standardised_rent_eur - x.standardised_rent_eur AS new_existing_gap_eur,
    e.monthly_earnings_eur,
    n.standardised_rent_eur / e.monthly_earnings_eur AS new_rent_share,
    x.standardised_rent_eur / e.monthly_earnings_eur AS existing_rent_share
FROM rent_county n
JOIN latest l ON n.quarter = l.quarter
LEFT JOIN rent_county x
    ON x.county = n.county
   AND x.quarter = n.quarter
   AND x.tenancy_type = 'existing'
JOIN earnings e ON e.quarter = n.quarter
WHERE n.tenancy_type = 'new';

CREATE OR REPLACE TABLE region_latest AS
WITH latest AS (
    SELECT MAX(quarter) AS quarter
    FROM rent_region
    WHERE tenancy_type = 'new'
)
SELECT
    n.region,
    n.quarter,
    n.standardised_rent_eur AS new_rent_eur,
    n.yoy_pct AS new_yoy_pct,
    x.standardised_rent_eur AS existing_rent_eur,
    x.yoy_pct AS existing_yoy_pct,
    e.monthly_earnings_eur,
    n.standardised_rent_eur / e.monthly_earnings_eur AS new_rent_share
FROM rent_region n
JOIN latest l ON n.quarter = l.quarter
LEFT JOIN rent_region x
    ON x.region = n.region
   AND x.quarter = n.quarter
   AND x.tenancy_type = 'existing'
JOIN earnings e ON e.quarter = n.quarter
WHERE n.tenancy_type = 'new';

CREATE OR REPLACE TABLE dublin_completions AS
SELECT
    quarter,
    SUM(completions) AS dublin_completions
FROM completions_la
WHERE local_authority IN (
    'Dublin City Council',
    'Fingal County Council',
    'South Dublin County Council',
    'Dún Laoghaire Rathdown County Council'
)
GROUP BY quarter;
