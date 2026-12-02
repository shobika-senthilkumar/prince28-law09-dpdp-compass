### D09 · Prompts and structured output

- My best router prompt: classify_v4 with 20 / 20
- What I changed in v4, and what happened to the score: Added explicit guidance that personal includes advice, recommendations, improvement, choices, planning, and learning goals. Accuracy improved from 19 / 20 (95%) in v3 to 20 / 20 (100%) in v4.
- The question my best version still gets wrong (line, wanted, got), and why: None — v4 classified all 20 test questions correctly.
- A label in my test set that I changed after seeing the results (or "none"): none
- Input tokens per question: Not recorded. The evaluation was completed using the configured gateway, but token counts were not captured in the comparison output.

### My contract (DocMeta)

- Fields I kept from my project card: doc_kind, year, language, summary, topics, instrument, section_or_rule, duty, applies_to, in_force_from, source_date
- Fields I deleted, and why they make no sense per document: None
- The field I tightened, and how: summary was constrained to 20–300 characters; topics to 1–6 short values; list fields to short values with a maximum of 8 items.

### Extraction run

- Prompt version: extract_v1 — 13 of 13 documents with parsed pages were successfully extracted with the Day 9 extractor.
- Not finished? Why, and how many are left: The extraction corpus contains 13 documents with parsed pages. Document 24 (41 pages) took substantially longer than the other documents and required 19 repaired chunks, but it ultimately completed successfully. The script was updated so the database transaction is not held open while Ollama is running, and extraction is resumable because documents already marked with `llm:extract_v1` are skipped.
- Most common failure reason, and what I did about it: LLM responses were sometimes truncated or returned invalid JSON. I added retry handling, JSON extraction/repair logic, reduced chunk size, tightened the extraction prompt, and added provider-enforced JSON schema support. Provider-enforced schema mode was also run across all 13 parsed documents with 0 failed documents. Repaired chunks were: document 23=11, 24=17, 25=0, 26=0, 27=0, 28=1, 29=1, 30=1, 31=1, 32=2, 33=1, 34=2, 35=2 (30 repaired chunks total).
- A record that was valid but wrong (document, field, what it said, and what is true): A test case returned year 2025 even though 2025 was not present in the source text. I added validation so a non-null year must appear in the source document.
- Cost at list price: Rs 0 in total, Rs 0 per document for the local Ollama extraction.

### One thing that went wrong today, and how I fixed it

- The prompt comparison script initially evaluated only v1-v3 because the version list was hard-coded. I updated it to include v4 and reran the evaluation. v4 achieved 20/20 (100%).

### Manual verification

I manually checked the final stored metadata for 5 records against their source documents:

| Document | Source | Verification |
|---|---|---|
| 23 | Digital Personal Data Protection Act 2023 - Gazette copy | Verified document type, year, language, summary, instrument, source date, and commencement handling. |
| 25 | DPDP Act enforcement timeline - GSR 843(E) | Verified as a 13 November 2025 Gazette notification concerning commencement of specified DPDP Act provisions. |
| 26 | Establishment of the Data Protection Board - GSR 844(E) | Verified as a 13 November 2025 Gazette notification establishing the Data Protection Board of India under Section 18. |
| 27 | Number of members in the Data Protection Board - GSR 845(E) | Verified as a 13 November 2025 Gazette notification specifying four Board members under Section 19(1). |
| 28 | FAQs on Data Protection Board | Verified as an FAQ document covering the Data Protection Board and relevant DPDP Rules provisions. |

These five records were manually reviewed after the final Day 9 extraction/schema run. Metadata fields that were clearly noisy or semantically misplaced were corrected manually before this verification was recorded.

> ## Day 11 - Chunking

  <!-- chunks:start -->

### Chunking strategies

- Implemented two chunking strategies:
  - `structure`
  - `fixed`
- `chunk_tokens`: 400
- `chunk_overlap`: 60 for fixed chunking.
- Added the `chunks` database table with document, page, heading-path, metadata, token, hash, and parent/child information.
- Added chunking unit tests: 16 passed.

### Strategy comparison

| Metric | Structure | Fixed |
|---|---:|---:|
| Documents | 10 | 10 |
| Chunks | 39 | 39 |
| Parents | 13 | 0 |
| Kinds | text 35, list 4 | text 39 |
| Median tokens | 333 | 398 |
| P90 tokens | 394 | 399 |
| Max tokens | 406 | 399 |
| Tiny chunks | 0 | 0 |
| Duplicates | 0 | 0 |

### Spot checks

| Strategy | ID | Document | Page | Headings | Kind | Tokens |
|---|---:|---|---:|---|---|---:|
| structure | 198 | consent-management-v2-acacbb80 | 2 | FREQUENTLY ASKED QUESTIONS: DIGITAL PERSONAL DATA PROTECTION FRAMEWORK; THEME: CONSENT MANAGEMENT | text | 255 |
| structure | 206 | cross-border-flow-of-data-2b7ef122 | 6 | FREQUENTLY ASKED QUESTIONS: DIGITAL PERSONAL DATA PROTECTION FRAMEWORK; THEME: CROSS-BORDER FLOW OF DATA | text | 121 |
| structure | 216 | faq-on-data-protection-board-ff290f9f | 2 | FREQUENTLY ASKED QUESTIONS: DIGITAL PERSONAL DATA PROTECTION FRAMEWORK; THEME: DATA PROTECTION BOARD OF INDIA | text | 397 |
| structure | 217 | faq-on-data-protection-board-ff290f9f | 3 | FREQUENTLY ASKED QUESTIONS: DIGITAL PERSONAL DATA PROTECTION FRAMEWORK; THEME: DATA PROTECTION BOARD OF INDIA | text | 198 |
| structure | 219 | faq-on-data-protection-board-ff290f9f | 4 | FREQUENTLY ASKED QUESTIONS: DIGITAL PERSONAL DATA PROTECTION FRAMEWORK; THEME: DATA PROTECTION BOARD OF INDIA | list | 111 |
| fixed | 54 | consent-management-v2-acacbb80 | 2 | — | text | 399 |
| fixed | 60 | cross-border-flow-of-data-2b7ef122 | 5 | — | text | 219 |
| fixed | 67 | faq-on-data-protection-board-ff290f9f | 1 | — | text | 398 |
| fixed | 68 | faq-on-data-protection-board-ff290f9f | 2 | — | text | 398 |
| fixed | 70 | faq-on-data-protection-board-ff290f9f | 4 | — | text | 67 |

### Decision

- Selected `structure` as the default chunking strategy.
- Rationale: structure-based chunking preserves meaningful document sections and heading paths, keeps related content together, and retains list structure. This provides better context for downstream retrieval and citation than fixed-size chunks alone.
- Fixed chunking remains available for comparison and fallback experiments.

<!-- chunks:end -->

  ### Verification

  - Page heading refresh updated 36 stored pages.
  - 26 of 36 pages contain detected heading paths.
  - Structure corpus rebuild completed successfully.
  - Stored structure chunks were verified to contain non-empty heading paths.
  - Chunk statistics and five spot checks were completed for both strategies.
