select
    point_id,
    basin_id,
    main_basin_id,
    outlet_sea,
    half,
    systems,
    override
from {{ ref('stg_hydro_points') }}
