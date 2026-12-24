SELECT mode
FROM {{ ref('stg_delays') }}
GROUP BY mode
HAVING COUNT(incident_date) < COUNT(*) * 0.99
