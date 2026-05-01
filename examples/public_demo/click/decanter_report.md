# DECANTER Report

**Source:** `/private/tmp/cc_public_demo/contractize/annotated`
**Candidates scanned:** 555

## Hook level summary
- level 0 (prohibited): 1
- level 1 (pure): 499
- level 2 (observable): 21
- level 3 (local_read): 26
- level 4 (network_read): 0
- level 5 (local_write): 1
- level 6 (external_or_destructive): 7

## Prohibited zones
- `decorators.password_option` — name contains 'password'

## Destructive sections
- `_termui_impl.pager` — calls .unlink()
- `_termui_impl._tempfilepager` — calls .unlink()
- `_termui_impl.Editor` — calls .unlink()
- `core.Command` — SQL pattern 'TRUNCATE '
- `core.Command.format_help_text` — SQL pattern 'TRUNCATE '
- `testing.CliRunner` — calls .rmtree()
- `utils.make_default_short_help` — SQL pattern 'TRUNCATE '

## Tool-surface candidates
- `_compat.get_best_encoding` — level 1 (pure)
- `_compat.get_binary_stderr` — level 1 (pure)
- `_compat.get_binary_stdin` — level 1 (pure)
- `_compat.get_binary_stdout` — level 1 (pure)
- `_compat.get_text_stderr` — level 1 (pure)
- `_compat.get_text_stdin` — level 1 (pure)
- `_compat.get_text_stdout` — level 1 (pure)
- `_compat.is_ascii_encoding` — level 1 (pure)
- `_compat.isatty` — level 1 (pure)
- `_compat.open_stream` — level 3 (local_read)
- `_compat.should_strip_ansi` — level 1 (pure)
- `_compat.strip_ansi` — level 1 (pure)
- `_compat.term_len` — level 1 (pure)
- `_termui_impl.open_url` — level 3 (local_read)
- `core.augment_usage_errors` — level 1 (pure)
- `core.batch` — level 1 (pure)
- `core.iter_params_for_processing` — level 1 (pure)
- `decorators.argument` — level 1 (pure)
- `decorators.command` — level 1 (pure)
- `decorators.command` — level 1 (pure)
- `decorators.command` — level 1 (pure)
- `decorators.command` — level 1 (pure)
- `decorators.command` — level 1 (pure)
- `decorators.confirmation_option` — level 1 (pure)
- `decorators.group` — level 1 (pure)
- `decorators.group` — level 1 (pure)
- `decorators.group` — level 1 (pure)
- `decorators.group` — level 1 (pure)
- `decorators.group` — level 1 (pure)
- `decorators.help_option` — level 1 (pure)
- `decorators.make_pass_decorator` — level 1 (pure)
- `decorators.option` — level 1 (pure)
- `decorators.pass_context` — level 1 (pure)
- `decorators.pass_meta_key` — level 1 (pure)
- `decorators.pass_obj` — level 1 (pure)
- `decorators.version_option` — level 1 (pure)
- `formatting.iter_rows` — level 1 (pure)
- `formatting.join_options` — level 1 (pure)
- `formatting.measure_table` — level 1 (pure)
- `formatting.wrap_text` — level 1 (pure)
- `globals.get_current_context` — level 1 (pure)
- `globals.get_current_context` — level 1 (pure)
- `globals.get_current_context` — level 1 (pure)
- `globals.pop_context` — level 1 (pure)
- `globals.push_context` — level 1 (pure)
- `globals.resolve_color_default` — level 1 (pure)
- `shell_completion.add_completion_class` — level 1 (pure)
- `shell_completion.get_completion_class` — level 1 (pure)
- `shell_completion.shell_complete` — level 1 (pure)
- `shell_completion.split_arg_string` — level 1 (pure)
- `termui.clear` — level 1 (pure)
- `termui.confirm` — level 1 (pure)
- `termui.echo_via_pager` — level 1 (pure)
- `termui.edit` — level 1 (pure)
- `termui.edit` — level 1 (pure)
- `termui.edit` — level 1 (pure)
- `termui.edit` — level 1 (pure)
- `termui.getchar` — level 1 (pure)
- `termui.hidden_prompt_func` — level 1 (pure)
- `termui.launch` — level 1 (pure)
- `termui.pause` — level 1 (pure)
- `termui.progressbar` — level 1 (pure)
- `termui.progressbar` — level 1 (pure)
- `termui.progressbar` — level 1 (pure)
- `termui.prompt` — level 1 (pure)
- `termui.raw_terminal` — level 1 (pure)
- `termui.secho` — level 1 (pure)
- `termui.style` — level 1 (pure)
- `termui.unstyle` — level 1 (pure)
- `testing.make_input_stream` — level 1 (pure)
- `types.convert_type` — level 1 (pure)
- `utils.echo` — level 2 (observable)
- `utils.format_filename` — level 3 (local_read)
- `utils.get_app_dir` — level 3 (local_read)
- `utils.get_binary_stream` — level 1 (pure)
- `utils.get_text_stream` — level 1 (pure)
- `utils.make_str` — level 1 (pure)
- `utils.open_file` — level 1 (pure)
- `utils.safecall` — level 1 (pure)

## Passive-hook-ready sections
- total: 546
- level 1: 499
- level 2: 21
- level 3: 26

