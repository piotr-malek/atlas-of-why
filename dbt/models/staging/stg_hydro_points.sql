select
    point_id,
    basin_id,
    main_basin_id,
    endo,
    coast,
    outlet_sea,
    nearest_sea,
    km_to_sea,
    half,
    override,
    systems
from {{ source('raw', 'hydro_points') }}
