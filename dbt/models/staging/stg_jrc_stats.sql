select
    point_id,
    radius_km,
    pixels,
    water_share,
    permanent_share,
    seasonal_share,
    median_months,
    median_seasonal_months,
    pin_months,
    west,
    south,
    east,
    north,
    fetched_at
from {{ source('raw', 'jrc') }}
qualify row_number() over (partition by point_id, radius_km order by fetched_at desc) = 1
