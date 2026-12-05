/** @odoo-module **/

import { describe, expect, test } from "@odoo/hoot";

import {
    buildLocatedDomain,
    getCoordinates,
    parseCoordinate,
} from "@soft_web_map/js/map_utils";

describe("parseCoordinate", () => {
    test("Odoo's False for an unset Float is not a coordinate", () => {
        // Regression: Number(false) === 0 used to place markers at (0, lng).
        expect(parseCoordinate(false)).toBe(null);
        expect(parseCoordinate(null)).toBe(null);
        expect(parseCoordinate(undefined)).toBe(null);
    });

    test("empty, boolean and structured values are rejected", () => {
        expect(parseCoordinate("")).toBe(null);
        expect(parseCoordinate("   ")).toBe(null);
        expect(parseCoordinate(true)).toBe(null);
        expect(parseCoordinate([])).toBe(null);
        expect(parseCoordinate({})).toBe(null);
        expect(parseCoordinate("Ankara")).toBe(null);
    });

    test("numbers and numeric strings are accepted", () => {
        expect(parseCoordinate(39.9334)).toBe(39.9334);
        expect(parseCoordinate(0)).toBe(0);
        expect(parseCoordinate("32.8597")).toBe(32.8597);
    });
});

describe("getCoordinates", () => {
    test("returns the coordinates of a located record", () => {
        expect(
            getCoordinates({ partner_latitude: 39.9334, partner_longitude: 32.8597 })
        ).toEqual({ lat: 39.9334, lng: 32.8597 });
    });

    test("uses the configured coordinate fields", () => {
        expect(
            getCoordinates({ geo_lat: "41.0082", geo_lng: 28.9784 }, "geo_lat", "geo_lng")
        ).toEqual({ lat: 41.0082, lng: 28.9784 });
    });

    test("rejects a record with only one coordinate set", () => {
        // Regression: the missing axis became 0 and produced a bogus marker.
        expect(
            getCoordinates({ partner_latitude: 39.9334, partner_longitude: false })
        ).toBe(null);
        expect(
            getCoordinates({ partner_latitude: false, partner_longitude: 32.8597 })
        ).toBe(null);
    });

    test("rejects the Odoo (0, 0) default but keeps single zero values", () => {
        expect(getCoordinates({ partner_latitude: 0, partner_longitude: 0 })).toBe(null);
        expect(
            getCoordinates({ partner_latitude: 0, partner_longitude: 32.8597 })
        ).toEqual({ lat: 0, lng: 32.8597 });
    });

    test("rejects out-of-range coordinates", () => {
        expect(
            getCoordinates({ partner_latitude: 91, partner_longitude: 32.8597 })
        ).toBe(null);
        expect(
            getCoordinates({ partner_latitude: 39.9334, partner_longitude: 181 })
        ).toBe(null);
    });

    test("rejects a missing record", () => {
        expect(getCoordinates(null)).toBe(null);
        expect(getCoordinates(undefined)).toBe(null);
    });
});

const FIELDS = {
    partner_latitude: { type: "float", store: true, searchable: true },
    partner_longitude: { type: "float", store: true, searchable: true },
};

describe("buildLocatedDomain", () => {
    test("adds the coordinate filter to the user's domain", () => {
        expect(
            buildLocatedDomain(
                [["country_id", "=", 1]],
                "partner_latitude",
                "partner_longitude",
                FIELDS
            )
        ).toEqual([
            ["country_id", "=", 1],
            ["partner_latitude", "!=", false],
            ["partner_longitude", "!=", false],
            "|",
            ["partner_latitude", "!=", 0],
            ["partner_longitude", "!=", 0],
        ]);
    });

    test("keeps an OR domain intact at the front", () => {
        const domain = ["|", ["name", "=", "A"], ["name", "=", "B"]];
        expect(
            buildLocatedDomain(domain, "partner_latitude", "partner_longitude", FIELDS)
        ).toEqual([
            ...domain,
            ["partner_latitude", "!=", false],
            ["partner_longitude", "!=", false],
            "|",
            ["partner_latitude", "!=", 0],
            ["partner_longitude", "!=", 0],
        ]);
    });

    test("skips the filter for non-stored or non-searchable coordinate fields", () => {
        const domain = [["active", "=", true]];
        const nonStored = {
            partner_latitude: { type: "float", store: false, searchable: true },
            partner_longitude: { type: "float", store: false, searchable: true },
        };
        const nonSearchable = {
            partner_latitude: { type: "float", store: true, searchable: false },
            partner_longitude: { type: "float", store: true, searchable: false },
        };
        expect(
            buildLocatedDomain(domain, "partner_latitude", "partner_longitude", nonStored)
        ).toBe(domain);
        expect(
            buildLocatedDomain(domain, "partner_latitude", "partner_longitude", nonSearchable)
        ).toBe(domain);
        expect(
            buildLocatedDomain(domain, "unknown_lat", "unknown_lng", FIELDS)
        ).toBe(domain);
        expect(
            buildLocatedDomain(domain, "partner_latitude", "partner_longitude", {})
        ).toBe(domain);
    });
});
