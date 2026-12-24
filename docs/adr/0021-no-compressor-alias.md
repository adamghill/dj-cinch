# 0021. Don't alias the `compressor` package for old plugins

Status: Rejected · 2026-12-24

## Context
Plugins for django-compressor import from `compressor`. They work unchanged if django-compressor is installed
next to dj-cinch and isn't in `INSTALLED_APPS`: 9 of the 10 that were tested do, see
[django-compressor-plugins.md](../django-compressor-plugins.md). dj-cinch could also put a `compressor` package
of its own in `sys.modules`, that points to `dj_cinch`. Then django-compressor wouldn't have to be installed.

## Decision
Don't. Plugins use the real django-compressor, or are ported.

## Reasons
- Fewer plugins would work. They would get our `CompilerFilter`, which has no shell
  ([0004](0004-commands-run-without-a-shell.md)), and django-vue-rollup and django-compressor-toolkit need one.
- If django-compressor is installed too, for example as a dependency of a plugin, the order of the imports could
  decide which one a plugin gets.
- We would have to imitate django-compressor's modules and `COMPRESS_*` settings, and follow its changes.
- It only saves the installation of one package that is otherwise unused.

## Consequences
- Commands of a plugin that isn't ported run with django-compressor's code: in a shell, and without
  `DJ_CINCH["COMMAND_TIMEOUT"]`.
- Plugins that replace a compressor class or the template tag don't work. An alias wouldn't change that.
