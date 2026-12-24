# 0004. Run external commands without a shell by default

Status: Accepted · 2026-08-02

## Context
Precompilers and command filters run a command string with `{infile}` and `{outfile}` filled in. With
`shell=True`, shell metacharacters in a filename or an option can be run as commands.

## Decision
`CommandInputFilter` and `CommandOutputFilter` split the command with `shlex` and run it with
`shell=False`. A placeholder has to be an argument of its own; one inside a longer argument raises
`FilterError`. A subclass that needs pipes or redirection sets `shell = True`, and then the file paths
are quoted.

`CompilerFilter`, django-compressor's name, is kept for ported filters (added 2026-12-24). They often put
several arguments in one option and rely on the shell to split it. `CompilerFilter` splits options with
`shlex`, still without a shell, and keeps file names whole.

## Alternatives
- **Keep the shell and quote every value.** One missed value is an injection.
- **Give `CompilerFilter` a shell.** More ported filters would work unchanged. But quoting the file paths
  isn't enough if the command has its own quotes, as in `"{infile}"`: a file named `a$(cmd).css` then
  runs `cmd`. django-compressor-toolkit has such commands.
- **Split options in `CommandInputFilter` too.** A path with a space in an option would break.

## Consequences
- A command such as `tool --out={outfile}` has to be rewritten so the placeholder stands alone, or
  use a subclass with `shell = True`.
- Pipes and redirection in `DJ_CINCH["PRECOMPILERS"]` command strings no longer work.
