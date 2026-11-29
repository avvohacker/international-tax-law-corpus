# Natural Earth boundaries

`ne_50m_admin_0_countries.geojson` is the Natural Earth 1:50m Admin 0 Countries
layer, in GeoJSON. Natural Earth data is in the **public domain**; no permission
is needed to use it, and no attribution is required, though the source is named
here and on the map.

- Source: <https://www.naturalearthdata.com/downloads/50m-cultural-vectors/>
- Download used: `ne_50m_admin_0_countries.geojson` from the Natural Earth
  vector repository.
- Purpose: the MLI participation map on the atlas. The site builder projects the
  polygons and colours each jurisdiction by its standing in the OECD table; it
  draws no state name inside the map.

The file is vendored so that the Pages build needs no network and no GIS
dependency. It is boundary geometry only: no party list, no status and no
treaty fact comes from it. Those are read from
`corpora/mli/signatories-and-parties.json`. Where a jurisdiction has no polygon
at this scale, or its polygon is too small to see, the builder draws it again as
a dot and the map's legend says so; a jurisdiction it cannot place would be
named on the page rather than dropped in silence.
