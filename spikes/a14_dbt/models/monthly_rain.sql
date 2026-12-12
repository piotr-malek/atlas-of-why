SELECT
    month(day) AS month,
    sum(precipitation_sum) AS rain_mm
FROM {{ ref('stg_era5') }}
GROUP BY 1
