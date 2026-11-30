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
