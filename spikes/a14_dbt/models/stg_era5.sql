SELECT day, precipitation_sum FROM {{ source('raw', 'era5') }}
