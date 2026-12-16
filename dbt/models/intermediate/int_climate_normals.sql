with normal_day as (
    select point_id, date, rain_mm, tmax_c, tmin_c
    from {{ ref('stg_era5_daily') }}
    where is_normals
)

select
    point_id,
    cast(month(date) as integer) as month,
    sum(rain_mm) / count(distinct year(date)) as rain_mm,
    avg(tmax_c) as tmax_c,
    avg(tmin_c) as tmin_c,
    cast(count(distinct year(date)) as integer) as years
from normal_day
group by 1, 2
