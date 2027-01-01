# 0020. Set WhiteNoise's pattern for hashed files

Status: Accepted · 2027-01-01 · [#17](https://github.com/adamghill/dj-cinch/pull/17)

## Context
WhiteNoise takes the hash out of a name, and asks Django's static files storage for the URL of what is left. Only
if that is the same file does it let browsers keep it forever. Django doesn't know dj-cinch's files, so they got a
`max-age` of 60 seconds, with a manifest storage or without. django-compressor has the same problem. Everything
works, so nobody notices.

`WHITENOISE_IMMUTABLE_FILE_TEST` fixes it, but replaces WhiteNoise's own test: a pattern that only matches `CACHE`
turns off long caching for the files that Django renamed.

## Decision
Set it in `AppConfig.ready()`, to a pattern that matches both kinds of name, if WhiteNoise's middleware is installed
and the project doesn't set it. `DJ_CINCH["WHITENOISE"]` turns it off. Changing the setting of another library is
a surprise, so the README, the docs and the changelog say that it happens.

## Alternatives
- **Only document the pattern.** Nothing surprising, but every project has to find out that it needs it.
- **Other file names.** Not enough alone: without an entry in Django's manifest, WhiteNoise doesn't recognize any
  name. With one it works if each name is unique without its hash, because all `output.<hash>.js` would share
  the entry `output.js`. But that needs a manifest storage, and `collectstatic` rewrites the manifest.
- **A subclass of WhiteNoise's middleware.** It keeps WhiteNoise's own test, but is still a line to change.
- **A fork of WhiteNoise.** A static file server to maintain, to save one line.

## Consequences
- Any file with 12 hexadecimal characters before its extension is kept forever, also if dj-cinch didn't make it.
- A subclass of the middleware isn't noticed, and needs the setting.
- A change to the length or the place of the hash has to change the pattern too. A test compares them.
