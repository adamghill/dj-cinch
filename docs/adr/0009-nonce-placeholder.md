# 0009. Keep the nonce out of cache keys with a placeholder

Status: Accepted · 2026-12-23

## Context
Sites with a strict Content Security Policy put a `nonce` on their tags. The output didn't have it, so
the browser blocked inline output. The value is also different in every response. As a part of the
block's content it changed the cache key, so nothing was ever found in the cache, and the offline
manifest had no entry for it.

## Decision
The value of `nonce` is replaced with a placeholder before the content is hashed or compressed. The
output, the cache and the offline manifest hold the placeholder, and the real value is put in when the
page is rendered. `DJ_ASSETS["URL_PLACEHOLDER"]` does the same for URLs in the manifest.

Only tags with the same nonce are combined, so a script without one doesn't get one.

## Alternatives
- **Copy the attribute to the output.** The cache and the manifest still miss on every request.
- **Take the nonce from the request.** Django 6.0 has one there, but older versions and django-csp
  each keep it somewhere else. The tag in the template already has it.

## Consequences
- A block that has several different nonces is left as it was, and isn't cached between requests.
- With offline compression, the tag needs a `nonce` attribute when the manifest is written too, even
  if it is empty: `nonce="{{ csp_nonce }}"` works, `{% if csp_nonce %}nonce=...{% endif %}` doesn't.
- A project that overrides the `dj_assets/*.html` templates has to add `compressed.nonce` to them.
