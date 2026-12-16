select
    slug,
    claim_id,
    url,
    status,
    match_score,
    checked_at
from {{ source('raw', 'source_checks') }}
