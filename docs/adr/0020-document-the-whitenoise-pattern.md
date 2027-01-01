# 0020. Document the WhiteNoise pattern instead of shipping it

Status: Accepted · 2027-01-01 · [#17](https://github.com/adamghill/dj-cinch/pull/17)

## Context
WhiteNoise only recognizes the hashed names of Django's manifest storage, so it serves dj-cinch's files with a
`max-age` of 60 seconds. `WHITENOISE_IMMUTABLE_FILE_TEST` fixes that, but it replaces WhiteNoise's own test.
Each project had to work out a pattern, and one that only matches `CACHE` turns off long caching for the
files that Django renamed.

## Decision
Put one pattern in `docs/scenarios.md` that matches both kinds of name. A test reads it from there and checks
it against the names that `get_filepath` makes, so that it can't get out of date.

## Alternatives
- **A constant or a function to import in `settings.py`.** It would follow a change of the names by itself. But
  it is public API for one line, for a library that dj-cinch doesn't depend on.
- **Set it from `AppConfig.ready()`.** Nothing to configure, but it changes the setting of another library
  without saying so, and projects with a pattern of their own would have to know about it.

## Consequences
- A change to the length or the place of the hash breaks the setting in existing projects. Files are then
  cached for a shorter time, and nothing else. It needs a note in the changelog.
