# 0019. Compress the templates of each engine

Status: Accepted · 2026-12-25

## Context
`TEMPLATES` can have several Django engines, for example one for each site. `manage.py compress`
collected the template names of all engines in one set, and loaded each name with `get_template(name)`.
If two engines had a different `index.html`, only the first one was compressed, and the other raised an
`OfflineGenerationError` during a request.

## Decision
Each engine finds the names in its own directories, and loads those templates itself. Entries in the
manifest are ordered by context, engine, template and block.

## Alternatives
- **Keep the set of names, and load each name from every engine that has it.** It needs the same loads,
  but an engine can't tell which names are its own without trying them all.
- **An option to run the command for one engine.** Each run would replace the manifest of the one before.

## Consequences
- Nothing changes for a project with one engine.
- A template in a directory that engines share is parsed once for each engine, because its `include` and
  `extends` can find other templates. Equal blocks still share one entry in the manifest.
- The command also fails if a block can only be rendered by one of the engines that can find it.
