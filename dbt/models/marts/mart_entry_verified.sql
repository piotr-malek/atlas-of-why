with status as (
    select slug, status, last_checked
    from {{ ref('mart_source_status') }}
)

select
    slug,
    max(last_checked) as last_checked,
    count(*) as quotes,
    count(*) filter (where status in ('gone', 'dead')) as missing,
    count(*) filter (where status != 'present') = 0 as all_present
from status
group by 1
