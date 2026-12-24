WITH latest_runs AS (
    SELECT DISTINCT ON (mode)
        mode,
        run_id
    FROM {{ source('raw', 'ingestion_runs') }}
    WHERE is_sample = FALSE
      AND row_count = source_total
    ORDER BY mode, completed_at DESC, run_id DESC
),

extracted AS (
    SELECT
        d.mode,
        d.run_id,
        d.source_id,
        TRIM(d.payload ->> 'Date') AS raw_date,
        TRIM(d.payload ->> 'Time') AS raw_time,
        TRIM(d.payload ->> 'Min Delay') AS raw_delay,
        TRIM(d.payload ->> 'Min Gap') AS raw_gap,
        NULLIF(UPPER(TRIM(d.payload ->> 'Line')), '') AS route,
        NULLIF(UPPER(TRIM(d.payload ->> 'Station')), '') AS station,
        NULLIF(UPPER(TRIM(d.payload ->> 'Code')), '') AS incident_code,
        NULLIF(UPPER(TRIM(d.payload ->> 'Bound')), '') AS direction,
        NULLIF(TRIM(d.payload ->> 'Vehicle'), '') AS vehicle
    FROM {{ source('raw', 'delay_records') }} d
    INNER JOIN latest_runs r
        ON d.mode = r.mode
        AND d.run_id = r.run_id
)

SELECT
    mode || ':' || source_id AS incident_id,
    mode,
    run_id,
    source_id,

    CASE
        WHEN raw_date ~ '^[0-9]{4}-[0-9]{2}-[0-9]{2}(T00:00:00([.][0-9]+)?)?$'
         AND pg_input_is_valid(LEFT(raw_date, 10), 'date')
        THEN LEFT(raw_date, 10)::date
    END AS incident_date,

    CASE
        WHEN raw_time ~ '^[0-9]{2}:[0-9]{2}(:[0-9]{2})?$'
         AND pg_input_is_valid(raw_time, 'time')
        THEN raw_time::time
    END AS incident_time,

    route,
    station,
    incident_code,
    direction,
    vehicle,

    CASE
        WHEN raw_delay ~ '^[0-9]+$'
         AND pg_input_is_valid(raw_delay, 'integer')
        THEN raw_delay::integer
    END AS delay_minutes,

    CASE
        WHEN raw_gap ~ '^[0-9]+$'
         AND pg_input_is_valid(raw_gap, 'integer')
        THEN raw_gap::integer
    END AS gap_minutes

FROM extracted
