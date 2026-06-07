# scholar — a CLI for academic literature search & citations

A small command-line tool for searching scholarly literature, exporting BibTeX,
and downloading open-access PDFs. It exposes a simple `search` / `lookup` /
`cite` / `download` interface and is designed to plug into agent skills (e.g.
the Claude "google-scholar" skill).

## Why OpenAlex?

Google Scholar has **no official API** and actively CAPTCHA-blocks scraping,
which makes it unreliable for automation. This tool is therefore backed by the
[OpenAlex API](https://openalex.org) — a free, official scholarly database of
~250M works, with **no API key** and **no rate-limit/CAPTCHA wall**.

Trade-off: OpenAlex is a *different corpus* than Google Scholar, so result
ordering and citation counts will differ. Coverage is broad and metadata is
clean. All metadata (including BibTeX) is built from the API response — never
fabricated.

## Install

Requires Python 3.8+. No third-party dependencies for core commands.

```bash
# A portable launcher is included at bin/scholar — put it on your PATH:
ln -s "$PWD/bin/scholar" ~/bin/scholar     # or copy it
chmod +x bin/scholar
scholar search "Frantz Fanon"

# Or just call the script directly:
python3 scholar_cli.py search "Frantz Fanon"
```

### Use as a Claude skill

[`SKILL.md`](SKILL.md) is the skill definition for the Claude "google-scholar"
skill. Point your skill loader at this repo (with `scholar` on PATH) to use the
commands below from an agent.

Optional: PDF text extraction (for reading downloaded papers) uses `pypdf`:

```bash
pip install pypdf
```

## Usage

```bash
# Keyword search (default 10 results)
scholar lookup "machine learning transformers"

# Limit results
scholar search "Frantz Fanon" -c 5

# Author filter (author:NAME tokens are pulled out of the query)
scholar lookup 'author:"Frantz Fanon" wretched of the earth'

# Title-only search
scholar search "Wretched of the Earth" --title-only

# JSON output (includes the abstract in the `snippet` field)
scholar lookup "asset pricing" --json

# BibTeX, constructed from API metadata
scholar lookup "asset pricing" --bibtex

# Cite a specific work by OpenAlex id, DOI, or doi.org URL
scholar cite W1555011329
scholar cite 10.2307/2652622

# Download the open-access PDFs for the results (free PDFs only)
scholar lookup "decolonization" --download --output-dir ./papers

# Download a single known PDF URL
scholar download "https://example.org/paper.pdf" --output paper.pdf

# Backend / polite-pool status (no auth required)
scholar auth
scholar auth --email you@example.com   # optional: faster OpenAlex rate limits
```

### `--download` behaviour

Only genuine open-access PDFs are fetched: results with no free full text (or
only a publisher landing page) are skipped, downloaded bytes are verified to
start with `%PDF`, and paywalled `403`s are reported and skipped. Files go to
`./scholar-pdfs/` unless `--output-dir` is given.

## Output

- **Table** (default): `[n] Title (year) cited-by=N`, plus authors, venue, id/DOI,
  pdf link, and an abstract excerpt.
- **`--json`**: array of objects with `title, authors, year, citations, venue,
  doi, clusterId, url, pdfUrl, snippet, bibtex`.
- **`--bibtex`**: entries typed from the work kind (article → `@article`,
  book-chapter → `@incollection`, book → `@book`, …).

## Notes

- Output is forced to UTF-8 so accented author/title names neither crash a
  Windows console nor render as mojibake.
- This is a discovery tool — use it to find papers and citation metadata, not as
  a substitute for reading them.
