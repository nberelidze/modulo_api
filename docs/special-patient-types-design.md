# Special patient types in `checkPatient` — design discussion and decisions

Summary of the planning conversation and the resulting implementation (branch `special_type_for_patients`).

## Requirement

`res_partner.special_type` (char) drives the patient kind:

| `special_type` | Patient kind |
| --- | --- |
| blank / NULL | Georgian citizen |
| `foreign_citizen` | Foreign citizen |
| `anonymous` | Anonymous patient |
| `animal` | Animal |

OpenERP validates the personal ID (`inno_id`) per type (`_is_valid_partner_inno_id`):

- Georgian: exactly 11 digits (`^[0-9]{11}\Z`).
- Foreign citizen: at least one alphanumeric character; only alphanumerics, `-` and `/`.
- Anonymous / animal: any non-blank value.
- Anything else: invalid.

The same logic had to be reproduced in the API.

## Starting point (before the change)

Flow: `CheckPatientExistsRequestSerializer` -> `check_patient_exists` -> `CheckPatientExists` view.

- The serializer stripped all non-digits and required 11 digits, which rejects foreign IDs.
- SQL matched only on `inno_id`, with no `special_type` condition.
- JWTs carried only `personal_number`. Every other endpoint (lab orders, order detail, stats, pivot, patient data) looked the patient up by `inno_id` alone.

## Decisions

1. **Backward compatible.** The new request field `patientType` is optional and defaults to `georgian_citizen`; existing payloads and responses are unchanged, and the Georgian path keeps the digit-stripping and 11-digit rule.
2. **Georgian mobile numbers only**, for every patient type (phone validation unchanged).
3. **Token binding (Option B).** `special_type` is needed for checkPatient, but downstream endpoints also need to be safe: free-form IDs (foreign, anonymous, animal) could collide with another partner's `inno_id`, and a token for one patient could then read another's results. Options considered:
   - A: treat `inno_id` as globally unique, change nothing downstream (rejected: uniqueness not guaranteed).
   - **B (chosen):** checkPatient resolves `res_partner.id` and stores it in the JWT as the `partner_id` claim. Downstream queries filter by `rp.id` when the claim exists and fall back to `inno_id` when it does not (old tokens behave as before).
   - C: carry `special_type` in the token (rejected: does not disambiguate within one type).

## Implementation

| Area | Change |
| --- | --- |
| `api/patient_types.py` (new) | `patientType` -> `special_type` mapping; `is_valid_partner_inno_id` (port of the OpenERP rule) |
| `api/serializers.py` | `PatientIdentitySerializerMixin` (`personalNumber` + `patientType`, type-aware validation) used by `CheckPatientExistsRequestSerializer` and `GetPatientRequestSerializer`; revoke serializer `max_length` 11 -> 64 |
| `api/utils.py` | `find_patient_partner_id` (matches `inno_id`, type, phone; lowest id wins); `check_patient_exists` kept as a bool wrapper; Georgian lookups require blank/NULL `special_type`; optional `partner_id` on `get_patient_by_personal_number`, `get_lab_orders`, `get_lab_order_stats`, `generate_pivot_table_v2`; `partner_id` claim added in `generate_patient_tokens` and carried through `refresh_patient_token` |
| `api/authentication.py` | exposes `partner_id` from the access token |
| `api/views.py` | check view generates tokens with `partner_id`; token-protected endpoints pass `request.auth.get('partner_id')` |
| `api/models.py` + migration `0002` | `PatientToken.personal_number` max_length 11 -> 64 (foreign IDs can be longer) |
| `api/tests.py` | validator, serializer and SQL-filter tests |

Request example:

```json
{"personalNumber": "AB-12/3", "patientType": "foreign_citizen", "mobilePhone": "555123456"}
```

## Notes and open items

- Deploy requires `manage.py migrate`.
- `generate_pivot_table` (v1) is unchanged because nothing calls it.
- Sessions, revoke and logout are still keyed by `personal_number`; a foreign ID equal to another patient's ID would share session listings and revocation. Keying these by `partner_id` is a possible follow-up.
- If several partners share the same anonymous/animal ID and phone, the lowest `res_partner.id` is chosen.
