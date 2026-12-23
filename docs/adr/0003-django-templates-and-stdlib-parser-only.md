# 0003. Support only Django templates and the standard-library HTML parser

Status: Accepted · 2026-08-02

## Context
django-compressor supports Jinja2 as well as Django templates, and a choice of HTML parsers (lxml,
html5lib, BeautifulSoup). Each one adds an optional dependency and more combinations to test.

## Decision
Remove Jinja2 support and the optional parsers. `HtmlParser`, built on `html.parser`, is the only
parser, and there is no setting to change it.

## Alternatives
- **Keep the parsers as extras.** They are the heavy or unmaintained dependencies the fork set out to
  drop ([0001](0001-fork-django-compressor.md)).

## Consequences
- The core package depends only on Django.
- Projects that compress Jinja2 templates have to stay on django-compressor.
- Don't bring back `DJ_ASSETS["PARSER"]`. A parsing problem is fixed in `HtmlParser`.
