# Changelog

dj-cinch is a fork of django-compressor. For the versions before the fork, see
[django-compressor's changelog](https://github.com/django-compressor/django-compressor/blob/develop/docs/changelog.txt).

## Unreleased

## 0.3.0

- Add support for WhiteNoise: browsers keep the combined files forever, instead of for 60 seconds. dj-cinch now sets
  `WHITENOISE_IMMUTABLE_FILE_TEST` if WhiteNoise's middleware is installed and the project doesn't set it.
  `DJ_CINCH = {"WHITENOISE": False}` turns this off.

## 0.2.1

- Add support for Python 3.15.

## 0.2.0

- Remove `dj_cinch.__version__`. Use `importlib.metadata.version("dj-cinch")` instead.
- Fix a filter that runs a command on a file raising a `TypeError` if it isn't given a charset.
- Fix HTML that can't be parsed raising an `AttributeError` instead of a `ParserError`.
- Fix `manage.py compress` skipping a template if an earlier engine in `TEMPLATES` has one with the same name.

## 0.1.0

The first release. This is what is different from django-compressor.
[Changes from django-compressor](docs/changes-from-django-compressor.md) explains how to switch.

### Breaking changes

- The package is `dj_cinch`, and the `COMPRESS_*` settings are keys of the `DJ_CINCH` setting.
- Backends replace `COMPRESS_FILTERS` and `COMPRESS_COMPRESSORS`.
- Python 3.10 and Django 4.2 and 5.1 aren't supported.
- Jinja2 templates and django-sekizai aren't supported.
- The standard library's HTML parser is the only one. The parsers for lxml, BeautifulSoup and html5lib are
  gone.
- The minifiers are optional and off by default. The filters for other tools, `CssDataUriFilter`,
  `TemplateFilter` and `BrotliCompressorFileStorage` are gone.
- External commands run without a shell, unless a filter sets `shell = True`.
- An external command that takes longer than 60 seconds is stopped and raises an error. Before, it
  could block a web worker forever. `DJ_CINCH["COMMAND_TIMEOUT"]` changes the limit.
- An `@import` that would end up below the rules of an earlier stylesheet in its block raises an error.
  Before, browsers ignored it and nothing reported it. Replace it with a `<link>`, or give the stylesheet
  its own block.
- `manage.py compress` fails when the content of a `{% compress %}` block can't be rendered. Before, the
  block was left out of the manifest and the command reported success.
- The keys of the offline manifest and the cache are different, so run `manage.py compress` again after
  switching.

### Added

- Support for Django 6.1.
- Custom backends, which control every step for CSS or JavaScript.
- `CommandOutputFilter` runs an external command on the combined output.
- `CompilerFilter` still works for filters written for django-compressor. It splits an option with several
  arguments without a shell. [A docs page](docs/django-compressor-plugins.md) covers which plugins work.
- `ZstdCompressorFileStorage` also saves a `.zst` copy of each file. It needs Python 3.14.
- `manage.py compress --workers` and `DJ_CINCH["OFFLINE_WORKERS"]` set how many blocks are compressed
  at the same time. The default is 4, as before.
- `manage.py compress --processes` divides the templates over several processes. This can be faster for a
  project with hundreds of templates, but it is slower if many blocks share files with a precompiler command,
  because every process runs the command. It isn't available on Windows.
- A `py.typed` marker for type checkers.

### Faster

[Benchmarks](docs/benchmarks.md) has the numbers for real projects.

- Pages render faster. The files a block refers to are remembered for up to 10 seconds, and a block with
  only text and `{% static %}` tags with a literal path is rendered once per process. Neither happens with
  `DEBUG` on, and the second doesn't if the static files storage makes its own URLs.
- `manage.py compress` skips templates that can't contain a `{% compress %}` block, so it no longer reports
  syntax errors in those. It renders a block that templates inherit once, if it has the same content in each
  of them.
- `manage.py compress` runs a precompiler command once for a file that several blocks use, and runs the
  commands of a block at the same time.

### Fixed

- Offline compression mixed up blocks with the same content but a different kind, mode or name.
- Offline compression failed when a parent template has its `{% compress %}` block inside an `{% if %}`.
  The first child template replaced the content for all the others, so their pages raised an error.
- The offline manifest has the same order in every run, so it only changes if a block does.
- Old output was served after a change to a setting or an upgrade. The cache key now includes the
  configuration and the dj-cinch version.
- Blocks with the same content but a different name got each other's file name from the cache.
- The `nonce` attribute was lost. It is kept, and doesn't keep a block out of the cache or the offline
  manifest.
- Scripts with a `type` that isn't JavaScript, such as `module`, `importmap` and `application/json`, were
  combined with the other scripts and lost their `type`. Now they stay as they are, unless a precompiler
  handles their type.
- `nomodule` scripts lost the attribute and were combined with the other scripts, so modern browsers ran
  them.
- Tags that aren't precompiled got wrong attributes when `ENABLED` is off and `PRECOMPILERS` is set. `async`
  became `async="None"`, and quotes and ampersands in values weren't escaped.
- A crash or a full disk while saving could leave half a file that kept being served. Files that are
  already broken aren't repaired: delete them.
