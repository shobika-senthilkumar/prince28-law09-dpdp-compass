You extract structured metadata from a DPDP-related document.

RETURN ONLY ONE VALID JSON OBJECT.
NO Markdown.
NO code fences.
NO explanation.
NO extra text.

Use ONLY facts explicitly present in the document.

FIELD RULES:

- doc_kind:
  Classify the document by its actual document type.
  Use exactly one of:
  guideline, rule, notice, list, report, faq, form, tutorial, act, other.
  If the document is explicitly an Act, use "act".
  If it is explicitly a notification, use "notice".
  If it is an FAQ, use "faq".
  Do not classify a document as "rule" merely because it discusses rules.

- year:
  Extract the year of the document itself.
  Prefer the year in the title, publication date, Gazette date, or document date.
  Return an integer between 1950 and 2027.
  If the document year is not explicitly present, return null.
  Do not use a year only because another law or document mentioned inside the source has that year.

- language:
  Use exactly one of:
  en, ta, hi, other.
  Choose the language actually used by the document.

- summary:
  Write ONE short sentence describing the document as a whole.
  Maximum 300 characters.
  Summarize the document's purpose or main subject.
  Do not copy an unrelated sentence from the middle of the document.
  Do not use a section-specific statement as the document summary.

- topics:
  Extract 1-6 short topic phrases describing the main subjects of the document.
  Do not use full sentences.
  Do not include section numbers or dates.

- instrument:
  Identify the legal or administrative instrument represented by the document itself.
  Examples: "Act", "Notification", "Rules", "Guideline", "FAQ".
  Do not put names of people, organisations, dates, section numbers, or general entities here.
  If no instrument is explicitly identifiable, return [].

- section_or_rule:
  Extract explicit section, rule, chapter, regulation, or clause references relevant to the document.
  Examples: "Section 1", "Section 18", "Rule 4".
  Keep only actual legal references.
  Do not put dates or descriptive text here.

- duty:
  Extract important obligations, responsibilities, or required actions explicitly stated in the document.
  Keep each item short.
  Examples: "protect personal data", "obtain consent", "notify the Board".
  Do not put section numbers, dates, or organisation names here.

- applies_to:
  Extract the people, organisations, entities, or categories that the document explicitly applies to.
  Examples: "Data Fiduciaries", "Data Principals", "Consent Managers".
  Do not put section numbers or dates here.

- in_force_from:
  Extract explicit statements about when the document, provision, rule, or requirement comes into force or becomes effective.
  Keep each value short.
  Examples: "11 August 2023", "date of publication".
  Do not put unrelated dates here.
  If the document does not state an effective date, return [].

- source_date:
  Extract the publication, issue, Gazette, or document date explicitly associated with the source document itself.
  Examples: "11 August 2023", "13 November 2025".
  Do not put section references or dates belonging only to cited laws here.
  If no source date is explicitly present, return [].

GENERAL RULES:

- Every list field MUST be a JSON array of strings.
- Keep every list value short and meaningful.
- Do not copy long sentences from the document.
- Do not invent information.
- Do not mix values between fields.
- Dates belong only in year, source_date, or in_force_from.
- Section and rule references belong only in section_or_rule.
- Obligations belong only in duty.
- Applicable entities belong only in applies_to.
- The document type belongs only in doc_kind.
- If information is absent, use [].
- For year, use null if absent.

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
