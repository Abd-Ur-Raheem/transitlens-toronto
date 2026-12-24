WITH expected AS (
    SELECT DISTINCT ON (mode)
        mode,
        row_count
    FROM {{ source('raw', 'ingestion_runs') }}
    WHERE is_sample = FALSE
      AND row_count = source_total
    ORDER BY mode, completed_at DESC, run_id DESC
),

actual AS (
    SELECT mode, COUNT(*) AS row_count
    FROM {{ ref('stg_delays') }}
    GROUP BY mode
),

required_modes(mode) AS (
    VALUES ('subway'), ('bus'), ('streetcar')
)

SELECT r.mode
FROM required_modes r
LEFT JOIN expected e ON r.mode = e.mode
LEFT JOIN actual a ON r.mode = a.mode
WHERE e.row_count IS NULL
   OR e.row_count <> COALESCE(a.row_count, 0)
