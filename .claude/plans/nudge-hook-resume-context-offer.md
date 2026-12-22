# Stop the unexpanded-skill-mention nudge from offering an invocation the agent cannot perform

## Context

Goal: when a prompt mentions a skill mid-message and that skill cannot be invoked by the agent (for example `/resume-context`, which sets `disable-model-invocation: true`), the advisory nudge must not tell the agent to offer to invoke it.

Ask: "ok let's do the two follow-ups and the optional one as well for harness-neutral wording guidance (and keeping in mind that this repo needs to work with other harnesses not just claude code)" (carried from a handoff)

Why now: the merged `/resume-context` work left `nudge-unexpanded-skill-mention.sh` and its `docs/hooks.md` entry telling the agent to "ask the engineer whether to invoke" any mentioned skill, including one the agent cannot invoke.

Why this plan replaces an earlier design on the same branch: a first implementation parsed each resolved `SKILL.md`'s frontmatter in the hook. `/code-review` round 1 found that most of its findings patched gaps the parser itself opened (row 9). A `plan-architect` consult ruled the parser the wrong foundation, because it sees only the frontmatter source of non-invocability and not `skillOverrides` in settings.

The harness already decides which skills the agent may invoke and shows the agent the result as its available-skills list. The hook can point the agent at that list instead of re-deriving it. How far that list reflects each source is row 5 of the ledger below.

Constraint: this repo must also work under harnesses other than Claude Code, so the wording names a harness only where the behavior is specific to it.

## Approach

Drop the frontmatter parser and keep HEAD's single message over every resolved skill. Reword that message's offer sentence so the agent asks the engineer about invoking only a skill in its own list of available skills, and has the engineer resend any other at the start of a new message. Reword its first sentence to name no harness and to read correctly over a list of skills. The hook then reads no `SKILL.md` content: the harness already decides which skills the agent may invoke, and the agent's list carries that answer (G1).

This adopts the `plan-architect` consult's design, with these changes:
- T2 words the offer per skill ("each one that appears…") instead of the consult's "If it appears…", because "it" over a list such as `/a, /b` is ambiguous when one is listed and the other is not.
- T2's first sentence states that the harness does not expand a mention outside the leading position, instead of HEAD's "did not expand it", which mismatches a list (row 18).
- T2's first sentence says "the harness" instead of "Claude Code" (row 7).
- The header comment states the new behavior (T1) instead of reverting to HEAD's text, which describes only the unconditional offer.
- `CHANGELOG.md` gets an entry (row 12).
- T5 adds three tests beside its wording test. One pins the first sentence over two skills. The other two pin that `SKILL.md` frontmatter leaves the message unchanged, and each checks this with no permission mode and again in plan mode (row 23). One covers three frontmatter shapes, and the other a two-skill list where only one skill carries frontmatter. Neither varies `skillOverrides`, so both pin the frontmatter source only (row 24).
- M5 deletes `TestMultipleDistinctSkills.test_fires_naming_both` and `TestFiresOnMidPromptMention.test_fires_and_names_the_skill`, as the engineer chose (rows 19 and 21). Two of T5's tests run the deleted tests' cases with stronger assertions (row 20). Deleting beats folding T5's assertions into the HEAD tests, because a fold would pin the message's fixed text from two classes and add no coverage.

Alternatives weighed:
- **The staged frontmatter parser.** Rejected: it sees one of two sources of non-invocability (row 3), its fixed "you cannot invoke it" claim takes one side of an in-repo disagreement (row 4), and round 1 priced it at a byte cap, a new stall surface, YAML divergence, and a lib with unit tests (row 9).
- **The parser plus a `skillOverrides` read.** Rejected: heavier still, since settings come from several files the hook would have to locate and merge, and it still re-derives a decision the harness already makes (G1).
- **Drop the offer and always tell the engineer to resend.** Lighter, but rejected: a skill the agent can invoke would cost the engineer a retyped message instead of a yes, and the Goal bars the offer only for skills the agent cannot invoke.
- **A hard-coded list of non-invocable names.** Rejected: it drifts, and it misses every consumer's own skills.

No mechanism below is heavier than HEAD's. M1 removes the only one the first implementation added.

**Assumption ledger**

**Root:** HEAD's nudge tells the agent to "ask the engineer whether to invoke" every installed skill mentioned outside the leading command run, including one the agent cannot invoke, such as `/resume-context`. The fix must reserve that offer for skills the agent can invoke, in wording that holds under every harness the hook is delivered to.

**Givens:**
- G1. The harness decides which skills the agent may invoke, from `SKILL.md` frontmatter and from settings `skillOverrides` among other sources, and shows the agent the result as its list of available skills. Reason: the harness vendor owns skill visibility (`docs/skills.md:105-114`, citing Claude Code's settings and skills docs).
- G2. The UserPromptSubmit payload gives the hook no copy of that list. Reason: the harness vendor defines the payload, and the hook reads only `.prompt`, `.cwd` and `.permission_mode` (the working tree's `nudge-unexpanded-skill-mention.sh:86-97`).
- G3. The hook runs under Claude Code (`claude/.claude/settings.json:296`), and the Cursor adapter also runs it, on `beforeSubmitPrompt` (`claude/.claude/hooks/tests/test_cursor_adapter_gate_matrix_arms.py:129`). The adapter drops its `additionalContext` there (`claude/.claude/scripts/cursor-adapter/hook-shim.py:1413-1420`), so today only Claude Code's agent receives T2. T2's harness-neutral wording is forward compatibility for Cursor. The Phase 5b hooks that would carry the text (`docs/scripts.md:741`) lie outside this follow-up. Reason: Cursor's `beforeSubmitPrompt` output has no context field (`.claude/plans/cursor-adapter.md:3945`).

**Mechanisms:**
- **M1.** Keep HEAD's resolution loop, `SKILL_LIST` builder, single two-line message and plan-mode guard, `if [ "$PERMISSION_MODE" = "plan" ]; then`, and add no read of `SKILL.md` content. This drops the first implementation's frontmatter parser and two-list split: `_MAX_FRONTMATTER_LINES`, `_skill_is_engineer_only`, `ENGINEER_ONLY_SKILLS`, `_resolved_file`, `_list_skills`, `_is_engineer_only` and `INVOCABLE_SKILLS`. Read HEAD's text with `git show HEAD:claude/.claude/hooks/nudge-unexpanded-skill-mention.sh`. anchors: root, row3, row4, row9, row14
- **M2.** In that message, replace both sentences with T2's. anchors: root, row5, row6, row7, row18
- **M3.** Add T2's two-line comment above the message, and replace HEAD's header line 17 with T1. anchors: row3, row4
- **M4.** In `docs/hooks.md:211`, replace HEAD's closing clause with T3, leaving the rest of the entry as HEAD has it. anchors: root
- **M5.** Edit the test file as follows. anchors: root, row10, row13, row18, row19, row20, row21, row22, row23
  - Add T5's class directly after `TestFiresOnMidPromptMention`.
  - Keep HEAD's `_make_skill(root, name)`, with no `frontmatter` parameter. T5's content tests write their frontmatter in the test body, so `_make_skill` keeps writing a plain skill.
  - Add none of the first implementation's tests, such as `TestEngineerOnlySkill`.
  - Delete `TestFiresOnMidPromptMention.test_fires_and_names_the_skill`, keeping that class's `test_declares_the_userpromptsubmit_event`. The class keeps its name, because its remaining test sends a mid-prompt mention and fails unless the hook fires, since it parses the hook's stdout as JSON.
  - Delete the whole `TestMultipleDistinctSkills` class.
  - In `TestSilentOnLeadingPosition.test_leading_chained_run_is_silent` and `TestDiscussionProseFalsePositive.test_fires_on_a_question_that_merely_discusses_a_skill`, change `project_root, cwd = project_workspace` to `_, cwd = project_workspace` (row 22).
- **M6.** Add T4 as the first bullet under `### Changed` in `## [Unreleased]` of `CHANGELOG.md`. anchors: row12

**Exact text.**

T1, the hook header, replacing HEAD's line 17 (line 16 stays):

```bash
# directories and asks the agent to check with the engineer before invoking
# it, or to have the engineer resend one the agent cannot invoke.
```

T2, the comment and message, replacing HEAD's `ADDITIONAL_CONTEXT=$(printf …)` assignment:

```bash
# Invocability is left to the agent's own list of available skills, since
# settings, not only SKILL.md frontmatter, can bar the agent from a skill.
ADDITIONAL_CONTEXT=$(printf '%s\n%s' \
  "This prompt mentions ${SKILL_LIST} outside the leading command position, where the harness does not expand slash commands, so nothing loaded automatically." \
  "Before proceeding, ask the engineer whether to invoke each one that appears in your list of available skills. You cannot invoke one that does not appear there or whose invocation is refused: tell the engineer to send that one at the start of a new message instead, since only a mention at the very start of the message, or chained immediately after other leading skill mentions, triggers automatic expansion.")
```

T3, the `docs/hooks.md:211` clause, replacing HEAD's closing clause, "asking the agent to check with the engineer before invoking it.", with:

```text
asking the agent to check with the engineer before invoking one that appears in its list of available skills, and otherwise, or when its invocation is refused, to tell the engineer to send it at the start of a new message.
```

T4, the `CHANGELOG.md` bullet:

```markdown
- **`nudge-unexpanded-skill-mention.sh` now has the agent offer to invoke a mentioned skill only when the skill is in the agent's list of available skills, and otherwise has the engineer send it at the start of a new message.** Before, it offered to invoke any mentioned skill, even one hidden from the agent, such as `/resume-context`, which this repository's `skillOverrides` setting hides. Its message now says "the harness" where it said "Claude Code". The change is live on `git pull`.
```

T5, the test class:

```python
class TestInvocationOfferWording:
    OFFER_LINE = (
        "Before proceeding, ask the engineer whether to invoke each one that appears in your list of "
        "available skills. You cannot invoke one that does not appear there or whose invocation is "
        "refused: tell the engineer to send that one at the start of a new message instead, since "
        "only a mention at the very start of the message, or chained immediately after other leading "
        "skill mentions, triggers automatic expansion."
    )

    FIRST_SENTENCE_TAIL = (
        "outside the leading command position, where the harness does not expand slash commands, "
        "so nothing loaded automatically."
    )

    def test_offer_defers_to_the_agents_list_of_available_skills(self, personal_skill, tmp_path):
        """An offer to invoke a skill the agent cannot invoke, such as /resume-context, misleads it.
        The text names no specific harness because the hook also runs outside Claude Code."""
        result = _run(f"do X /{FIXTURE_SKILL}", tmp_path, personal_skill)

        assert result.returncode == 0
        context = _context(result)
        assert context is not None
        assert context.splitlines() == [
            f"This prompt mentions /{FIXTURE_SKILL} {self.FIRST_SENTENCE_TAIL}",
            self.OFFER_LINE,
        ]

    def test_first_sentence_reads_correctly_over_a_list_of_skills(self, project_workspace, isolated_home):
        """Skills appear in first-appearance order, and the sentence carries no singular pronoun."""
        _, cwd = project_workspace
        result = _run(f"do X /{FIXTURE_SKILL_B} /{FIXTURE_SKILL_A}", cwd, isolated_home)

        assert result.returncode == 0
        context = _context(result)
        assert context is not None
        assert context.splitlines()[0] == (
            f"This prompt mentions /{FIXTURE_SKILL_B}, /{FIXTURE_SKILL_A} {self.FIRST_SENTENCE_TAIL}"
        )

    @pytest.mark.parametrize(
        "frontmatter_line",
        [
            "disable-model-invocation: true",
            "user-invocable: false",
            'disable-model-invocation: "true"',
        ],
    )
    def test_skill_md_content_leaves_the_message_unchanged(self, personal_skill, tmp_path, frontmatter_line):
        """The message is byte-identical whatever SKILL.md frontmatter says. A frontmatter reader sees only
        one of the sources that bar the agent from a skill, since `skillOverrides` settings bar it too."""
        prompt = f"do X /{FIXTURE_SKILL}"
        permission_modes = (None, "plan")
        plain_contexts = [_context(_run(prompt, tmp_path, personal_skill, mode)) for mode in permission_modes]
        skill_md = personal_skill / ".claude" / "skills" / FIXTURE_SKILL / "SKILL.md"
        skill_md.write_text(f"---\nname: {FIXTURE_SKILL}\n{frontmatter_line}\n---\n# {FIXTURE_SKILL}\n")

        rewritten_contexts = [_context(_run(prompt, tmp_path, personal_skill, mode)) for mode in permission_modes]

        assert None not in plain_contexts
        assert rewritten_contexts == plain_contexts

    def test_one_barred_skill_among_two_leaves_the_message_unchanged(self, project_workspace, isolated_home):
        project_root, cwd = project_workspace
        prompt = f"do X /{FIXTURE_SKILL_A} /{FIXTURE_SKILL_B}"
        permission_modes = (None, "plan")
        plain_contexts = [_context(_run(prompt, cwd, isolated_home, mode)) for mode in permission_modes]
        skill_md = project_root / ".claude" / "skills" / FIXTURE_SKILL_A / "SKILL.md"
        skill_md.write_text(f"---\nname: {FIXTURE_SKILL_A}\ndisable-model-invocation: true\n---\n# {FIXTURE_SKILL_A}\n")

        mixed_contexts = [_context(_run(prompt, cwd, isolated_home, mode)) for mode in permission_modes]

        assert None not in plain_contexts
        assert mixed_contexts == plain_contexts
```

T6, a mutant for Verification step 3 only, never staged. Step 3 inserts it at two points in the hook, one at a time. Wherever it runs, it appends a line for each resolved skill whose `SKILL.md` sets either invocation key:

```bash
for _name in "${RESOLVED_SKILLS[@]}"; do
  for _skill_md in "$CONFIG_DIR/skills/$_name/SKILL.md" "$PROJECT_SKILLS_ROOT/$_name/SKILL.md"; do
    if [[ -f "$_skill_md" ]] && grep -qE '^(disable-model-invocation|user-invocable):' "$_skill_md"; then
      ADDITIONAL_CONTEXT="$ADDITIONAL_CONTEXT"$'\n'"Mutant: /$_name sets an invocation key."
    fi
  done
done
```

**Rows:**
1. HEAD's hook emits "Ask the engineer whether to invoke it before proceeding: …" for every resolved skill, and its first sentence says "so Claude Code did not expand it". [verified: read of the main checkout's copy, `:202-208`; M1's `git show HEAD:` read confirms it on this branch]
2. `/resume-context` is barred from agent invocation by two independent sources. One is `disable-model-invocation: true` (`claude-skills/skills/resume-context/SKILL.md:6`). The other is `skillOverrides` `"user-invocable-only"` (`claude/.claude/settings.json:120`), which `docs/skills.md:111` documents as hidden from the model and not model-invocable. [verified: reads]
3. A frontmatter reader in the hook sees only the first source. The second lives in settings files the hook would have to locate and merge, and `claude-skills/skills/tests/test_skills.py:232-233` records that a repository's settings can reset the override. [verified: reads]
4. In-repo text disagrees on whether `disable-model-invocation: true` refuses the agent's own Skill-tool call. `claude-skills/skills/tests/test_skills.py:587-589` and `docs/skills.md:124` say it is refused. `plugins/skill-management/skills/skill-review/SKILL.md:29-30` and `README.md:80` say it still works. [verified: reads] T2 takes neither side: it defers to the agent's list and to an actual refusal.
5. A skill barred only by `disable-model-invocation: true` is absent from Claude Code's list of available skills. [unverified: the one observation cannot tell the two sources apart] The session saw `resume-context` missing from its own list, but that skill also carries `user-invocable-only`, which row 2 documents as hidden. If such a skill is listed, the agent asks, and T2's "or whose invocation is refused" clause sends a refused call to the resend advice. If row 4's "still works" side holds, the call succeeds, and the offer was correct.
6. Under Cursor, no agent receives T2 until Phase 5b (G3). [verified: G3's reads] Once one does, it is unknown whether Cursor gives the agent a list of available skills, honors `disable-model-invocation`, or expands only a leading skill mention. [unverified] T2 names no harness, so it will then claim nothing about Cursor that HEAD's text did not, and it will not name the wrong harness.
7. The engineer's constraint reads "(and keeping in mind that this repo needs to work with other harnesses not just claude code)". [unverified: carried from a handoff] The handoff's reading, which this plan applies, is to name Claude Code only where the behavior is specific to it. [unverified: the handoff agent's text, not the engineer's] The hook reads no payload field naming its harness (G2), so T2 names none. Under Cursor that wording takes effect only once Phase 5b delivers the text (G3). The hook header and `docs/hooks.md` keep their `v2.1.199` and `code.claude.com` citation, because that expansion rule is Claude Code's.
8. M1 removes the `SKILL.md` content read the first implementation added, so the hook again only tests each candidate path with `[[ -f ]]`, as HEAD does (`:185-186`). [verified: reads of the working tree and of the main checkout's copy] Round 1's platform finding R2 said the read broke `.claude/plans/hook-performance.md:247`'s record that the hook's I/O-bound calls are its `_lib_jq` sites. Removing the read makes that record hold again. [verified: reads of `:247` and of that finding]
9. Round 1's findings target either the parser (platform R1-R5, SDET R1, R2, R5 and R7) or the two-sentence split (SDET R3, R4 and R6). M1 removes both, so none applies to this design. [verified: both findings files]
10. The tests that read message text stay green under T2. `TestPlanModeSentence` asserts "plan mode" only in plan mode, `TestDedup` counts `/zzz-fixture-skill` once, and the injection tests assert "touch", ";rm", "$(whoami)" and "`id`" absent. T2 contains none of these strings. [verified: reads of the test file]
11. Residual: a skill a consumer sets to `skillOverrides` `"off"` is missing from both the agent's list and the `/` menu (`docs/skills.md:112`), so T2's resend advice cannot expand it either. [verified: read] This residual is accepted. HEAD's offer was wrong for such a skill too. None of this repo's ten `"off"` entries (`claude/.claude/settings.json:122-131`) names a skill with a `SKILL.md` under `claude-skills/skills/` or `.claude/skills/`. [verified: glob]
12. `CHANGELOG.md:3` says all notable changes are recorded there, and its `### Changed` list already holds a comparably small consumer-visible fix, its entry on `skill-review` and `agent-review` citing the files that now hold the rules they name (the working tree's `:24`). [verified: read of the working tree's copy]
13. Ruff enforces E501 at 130 columns (`pyproject.toml:2`, `:6`), so T5 splits its literals by implicit concatenation. [verified: read]
14. The plan-mode sentence keeps HEAD's guard and fires for any resolved skill, including one the agent cannot invoke. [verified: row 1's read] For such a skill its "if the engineer confirms" has nothing to wait on, though its precedence claim still holds for a skill the engineer resends. The hook cannot gate the sentence on invocability (G2).
15. `CHANGELOG.md` stays in this plan's scope. [engineer-verified: "Keep it (Recommended)"] anchors: root
16. The carried `Ask:` quote still states the goal for this plan, with the other two follow-ups on their own branches. [engineer-verified: "Yes, still my goal"] anchors: root
17. No instrument under `evals/` measures how an agent acts on a hook's `additionalContext`. [verified: `evals/README.md` section headings, and a grep of `evals/` for the hook's name, `UserPromptSubmit` and `additionalContext`] The grep's only hits belong to the main session rule adherence gate, a one-time pre-merge instrument that scores four `CLAUDE.md` rules (`evals/README.md:509-516`).
18. HEAD's first sentence says "did not expand it" after a `SKILL_LIST` that joins several names with ", " (`:193-200`, `:203`). [verified: read of the main checkout's copy] Every listed skill sits outside the leading run, so "it" misstates no fact, but T5's two-skill test would pin the mismatched pronoun. T2's first sentence states the expansion rule instead, which reads the same over one skill or several.
19. HEAD's `TestMultipleDistinctSkills.test_fires_naming_both`, made redundant by T5's two-skill test, is folded into another test or removed. [engineer-verified: "Fold or remove it"] anchors: root
20. T5 still runs each deleted HEAD test's case, with stronger assertions.
    - `test_fires_naming_both`: T5's `test_first_sentence_reads_correctly_over_a_list_of_skills` runs its two skills in reverse order, `do X /{FIXTURE_SKILL_B} /{FIXTURE_SKILL_A}`, with the same `project_workspace` and `isolated_home` fixtures. It asserts the same exit code and non-empty context, and its line-0 equality contains both names the HEAD test checks as substrings. The reversed order also pins that the message lists skills in first-appearance order, as the hook builds the list (`:136-145`, `:180-201`), so an ascending sort or a reversal of the list fails the test. HEAD's own prompt, `do X /{FIXTURE_SKILL_A} /{FIXTURE_SKILL_B}`, still runs in `test_one_barred_skill_among_two_leaves_the_message_unchanged`, which asserts that the hook fires on it in both permission modes. [verified: reads of the main checkout's copy, `:281-290`, of the working tree's test file, current `:127-137` and `:161-172`, and of the working tree's hook at the lines cited]
    - `test_fires_and_names_the_skill`: T5's `test_offer_defers_to_the_agents_list_of_available_skills` runs its prompt, `do X /{FIXTURE_SKILL}`, with the same `personal_skill` and `tmp_path` fixtures. It asserts the same exit code and non-empty context, and its two-line equality contains the name the HEAD test checks as a substring. [verified: reads of the main checkout's copy, `:91-97`, and of the working tree's test file, current `:114-125`]
    - Six other tests still assert that a single mentioned skill is named. [verified: read of the test file, current `:241`, `:278`, `:286`, `:313`, `:535`, `:577`]
21. `TestFiresOnMidPromptMention.test_fires_and_names_the_skill` is deleted along with `test_fires_naming_both`. [engineer-verified: "Delete both"] anchors: root
22. `/code-review` round 2 settled binding each unused `project_root` from `project_workspace` to `_`, in T5's two-skill test and at HEAD's three sibling sites (`:125`, `:282`, `:299`). The `:282` site lies in `TestMultipleDistinctSkills`, which M5 deletes, so the edit survives at two HEAD sites. [verified: this branch's review-ledger row for that round-2 finding, the main checkout's copy at those lines, and the working tree's `:129`, `:192`, `:353`]
23. T5's two content tests run the hook with no permission mode and again in plan mode, before and after the `SKILL.md` rewrite, and compare its output with itself. With no permission mode, the hook emits only its two-line message. In plan mode it appends the plan-mode sentence (`nudge-unexpanded-skill-mention.sh:209-211`). [verified: read of the working tree's hook] Without the plan-mode run, a frontmatter reader that changed only that sentence, such as an attempt to gate it on invocability (row 14), would pass every content case. [verified: `/code-review` round 3's staff-sdet finding R1, and a read of the working tree's test file, current `:147-172`]
24. T5's two content tests vary only `SKILL.md` frontmatter, never `skillOverrides`, so they pin only that the hook ignores the frontmatter source. A hook change that read `skillOverrides` and altered the message for an overridden skill would pass every content case in both permission modes. [verified: read of the working tree's test file, current `:139-172`]
25. No test pins the plan-mode sentence's text, because `TestPlanModeSentence` asserts only that the substring "plan mode" is present in plan mode and absent otherwise. [verified: read of the working tree's test file, current `:362-381`]

## Critical files

- `claude/.claude/hooks/nudge-unexpanded-skill-mention.sh`: M1, M2, M3. Reuse HEAD's resolution loop, `SKILL_LIST` builder and plan-mode guard, not the first implementation's `_list_skills`.
- `claude/.claude/hooks/tests/test_nudge_unexpanded_skill_mention.py`: M5, which adds T5's class, deletes the two HEAD tests it subsumes (rows 20 and 21), and binds two unused project roots to `_` (row 22). Reuse `_run`, `_context`, and the `personal_skill`, `project_workspace` and `isolated_home` fixtures.
- `docs/hooks.md`: M4, line 211 only.
- `CHANGELOG.md`: M6, one bullet.

Starting state: the branch has no commits, the first implementation exists nowhere, and the index and the working tree already hold every edit M1 to M6 make, M5's two deletions included.

Before `/plan-it` Step 7 commits this plan:
1. Check that `git diff --stat -- CHANGELOG.md claude/.claude/hooks/nudge-unexpanded-skill-mention.sh claude/.claude/hooks/tests/test_nudge_unexpanded_skill_mention.py docs/hooks.md` prints nothing, which shows the working tree holds the staged content.
2. Run `git restore --staged CHANGELOG.md claude/.claude/hooks/nudge-unexpanded-skill-mention.sh claude/.claude/hooks/tests/test_nudge_unexpanded_skill_mention.py docs/hooks.md`.

Unstaging keeps the code out of the plan commit, so HEAD keeps the base's code, which M1 to M6 are defined against and Verification steps 2 and 3 diff and swap against.

Implement in this order, in one `code-writer` dispatch:
1. Verification step 2's staging.
2. Verification step 3's three red-baseline runs.

No lasting edit remains, so the work needs no split.

Projected diff: about 113 lines against HEAD (hook about 9, test about 101 with about 23 of them removed, `docs/hooks.md` 2, `CHANGELOG.md` 1).

## Verification

Run every command from the worktree root.

1. `scripts/venv-run.sh pytest claude/.claude/hooks/tests/test_nudge_unexpanded_skill_mention.py` passes, with `TestInvocationOfferWording` and `TestPlanModeSentence` included.
2. Staged end state against HEAD:
   - Stage the four Critical files, and the plan file too if it changed after its commit. Then `git diff --stat` prints nothing, and `git diff --cached HEAD --stat` lists exactly the four Critical files, plus the plan file only when it changed after its commit. Together these show the index equals the working tree, so a commit carries this design and not the first implementation.
   - `git diff HEAD -- claude/.claude/hooks/nudge-unexpanded-skill-mention.sh` shows only the T1 hunk and the T2 hunk.
   - `git diff HEAD -- claude/.claude/hooks/tests/test_nudge_unexpanded_skill_mention.py` adds only:
     - `TestInvocationOfferWording`
     - two `_, cwd = project_workspace` lines (row 22)

     It removes only these (M5):
     - the two `project_root, cwd = project_workspace` lines those replace
     - `TestFiresOnMidPromptMention.test_fires_and_names_the_skill`
     - the `TestMultipleDistinctSkills` class
   - `git diff HEAD --word-diff -- docs/hooks.md` changes only line 211, inside the clause T3 replaces.
   - `git grep -n -e _skill_is_engineer_only -e ENGINEER_ONLY_SKILLS -e INVOCABLE_SKILLS -e _MAX_FRONTMATTER_LINES -e _list_skills -e TestEngineerOnlySkill -- claude/ docs/` prints nothing.
   - `git grep -n -e disable-model-invocation -e 'bounded pure-bash scan' -e 'cannot be invoked by the agent' -- docs/hooks.md claude/.claude/hooks/nudge-unexpanded-skill-mention.sh` prints nothing. The check omits "frontmatter", which T2's own comment and three other `docs/hooks.md` entries (`:168`, `:492`, `:500`) carry.
3. Red baselines, each run after step 2 so that `git restore` restores the staged target. Record each failing test and the first differing assertion pytest names. Each run swaps the hook in place, not in a scratch directory, because the hook sources `_lib.sh` from its own directory (`:73`) and the tests run the copy under `HOOKS_DIR` (`claude/.claude/tests/helpers.py:34`).
   - Against HEAD's hook:
     1. Run `git show HEAD:claude/.claude/hooks/nudge-unexpanded-skill-mention.sh > claude/.claude/hooks/nudge-unexpanded-skill-mention.sh`.
     2. Run `scripts/venv-run.sh pytest claude/.claude/hooks/tests/test_nudge_unexpanded_skill_mention.py -k TestInvocationOfferWording`.
     3. Run `git restore claude/.claude/hooks/nudge-unexpanded-skill-mention.sh`.

     Expected: both wording tests fail on line 0. Every content case passes in both permission modes, because HEAD reads no `SKILL.md` content either.
   - Against T6, a hook that reads `SKILL.md` frontmatter, at each of its two insertion points in turn:
     1. Insert T6 directly after the hook's `ADDITIONAL_CONTEXT=$(printf …)` assignment.
     2. Rerun the `-k` command.
     3. Run `git restore claude/.claude/hooks/nudge-unexpanded-skill-mention.sh`.
     4. Insert T6 inside the plan-mode guard, directly before its `fi`.
     5. Rerun the `-k` command.
     6. Run `git restore claude/.claude/hooks/nudge-unexpanded-skill-mention.sh`.

     Expected: in each of the two runs, all four content cases fail at their equality assertion, and both wording tests pass. In the first run, pytest names index 0, the run with no permission mode, as the first differing item. In the second, it names index 1, the plan-mode run.

     T6 stands in for the first implementation, which exists nowhere, since the branch has no commits. Without a failing run, the four content cases could pass vacuously, for example by writing a `SKILL.md` the hook never resolves. The second insertion point changes only the plan-mode output, so it shows the plan-mode run catches a reader that the run with no permission mode misses (row 23).
   - After all three runs, rerun step 1, and check that `git diff --stat -- claude/.claude/hooks/nudge-unexpanded-skill-mention.sh` prints nothing.
4. Resolution smoke check, not a text check. Run `printf '%s' '{"prompt":"later, /resume-context","cwd":"/tmp"}' | bash claude/.claude/hooks/nudge-unexpanded-skill-mention.sh`, which should print an envelope whose `additionalContext` names `/resume-context`. Record the outcome:
   - It prints that envelope: the step passes.
   - It prints nothing, and `skills/resume-context/SKILL.md` is absent under the active config dir: record step 4 as not run, which is not a failure.
   - It prints nothing, and that file is present: the step fails.

   HEAD passes this step too, so it guards nothing the tests do not.
5. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` exits 0.
6. `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck` and `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` are clean.
7. `/code-review` runs on the staged state from step 2, because its round 1 reviewed the first implementation.

Accepted residual, which no step covers:
- How an agent acts on T2 (rows 5 and 6).
- The plan-mode sentence's "if the engineer confirms" beside T2's resend advice, for a skill the agent cannot invoke (row 14).

No instrument under `evals/` could host either (row 17).

## Out of scope

- Follow-up A (moving `resume-context-same-session.sh`'s argument-strip logic into a shared library) and Follow-up C (harness-neutral wording guidance in the project `CLAUDE.md`). The `Ask:` quote covers both. The handoff that carried it plans each on its own branch and PR, and neither touches this hook.
- Whether Cursor expands only a leading skill mention, lists available skills, or honors `disable-model-invocation` (row 6), and delivering this hook's `additionalContext` under Cursor, which the adapter's Phase 5b owns (G3). The hook's leading-run premise under Cursor predates this change, and settling it needs a Cursor probe.
- Reconciling the in-repo disagreement on Skill-tool calls to a `disable-model-invocation` skill (row 4). T2 does not depend on it, and the fix touches `README.md` and a plugin skill, which needs its own `plugin-semver` bump.
- Gating the plan-mode sentence on invocability (row 14), which the hook cannot see (G2).
- An agent-behavior eval for T2 and for the plan-mode sentence beside it (rows 5, 6 and 14). No existing instrument hosts one (row 17), so it needs a new eval, which is wider than a hook-wording fix.
- A content case that varies `skillOverrides` (row 24). G1's sources of non-invocability are the harness's to add to, so no set of per-source cases is complete, and the frontmatter cases already cover the reader the first implementation added (row 9).
- Other names in the hook header and the docs entry. The `v2.1.199` and `code.claude.com` citation names behavior specific to Claude Code (row 7). "Audience: Claude (the agent)" at `:6` names a model, not a harness.
- `docs/skills.md`, `claude-skills/skills/tests/test_skills.py`, `claude-skills/skills/resume-context/SKILL.md` and `claude/.claude/hooks/tests/test_cursor_adapter_gate_matrix_arms.py`. None describes the nudge's message. The matrix's no-write entry for this hook (`:268`) stays true, because the change removes a read and adds no write.
- `.claude/plans/cursor-adapter.md:3945`, whose ledger row cites this hook's emission line as that plan's session read it. The citation drifts by the lines T1 and T2 add, and a plan's ledger is a record, not a description to keep current.
- The `"off"` residual (row 11), and the plugin-skill gap the hook header already lists.
