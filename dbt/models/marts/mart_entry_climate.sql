with normals as (
    select
        point_id,
        list(
            {'month': month, 'rain_mm': round(rain_mm, 1), 'tmax_c': round(tmax_c, 1), 'tmin_c': round(tmin_c, 1)}
            order by month
        ) as months,
        round(sum(rain_mm), 1) as annual_rain_mm,
        list(month order by rain_mm desc, month)[1] as wettest_month,
        list(month order by rain_mm, month)[1] as driest_month
    from {{ ref('int_climate_normals') }}
    group by 1
),

recent_coverage as (
    select
        point_id,
        min(date) filter (where not is_normals) as recent_from,
        max(date) filter (where not is_normals and rain_mm is not null) as data_end,
        count(distinct year(date)) filter (where is_normals) as normal_years,
        cast(timezone('UTC', max(fetched_at)) as date) as as_of
    from {{ ref('stg_era5_daily') }}
    group by 1
),

spans as (
    select
        normals.*,
        cast(normals.driest_month % 12 + 1 as integer) as season_start_month,
        recent_coverage.recent_from,
        recent_coverage.data_end,
        recent_coverage.normal_years,
        recent_coverage.as_of,
        make_date(
            cast(year(recent_coverage.data_end) as integer)
            - case when month(recent_coverage.data_end) < normals.driest_month % 12 + 1 then 1 else 0 end,
            cast(normals.driest_month % 12 + 1 as integer),
            1
        ) as season_start,
        cast(recent_coverage.data_end - interval 89 day as date) as recent_start
    from normals
    inner join recent_coverage on recent_coverage.point_id = normals.point_id
),

span_rain as (
    select
        spans.point_id,
        sum(day.rain_mm) filter (
            where not day.is_normals and day.date between spans.season_start and spans.data_end
        ) as season_rain_mm,
        sum(day.rain_mm) filter (
            where day.is_normals and (
                case
                    when strftime(spans.season_start, '%m%d') <= strftime(spans.data_end, '%m%d')
                        then strftime(day.date, '%m%d') between strftime(spans.season_start, '%m%d') and strftime(spans.data_end, '%m%d')
                    else strftime(day.date, '%m%d') >= strftime(spans.season_start, '%m%d')
                        or strftime(day.date, '%m%d') <= strftime(spans.data_end, '%m%d')
                end
            )
        ) as season_normal_total_mm,
        sum(day.rain_mm) filter (
            where not day.is_normals and day.date between spans.recent_start and spans.data_end
        ) as recent_rain_mm,
        sum(day.rain_mm) filter (
            where day.is_normals and (
                case
                    when strftime(spans.recent_start, '%m%d') <= strftime(spans.data_end, '%m%d')
                        then strftime(day.date, '%m%d') between strftime(spans.recent_start, '%m%d') and strftime(spans.data_end, '%m%d')
                    else strftime(day.date, '%m%d') >= strftime(spans.recent_start, '%m%d')
                        or strftime(day.date, '%m%d') <= strftime(spans.data_end, '%m%d')
                end
            )
        ) as recent_normal_total_mm
    from spans
    inner join {{ ref('stg_era5_daily') }} as day on day.point_id = spans.point_id
    group by 1
),

figures as (
    select
        spans.*,
        case when spans.recent_from <= spans.season_start then round(coalesce(span_rain.season_rain_mm, 0), 1) end as season_rain_mm,
        case
            when spans.recent_from <= spans.season_start
                then round(coalesce(span_rain.season_normal_total_mm, 0) / spans.normal_years, 1)
        end as season_normal_mm,
        case when spans.recent_from <= spans.recent_start then round(coalesce(span_rain.recent_rain_mm, 0), 1) end as recent_rain_mm,
        case
            when spans.recent_from <= spans.recent_start
                then round(coalesce(span_rain.recent_normal_total_mm, 0) / spans.normal_years, 1)
        end as recent_normal_mm
    from spans
    left join span_rain on span_rain.point_id = spans.point_id
)

select
    point_id,
    months,
    annual_rain_mm,
    cast(wettest_month as integer) as wettest_month,
    cast(driest_month as integer) as driest_month,
    season_start_month,
    data_end,
    season_start,
    season_rain_mm,
    season_normal_mm,
    round(season_rain_mm / nullif(season_normal_mm, 0), 2) as season_pct_of_normal,
    recent_rain_mm,
    recent_normal_mm,
    round(recent_rain_mm / nullif(recent_normal_mm, 0), 2) as recent_pct_of_normal,
    as_of
from figures
