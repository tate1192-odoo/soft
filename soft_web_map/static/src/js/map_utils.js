/** @odoo-module **/

/**
 * Pure helpers shared by the map model and renderer.
 *
 * These functions deliberately have no OWL or Leaflet imports so they can be
 * unit tested without mounting a component or loading the Leaflet bundle.
 */

/**
 * Convert a value coming from ``search_read`` into a finite coordinate.
 *
 * Odoo returns ``False`` for an unset Float field, and ``Number(false)`` is
 * ``0``: treating that as a coordinate places markers at (0, lng) or (lat, 0).
 * Numeric strings are accepted for models that keep coordinates in Char
 * fields; booleans, arrays, objects and empty strings are rejected.
 *
 * @param {*} value
 * @returns {number|null} the coordinate, or null when unusable
 */
export function parseCoordinate(value) {
    if (typeof value !== "number" && typeof value !== "string") {
        return null;
    }
    if (typeof value === "string" && value.trim() === "") {
        return null;
    }
    const number = Number(value);
    return Number.isFinite(number) ? number : null;
}

/**
 * Return the coordinates of a record, or ``null`` when it has no usable
 * geolocation.
 *
 * @param {Object} record
 * @param {string} [latField]
 * @param {string} [lngField]
 * @returns {{lat: number, lng: number}|null}
 */
export function getCoordinates(
    record,
    latField = "partner_latitude",
    lngField = "partner_longitude"
) {
    if (!record) {
        return null;
    }
    const lat = parseCoordinate(record[latField]);
    const lng = parseCoordinate(record[lngField]);
    if (lat === null || lng === null) {
        return null;
    }
    if (lat < -90 || lat > 90 || lng < -180 || lng > 180) {
        return null;
    }
    // (0, 0) is the default value of the Odoo geolocation fields.
    if (lat === 0 && lng === 0) {
        return null;
    }
    return { lat, lng };
}

/**
 * Extend the search domain so the pager loads and counts located records
 * instead of the first ``limit`` rows of the action domain.
 *
 * A plain list of leaves is implicitly ANDed by Odoo, so appending the
 * coordinate leaves combines them with the user's domain. The trailing "|"
 * excludes only the (0, 0) pair, which Odoo uses for a failed geolocation;
 * individual zero values remain valid coordinates.
 *
 * The filter is skipped when a coordinate field is not stored or not
 * searchable (for example a non-stored computed field), because searching on
 * such a field raises on the server. The renderer still drops records without
 * usable coordinates in that case.
 *
 * @param {Array} domain the user's search domain
 * @param {string} latField
 * @param {string} lngField
 * @param {Object} [fields] model field metadata delivered with ``get_views``
 * @returns {Array} the domain to use for ``search_read`` and ``search_count``
 */
export function buildLocatedDomain(domain, latField, lngField, fields = {}) {
    const canFilter = (name) => {
        const field = fields[name];
        return Boolean(field) && field.store === true && field.searchable !== false;
    };
    if (!canFilter(latField) || !canFilter(lngField)) {
        return domain;
    }
    return [
        ...domain,
        [latField, "!=", false],
        [lngField, "!=", false],
        "|",
        [latField, "!=", 0],
        [lngField, "!=", 0],
    ];
}
