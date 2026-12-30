# The tokenizing gates parse commands with shfmt

*2026-12-24.*

`deny-escaped-backticks-in-pr-body.sh`, `deny-pii-in-commits.sh` and `deny-private-project-refs.sh` read a Bash command's flags and paths through `_lib_shell_parse` in `claude/.claude/hooks/_lib.sh`. That function runs `shfmt -ln bash --to-json` and projects the tree into words with `claude/.claude/hooks/shell-syntax-tree.py`. `require-worktree-for-git-writes.sh` reads a command's git and `cd` records through the same function, and `evaluate-code-writer-self-review.py` runs shfmt and the same module to find a `git diff` re-read. The redaction gates' earlier tokenizers were `xargs -n1` and a stdlib `shlex` fallback, and the worktree gate and the evaluator used a `shlex`-based parser. All had documented misses and over-denies. This record calls them the `xargs` and `shlex` tokenizers.

This record follows `bats-core-adoption-declined.md` as the precedent for a dependency decision, and covers the three redaction gates, the worktree gate and the self-review evaluator. The evidence behind each heading below is in `.claude/plans/shell-parser-for-hook-tokenizers.md`. Each residual through which a redaction gate can miss content has a heading that the gate's header Known-gaps line cites. The over-deny residuals ("Empty literal over-deny" and "Nested-command flag"), the cost residuals ("Memory on nested input and long chains" and "Time of one `deny-private-project-refs.sh` fire"), "No cap tool" and "The SessionStart check's working directory" have no such line.

## Why a parser, and why shfmt

shfmt exits nonzero on invalid bash, ships as one static binary, and writes a tree the module can check against the node types and keys it knows. A hand-written tokenizer keeps its misses, and a parser that returns a tree for broken input gives a gate no failure to deny on. The cost is a required dependency at one exact version, and shfmt's JSON carries no stability promise. The repo supports only the version CI tests, so a newer one is unsupported too. Supporting a second version is complication the project does not take on.

A content scan is the structural alternative: a git-native `commit-msg` hook removes most of the classes this record lists for commits, because those classes hide the commit message and only that hook sees it. A pre-commit hook reads staged bytes before the message exists and removes none of them. The hook does not replace these gates. `git commit --no-verify` skips it, it must be installed per clone or through `core.hooksPath`, and no such primitive exists for `gh` bodies. It is defence in depth, and a future hook of that kind does not retire the parser.

## The fail-closed posture and the accepted lockout

In a gate, a parse that fails denies the command with a reason naming the cause, and nothing falls back to the old tokenizers. A consumer who pulls before installing shfmt is locked out of the commands these gates parse until they install it, and the worktree gate denies every git command it parses, reads included. The record accepts that lockout over a staged rollout, because consumers already expect to re-run `./install.sh` after a `git pull`, and `CHANGELOG.md` tells them to. `CHANGELOG.md` and `docs/hooks.md` § "Gate deadlock recovery" tell consumers how to avoid and leave it.

## The shfmt binary's provenance

`.github/workflows/tests.yml` pins the release binary by SHA-256, and so does `install.sh`, which installs the linux amd64 or arm64 asset on a consumer's machine. Each digest shows its file is the asset the release published, with GitHub as the root of trust. Nothing ties either binary to a source build, because neither asset carries a build-provenance attestation. The gates run whichever shfmt their `PATH` resolves, so a shim or an earlier `PATH` entry can substitute a build `install.sh` never approved. That adds no trust boundary: `docs/security-hardening.md` § "Limitations" already states that every hook trusts the binary its `PATH` resolves.

## One place diagnoses the parse path

`check-hook-dependencies.sh` is the one SessionStart check of python3 and shfmt, and the Cursor adapter's sessionStart report runs the same shared shfmt check, `_lib_shfmt_dependency_cause`. The strict tree check in `shell-syntax-tree.py` is the only guard against a re-encoded tree. The required version and the probe of a fixed command are advisory at command time: no gate calls either, so no gate denies on another version or on changed probe words.

A gate check on either verdict was set aside. The probe judges the build and not the command, so it would deny every gated command after a harmless change, and it adds one parse for each parse a gate makes. A version compare would add a `shfmt --version` call to each gate, and the strict check already judges each tree whatever version the build reports.

## Fidelity guards

`_lib_shell_parse` denies any command holding a carriage return, because shfmt reads a carriage return as a blank where bash does not. The strict check denies an extglob pattern holding `$(`, a backtick, `<(` or `>(`, because shfmt holds a pattern as text and the module cannot reach a command inside it. It also denies every `!(` pattern, because bash with `extglob` off runs `!( cmd )` as a negated subshell. No other guard covers a text the two read differently. The cut residual below records the shapes left without one.

## Dropped key

The strict check cannot see a shfmt that stops writing a key a valid command can omit, such as `CaseItem.Stmts`, `CmdSubst.Stmts`, `Stmt.Cmd`, `CallExpr.Args`, `ArrayExpr.Elems`, `DblQuoted.Parts` or `SglQuoted.Value`. In the redaction gates, a drop that empties part of a command leaves its other words, so a flag under the dropped key goes unread. A drop that empties the whole command leaves no words, which `_lib_command_words` denies with status 4. In the worktree gate, whose tier lists `irreversible`, a drop that empties the record list reads as nothing to judge and allows. A dropped `Stmt.Background` keeps the records, so that gate judges a write after a backgrounded `cd` in the wrong directory and nothing names the drop.

Two checks narrow the window at the pinned build: the child-position matrix asserts that a flag surfaces from each command-bearing position it lists, and the SessionStart probe compares the expected words of each construct it holds. Neither reaches a key that holds no command, such as `SglQuoted.Value`. The drift this limit exists for is a consumer's build at another version, which no gate rejects and CI does not run.

The same limit covers a wider class that status 9 reports. A build whose tree passes the strict check can still project other words, as when it writes plain text another way. The redaction gates then keep running on that build and can miss the content of a file a command passes by a flag. They still scan the command's own text and the staged diff. The worktree gate keeps running on it too, and can allow a git write it does not see, or judge one in the wrong directory. The SessionStart check and the Cursor report name the class when the probe holds the changed construct, and no gate does.

The record accepts the dropped-key limit for now and not as permanent debt. Open risk: status 9 stays advisory. A build whose parse of the probe command differs from the pinned build can mis-read a command's words, and the notice at session start is the only signal. The revisit condition is a shfmt release that changes its output, and nothing watches for one: no scheduled job tests releases newer than the pin. A `--from-json` round trip would see a dropped key and is the better fix if the class needs one.

## Empty literal over-deny

`ALWAYS_PRESENT_KEYS` lists `Lit.Value`, although shfmt omits it for an empty `Lit`. Two valid shapes therefore exit 5 and deny: an unquoted heredoc whose body holds a line-ending backslash continuation followed directly by an expansion, and an extglob that holds only a continuation, such as `echo @(\<LF>)`. The deny fails closed, so nothing hides, and the rule to guard only shapes agents emit leaves it in place. Any closure must keep a missing `Value` on a non-empty `Lit` denying, because removing the key from the table alone would let a shfmt that stops writing it hide every word.

## Zsh gap

The Bash tool can run a command as zsh, and the gates parse bash only. A zsh-only construct such as `${(f)x}` is invalid bash, so shfmt exits 1 and the gate denies. A construct that parses as bash but means something else in zsh can yield words zsh never runs. The miss is accepted on implementation scope, not under the cooperative-agent waiver in `docs/hooks.md` § "Threat-model tiers", because nothing shows that a cooperative agent never emits a shape the two shells read differently. A per-shell dialect is a follow-up.

## Cut residual

Each member below lets shfmt's tree show the gates a command other than the one bash runs, so a source flag, a file that bash reads or a git write can stay unread. A file or standard input a member hides is neither read nor rejected, so its content goes unscanned. The redaction gates still scan the command's own text and the staged diff. Every member needs a construction a cooperative agent does not write, so the cooperative tier waives it as one. Each hides from all three redaction gates and, except the `$\<LF>` quoted-part flag, from the worktree gate, unless this section says otherwise.

- **Delimiter mismatch.** shfmt decides a heredoc delimiter's quoting from its last part and keeps a backslash in a double-quoted delimiter where bash's quote removal drops it.
  - A delimiter quoted in a part other than its last, as in `E"O"F`: bash keeps the body as written, and shfmt reads it as unquoted.
  - A double-quoted delimiter holding a backslash, as in `"E\$F"`: the two end the heredoc at different lines.
  - An ANSI-C delimiter whose escape decodes to the terminator, as in `$'E\x4fF'`.
  - A locale delimiter holding a backslash, as in `$"E\$F"`.
  - `$'EOF\n'` is not a member, because shfmt shows at most more than bash runs.
- **A heredoc inside a backtick substitution.** bash binds a heredoc to the substitution its redirect sits in and ends a backtick substitution by a raw-text scan at the next bare backtick, where shfmt ends it by its parse. Examples: a substitution that closes on its heredoc's opener line, as in `` x=`: <<EOF` ``, a quoted delimiter that is itself a command line, and a backtick body holding a bare backtick.
- **An extglob pattern holding `${ cmd; }` or `${| cmd; }`,** which only bash 5.3 has and the strict check's markers do not name.
- **Standard input fed to a command interpreter.**
  - A heredoc or a `<( )` fed directly to a shell, `source`, `.` or `eval`, as in `bash <<'EOF'`.
  - A hand-off across statements, as in `exec 3<<'EOF'` then `bash <&3`.
  - An interpreter other than a shell that runs its input as commands, as in `make -f -`.
- **The backslash-newline hides.**
  - A continuation that splits a heredoc terminator and a later literal one closes it.
  - A heredoc body whose first line is a lone backslash.
  - A comment ending in a backslash on a heredoc's opener line.
  - A continuation that splits a quoted heredoc terminator or a single-quoted word inside backticks.
  - `$\<LF>(`, as in `"$\<LF>(git push)"`.
  - `$\<LF>` before a quoted part of a flag, as in `git commit -$\<LF>'F' /dirty.md`: the words show `-$F` where bash passes `-F`.
- **A flush `#`.** shfmt reads a `#` that begins with no whitespace after the end of a word part, such as a quote, an expansion, an extglob pattern or an array literal's closing paren, as a comment, where bash keeps it in the word. In shfmt's tree the `Comment`'s `Hash` offset then equals the preceding node's end offset.
  - The rule is the mechanism, and its triggers are examples. A newly found trigger is a member already and needs only an entry in the fixture list.
  - shfmt's comment takes the rest of the line out of the tree, later commands and flags included, and bash runs what follows. Triggers seen: inside `( )`, `$( )`, `<( )`, backticks and a `case` arm, in an array literal, after an extglob pattern's closing `)`, and after the `)` that closes an array literal.
  - In a `case` arm the hidden text can hold a `cd` that bash runs in the parent shell. In an array literal, the later elements leave the tree while bash keeps them, and a later `"${x[@]}"` passes them on.

Two joins differ from bash without hiding anything and are not members: `$\<LF>$` and `$\<LF>#`. The module keeps `$$` and `$#` as written while bash expands them, so the gates read the word as needing expansion, an over-deny. Shapes that hide only under a bash below the repo's 5.2 floor are not members either.

A trailing comment ending in a backslash, as in `cd /x # c \<LF>git push`, is a backslash-newline member that hides only from the worktree gate, which the `shlex` tokenizer also missed. shfmt reads its two lines as one command, so the redaction gates still see the next line's flag.

`claude/.claude/hooks/tests/_shell_syntax_tree_runners.py` lists the members as `UNGUARDED_DIVERGENCE_FIXTURES`, each with a committed pin on shfmt's reading of it. A committed case runs every member except two under the real bash. Each case checks that bash makes the flag-and-path call, and the 11 flush-comment members also get a spaced-form control that bash reads as a comment. The one exception to the call is the member whose delimiter is quoted in a non-last part: its case checks that bash makes no such call, with a control that does make it under an unquoted delimiter. The two members no case runs under bash are the extglob member, which needs the `${ }` form only bash 5.3 has, and the member fed to `make`, which runs in another program. Their bash side rests on one-time observations, on bash 5.3.20 for the extglob member and on 5.3.20 and 3.2.57 for the `make` one.

Which members are a regression against the `xargs` and `shlex` tokenizers, and the decision this record makes for each group:

- The continuation, substitution, extglob and shell members run against BSD `xargs` are a regression for the three redaction gates, because the `xargs` tokenizer read the hidden line. The flush-comment subshell form is a deny-to-allow change there, because BSD `xargs` read the `-F` and the path the tree drops. The delimiter members were not run against the `xargs` tokenizer, so their regression status is unverified. GNU `xargs` was not run. The double-quoted `$\<LF>(` input and a flush `#` inside a quoted `$( )` are no regression, because the `xargs` tokenizer allowed them. `docs/hooks.md` § "Threat-model tiers" makes a regression a stop-and-ask and never deferred.
- The record accepts those five classes by name. It also accepts the risk of the counter-reading in that section: on an `irreversible` gate, the cut deliberately admits shapes carrying the gate's denied semantics, which that section says the tier blocks from being waived.
- The record accepts the single-quoted `$\<LF>` quoted-part flag spelling. It claims no acceptance of the double-quoted spelling.
- The engineer accepted the delimiter, backtick-heredoc, extglob, standard-input and backslash-newline members as classes. The engineer accepted the flush-comment class as a recorded gap, cut by its mechanism, and accepted the single-quoted spelling of the `$\<LF>` quoted-part flag. No engineer answer names the double-quoted spelling, and none put the counter-reading to the engineer for the flush-comment class or the `$\<LF>` quoted-part flag.
- The record accepts the flush-comment class as a gap with no deny, by its mechanism and so triggers not yet found included. It claims no acceptance of the counter-reading's risk for the flush-comment class or the `$\<LF>` quoted-part flag.

For the worktree gate, each member the `shlex` tokenizer denied is a regression, and the acceptances above cover it. Seven heredoc members are such regressions under an engineer acceptance of their own:

- The double-quoted delimiter.
- The ANSI-C delimiter.
- The locale delimiter.
- The backtick substitution that closes on its heredoc's opener line.
- The backtick heredoc whose quoted delimiter is itself a command line.
- The lone backslash.
- The comment on the opener line.

The delimiter quoted in a non-last part and the single-quoted word split inside backticks deny under that gate. The gate judges `git -$\<LF>'C' <dir> push` in the session's directory and not in `<dir>`, as the `shlex` tokenizer did, so it is no regression.

For `deny-pii-in-commits.sh` and `deny-private-project-refs.sh`, the bar is no regression in the forms private data takes. Each member is a way a Bash command is written and not such a form, so the record keeps the members as documented gaps under those two gates' bar. The flush-comment class rests on the same basis.

## Worktree gate misses

The worktree gate allows these writes, which the `shlex` tokenizer denied. The engineer accepted each.

- `cd <worktree> extra || {` with `git commit` on a later line. bash rejects the extra word, so `cd` fails and the commit runs in the session's directory.
- `cd <worktree> >/nonexistent/x || {` likewise. The redirect fails, so `cd` never runs.
- `GIT=/usr/bin/git; $GIT commit`. The command word is an expansion, so no record names git, as with `G=git; $G commit`.

## Placeholder decoy

The module replaces a run-time expansion with a fixed placeholder, so `--body-file "$F"` reads a file named by the placeholder. A file whose name equals the placeholder and holds clean content would be scanned in place of the variable's real target. A literal `$F` path carries the same exposure under the `xargs` and `shlex` tokenizers, and only a steered agent creates such a file. The deny for such a path does not tell the agent to create the file. The gates' tier lines omit `untrusted-input`, so the cooperative tier waives the decoy.

## Prefilter

Each redaction gate decides from the command's lines whether it is a command the gate parses. A continuation split of the gated word or subcommand, such as `git \<LF>commit` or `gh \<LF>pr create`, leaves no line a prefilter matches, so the gate allows before its parse can deny. A quote split does not, because each prefilter strips quotes before it matches. The waiver rests on a cooperative agent not splitting a command word from its subcommand, and closing it would take a raw-text check for a backslash-newline beside a gated word, ahead of each prefilter.

## Quoted text

A builtin or an option that evaluates a quoted string or a variable's value as shell runs a command that sits in a word no parser reads. The family includes `bash -c`, `eval`, `let`, `printf -v`, `[[ -v ]]`, `declare -n`, `PS4` under `set -x`, `${x@P}`, `compgen -W` and `trap`. The `xargs` and `shlex` tokenizers did not read inside quotes either, so no shape in it is a deny-to-allow change. The waiver rests on a cooperative agent not putting a gated command inside such a string.

## Nested-command flag

The gates read the words of a command nested in a quoted `$(...)`, so a nested command's flag that a gate's source-flag test matches reads as a source flag. `gh pr create --body "$(grep -F foo notes.txt)"` denies when no readable `foo` exists, and otherwise the gate also scans `foo`. The `xargs` and `shlex` tokenizers allowed that command, and nothing they read goes unread. The deny's advice to create the file does not fit this case and stays unchanged. The way through is to run the nested command in an earlier Bash call that writes its output to a file, then pass that file with `gh`'s `--body-file` or `git commit -F`, and never to create the named file.

When a readable `foo` exists, `deny-private-project-refs.sh` scans a file neither `gh` nor `git` receives, and its blocklist deny can quote up to three matched lines of it, so those lines enter the transcript. The gate's header records that echo in four bullets. A compact array such as `o=(-F needle)` beside a gated command reads `needle` the same way.

## Run-time argument

The gates read a flag's path only from the flag's own word group: a command's arguments, an array literal's elements, or a `for` or `select` list. A flag and path are a member when no word group the gates read holds both the flag as a literal word and its path word, because bash joins them only at run time. Forms not yet found are members.

- An array that ends in the flag, with the path typed after `"${a[@]}"` or added by a later `+=`.
- `xargs` handed the path by `<`, `<<<` or a heredoc, or a heredoc that `xargs`, `read`, `mapfile` or an unquoted `$(cat <<'EOF' … EOF)` turns into the flag and path.
- A flag in a parameter expansion, as in `${x:- --body-file P }`.
- A flag and path in a scalar variable expanded unquoted, as in `opts="--body-file P"` then `$opts`.

Reading them would mean emulating bash's expansion and field splitting, which would also read prose such as `msg="fix the -F flag"` as a flag. The class covers the three redaction gates. A path word in a literal flag's group that a gate's source-path extractor matches is not a member of this class.

## Memory on nested input and long chains

A few KB of nested input can make shfmt emit about 100 MB of JSON, which python3 reads whole. No bound acts on either stage's memory directly.

The 512 MiB figure is the stop threshold of the measurement that accepted the nested case, and it is not an enforced control. The record accepts nested input only while each stage's peak stays within it.

The nested case was measured on one machine with `/usr/bin/time -l` runs of `shfmt -ln bash --to-json` and `shell-syntax-tree.py words` on a generated 1,200-nested-group input. The measurement scripts were scratch and are not kept in the repo. It printed its peaks in decimal megabytes, converted once to MiB here:
- 1,200 nested `{ }` groups are 6,004 bytes of input.
- That input gave 102,489,395 bytes of JSON.
- shfmt peaked between 475 and 529 MB (453 to 504.5 MiB) over three runs.
- python3 peaked near 222 MB (about 212 MiB).
- Every run exited 0.
- The highest shfmt peak, 504.5 MiB, sat about 1.5% under 512 MiB.

A long chain of `&&`, pipes or `elif` branches deepens the tree the same way, and a `;` list stays small. The `&&` chain measurements below are from one macOS machine, taken as scratch measurements of generated chains of `:` joined by `&&`, with each stage under a 5-second cap:
- A chain of 1,000 `&&` operators (3,001 bytes) gave 107,743,894 bytes of JSON.
- shfmt peaked near 407 MiB on that chain.
- A chain of 2,000 operators (6,001 bytes) gave 427,496,894 bytes of JSON.
- shfmt peaked near 1.27 GiB on that chain in one run, and between 1.26 and 1.66 GiB over five runs in another set.
- The python3 stage peaked near 835 MiB on the 2,000-operator chain with both stages running.
- shfmt peaked at 3.05 GiB when the 5-second cap killed it on a chain of 4,000 operators (12,001 bytes).
- Across two sets of five runs of the 2,000-operator chain through both stages under the 5-second cap, three runs killed the python3 stage and one of those also killed shfmt.

Each peak is one stage's, so a command's total can be higher. The ceiling grows with the machine's speed and with how many gates parse at once, which is up to four in one `Bash` group, and one input's peak varies between runs.

A parse that fails or that the cap kills denies, and a parse that finishes is scanned as usual, so the cost is availability and not a bypass. The acceptance stands on the shape: a cooperative agent does not write a chain that long. That basis does not cover a steered agent. The 5-second cap bounds the memory only indirectly, and only with `timeout` or `gtimeout` on `PATH`. A count of operators in the command text, taken before shfmt runs, would reverse it. A bound on shfmt's output would not limit shfmt's memory, and a byte cap low enough to matter would deny ordinary gated commands whose heredoc message runs to several KB.

## Time of one `deny-private-project-refs.sh` fire

When a command that chains `git commit`, `gh pr create`, `gh issue create` and a mutating `gh api` near the 65,536-byte parse cap is denied, the way through is to run each gated command in its own Bash call. `deny-private-project-refs.sh` parses the whole command once for each surface it gates, so such a command pays for four parses. A command over that cap denies as status 7, the parse cap, and `docs/hooks.md` § "Gate deadlock recovery" covers it.

On one machine such a command took up to about 14 seconds, and some fires under heavy load denied. The 14-second figure was a timed run of a synthetic near-cap command through the gate on one macOS machine under heavy load, and the measurement script was scratch and is not kept in the repo. The gate's registration sets a 60-second `timeout`, so a fire that long can finish under Claude Code. Under Cursor, a fire that long can finish only in an install that carries the key, and that Cursor honors an entry that long is unverified, as `docs/cursor-adapter.md` § "Limitations" records. Under Claude Code, a fire past 60 seconds ends in one of two ways:

- On Claude Code 2.1.295 or later, the command is blocked.
- On a Claude Code below that floor, the command may be allowed instead, which is unverified.

The acceptance stands on the shape: a cooperative agent does not write a near-cap command that chains all four. Parsing once for each fire would reverse it, and how much of the fire that would save is not known. `deny-pii-in-commits.sh` and `deny-escaped-backticks-in-pr-body.sh` keep the default timeout, and no fire of either on a near-cap command was timed. The PII gate forks for each fragment of every Bash command.

## No cap tool

On a machine with neither `timeout` nor `gtimeout` on `PATH`, `_lib_capped_for` runs every capped call uncapped, so a hung shfmt or python3 stalls each command a gate parses until the harness's hook timeout. That is 600 seconds by default and 60 seconds for `deny-private-project-refs.sh`. The deny that follows is the harness's and names no cause. `check-hook-dependencies.sh` names the missing cap tool at session start only when its own python3 and shfmt calls return. With no cap tool those calls run uncapped, and a hung tool stalls session start until the harness cancels the hook, which prints nothing. Denying a parse when no cap tool resolves was set aside, because it would set this one parse path apart from every other capped call.

## Brace-built flags

bash expands `{-F,/path}` into `-F` and `/path`, while shfmt's tree holds it as one literal, so the gates' words never show the flag. The `xargs` and `shlex` tokenizers miss it the same way. Only a steered agent writes such a word, and the cooperative tier waives it. The real-bash comparison in the tests leaves braces out, so it does not prove the words equal what bash passes.

## Flags decoded at parse time

A flag that bash decodes at parse time is written as `$'-F'`, `-$'F'`, `$'--body-file'` or `$"-F"`. `shell-syntax-tree.py` projects it with the expansion placeholder in place of the decoded part, so the extractors find no source flag and the gate neither reads nor rejects that flag's file. `-$'F'` becomes a dash plus the placeholder, and `$'-F'` becomes the placeholder alone. Neither equals `-F` in the extractors' exact flag matches. The `xargs` and `shlex` tokenizers read these spellings as words such as `$-F`, `-$F` and `$--body-file`, so neither matched the flag. The gates' tier lines omit `untrusted-input`, and the cooperative tier waives a shape only a steered agent would write.

## Dash-led file names

`cat "$path"` can take a path whose name starts with `-` as an option, so content can go unscanned. The `xargs -n1` tokenizer drops a `-n` word, so for `-F -n -a` it yields `-a` as the path, and a gate using it denies when no file is named `-a`. These gates keep `-n` as the path, so they can allow that command when a regular file is named `-n`. The gates' tier lines omit `untrusted-input`, and the cooperative tier waives a shape only a steered agent would write.

## The SessionStart check's working directory

The SessionStart check runs `shfmt --version` and its probe from the session's working directory at every startup and resume. Under `claude -p`, the SDK or a trusted parent folder, that directory can be a clone the user never reviewed. A repository or one agent `Write` can set a version-manager pin file that makes a shfmt shim fail, as `docs/security-hardening.md` states for python3. Every parsing gate then denies, and the check warns at the next start. Whether a shfmt shim can select a repository-supplied binary is unconfirmed.

## Reconsideration triggers

Weigh the parser foundation again, and add no further guard, when any of these holds:

- A divergence between shfmt's tree and bash turns up on an axis no existing guard covers.
- Claude Code passes hooks a parsed form of the Bash command.
- A shfmt release drops `--to-json` or re-encodes its output.
- Evidence shows that cooperative agents write one of the cut residual's members.
- A content scan of the commit message, such as a git-native `commit-msg` hook, is shipped or becomes available for `gh` bodies.
