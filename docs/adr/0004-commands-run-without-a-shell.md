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

## Alternatives
- **Keep the shell and quote every value.** One missed value is an injection.

## Consequences
- A command such as `tool --out={outfile}` has to be rewritten so the placeholder stands alone, or
  use a subclass with `shell = True`.
- Pipes and redirection in `DJ_ASSETS["PRECOMPILERS"]` command strings no longer work.
