select
    point_id,
    date,
    river_discharge_cms as discharge_cms,
    fetched_at
from {{ source('raw', 'glofas_forecast') }}
qualify row_number() over (partition by point_id, date order by fetched_at desc) = 1
