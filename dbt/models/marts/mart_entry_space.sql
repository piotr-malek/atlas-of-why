{% set as_of = var('as_of', run_started_at.strftime('%Y-%m-%d')) %}

with latest as (
    select point_id, scene_id, scene_date, water_fraction
    from {{ ref('stg_s2_scenes') }}
    where usable and water_fraction is not null
    qualify row_number() over (partition by point_id order by scene_at desc, aoi_clear_share desc) = 1
),

last_12 as (
    select *
    from {{ ref('int_s2_month_vs_typical') }}
    where month > cast(date_trunc('month', date '{{ as_of }}') as date) - interval 12 month
)

select
    latest.point_id,
    latest.scene_id as latest_scene_id,
    latest.scene_date as latest_scene_date,
    latest.water_fraction as latest_water_fraction,
    list(
        struct_pack(
            month := last_12.month,
            scene_date := last_12.scene_date,
            water_fraction := last_12.water_fraction,
            typical_water_fraction := last_12.typical_water_fraction,
            typical_years := last_12.typical_years
        )
        order by last_12.month
    ) as last_12_months,
    date '{{ as_of }}' as as_of
from latest
inner join last_12 on last_12.point_id = latest.point_id
group by 1, 2, 3, 4
