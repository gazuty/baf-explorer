# baf-explorer

A small tool for working out what the lines of a Bet Angel automation rules
file (`.baf`) mean. It knows how the file is laid out and nothing about what
any setting does. Mapping lines to settings is left to you, using your own
files and your own Bet Angel.

It needs Python 3.10 or later and nothing else. The tests need `pytest`.

## The layout

A `.baf` file is plain text with one value per line.

- **Header.** The first line is the file format. The last line is the number
  of rules.
- **Each rule** is a block of settings whose last line is the number of
  conditions, then the conditions, then a trailing block of fixed length.
- **Each condition** is a type, the description the rules editor shows, the
  number of parameter lines, then the parameters.

For file format `34.0` the header is 9 lines, a rule's settings are 49 lines
and its trailing block is 88 lines. These were worked out by inspection: the
format is not documented, and another version may use other lengths. The
tool refuses another format unless told to go on (`--any-version`), and the
three lengths are options (`--header-lines`, `--settings-lines`,
`--trailer-lines`).

A walk that does not fit the file stops and names the line. A walk that
fits is good evidence the lengths are right, not proof: lengths that are
wrong in ways that cancel out can pass on a small file. When working out
the lengths for another version, check them on a file with several rules
and conditions, and against the rules editor.

## Show a file

```bash
python baf_explorer.py show "my rules.baf"
```

Every line is printed with its line number and its address, such as
"rule 2, settings line 5" or "rule 1, condition 1, parameter 2". Add
`--json` for a list a program can read.

Values are printed as Python writes a string, so a character the console
cannot show, or a byte of a file that is not UTF-8, appears as an escape
such as `\x96`. Nothing is lost and the diff is unaffected.

## Find the line a setting lives on

1. Open your rules in Bet Angel and save them as `before.baf`.
2. Change one setting. Save as `after.baf`.
3. Compare:

```bash
python baf_explorer.py diff before.baf after.baf
```

The answer is the address whose value moved. Adding a condition at the end
of a rule does not shift the addresses of the rules after it, so the diff
stays short. Conditions and rules are addressed by their order, so do not
insert, delete or reorder them between the two saves unless that is the
change you are studying.

The exit code is 0 when the files are the same, 1 when they differ and 2 on
an error.

Repeat for each setting you use. A setting with several choices needs one
save per choice to learn every value the line can hold.

## Use the descriptions as a check

Each condition stores the description the editor shows, next to its
parameters. When you write code that decodes a condition, rebuild that
description from what you decoded and compare. If they differ, the decoding
is wrong.

## Advice for a converter built on this

- Give every line a known meaning or pin it to the value you have seen.
  Stop on anything else. An unknown line may be a betting setting.
- The file does not say which markets the rules run on, how often Guardian
  looks at each market, or your account currency. Record those separately.
- Prove a conversion against your own bet history before trusting it, and
  keep the code unable to send a bet until you have.

## Try it without a real file

```bash
python make_example.py example.baf
python baf_explorer.py show example.baf
```

`example.baf` is invented: every value is a placeholder naming its own
position. Bet Angel will not open it.

## Care with output

`show` and `diff` print the contents of the files they read. Treat the
output as you would the rules themselves.

## Tests

```bash
python -m pytest -q
```
