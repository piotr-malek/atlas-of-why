with climate as (
    select point_id, annual_rain_mm, wettest_month, season_start, season_rain_mm, season_pct_of_normal, as_of
    from {{ ref('mart_entry_climate') }}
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
)

select
    point_id,
    point_id || ':' || kind as fact_id,
    kind,
    'climate_year' as dataset,
    text,
    as_of
from climate_fact
