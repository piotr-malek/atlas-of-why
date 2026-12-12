{% set as_of = var('as_of', run_started_at.strftime('%Y-%m-%d')) %}

with first_months as (
    select point_id, min(month) as first_month
    from {{ ref('int_s2_monthly') }}
    group by 1
),

spine as (
    select
        first_months.point_id,
        cast(unnest(generate_series(
            first_months.first_month,
            cast(date_trunc('month', date '{{ as_of }}') as date),
            interval 1 month
        )) as date) as month
    from first_months
),

history as (
    select point_id, month, scene_date, water_fraction
    from {{ ref('int_s2_monthly') }}
)

select
    spine.point_id,
    spine.month,
    max(history.scene_date) filter (where history.month = spine.month) as scene_date,
    max(history.water_fraction) filter (where history.month = spine.month) as water_fraction,
    median(history.water_fraction) filter (where history.month < spine.month) as typical_water_fraction,
    count(history.month) filter (where history.month < spine.month) as typical_years
from spine
left join history
    on history.point_id = spine.point_id
    and month(history.month) = month(spine.month)
    and history.month <= spine.month
group by 1, 2
