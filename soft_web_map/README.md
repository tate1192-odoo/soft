# Soft Web Map (Leaflet / OpenStreetMap)

Leaflet Map View for Odoo 19
===================================
This module integrates the Leaflet.js library with Odoo 19, allowing you to add a custom
map view (`leaflet_map`). The view is perfect for displaying geolocated data with markers on
OpenStreetMap.
Key Features:
-------------
- Interactive map view using Leaflet.js
- OpenStreetMap integration
- Marker clustering support
- Customizable map settings
- Responsive design
- Geolocation support (coordinates can be entered manually; install `base_geolocalize` for the
  Geolocate button)
- Contact address visualization
- Only located records are loaded, counted and paginated

## Installation

The core module is standalone and provides the `leaflet_map` view type for any model.
Install the optional **Soft Web Map — Contacts** (`soft_web_map_contacts`) bridge module to
add the view to the Contacts application; the bridge also installs Contacts and
`base_geolocalize`.

## Enterprise

Odoo Enterprise already ships a map view and Leaflet through its `web_map`
module. `soft_web_map` declares `excludes: ["web_map"]`, so it is intended for
Odoo Community; on Enterprise use `web_map` instead.

## Configuration

- `soft_web_map.tile_url` (System Parameter): tile server URL. Defaults to
  `https://tile.openstreetmap.org/{z}/{x}/{y}.png`.
- `soft_web_map.copyright` (System Parameter): attribution HTML shown in the map's
  attribution control. Defaults to the OpenStreetMap copyright notice.

The default public OpenStreetMap tile server is intended for light usage.
Production deployments should use a tile provider that matches their traffic
and review the provider's usage policy.

Scroll-wheel zoom is disabled so the map does not capture page scrolling; use
the Leaflet +/- controls or the keyboard.

The "Open in Google Maps" link uses the Google Maps URLs (`api=1`) endpoint,
which accepts at most three waypoints in addition to the destination. Only the
first four located records are included, so the generated URL stays short and
valid.

Production tile servers must be credited correctly: keep the attribution set
by `soft_web_map.copyright`, send a valid `Referer`/`User-Agent`, and respect
the provider's caching and rate-limit policy. Do not use the public OSM tile
server for bulk or high-traffic usage; use a dedicated provider or your own
tile server instead. If you add address geocoding through Nominatim, respect
its absolute maximum of one request per second.

## View architecture

```xml
<leaflet_map latitude="partner_latitude"
             longitude="partner_longitude"
             limit="80"
             zoom="6"
             clustering="1"
             clustering_radius="80"
             hide_title="0"
             hide_name="0"
             hide_address="0"
             map_height="500px">
    <field name="display_name"/>
    <field name="email"/>
</leaflet_map>
```

| Attribute | Description |
|---|---|
| `latitude`, `longitude` | Coordinate fields. Defaults: `partner_latitude` / `partner_longitude`. |
| `limit` | Maximum records on the map (1-1000, default 80). |
| `zoom` | Initial zoom, used when there are no markers to fit. |
| `select_zoom` | Zoom used when a sidebar record is selected (1-18, default 15). |
| `fit_max_zoom` | Maximum zoom used when fitting the map to markers (1-18, default 15). |
| `map_height` | Plain CSS length (e.g. `500px`, `60vh`). The stylesheet enforces a 400px minimum; omit to fill the view. |
| `hide_title` | Hide the sidebar title. |
| `hide_name` | Hide the record name in the sidebar and popup. |
| `hide_address` | Hide the address in the popup. |
| `clustering` | Enable marker clustering (also enabled automatically when more than 100 markers are loaded). |
| `clustering_radius` | Cluster radius in pixels (default 50). |
| `show_controls` | Show or hide the Leaflet zoom control. |
| `default_order` | Default `search_read` order, for example `name asc`. |
| `tile_url` | Override the tile URL for this view. |
| `panel_title` / `string` | Sidebar title; defaults to the action name. |

`<field name="..."/>` adds a field to the `search_read` field list. The popup
shows the name, address, email and phone when those fields are available. If the
model has a `display_address` field (for example `field.operation`), it is
fetched automatically and that value is used as the popup address instead of the
individual street/zip/city/state/country components. `<options>` supports
`<tile_layer url="..."/>` and `<clustering enabled="1" radius="80"/>`.

## Record selection and coordinates

The view extends the action domain so only records with both coordinates are
loaded: unset (`False`) values and Odoo's `(0, 0)` default are excluded.
`limit` therefore applies to located records, and the pager and the
"located / total" statistics reflect them. When a coordinate field is not
stored or not searchable (for example a non-stored computed field), the domain
filter is skipped; the renderer still ignores records without usable
coordinates.

A coordinate is used only when both axes are finite numbers within -90..90 /
-180..180. A missing axis is never treated as `0` (Odoo returns `False` for an
unset `Float` field).

If the current action has no form view, the popup's "View Details" button opens
a standalone form action instead of switching views. If the Leaflet asset
bundle cannot be loaded, the map shows an error message instead of failing the
whole action.

## Credits

This module is maintained by Softteknik Bilişim.

Bundled libraries:
- [Leaflet](https://leafletjs.com) 1.9.4, BSD 2-Clause.
- [Leaflet.markercluster](https://github.com/Leaflet/Leaflet.markercluster), MIT.

Bundled libraries keep their own license files under `static/lib/leaflet/`.

## License

LGPL-3 (module metadata).
