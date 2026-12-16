{% set window = var('climatology_window_days', 7) %}

with climatology_day as (
    select
        point_id,
        year(date) as year,
        dayofyear(date) - case when month(date) > 2 and dayofyear(make_date(year(date), 12, 31)) = 366 then 1 else 0 end as day,
        discharge_cms
    from {{ ref('stg_glofas_daily') }}
    where date between date '1997-01-01' and date '2021-12-31'
        and not (month(date) = 2 and day(date) = 29)
),

calendar as (
    select cast(range as integer) as day from range(1, 366)
),

windowed as (
    select
        climatology_day.point_id,
        calendar.day,
        climatology_day.year,
        climatology_day.discharge_cms
    from calendar
    inner join climatology_day
        on least(abs(calendar.day - climatology_day.day), 365 - abs(calendar.day - climatology_day.day)) <= {{ window }}
)

select
    point_id,
    day,
    round(quantile_cont(discharge_cms, 0.1), 6) as p10,
    round(quantile_cont(discharge_cms, 0.5), 6) as p50,
    round(quantile_cont(discharge_cms, 0.9), 6) as p90,
    cast(count(distinct year) as integer) as years
from windowed
group by 1, 2
