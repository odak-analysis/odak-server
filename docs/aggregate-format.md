# Aggregate data format v1

The edge sends one JSON object per payload. [The JSON Schema](../schemas/aggregate-v1.schema.json) defines the allowed fields. Enable validation of the `date` and `date-time` formats when applying the schema.

## Payload fields

| Field | Meaning |
| --- | --- |
| `version` | Format version. This schema accepts the integer `1`. |
| `store_id` | Server-assigned store code, also used in the edge configuration. |
| `sent_at` | Time the edge sent the payload, as an RFC 3339 timestamp with `Z` or an explicit UTC offset. |
| `records` | Array of hourly entry and aisle totals for that store. Each record matches one shape below. |

## Record fields

| Field | Record | Meaning |
| --- | --- | --- |
| `date` | Both | Calendar date at the store in `YYYY-MM-DD` format. |
| `hour` | Both | Store-local hour, an integer from 0 through 23. |
| `entry_count` | Entry | Non-negative integer count of entry crossings in the hour. |
| `aisle_id` | Aisle | Server-assigned aisle code within the store, also used in the edge configuration. |
| `visit_count` | Aisle | Non-negative integer count of visits to the aisle that ended in the hour. |
| `total_dwell_seconds` | Aisle | Sum of the dwell time for those visits, in non-negative seconds. Fractional seconds are allowed. It is `0` when `visit_count` is `0`; the schema cannot check this, so the receiver rejects such a record. |

The server assigns short store and aisle codes. The edge configuration uses those same codes.

## Hourly totals and repeated sends

Count an entry in the store-local hour when the person crosses the entrance line. Count an aisle visit and its full duration in the hour when the visit ends. For example, a visit from 10:58 to 11:03 contributes one visit and 300 seconds to hour 11.

Each record gives a running total for its key. The entry key is `(store_id, date, hour)`. The aisle key is `(store_id, date, hour, aisle_id)`. On a repeated send for a key, the server replaces the stored totals with the incoming totals. If an entry total of 12 is followed by a total of 15 for the same key, the stored count is 15.

The edge sends a record for every hour it measured, with zero counts when nothing happened. A missing record means the hour was not measured, so the dashboard can tell "no visitors" from "no data".

A payload contains at most one record per key. The schema cannot check this, so the receiver rejects a payload that repeats a key.

## Privacy and versioning

Store and aisle codes identify locations. The date and hour identify a reporting window, and the send timestamp describes the payload. Counts and dwell seconds summarize a whole hour. No field identifies an individual. The schema rejects all extra fields, including track numbers, coordinates, and image data.

A breaking change to this contract requires version 2 and its own schema. A receiver selects the schema using `version`.

## Example

```json
{
  "version": 1,
  "store_id": "store-01",
  "sent_at": "2026-12-01T11:05:00+03:00",
  "records": [
    { "date": "2026-12-01", "hour": 10, "entry_count": 15 },
    {
      "date": "2026-12-01",
      "hour": 10,
      "aisle_id": "aisle-02",
      "visit_count": 4,
      "total_dwell_seconds": 135.5
    }
  ]
}
```
