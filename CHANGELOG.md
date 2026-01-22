# 0.2.0 (2026-01-19)

## New features

- Add `dtc`-command. `dtc` replaces `auto-curate`, `get-records`, `post-records`,
  and `read-pages` which are now subcommands of `dtc`. It provides the new
  subcommands `list-incoming` and `clean-incoming`.


# 0.1.4 (2026-01-19)

## New features

- Add -d/--dry-run option to auto-curate. If given, auto-curate will not modify
  any data, but only print what it would do.

- Add -i/--include option to include only the given inboxes into the auto-create
  process
