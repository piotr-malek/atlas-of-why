select
    point_id,
    scene_id,
    datetime as scene_at,
    cast(timezone('UTC', datetime) as date) as scene_date,
    scene_cloud_cover,
    aoi_clear_share,
    water_fraction,
    usable,
    fetched_at
from {{ source('raw', 's2') }}
qualify row_number() over (partition by point_id, scene_id order by fetched_at desc) = 1
