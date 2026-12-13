{{ config(enabled=false) }}
{% set ratio_max = var('river_ratio_max') %}

with glofas as (
    select point_id, avg(discharge_cms) as glofas_mean_cms
    from {{ ref('stg_glofas_daily') }}
    where date between date '1997-01-01' and date '2021-12-31'
    group by 1
),

reach as (
    select point_id, river_reach_id, river_reach_cms
    from {{ ref('stg_hydro_points') }}
    where river_reach_cms > 0
)

select
    glofas.point_id,
    round(glofas.glofas_mean_cms, 1) as glofas_mean_cms,
    reach.river_reach_id as reach_id,
    reach.river_reach_cms as reach_cms,
    round(glofas.glofas_mean_cms / reach.river_reach_cms, 2) as ratio,
    glofas.glofas_mean_cms / reach.river_reach_cms between 1 / {{ ratio_max }} and {{ ratio_max }} as ok
from glofas
inner join reach on reach.point_id = glofas.point_id
