# Todo

If you have any suggestions or comments, feel free to contact me per mail.

## Roadmap

- Fix latent bugs; tests pin the current behaviour, update them with the fix.
  - `ospath.splitdir`: comparison result discarded (B015).
  - `ospath.trim_end`: POSIX branch is dead.
  - `ospath.trimname`: unknown `side` raises `UnboundLocalError`.
  - `winnt.get_drive_unc_map(swap=True)`: the last drive of a shared UNC path
    wins.
  - `builddoc`: `sphinxopts` raises `TypeError`; `load_config` raises
    `ImportError`.
  - `finddialog.FindService.do_find`: backward empty match without a previous
    match raises `ValueError`.
  - `finddialog.FindData`: all instances share the default history lists.
  - `finddialog`: Cancel ends the modal dialog with 0, not `wx.ID_CANCEL`.
  - `packer`: `strerror` can be `None`.
  - `packer.zip`: an `OSError` other than errno 22 raises `UnboundLocalError`.
  - `packer` changes the global `zlib.Z_DEFAULT_COMPRESSION`.
  - `cfgfile`: int option with grouping raises `TypeError`, not `OptionError`.
  - `progressbar.Bar.reset` adds the current value twice.
  - `logkit`: consecutive stderr writes are joined into one log message.
  - `aboutdlg.conv_sec_to_time(10**20)` raises `OverflowError`.
  - `scrollmsgdialog`: read-only STC ignores `set_message` and
    `append_message`.
  - `stc.modify_digits`: the `=start;inc` counter does nothing (error
    swallowed).
  - `stc.modify_digits`: a rectangle selected upwards also changes the line
    below.
  - `filetype`: link icons call `dc.Clear()` on a released DC (asserts on GTK).

## Potential features or ideas

- Move wx imports out of `cfgfile`, `etc`, `g11n`, `lrtscheduler`, `winnt`,
  `img/` into `ui/` (STYLE GUI 3).

## Rejected features

- ...

## Other notes

- ...
