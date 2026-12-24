SELECT DISTINCT
    MD5(JSON_BUILD_ARRAY(mode, route)::text) AS route_key,
    mode,
    route,
    COALESCE(route, 'UNKNOWN ROUTE') AS route_label
FROM {{ ref('stg_delays') }}
