# VSign architecture baseline

VSign is split into four independently deployable boundaries:

1. **Client** captures camera frames and sends normalized landmarks.
2. **Application backend** owns sessions, authentication, audit logs, and rate limits.
3. **AI service** validates frame payloads and runs the signer-independent model.
4. **Language layer** converts glosses to Vietnamese, translates to the target language,
   and optionally produces speech.

The AI service is intentionally stateless. A recognition request must include a
session identifier and a short-lived session token. Model files are runtime
artifacts and are excluded from Git; their version and checksum should be stored
with each evaluation result.

## Initial API contract

- `GET /health` reports process health and whether a model checkpoint is present.
- `POST /v1/recognition` accepts `{ session_id, frames, language }` and requires
  `X-Session-Token`.
- Missing models return `200` with `status=model_unavailable`, allowing the client
  to show a useful setup message without presenting a fabricated prediction.

Future model runners should preserve this contract and populate `predicted_gloss`
and `confidence` only after confidence gating and temporal segmentation.

