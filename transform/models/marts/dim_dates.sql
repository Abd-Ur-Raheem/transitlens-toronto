SELECT DISTINCT
    incident_date AS date_key,
    EXTRACT(YEAR FROM incident_date)::int AS year,
    EXTRACT(MONTH FROM incident_date)::int AS month,
    EXTRACT(ISODOW FROM incident_date)::int AS weekday_number,
    TO_CHAR(incident_date, 'FMDay') AS weekday,
    EXTRACT(ISODOW FROM incident_date) IN (6, 7) AS is_weekend
FROM {{ ref('stg_delays') }}
WHERE incident_date IS NOT NULL
