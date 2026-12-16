{% set min_en = var('lang_gap_min_en_bytes', 1000) %}
{% set clip = var('lang_gap_clip', 4) %}

with local_article as (
    select
        hotspot.qid,
        unnest(hotspot.local_wikis) as wiki,
        unnest(hotspot.local_lens) as local_len,
        hotspot.en_len
    from {{ ref('stg_hotspots') }} as hotspot
),

ratio as (
    select qid, wiki, local_len / greatest(coalesce(en_len, 0), {{ min_en }}) as r, en_len is not null as has_en
    from local_article
),

language_median as (
    select wiki, median(r) as k
    from ratio
    where has_en
    group by 1
)

select
    ratio.qid,
    least(greatest(log2(max(ratio.r / language_median.k)), 0), {{ clip }}) as lang_gap,
    arg_max(ratio.wiki, ratio.r / language_median.k) as gap_wiki
from ratio
inner join language_median on language_median.wiki = ratio.wiki
where language_median.k > 0
group by 1
