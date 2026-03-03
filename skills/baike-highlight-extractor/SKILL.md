---
name: baike-highlight-extractor
description: Extract 5-10 high-value highlight snippets from one or multiple encyclopedia Markdown files and output structured fields (tag_title, tag_belong, tag_content, tag_catalog, tag_type) plus visual knowledge cards. Use when input is baike/encyclopedia markdown and the goal is concise, hook-driven knowledge consumption.
---

# Baike Highlight Extractor

Run a deterministic extractor that turns long encyclopedia markdown into concise highlight snippets.

## Workflow

1. Run the extractor script on one file or a directory of files.
2. Generate 5-10 highlights per entry.
3. Enforce the required output schema:
   - `tag_title`
   - `tag_belong`
   - `tag_content`
   - `tag_catalog`
   - `tag_type` (one of: `摘要`, `猎奇/冷知识`, `特征/核心内容`, `与用户强相关`, `未解之谜`)
4. Produce JSON and HTML card outputs.
5. Keep `tag_title` concise and memorable (<=12 Chinese characters).
6. Remove overlapping/duplicate highlights in one entry.
7. Rewrite `tag_title` with catchy headline templates (numeric shock, myth-busting, relevance hook, suspense, taxonomy, mechanism).

## Commands

Single file:

```bash
python3 scripts/extract_baike_highlights.py \
  --input /path/to/entry.md \
  --output-dir ./output
```

Use a custom strategy config (optional, defaults to `references/highlight_strategy.json`):

```bash
python3 scripts/extract_baike_highlights.py \
  --input /path/to/entry.md \
  --output-dir ./output \
  --strategy-config /path/to/highlight_strategy.json
```

Use source image from markdown (optional):

```bash
python3 scripts/extract_baike_highlights.py \
  --input /path/to/entry.md \
  --output-dir ./output \
  --use-source-image
```

Batch (directory):

```bash
python3 scripts/extract_baike_highlights.py \
  --input /path/to/md-dir \
  --output-dir ./output
```

Batch (multiple paths):

```bash
python3 scripts/extract_baike_highlights.py \
  --input /path/a.md /path/b.md /path/c-dir \
  --output-dir ./output
```

## Output

For each input markdown file, generate:

- `<entry>.highlights.json`: structured highlights
- `<entry>.cards.html`: visual card view

## Selection Rules

- Extract at least 5 and at most 10 highlights per entry.
- Prioritize these five dimensions:
  1. concise summary (`摘要`)
  2. curiosity hook (`猎奇/冷知识`)
  3. traits/core content (`特征/核心内容`)
  4. user relevance (`与用户强相关`)
  5. open questions/future extension (`未解之谜`)
- Keep `tag_belong` as original sentence.
- Keep `tag_content` as complete semantic paragraph around `tag_belong`.
- Build `tag_catalog` from markdown heading path (mainly `##` and `###`).

## Notes

- The extractor is heuristic and deterministic; no network model calls are required.
- If a category is sparse in source text, the extractor backfills from strongest remaining candidates while preserving the 5-10 count rule.
