with climate as (
    select
        point_id, annual_rain_mm, wettest_month, driest_month, months, season_start, season_rain_mm,
        season_pct_of_normal, as_of
    from {{ ref('mart_entry_climate') }}
),

rain_month as (
    select climate.point_id, m.month, m.rain_mm >= {{ var('rainy_month_mm') }} as rainy
    from climate, unnest(climate.months) as t(m)
),

run_start as (
    select rain_month.point_id, rain_month.month as start_month
    from rain_month
    join rain_month as previous
        on previous.point_id = rain_month.point_id and previous.month = (rain_month.month + 10) % 12 + 1
    where rain_month.rainy and not previous.rainy
),

rainy_run as (
    select
        run_start.point_id,
        run_start.start_month,
        min(step.k) as run_length
    from run_start
    cross join range(1, 13) as step(k)
    join rain_month as after
        on after.point_id = run_start.point_id and after.month = (run_start.start_month - 1 + step.k) % 12 + 1
    where not after.rainy
    group by 1, 2
),

rainy_label as (
    select
        point_id,
        list(
            case
                when run_length = 1 then strftime(make_date(2000, start_month, 1), '%b')
                else strftime(make_date(2000, start_month, 1), '%b') || '–'
                    || strftime(make_date(2000, (start_month + run_length - 2) % 12 + 1, 1), '%b')
            end
            order by run_length desc, start_month
        ) as runs
    from rainy_run
    group by 1
),

rainy_months as (
    select
        climate.point_id,
        case
            when not exists (select 1 from rain_month where rain_month.point_id = climate.point_id and rainy)
                then 'No month averages {{ var("rainy_month_mm") }} mm of rain; the wettest is '
                    || strftime(make_date(2000, cast(climate.wettest_month as integer), 1), '%B') || '.'
            when rainy_label.runs is null
                then 'Every month averages {{ var("rainy_month_mm") }} mm of rain or more; the driest is '
                    || strftime(make_date(2000, cast(climate.driest_month as integer), 1), '%B') || '.'
            else 'Rainy months ({{ var("rainy_month_mm") }} mm or more): '
                || case
                    when len(rainy_label.runs) = 1 then rainy_label.runs[1]
                    else array_to_string(rainy_label.runs[1:-2], ', ') || ' and ' || rainy_label.runs[-1]
                end
                || '. Driest: ' || strftime(make_date(2000, cast(climate.driest_month as integer), 1), '%B') || '.'
        end as text,
        climate.as_of
    from climate
    left join rainy_label using (point_id)
    where climate.months is not null
),

climate_fact as (
    select
        point_id,
        'climate_annual_rain' as kind,
        'About ' || format('{:,}', cast(round(annual_rain_mm, -1) as bigint))
        || ' mm of rain falls here in a normal year (1991–2020).' as text,
        as_of
    from climate

    union all

    select
        point_id,
        'climate_wettest_month' as kind,
        strftime(make_date(2000, cast(wettest_month as integer), 1), '%B') || ' is the wettest month.' as text,
        as_of
    from climate

    union all

    select
        point_id,
        'climate_season_to_date' as kind,
        'Rain since ' || strftime(season_start, '%-d %B %Y') || ': '
        || format('{:,}', cast(round(season_rain_mm, -1) as bigint)) || ' mm, '
        || cast(cast(round(season_pct_of_normal * 100) as bigint) as varchar) || '% of normal for the same dates.' as text,
        as_of
    from climate
    where season_rain_mm is not null and season_pct_of_normal is not null

    union all

    select point_id, 'climate_rainy_months' as kind, text, as_of
    from rainy_months
)

select
    point_id,
    point_id || ':' || kind as fact_id,
    kind,
    'climate_year' as dataset,
    text,
    as_of
from climate_fact
