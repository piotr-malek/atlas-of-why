select
    point_id,
    date,
    river_discharge_cms as discharge_cms,
    api_latitude,
    api_longitude,
    fetched_at
from {{ source('raw', 'glofas') }}
qualify row_number() over (partition by point_id, date order by fetched_at desc) = 1
