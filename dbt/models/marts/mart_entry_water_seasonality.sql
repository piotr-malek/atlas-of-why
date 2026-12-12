select
    point_id,
    max(water_share) filter (where radius_km = 0.5) as water_share_500m,
    max(permanent_share) filter (where radius_km = 0.5) as permanent_share_500m,
    max(seasonal_share) filter (where radius_km = 0.5) as seasonal_share_500m,
    max(water_share) filter (where radius_km = 2) as water_share_2km,
    max(permanent_share) filter (where radius_km = 2) as permanent_share_2km,
    max(seasonal_share) filter (where radius_km = 2) as seasonal_share_2km,
    max(median_seasonal_months) filter (where radius_km = 2) as seasonal_months_2km,
    any_value(pin_months) as pin_months,
    [any_value(west), any_value(south), any_value(east), any_value(north)] as overlay_bounds
from {{ ref('stg_jrc_stats') }}
group by 1
