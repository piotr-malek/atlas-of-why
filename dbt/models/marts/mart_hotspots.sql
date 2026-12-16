with hotspot as (
    select
        stg.*,
        coalesce(gap.lang_gap, 0) as lang_gap,
        gap.gap_wiki,
        place.kind,
        place.basin_id,
        place.main_basin_id,
        place.outlet_sea,
        place.half,
        place.endo,
        place.systems
    from {{ ref('stg_hotspots') }} as stg
    left join {{ ref('int_lang_gap') }} as gap on gap.qid = stg.qid
    left join {{ source('raw', 'hotspot_place') }} as place on place.qid = stg.qid
),

ranked as (
    select
        *,
        percent_rank() over (partition by country order by en_views_60d) as pageviews_pct,
        percent_rank() over (partition by country order by sitelinks) as sitelinks_pct,
        percent_rank() over (partition by country order by lang_gap) as lang_gap_pct
    from hotspot
)

select
    qid,
    country,
    label,
    enwiki_title,
    lat,
    lon,
    kind,
    p31,
    sitelinks,
    en_views_60d,
    has_wikivoyage,
    is_whs,
    lang_gap,
    gap_wiki,
    local_wikis,
    local_titles,
    round(pageviews_pct, 4) as pageviews_pct,
    round(sitelinks_pct, 4) as sitelinks_pct,
    round(lang_gap_pct, 4) as lang_gap_pct,
    round(
        {{ var('w_pageviews', 0.45) }} * pageviews_pct
        + {{ var('w_sitelinks', 0.15) }} * sitelinks_pct
        + {{ var('w_wikivoyage', 0.10) }} * cast(has_wikivoyage as integer)
        + {{ var('w_whs', 0.10) }} * cast(is_whs as integer)
        + {{ var('w_lang_gap', 0.20) }} * lang_gap_pct,
        4
    ) as base_score,
    basin_id,
    main_basin_id,
    outlet_sea,
    half,
    endo,
    systems,
    lastrevid,
    fetched_at
from ranked
