with checks as (
    select slug, claim_id, url, status, checked_at
    from {{ ref('stg_source_checks') }}
),

latest as (
    select *
    from checks
    qualify row_number() over (partition by slug, claim_id order by checked_at desc) = 1
),

last_present as (
    select slug, claim_id, max(checked_at) as last_present_at
    from checks
    where status = 'present'
    group by 1, 2
)

select
    latest.slug,
    latest.claim_id,
    latest.url,
    latest.status,
    cast(timezone('UTC', latest.checked_at) as date) as last_checked,
    cast(timezone('UTC', last_present.last_present_at) as date) as last_present
from latest
left join last_present on last_present.slug = latest.slug and last_present.claim_id = latest.claim_id
