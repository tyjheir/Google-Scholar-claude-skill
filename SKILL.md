---
name: google-scholar
description: This skill should be used when the user asks to "search Google Scholar", "find academic papers", "scholar search", "lookup papers", "find citations", "academic search", "search for papers by author", "find journal articles", "get BibTeX", "cite this paper", "download paper", or needs to search scholarly literature via the scholar CLI tool.
version: 0.3.0
metadata:
  mcpmarket-version: 1.0.0
---
# Scholar CLI (scholar)

Search academic literature via the `scholar` command-line tool.

**Backend:** This build is powered by the **OpenAlex API** (https://openalex.org)
— a free, official scholarly database (~250M works). No API key, and it does
**not** CAPTCHA-block, so it is reliable for automated use. (Google publishes no
official API and actively blocks scraping; OpenAlex is the substituted source.
Coverage is broad and metadata is clean, but it is a different corpus than
Google Scholar, so result ordering and counts will differ.)

**Requires:** `scholar` on PATH — a small shim that runs `scholar_cli.py` from
this repo. See the README for setup. Example shim (`~/bin/scholar`):

```bash
#!/usr/bin/env bash
exec python3 /path/to/scholar_cli.py "$@"
```

**Check:** `command -v scholar || echo "MISSING: scholar CLI not installed"`

## IRON LAW: No Hallucinated Metadata

**NEVER fabricate paper titles, authors, journals, years, or abstracts from memory.**

When the user asks about a specific paper or needs citation details:

```
User mentions a paper
    ↓
Do you have the exact metadata from a scholar command in this session?
    ↓
YES → Use that data
NO  → Run scholar search/lookup (add --json for abstracts) FIRST, then report
```

### Rationalization Table

| Excuse | Reality | Do Instead |
|--------|---------|------------|
| "I know this famous paper" | Training data has wrong years, missing authors, garbled titles | Run `scholar lookup "title" --bibtex` |
| "I'll fill in details later" | You won't — the hallucinated version sticks | Get the API data first, present after |
| "It's a well-known paper" | Even well-known papers have co-authors you'll forget | Let the API provide the metadata |
| "The user just wants a quick answer" | A wrong answer is worse than a 2-second lookup | A lookup adds seconds, not minutes |

### Red Flags — STOP If You Catch Yourself:

- **About to type a paper title from memory** → STOP. Run `scholar lookup`.
- **About to list authors without a source** → STOP. Run `--bibtex` or `--json`.
- **Saying "published in" without verification** → STOP. Check the BibTeX/JSON.
- **Writing an abstract from memory** → STOP. Use `--json` (the `snippet` field).

## Authentication

**None required.** OpenAlex needs no key or login. Optionally join the faster
"polite pool" by registering a contact email:

```bash
scholar auth                              # show backend status
scholar auth --email you@example.com      # optional: faster rate limits
```

## Core Commands

### Search / Lookup

`search` and `lookup` are equivalent keyword searches over OpenAlex.

```bash
# Keyword search (default 10 results)
scholar lookup "machine learning transformers"

# Limit result count
scholar search "Frantz Fanon" -c 5

# Author filter (author:NAME tokens are extracted from the query)
scholar lookup "author:Fanon black skin white masks"

# Title-only search
scholar search "Wretched of the Earth" --title-only

# JSON output (includes the abstract in the `snippet` field)
scholar lookup "asset pricing" --json

# BibTeX citations (constructed from API metadata)
scholar lookup "asset pricing" --bibtex

# Download the open-access PDFs for the results (free PDFs only)
scholar lookup "decolonization" --download
scholar lookup "decolonization" --download --output-dir ./papers
```

**`--download` notes:** Only genuine open-access PDFs are fetched. Results with
no free full text (or only a publisher landing page) are skipped, downloaded
bytes are verified to be a real PDF, and paywalled 403s are reported and skipped.
Files go to `./scholar-pdfs/` unless `--output-dir` is given.

### Cite (BibTeX by id)

Fetch BibTeX for a specific work. Accepts an **OpenAlex id** (`W…`, shown as
`clusterId`/`id` in results), a **DOI**, or a **doi.org URL**:

```bash
scholar cite W1555011329                      # OpenAlex id
scholar cite 10.2307/2652622                  # DOI
scholar cite W2051408509 W1486145806 --json   # multiple, JSON output
```

### Download (Single PDF)

Downloads an open-access PDF URL (e.g. the `pdfUrl` from a result). Paywalled
papers won't resolve — return the URL and let the user fetch it manually.

```bash
scholar download "https://example.org/paper.pdf" --output paper.pdf
```

## Quick Reference

| Need | Command |
|------|---------|
| Keyword search | `scholar lookup "keywords"` or `scholar search "keywords"` |
| Author search | `scholar lookup "author:name keyword"` |
| Title-only | Add `--title-only` |
| Limit results | Add `-c N` |
| BibTeX citations | Add `--bibtex` |
| BibTeX by id/DOI | `scholar cite <W-id|DOI>` |
| JSON output (with abstract) | Add `--json` |
| Download free PDFs for results | Add `--download` (optional `--output-dir DIR`) |
| Download single PDF | `scholar download "url" --output file.pdf` |
| Backend status | `scholar auth` |

## Decision Tree: Which Command?

```
Do you already have a work id (W…) or DOI?
  YES → scholar cite <id>
  NO  ↓
Do you need author-specific results?
  YES → scholar lookup "author:name keyword"
  NO  ↓
Searching by title text only?
  YES → scholar search "title words" --title-only
  NO  → scholar search "keywords"
```

**When to add flags:**

```
Need citation metadata (authors, journal, year)?     → --bibtex
Need the abstract or machine-readable output?         → --json  (abstract is in `snippet`)
Limit how many results come back?                     → -c N
Want the free PDFs saved to disk?                     → --download (+ optional --output-dir)
```

## Verified Paper Information Workflow

When presenting paper information to the user, follow this workflow:

```
1. Run scholar search/lookup (add --bibtex for citation fields, --json for the abstract)
2. Use the returned fields as authoritative:
   - title, authors, year, venue (journal/booktitle), doi, citations, abstract
3. Present ONLY the fields the tool returned
4. If a field is missing/null, say "not available" — do NOT fill from memory
```

Note: abstracts come from the `--json`/table `snippet` field (reconstructed from
OpenAlex), **not** from the BibTeX entry. BibTeX carries citation fields only.

## Output Format

**Table output (default):** `[n] Title (year) cited-by=N`, then authors, venue,
id/DOI, pdf, and an abstract excerpt.

**JSON output (`--json`):** Array of result objects:

```json
{
  "title": "A Dying Colonialism",
  "authors": "Frantz Fanon, Haakon Chevalier, Adolfo Gilly",
  "year": 1959,
  "citations": 625,
  "venue": "Venue Name or null",
  "doi": "https://doi.org/... or null",
  "clusterId": "W1555011329",
  "url": "https://openalex.org/W1555011329",
  "pdfUrl": "https://... or null",
  "snippet": "Abstract text...",
  "bibtex": "@book{...}"
}
```

**BibTeX output (`--bibtex`):** Entries built from API fields, with the entry
type chosen from the work type (article→`@article`, book-chapter→`@incollection`,
book→`@book`, etc.):

```bibtex
@article{dworkin2000frantz,
  title={Frantz Fanon: Black Skin, White Mask},
  author={Dennis Dworkin and Mark Nash and Isaac Julien},
  journal={The American Historical Review},
  year={2000},
  volume={105},
  number={1},
  pages={327--327},
  doi={10.2307/2652622}
}
```

## Domain Knowledge Integration

When searching, ALWAYS consult the domain knowledge file first (if present):

**File:** `${CLAUDE_PLUGIN_ROOT}/skills/google-scholar/domain-knowledge.local.md`

This file contains the user's curated list of trusted journals, authors, and
research groups. Use it to:

1. **Prioritize results** from known-good journals and authors
2. **Flag unfamiliar sources** - if a result is from an unknown venue, note it
3. **Suggest related searches** - use known authors to refine queries
4. **Assess quality** - weight results higher when they appear in trusted venues

### How to Use Domain Knowledge

```
User asks: "find papers on corporate disclosure"
    ↓
1. Read domain-knowledge.local.md
2. Run scholar search/lookup
3. Cross-reference results against trusted journals/authors
4. Present results with quality signals:
   - ★ = from trusted journal or by trusted author
   - Results from unknown sources shown without star
```

## Operational Rules

1. **No hallucinated metadata** — NEVER cite title/author/venue/year/abstract from memory. Use `--bibtex`/`--json`/`scholar cite` to get verified data.
2. **Scholar is for discovery** — Use it to find papers, not to read them.
3. **Use `--json`** when results will be processed programmatically or you need abstracts.
4. **Use `--bibtex`** when presenting citation details (authors, venue, year, DOI).
5. **Cross-reference domain knowledge** — Always check trusted journals/authors.
6. **Backend is OpenAlex, not Google Scholar** — result sets and citation counts differ from Google Scholar; don't claim parity.
7. **No CAPTCHA, but be reasonable** — OpenAlex is free; keep request volume sensible and set a polite-pool email for heavy use.
