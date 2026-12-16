select
    point_id,
    date,
    precipitation_sum_mm as rain_mm,
    temperature_2m_max_c as tmax_c,
    temperature_2m_min_c as tmin_c,
    date between date '1991-01-01' and date '2020-12-31' as is_normals,
    fetched_at
from {{ source('raw', 'era5') }}
qualify row_number() over (partition by point_id, date order by fetched_at desc) = 1
