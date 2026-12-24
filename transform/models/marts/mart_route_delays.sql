SELECT
    r.route_key,
    r.mode,
    r.route_label,
    COUNT(*) AS reported_incidents,
    COUNT(f.delay_minutes) AS valid_duration_records,
    SUM(f.delay_minutes) AS total_delay_minutes,
    ROUND(AVG(f.delay_minutes), 2) AS avg_delay_minutes,
    MAX(f.delay_minutes) AS max_delay_minutes,
    COUNT(*) FILTER (
        WHERE f.is_long_delay
    ) AS long_delay_count

FROM {{ ref('fct_delays') }} f
JOIN {{ ref('dim_routes') }} r
    ON f.route_key = r.route_key
GROUP BY r.route_key, r.mode, r.route_label
