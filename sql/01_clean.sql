-- Clean the staged RTB, earnings and completions extracts.

CREATE OR REPLACE TABLE rent_national AS
SELECT
    tenancy_type,
    quarter,
    CAST(rent_index AS DOUBLE) AS rent_index,
    CAST(standardised_rent_eur AS DOUBLE) AS standardised_rent_eur,
    CAST(qoq_pct AS DOUBLE) AS qoq_pct,
    CAST(yoy_pct AS DOUBLE) AS yoy_pct
FROM staging_national
WHERE quarter IS NOT NULL
  AND standardised_rent_eur IS NOT NULL;

CREATE OR REPLACE TABLE rent_region AS
SELECT
    tenancy_type,
    quarter,
    region,
    CAST(standardised_rent_eur AS DOUBLE) AS standardised_rent_eur,
    CAST(yoy_pct AS DOUBLE) AS yoy_pct
FROM staging_region
WHERE quarter IS NOT NULL
  AND standardised_rent_eur IS NOT NULL;

CREATE OR REPLACE TABLE rent_county AS
SELECT
    tenancy_type,
    quarter,
    county,
    CAST(standardised_rent_eur AS DOUBLE) AS standardised_rent_eur,
    CAST(yoy_pct AS DOUBLE) AS yoy_pct
FROM staging_county
WHERE quarter IS NOT NULL
  AND county IS NOT NULL
  AND standardised_rent_eur IS NOT NULL;

CREATE OR REPLACE TABLE rent_city AS
SELECT
    tenancy_type,
    quarter,
    city,
    CAST(standardised_rent_eur AS DOUBLE) AS standardised_rent_eur
FROM staging_city
WHERE quarter IS NOT NULL
  AND standardised_rent_eur IS NOT NULL;

CREATE OR REPLACE TABLE earnings AS
SELECT
    quarter,
    CAST(weekly_earnings_eur AS DOUBLE) AS weekly_earnings_eur,
    CAST(weekly_earnings_eur AS DOUBLE) * 52.0 / 12.0 AS monthly_earnings_eur
FROM staging_earnings
WHERE weekly_earnings_eur IS NOT NULL;

CREATE OR REPLACE TABLE completions_national AS
SELECT
    quarter,
    CAST(completions AS INTEGER) AS completions
FROM staging_completions_national
WHERE completions IS NOT NULL;

CREATE OR REPLACE TABLE completions_la AS
SELECT
    quarter,
    local_authority,
    CAST(completions AS INTEGER) AS completions
FROM staging_completions_la
WHERE completions IS NOT NULL;
