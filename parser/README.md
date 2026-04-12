# parser

This folder owns the parsing layer.

Its job is to take raw source documents from the scraper layer and turn them into normalized deal records.

Current contract:

- input: `RawSourceDocument`
- output: `DealRecord[]`

Why this boundary matters:

- chains use different HTML structures and different parsing strategies
- we can keep raw fetch logic separate from parsing logic
- a future database layer can sit between scraper and parser without changing the parser API much

Recommended parsing strategy:

1. Prefer chain-specific parsers over one universal parser.
2. Use structured data like JSON-LD first when it is current and trustworthy.
3. Use explicit CSS selectors for known deal cards second.
4. Use keyword heuristics only as a fallback.
5. Return zero deals rather than low-quality false positives.
