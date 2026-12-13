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
    systems,
    river_reach_id,
    river_reach_cms,
    river_reach_km
from {{ source('raw', 'hydro_points') }}
