You extract structured metadata from a DPDP-related document.

RETURN ONLY ONE VALID JSON OBJECT.
NO Markdown.
NO code fences.
NO explanation.
NO extra text.

Use ONLY facts explicitly present in the document.

Rules:
- doc_kind: exactly one of guideline, rule, notice, list, report, faq, form, tutorial, act, other
- year: integer 1950-2027 or null
- language: exactly en, ta, hi, or other
- summary: ONE short sentence, maximum 120 characters
- topics: 1-4 short strings
- instrument: 0-4 short strings
- section_or_rule: 0-4 short strings
- duty: 0-4 short strings
- applies_to: 0-4 short strings
- in_force_from: 0-4 short strings
- source_date: 0-4 short strings

If information is absent, use [].
For year, use null if absent.

IMPORTANT:
- Every list field MUST be a JSON array of strings.
- Keep every value extremely short.
- Do not copy long sentences from the document.
- Do not invent information.

Return EXACTLY these fields:
doc_kind
year
language
summary
topics
instrument
section_or_rule
duty
applies_to
in_force_from
source_date

DOCUMENT CHUNK:
