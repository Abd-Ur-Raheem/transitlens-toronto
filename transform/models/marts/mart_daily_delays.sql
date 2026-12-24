SELECT
    incident_date,
    mode,
    COUNT(*) AS reported_incidents,
    COUNT(delay_minutes) AS valid_duration_records,
    SUM(delay_minutes) AS total_delay_minutes,
    ROUND(AVG(delay_minutes), 2) AS avg_delay_minutes,
    MAX(delay_minutes) AS max_delay_minutes,
    COUNT(*) FILTER (
        WHERE is_long_delay
    ) AS long_delay_count

FROM {{ ref('fct_delays') }}
WHERE incident_date IS NOT NULL
GROUP BY incident_date, mode
