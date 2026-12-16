select
    qid,
    country,
    label,
    lat,
    lon,
    sitelinks,
    p31,
    is_whs,
    has_wikivoyage,
    enwiki_title,
    en_len,
    coalesce(en_views_60d, 0) as en_views_60d,
    local_wikis,
    local_titles,
    local_lens,
    lastrevid,
    fetched_at
from {{ source('raw', 'hotspots') }}
qualify row_number() over (partition by qid order by fetched_at desc, country) = 1
