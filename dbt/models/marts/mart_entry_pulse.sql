with daily as (
    select point_id, date, discharge_cms, fetched_at
    from {{ ref('stg_glofas_daily') }}
),

latest as (
    select
        point_id,
        max(date) as latest_date,
        cast(timezone('UTC', max(fetched_at)) as date) as as_of
    from daily
    group by 1
),

latest_day as (
    select
        latest.point_id,
        latest.latest_date,
        latest.as_of,
        today.discharge_cms as latest_cms,
        week_ago.discharge_cms as week_ago_cms,
        dayofyear(latest.latest_date)
        - case
            when month(latest.latest_date) > 2 and dayofyear(make_date(year(latest.latest_date), 12, 31)) = 366 then 1
            else 0
        end as day
    from latest
    inner join daily as today on today.point_id = latest.point_id and today.date = latest.latest_date
    left join daily as week_ago on week_ago.point_id = latest.point_id and week_ago.date = latest.latest_date - 7
),

curve as (
    select
        point_id,
        list({'day': day, 'p10': round(p10, 2), 'p50': round(p50, 2), 'p90': round(p90, 2)} order by day) as curve,
        max(years) as years
    from {{ ref('int_discharge_climatology') }}
    group by 1
),

recent as (
    select
        latest.point_id,
        list({'date': daily.date, 'cms': round(daily.discharge_cms, 2)} order by daily.date) as recent
    from latest
    inner join daily
        on daily.point_id = latest.point_id
        and daily.date between latest.latest_date - 59 and latest.latest_date
    group by 1
),

forecast as (
    select
        latest.point_id,
        list({'date': ahead.date, 'cms': round(ahead.discharge_cms, 2)} order by ahead.date) as forecast,
        avg(ahead.discharge_cms) filter (
            where ahead.date between latest.latest_date + 24 and latest.latest_date + 30
        ) as month_ahead_cms
    from latest
    inner join {{ ref('stg_glofas_forecast') }} as ahead
        on ahead.point_id = latest.point_id and ahead.date > latest.latest_date
    group by 1
),

classified as (
    select
        latest_day.point_id,
        curve.curve,
        coalesce(recent.recent, []) as recent,
        coalesce(forecast.forecast, []) as forecast,
        latest_day.latest_date,
        latest_day.latest_cms,
        case
            when latest_day.latest_cms < climatology.p10 then 'low'
            when latest_day.latest_cms > climatology.p90 then 'high'
            else 'usual'
        end as band,
        case
            when latest_day.week_ago_cms is null or latest_day.week_ago_cms = 0 then 'steady'
            when latest_day.latest_cms > latest_day.week_ago_cms * 1.1 then 'rising'
            when latest_day.latest_cms < latest_day.week_ago_cms * 0.9 then 'falling'
            else 'steady'
        end as trend_7d,
        case
            when forecast.month_ahead_cms is null then null
            when forecast.month_ahead_cms > latest_day.latest_cms * 1.1 then 'rising'
            when forecast.month_ahead_cms < latest_day.latest_cms * 0.9 then 'falling'
            else 'steady'
        end as forecast_trend,
        curve.years,
        latest_day.as_of
    from latest_day
    left join {{ ref('int_discharge_climatology') }} as climatology
        on climatology.point_id = latest_day.point_id and climatology.day = latest_day.day
    left join curve on curve.point_id = latest_day.point_id
    left join recent on recent.point_id = latest_day.point_id
    left join forecast on forecast.point_id = latest_day.point_id
)

select
    point_id,
    curve,
    recent,
    forecast,
    latest_date,
    latest_cms,
    band,
    trend_7d,
    forecast_trend,
    'This week the river is '
    || case band when 'low' then 'unusually low' when 'high' then 'unusually high' else 'within its usual range' end
    || ' for the time of year and ' || trend_7d
    || coalesce('; the forecast has it ' || forecast_trend || ' over the next 30 days', '')
    || '.' as this_week,
    years,
    as_of
from classified
