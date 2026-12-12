select
    point_id,
    cast(date_trunc('month', scene_date) as date) as month,
    scene_id,
    scene_date,
    aoi_clear_share,
    water_fraction
from {{ ref('stg_s2_scenes') }}
where usable and water_fraction is not null
qualify row_number() over (
    partition by point_id, date_trunc('month', scene_date)
    order by aoi_clear_share desc, scene_at desc
) = 1
