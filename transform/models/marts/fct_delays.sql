SELECT
    s.incident_id,
    r.route_key,
    s.mode,
    s.incident_date,
    s.incident_time,
    s.station,
    s.incident_code,
    s.direction,
    s.vehicle,
    s.delay_minutes,
    s.gap_minutes,

    CASE
        WHEN s.delay_minutes IS NULL THEN NULL
        ELSE s.delay_minutes >= 15
    END AS is_long_delay

FROM {{ ref('stg_delays') }} s
LEFT JOIN {{ ref('dim_routes') }} r
    ON s.mode = r.mode
    AND s.route IS NOT DISTINCT FROM r.route
