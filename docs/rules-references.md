# References — rules

Reference material for `.claude/rules/*.md` files. Not loaded at runtime —
read when editing a rule to verify a claim still holds or to add new
guidance. One section per rule file; one entry per claim within a section.

## Raw SQL & DDL conventions

Source for `claude/.claude/rules/sql-ddl-conventions.md`.

- `ALTER TABLE ... ADD COLUMN` rewrite behavior verified against
  `postgresql.org/docs/current/sql-altertable.html`.
- `ALTER TYPE ... ADD VALUE` transaction behavior verified against
  `sql-altertype.html` and the PostgreSQL 12 release notes ("Now it can be
  called in a later transaction, so long as the new enumerated value is not
  referenced until after it is committed").
- Schema-shape conventions distilled and specialist-verified from this repo's
  `staff-data-engineer.md` / `staff-analytics-engineer.md` review agents.

## CLAUDE.md and AGENTS.md conventions

Source for `claude/.claude/rules/claude-md-conventions.md`. Fetched
2026-09-03 against `code.claude.com/docs/en/memory`.

- [Claude Code — How Claude remembers your project](https://code.claude.com/docs/en/memory)
  — CLAUDE.md-loaded-not-AGENTS.md and the `@AGENTS.md` import pattern.

  > "Claude Code reads CLAUDE.md, not AGENTS.md. If your repository already uses
  > AGENTS.md for other coding agents, create a CLAUDE.md that imports it so both
  > tools read the same instructions without duplicating them."

  Independently corroborated: zero AGENTS.md entries in the Claude Code
  changelog, and Claude Code is absent from agents.md's supported-tools list.

## GitHub Actions workflow conventions

Source for `claude/.claude/rules/github-actions-workflows.md`. All fetched
2026-07-31 against `docs.github.com` and `github.com` unless noted.

- **Doc rename** — `docs.github.com/en/actions/reference/security/secure-use`
  ("Secure use reference"). The old URL
  `docs.github.com/en/actions/security-guides/security-hardening-for-github-actions`
  301-redirects here (verified via `curl -o /dev/null -w '%{http_code}'`).
  Drift note: the rule file's header previously cited the old title
  "Security hardening for GitHub Actions."

- **Pin actions to a commit SHA** —
  `docs.github.com/en/actions/reference/security/secure-use`, "Using
  third-party actions" section:
  > Pinning an action to a full-length commit SHA is currently the only way
  > to use an action as an immutable release. ... a tag can be moved or
  > deleted if a bad actor gains access to the repository storing the
  > action.

- **`permissions:` scope** —
  `docs.github.com/en/actions/reference/security/secure-use#use-secrets-for-sensitive-information`:
  > The permissions can then be increased, as required, for individual jobs
  > within the workflow file.
  Drift note: the rule file's prior wording truncated this to "...for
  individual jobs," dropping "within the workflow file."

- **`persist-credentials: false`** — `github.com/actions/checkout` README,
  Checkout v4 section:
  > The auth token is persisted in the local git config. This enables your
  > scripts to run authenticated git commands. The token is removed during
  > post-job cleanup. Set `persist-credentials: false` to opt-out.

- **Script injection via `${{ github.event.* }}`** —
  `docs.github.com/en/actions/concepts/security/script-injections`: values
  "typically end with `body`, `default_branch`, `email`, `head_ref`,
  `label`, `message`, `name`, `page_name`, `ref`, and `title`" are
  attacker-controlled and must not flow "into workflows, actions, API
  calls, or anywhere else where they could be interpreted as executable
  code" — the risk is defined by execution semantics, not by which YAML key
  carries the value. Same page, on branch names and email addresses:
  > In addition, there are other less obvious sources of potentially
  > untrusted input, such as branch names and email addresses, which can be
  > quite flexible in terms of their permitted content.

- **`with:` as the safe pattern (with a named exception)** —
  `docs.github.com/en/actions/reference/security/secure-use`, on passing a
  context value to a JavaScript action instead of inlining it in `run:`:
  > The recommended approach is to create a JavaScript action that
  > processes the context value as an argument. This approach is not
  > vulnerable to the injection attack, since the context value is not used
  > to generate a shell script, but is instead passed to the action as an
  > argument.
  This is safe specifically because the receiving action treats the value
  as an inert argument. `actions/github-script`'s `script:` input is also
  set via `with:`, but the receiving action executes that field as code —
  it is a sink despite the field name. Drift note: the rule file's prior
  wording scoped the risk to `run:` only and named `with:`/`if:`/
  `actions/github-script` as excluded fields; GitHub's own framing is
  field-agnostic (execution semantics, not field name), and no longer
  publishes an enumerated field list, only the suffix heuristic above.

- **`pull_request_target` and `workflow_run` privilege** —
  `docs.github.com/en/actions/reference/security/secure-use`:
  > The `pull_request_target` and `workflow_run` workflow triggers, when
  > used with the checkout of an untrusted pull request, expose the
  > repository to security compromises. These workflows are privileged,
  > which means they share the same cache of the main branch with other
  > privileged workflow triggers, and may have repository write access and
  > access to referenced secrets.
  On `workflow_run`'s own privileged-token behavior —
  `docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows`:
  > The workflow started by the `workflow_run` event is able to access
  > secrets and write tokens, even if the previous workflow was not.
  Same page's context table lists `GITHUB_SHA`/`GITHUB_REF` for this event
  as the last commit / ref of the default branch, not the triggering run's
  own commit — the default-branch-context claim.
  Same page, on untrusted-code checkout:
  > Workflows that use these triggers must not explicitly check out
  > untrusted code, including from pull request forks or from repositories
  > that are not under your control.
  Drift note: the rule file's prior wording covered only
  `pull_request_target`, omitting `workflow_run` (a trigger GitHub's own
  source sentence treats identically), and truncated the untrusted-code
  sentence to "...including from pull request forks."

- **OIDC over long-lived secrets** —
  `docs.github.com/en/actions/concepts/security/openid-connect`, "Benefits
  of using OIDC":
  > You won't need to duplicate your cloud credentials as long-lived GitHub
  > secrets. ... your cloud provider issues a short-lived access token that
  > is only valid for a single job, and then automatically expires.

- **OIDC subject-claim scoping** —
  `docs.github.com/en/actions/reference/security/oidc`:
  > To control how your cloud provider issues access tokens, you must
  > define at least one condition, so that untrusted repositories can't
  > request access tokens for your cloud resources.
  A repo-only condition still grants every branch, tag, and PR in that
  repo — narrower subjects (`repo:ORG/REPO:environment:NAME`,
  `repo:ORG/REPO:ref:refs/heads/BRANCH`) are available. Wildcards are not
  categorically wrong: GitHub's own AWS how-to
  (`docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-aws`)
  ships `"token.actions.githubusercontent.com:sub": "repo:octo-org/octo-repo:*"`
  as a supported example condition.

- **`timeout-minutes` default and platform backstop** —
  `docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#jobsjob_idtimeout-minutes`:
  > The maximum number of minutes to let a job run before GitHub
  > automatically cancels it. Default: 360
  This default applies regardless of runner type. The platform backstop
  differs by runner type —
  `docs.github.com/en/actions/reference/limits`:
  > Each job in a workflow can run for up to 6 hours of execution time.
  (GitHub-hosted) / "Each job in a workflow can run for up to 5 days of
  execution time." (self-hosted)

- **Runner image mutation** — `github.com/actions/runner-images` README,
  "Image Releases" → "Cadence":
  > We typically deploy weekly updates to the software on the runner
  > images.
  Grounds the rule file's claim that a versioned OS-label pin
  (`ubuntu-24.04`) reduces drift but is not a full immutable pin the way an
  action SHA is.

- **Composite action (`action.yml`) schema — no `permissions:`,
  `concurrency:`, `runs-on:`, or `timeout-minutes` key** —
  `docs.github.com/en/actions/reference/workflows-and-actions/metadata-syntax`,
  fetched 2026-09-03. The documented `runs.steps[*]` key set for a composite
  step is `name`, `id`, `if`, `uses`, `run`, `shell`, `env`,
  `working-directory`, `with`, `continue-on-error`. None of `permissions`,
  `concurrency`, `runs-on`, or `timeout-minutes` appears in that key set.
  `runs.steps[*].uses` and `runs.steps[*].with` are documented and behave
  like their workflow-file counterparts, grounding the "transfers directly"
  guidance in the rule body for SHA-pinned nested `uses:` and
  `actions/checkout`'s `persist-credentials: false` `with:` input.

- **Composite-action context availability — `secrets` is the one
  documented inputs-only context; `github.event.*` carries no documented
  restriction** — `docs.github.com/en/actions/learn-github-actions/contexts`,
  "Context availability" and `github`-context-properties sections, fetched
  2026-09-03.

  The `secrets` context is the one documented restriction: "The secrets
  context is not available for composite actions due to security reasons.
  If you want to pass a secret to a composite action, you need to do it
  explicitly as an input."

  That page's "Context availability" table is keyed to workflow-file YAML
  locations (`run-name`, `concurrency`, `jobs.<job_id>.steps.run`, and
  similar). The string "composite" does not appear in that table, so it is
  silent on composite actions rather than an affirmative listing of
  `github` as available there. The claim instead rests on the `secrets`
  carve-out above being the only composite-action restriction GitHub
  documents: no equivalent carve-out names `github.event.*`.

  GitHub's metadata-syntax page (above) separately shows a canonical
  `runs.steps[*].run` example using `${{ github.action_path }}` directly,
  with no `env:` indirection — consistent with, though not proof of,
  `github.event.*` behaving the same way.

  The **contexts page** (not the metadata-syntax page) documents one
  exception to direct `run:` availability: `github.action_ref` and
  `github.action_repository` must not be used directly in a composite
  step's `run:` and require `env:` indirection instead.

  The "Context-dependent, not authorable in `action.yml`" bullet's
  `pull_request_target`/`workflow_run`-privilege and OIDC-subject-pinning
  claims, as applied to composite actions, restate the existing
  workflow-level citations above unchanged. A composite step runs inline
  within the calling job, inheriting the caller's trigger context and OIDC
  trust policy rather than having its own. No separate composite-action
  citation applies.

## Terraform conventions

Source for `claude/.claude/rules/terraform-conventions.md`. All fetched
2026-09-12.

- **`user_pool_tier` valid values** — verbatim-confirmed against
  `raw.githubusercontent.com/hashicorp/terraform-provider-aws/main/website/docs/r/cognito_user_pool.html.markdown`:
  > `user_pool_tier` - (Optional) The user pool feature plan, or tier.
  > Valid values: `LITE`, `ESSENTIALS`, `PLUS`.
- **Custom Validation Rules (the `validation` block)** — VERIFIED at
  `developer.hashicorp.com/terraform/language/values/variables` §
  "Reference Variable Values", illustrating the `environment` variable:
  > ```
  > validation {
  >   condition     = contains(["dev", "staging", "prod"], var.environment)
  >   error_message = "Environment must be dev, staging, or prod."
  > }
  > ```
  Triangulated against the Style Guide,
  `developer.hashicorp.com/terraform/language/style`: "Only use variable
  validation when your variable values have uniquely restrictive
  requirements."
- **`nullable` argument** — VERIFIED at
  `developer.hashicorp.com/terraform/language/block/variable`: "Enabling
  the `nullable` argument lets module consumers assign the value `null`
  to the variable." Defaults to `true`; when `false`, the variable must
  have a non-null value. That same page: "If nullable is true and the
  variable has a default argument, you can explicitly set the variable
  value to null, overwriting the default argument" — the mechanism the
  rule's null-validation-branch guidance rests on.
- **Type a provider-native string enum as its own type, not a `bool`
  mapped through a ternary — confirmed negative as a HashiCorp
  recommendation.** Neither the Style Guide nor the Types reference
  (`developer.hashicorp.com/terraform/language/expressions/types`) states
  a preference between the two. Terraform has no native enum type at
  all, tracked as open feature request
  `github.com/hashicorp/terraform/issues/33916`. This bullet's preference
  is this repo's own convention, reasoned from the `validation`-block
  mechanism above, not a stated HashiCorp rule.
- **Major-version bump on a breaking change** — VERIFIED via two
  triangulated sources:
  `developer.hashicorp.com/terraform/registry/modules/publish` requires a
  Git tag matching semantic versioning, and `semver.org` itself states
  the rule that format defers to: "MAJOR version X (X.y.z | X > 0) MUST
  be incremented if any backward incompatible changes are introduced to
  the public API."

## Go conventions

Source for `claude/.claude/rules/go-conventions.md`. Pages fetched
2026-11-29 and 2026-11-30; re-verify by 2027-02-28. `go.dev` and
`pkg.go.dev` are the Go project's first-party domains.

- **Effective Go is not actively updated**
  - `go.dev/doc/effective_go`: "This document was written for Go's release in
    2009 and is not actively updated. While it remains a good guide for using
    the core language, it does not cover significant changes to the language
    (generics), ecosystem (modules), or libraries added since." Used only for
    package names, getters, and zero-value usefulness.
- **Avoid meaningless package names**
  - `go.dev/wiki/CodeReviewComments` (self-described as "a laundry list of
    common style issues, not a comprehensive style guide"): "Avoid
    meaningless package names like util, common, misc, api, types, and
    interfaces."
  - Second source: `go.dev/blog/package-names`: "Packages named util,
    common, or misc provide clients with no sense of what the package
    contains."
- **Package names are lowercase single words by convention**
  - `go.dev/doc/effective_go`: "By convention, packages are given lower case,
    single-word names; there should be no need for underscores or
    mixedCaps."
  - Second source: `go.dev/blog/package-names`: "Good package names are
    short and clear. They are lower case, with no under_scores or
    mixedCaps."
- **Avoid package names that clients commonly use as variable names.**
  - `go.dev/blog/package-names` (4 February 2015): "Avoid giving a package a
    name that is commonly used in client code. For example, the buffered I/O
    package is called bufio, not buf, since buf is a good variable name for a
    buffer."
- **Identifiers need not repeat the package name.**
  - `go.dev/wiki/CodeReviewComments`: "All references to names in your
    package will be done using the package name, so you can omit that name
    from the identifiers." and "Instead, name the type File, which clients
    will write as chubby.File."
  - Second source: `go.dev/blog/package-names`: "the names for those contents
    need not repeat the package name. The HTTP server provided by the http
    package is called Server, not HTTPServer."
- **Putting `Get` in a getter's name is neither idiomatic nor necessary.**
  - `go.dev/doc/effective_go`: "it's neither idiomatic nor necessary to put
    Get into the getter's name. If you have a field called owner (lower case,
    unexported), the getter method should be called Owner (upper case,
    exported), not GetOwner."
- **Initialisms keep one case**
  - `go.dev/wiki/CodeReviewComments`: "Words in names that are initialisms or
    acronyms (e.g. “URL” or “NATO”) have a consistent case."; "ServeHTTP not
    ServeHttp."; "so write “appID” instead of “appId”."
- **Receivers**
  - `go.dev/wiki/CodeReviewComments`:
    - Sub-bullet "Often a one- or two-letter abbreviation": "often a one or
      two letter abbreviation of its type suffices (such as “c” or “cl” for
      “Client”)"; "It can be very short as it will appear on almost every
      line of every method of the type; familiarity admits brevity."
    - Sub-bullet "Be consistent across a type's methods": "Be consistent,
      too: if you call the receiver “c” in one method, don’t call it “cl” in
      another."
    - Sub-bullet "Don't use `me`, `this`, or `self`": "Don’t use generic
      names such as “me”, “this” or “self”"
    - Sub-bullet "Don't mix receiver types": "Don’t mix receiver types."
    - Sub-bullet "Use a pointer receiver when": "If the receiver is a struct
      that contains a sync.Mutex or similar synchronizing field, the
      receiver must be a pointer to avoid copying."
- **Put a server's logic packages in `internal/`.**
  - `go.dev/doc/modules/layout` (which says it provides "some guidelines"):
    "Server projects typically won’t have packages for export, since a server
    is usually a self-contained binary (or a group of binaries)."; "it’s
    recommended to keep the Go packages implementing the server’s logic in
    the internal directory."
  - No second source was found.
- **Keep all Go commands together in `cmd/`.**
  - `go.dev/doc/modules/layout`: "it’s a good idea to keep all Go commands
    together in a cmd directory".
  - No second source was found.
- **Aim for a useful zero value, and document it when it isn't obvious.**
  - `go.dev/doc/effective_go`: "it's helpful to arrange when designing your
    data structures that the zero value of each type can be used without
    further initialization".
  - `go.dev/doc/comment`: "Go types should also aim to make the zero value
    have a useful meaning. If it isn’t obvious, that meaning should be
    documented."
- **Give every exported name a doc comment that begins with that name.**
  - `go.dev/wiki/CodeReviewComments`: "Comments should begin with the name of
    the thing being described and end in a period".
  - `go.dev/doc/comment`: "Every exported (capitalized) name should have a
    doc comment."
- **Begin a package comment's first sentence with `Package <name>`.**
  - `go.dev/doc/comment`: "the first sentence begins with “Package ”."
- **A paragraph starting `Deprecated:` marks an identifier as deprecated.**
  - `go.dev/doc/comment`: "Paragraphs starting with Deprecated: are treated
    as deprecation notices. Some tools will warn when deprecated identifiers
    are used."
- **Expect a type to be safe for only one goroutine at a time**
  - `go.dev/doc/comment`: "By default, programmers should expect that a type
    is safe for use only by a single goroutine at a time. If a type provides
    stronger guarantees, the doc comment should state them."
- **Don't discard an error with `_`.**
  - `go.dev/wiki/CodeReviewComments`: "Do not discard errors using _
    variables."
- **Don't use `panic` for normal error handling**
  - `go.dev/wiki/CodeReviewComments`: "Don’t use panic for normal error
    handling. Use error and multiple return values."
- **Error strings should not be capitalized (unless beginning with proper
  nouns or acronyms) or end with punctuation**
  - `go.dev/wiki/CodeReviewComments`: "Error strings should not be
    capitalized (unless beginning with proper nouns or acronyms) or end with
    punctuation, since they are usually printed following other context."
- **Try to keep the normal code path at minimal indentation**
  - `go.dev/wiki/CodeReviewComments`: "Try to keep the normal code path at a
    minimal indentation, and indent the error handling, dealing with it
    first."
- **Wrap an error with `%w` to expose it to callers; don't wrap when that
  would expose implementation details.**
  - `go.dev/blog/go1.13-errors`: "Wrap an error to expose it to callers. Do
    not wrap an error when doing so would expose implementation details."
    - Sub-bullet "Which to do depends on context": "There is no single answer
      to this question; it depends on the context in which the new error is
      created."
    - Sub-bullet "`%w` is otherwise identical to `%v`": "In all other ways,
      %w is identical to %v."
  - Corroboration only: `google.github.io/styleguide/go/best-practices`:
    "it's often better to translate domain-specific errors into a
    standardized error space (e.g., gRPC status codes) rather than simply
    wrapping the raw underlying error with %w." This corroborates "don't wrap
    when that would expose implementation details".
- **`errors.Is` and `errors.As` are usually better than calling `Unwrap` by
  hand**
  - `go.dev/blog/go1.13-errors`: "It is usually better to use errors.Is or
    errors.As, however, since these functions will examine the entire chain
    in a single call." The sentence follows the page's description of the
    `Unwrap` function, so the rule contrasts `errors.Is`/`errors.As` with
    calling `Unwrap` by hand.
  - Second source: `pkg.go.dev/errors`: "Unwrap only calls a method of the
    form "Unwrap() error". In particular Unwrap does not unwrap errors
    returned by Join." This is a second reason, beyond the single call, to
    prefer `Is`/`As`.
  - Corroboration only: `google.github.io/styleguide/go/best-practices`:
    "(Note: errors.Unwrap is generally not recommended here as it doesn't
    handle multi-errors)".
- **For most uses, prefer `errors.AsType` to `errors.As` (Go 1.26+).**
  - `pkg.go.dev/errors` (rendered go1.27.4, `AsType` marked "added in
    go1.26.0"): "For most uses, prefer AsType. As is equivalent to AsType but
    sets its target argument rather than returning the matching error and
    doesn't require its target argument to implement error."
- **Interfaces generally belong in the package that uses them**
  - `go.dev/wiki/CodeReviewComments`: "Go interfaces generally belong in the
    package that uses values of the interface type, not the package that
    implements those values. The implementing package should return concrete
    (usually pointer or struct) types: that way, new methods can be added to
    implementations without requiring extensive refactoring."
- **Don't define an interface on the implementor side "for mocking".**
  - `go.dev/wiki/CodeReviewComments`: "Do not define interfaces on the
    implementor side of an API “for mocking”; instead, design the API so that
    it can be tested using the public API of the real implementation."
- **Don't define an interface before it is used.**
  - `go.dev/wiki/CodeReviewComments`: "Do not define interfaces before they
    are used".
- **Pass `context.Context` as the first parameter, typically named `ctx`;
  don't store it in a struct.**
  - `pkg.go.dev/context`: "Do not store Contexts inside a struct type;
    instead, pass a Context explicitly to each function that needs it."; "The
    Context should be the first parameter, typically named ctx".
  - `go.dev/wiki/CodeReviewComments` agrees: "Most functions that use a
    Context should accept it as their first parameter".
  - Second source: `go.dev/blog/context` (29 July 2014): "At Google, we
    require that Go programmers pass a Context parameter as the first
    argument to every function on the call path between incoming and
    outgoing requests."
  - `go.dev/blog/context-and-structs` (Go 1.7+ `context`):
    - Sub-bullet "A stored context obscures lifetime from callers": "when you
      store the context in a struct, you obscure lifetime to the callers".
    - Sub-bullet "For an API that predates `context`": "The duplicate
      approach should be preferred over the context-in-struct". The page
      defines the duplicate approach as "duplicating functions, with
      duplicates accepting context.Context and having Context as their
      function name suffix".
    - Sub-bullet "Duplicating a large API can be infeasible": "in some cases
      it’s impractical: for example, if your API exposes a large number of
      functions, then duplicating them all might be infeasible."
- **Call `cancel` as soon as the operations running in the context
  complete**
  - `pkg.go.dev/context`: "Canceling this context releases resources
    associated with it, so code should call cancel as soon as the operations
    running in this Context complete." The sentence appears under
    `WithCancel`, `WithDeadline`, and `WithTimeout`, and the `WithTimeout`
    example uses `defer cancel()`.
  - Second source: `go.dev/blog/context`: its example reads
    `defer cancel() // Cancel ctx as soon as handleSearch returns.`
- **Make it clear when, or whether, each goroutine exits.**
  - `go.dev/wiki/CodeReviewComments`: "When you spawn goroutines, make it
    clear when - or whether - they exit."; "Goroutines can leak by blocking
    on channel sends or receives: the garbage collector will not terminate a
    goroutine even if the channels it is blocked on are unreachable."
  - `go.dev/blog/pipelines` (the post is from 2014 and predates `context`):
    "Goroutines are not garbage collected; they must exit on their own."
    - Sub-bullet "Closing a done channel can unblock all the senders": "main
      can unblock all the senders simply by closing the done channel."
  - `go.dev/blog/context`:
    - Sub-bullet "When a request is canceled or times out": "When a request
      is canceled or times out, all the goroutines working on that request
      should exit quickly so the system can reclaim any resources they are
      using."
- **Close a channel only after every send to it is done.**
  - `go.dev/blog/pipelines`: "Sends on a closed channel panic, so it’s
    important to ensure all sends are done before calling close."
- **A program that modifies data being simultaneously accessed by multiple
  goroutines must serialize that access**
  - `go.dev/ref/mem` (version of June 6, 2022): "Programs that modify data
    being simultaneously accessed by multiple goroutines must serialize such
    access."; "To serialize access, protect the data with channel operations
    or other synchronization primitives such as those in the `sync` and
    `sync/atomic` packages."
  - `go.dev/doc/articles/race_detector`: "Concurrent reads and writes of the
    same map are not safe".
- **Use the race detector (`go test -race`).**
  - `go.dev/doc/articles/race_detector`: "To use it, add the -race flag to
    the go command" (its usage list includes `go test -race mypkg`); "The
    race detector only finds races that happen at runtime, so it can't find
    races in code paths that are not executed."
  - `go.dev/doc/security/best-practices`, under the heading "Check for race
    conditions with Go’s race detector": "Identify potential race conditions
    in your Go code using the built-in race detector, which can help you
    ensure the safety and reliability of your concurrent programs."
- **`log/slog` brings structured logging to the standard library (Go
  1.21+).**
  - `go.dev/blog/slog` (22 August 2023): "The new log/slog package in Go 1.21
    brings structured logging to the standard library."; "We added a vet
    check to catch common mistakes, but did not change the design."; "By
    early July, the log/slog package implementation was complete, along with
    the testing/slogtest package for verifying handlers and the vet check for
    correct usage of alternating keys and values."
- **Use table-driven tests when many cases share similar testing logic.**
  - `go.dev/wiki/TestComments`: "Table-driven tests should be used whenever
    many different test cases can be tested using similar testing logic"
    - Sub-bullet "Don't use a case's index": "Do not use the index of the
      test in the test table as a substitute for naming your tests or
      printing the inputs."
  - Second source: `go.dev/blog/subtests` (3 October 2016, Go 1.7): "This
    approach, commonly referred to as table-driven tests, reduces the amount
    of repetitive code compared to repeating the same code for each test and
    makes it straightforward to add more test cases."
- **Avoid assert libraries.**
  - `go.dev/wiki/TestComments`: "Avoid the use of ‘assert’ libraries to help
    your tests."
    - Sub-bullet "Prefer `t.Error` over `t.Fatal`": "prefer calling t.Error
      over t.Fatal."; "t.Fatal is usually only appropriate when some piece of
      test setup fails, without which you cannot run the test at all."
    - Sub-bullet "Compare with `cmp.Equal`/`cmp.Diff`": "Use cmp.Equal for
      equality comparison and cmp.Diff to obtain a human-readable diff
      between objects. Although the cmp package is not part of the Go
      standard library, it is maintained by the Go team". The `cmp` import
      path is `github.com/google/go-cmp/cmp`, per its `pkg.go.dev` page
      title.
  - `go.dev/wiki/TableDrivenTests`: "A t.Errorf call is not an assertion."
- **In most tests, failure messages should include the function name and,
  when they are short, the inputs.**
  - `go.dev/wiki/TestComments`: "In most tests, failure messages should
    include the name of the function that failed"; "In most tests, your test
    failure messages should include the function inputs if they are short."
    - Sub-bullets "Print the actual value before the expected one" and "A
      usual format is": "Test outputs should output the actual value that the
      function returned before printing the value that was expected. A usual
      format for printing test outputs is “YourFunc(%v) = %v, want %v”."
- **Call `t.Helper()` in a test helper that takes a `*testing.T`**
  - `go.dev/wiki/TestComments`: "If you pass a *testing.T, call t.Helper to
    attribute failures in the test helper to the line where the helper is
    called."
    - Sub-bullet "Don't use it to implement assert libraries": "t.Helper
      should not be used to implement assert libraries."
- **Call `t.FailNow` and `t.Fatal` only from the goroutine running the
  test.**
  - `pkg.go.dev/testing`: "FailNow must be called from the goroutine running
    the test or benchmark function, not from other goroutines created during
    the test. Calling FailNow does not stop those other goroutines."; "Fatal
    is equivalent to Log followed by FailNow." That equivalence carries the
    FailNow constraint over to `t.Fatal`.
  - Corroboration only: `google.github.io/styleguide/go/best-practices`: "it
    is incorrect to call t.FailNow, t.Fatal, etc. from any goroutine but the
    one running the Test function (or the subtest)."
- **`t.Cleanup` registers a function to run when the test and its subtests
  complete.**
  - `pkg.go.dev/testing` (rendered go1.27.4): "Cleanup registers a function
    to be called when the test (or subtest) and all its subtests complete."
  - No second source was found.
- **`t.TempDir` returns a temporary directory**
  - `pkg.go.dev/testing` (rendered go1.27.4): "TempDir returns a temporary
    directory for the test to use. The directory is automatically removed
    when the test and all its subtests complete."
  - No second source was found.
- **`t.Setenv` restores the environment variable afterwards.**
  - `pkg.go.dev/testing` (rendered go1.27.4), `T.Setenv`: "Setenv calls
    os.Setenv(key, value) and uses Cleanup to restore the environment
    variable to its original value after the test. Because Setenv affects
    the whole process, it cannot be used in parallel tests or tests with
    parallel ancestors."
  - No second source was found.
- **Loop variables are per-iteration from Go 1.22**
  - `go.dev/wiki/TableDrivenTests`: its code comment "test := test // NOTE:
    uncomment for Go < 1.22" marks the per-iteration loop-variable change.
  - `go.dev/doc/go1.22`: "In Go 1.22, each iteration of the loop creates
    new variables, to avoid accidental sharing bugs." The release notes
    don't state the `go.mod` condition outright. The bullet's "`go` line
    1.22 or later" is an inference from `go.dev/ref/mod`, whose
    compiler-rejects clause is quoted under **The `go` directive is a
    mandatory minimum since Go 1.21**.
  - Second source: `go.dev/blog/subtests`: "Note that we need to capture the
    range variable to ensure that tc gets bound to the correct instance."
- **New benchmarks should prefer `B.Loop` (Go 1.24+).**
  - `pkg.go.dev/testing` (rendered go1.27.4): "New benchmarks should prefer
    using B.Loop, which is more robust and more efficient." (`B.Loop` is
    marked "added in go1.24.0").
  - No second source was found.
- **Consider fuzzing**
  - `go.dev/doc/security/best-practices`: "Fuzzing can often reach edge cases
    that programmers miss, or deem too improbable to test."
- **Include `go.mod` and `go.sum` in the repository.**
  - `go.dev/doc/modules/managing-dependencies`: "Include the go.mod and
    go.sum files in your repository with your code."
- **`go mod tidy` adds missing modules and removes unused ones.**
  - `go.dev/doc/modules/managing-dependencies`: "To keep your managed
    dependency set tidy, use the go mod tidy command. Using the set of
    packages imported in your code, this command edits your go.mod file to
    add modules that are necessary but missing. It also removes unused
    modules that don’t provide any relevant packages."
- **`replace` points Go tools at a local copy or fork of a required
  module.**
  - `go.dev/doc/modules/managing-dependencies`: "To tell Go commands to use
    the local copy of the module’s code, use the replace directive in your
    go.mod file to replace the module path given in a require directive.";
    "You do this by using a replace directive in your go.mod file to replace
    the external module’s original module path with a path to the fork in
    your repository."
    - Sub-bullet "Go tools don't authenticate external modules it replaces":
      "When you use the replace directive, Go tools don’t authenticate
      external modules".
  - `go.dev/ref/mod`:
    - Sub-bullet "It applies only in the main module's `go.mod`": "replace
      directives only apply in the main module’s go.mod file and are ignored
      in other modules."
  - No second source was found for the "ignored in other modules" claim.
- **The `go` directive is a mandatory minimum since Go 1.21**
  - `go.dev/ref/mod`: "The go directive sets the minimum version of Go
    required to use this module. Before Go 1.21, the directive was advisory
    only; now it is a mandatory requirement". Compiler-rejects clause: "the
    compiler rejects use of language features introduced after the version
    specified by the `go` directive."
  - No second source was found. `go.dev/doc/modules/gomod-ref` repeats
    `go.dev/ref/mod`'s wording for the `go` directive, so it does not count
    as independent.
- **`govulncheck` scans code for vulnerabilities.**
  - `go.dev/doc/security/best-practices`: "You can use govulncheck, backed by
    the Go vulnerability database, to scan your code for vulnerabilities"
- **`go vet ./...` flags potential issues in your source code.**
  - `go.dev/doc/security/best-practices`: "Go’s vet command is designed to
    analyze your source code and flag potential issues that might not
    necessarily be syntax errors, but could lead to problems during
    runtime."; "To run go vet for a specified project, run: go vet ./..."
- **Update to the latest minor Go version**
  - `go.dev/doc/security/best-practices`: "Be sure to update to the latest
    minor Go version to ensure you have the latest security fixes."
- **Each major Go release is supported until two newer major releases
  exist.**
  - `go.dev/doc/devel/release#policy`: "Each major Go release is supported
    until there are two newer major releases."
- **A module's major version number signals backward-incompatible public API
  changes.**
  - `go.dev/doc/modules/version-numbers`: "Signals backward-incompatible
    public API changes. This release carries no guarantee that it will be
    backward compatible with preceding major versions." (describing the major
    version number)
- **As a best practice, let Go tools generate pseudo-versions rather than
  writing your own.**
  - `go.dev/doc/modules/version-numbers`: "As a best practice, always allow
    Go tools to generate the pseudo-version number rather than creating your
    own."
- **A tool dependency can be added with `go get -tool` (Go 1.24+)**
  - `go.dev/doc/modules/managing-dependencies`: "In Go 1.24 and above, you
    can add a tool dependency with: $ go get -tool
    golang.org/x/tools/cmd/stringer This will add a tool directive to your
    go.mod file".
- **Google's Go style guide, as corroboration only.**
  - `google.github.io/styleguide/go/decisions` ("normative but not
    canonical") and `google.github.io/styleguide/go/best-practices` were
    fetched and searched in full. They are scoped to Google's own codebase,
    so no bullet rests on them alone.
  - The two Google pages agree with these rule bullets:
    - package names
    - getters
    - initialisms
    - receivers
    - error strings
    - discarding errors with `_`
    - indent error flow
    - consumer-defined interfaces
    - no interface "for mocking"
    - `ctx` first and not in a struct
    - goroutine lifetimes
    - assert libraries
    - `t.Error` over `t.Fatal`
    - `cmp`
    - failure messages
    - `t.Helper`
  - Google's wording for `cmp`, failure messages and `t.Helper` is
    near-identical to `go.dev/wiki/TestComments`, so that wording does not
    count as independent there.
  - Where Google adds an exception the rule does not state:
    - Getters: "unless the underlying concept uses the word "get" (e.g. an
      HTTP GET)".
    - Error strings: "unless beginning with an exported name, a proper noun
      or an acronym".
    - `ctx`: "The one exception is for methods whose signature must match an
      interface in the standard library or in a third party library outside
      Google's control."
    - Interfaces: "The producer package may export the interface if the
      interface is the product (a common protocol)".

    The first-party sources behind the rule state no such exception. The
    interfaces bullet already says "generally".
  - Not adopted, Google-only: "Do not attempt to distinguish errors based on
    their string form." (Best Practices). No first-party page states it.

## `paths:` glob-dialect conventions

Source for `claude/.claude/rules/rule-authoring-conventions.md`. Verified
against `code.claude.com/docs/en/memory` § "Path-specific rules", fetched
2026-09-03. Single-sourced deliberately, not by omission: the `paths:`
glob dialect is Claude Code's own closed-source, single-vendor behavior,
with no second independent first-tier origin (spec, standards body, or
competing implementation) to triangulate against.

- **Brace expansion** — "You can specify multiple patterns and use brace
  expansion to match multiple extensions in one pattern"; `src/*.{ts,tsx}`
  expands to two patterns.
- **Brace-expansion budget** — a rule's whole `paths` list shares a budget
  of 1,000 expanded patterns and 4 MiB: "Claude Code uses any pattern that
  would exceed the budget unexpanded, and its literal braces match no
  files."
- **Malformed bracket expression** — "A pattern with a `[` that can't be
  read as a bracket expression, such as `photos [2024/**`, is invalid: it
  matches nothing, and the rule's other patterns keep working."
- **No `paths:` key** — the rule loads unconditionally at launch, "with the
  same priority as `.claude/CLAUDE.md`."
- **Zero-segment `**/` match — established by measurement, not by this
  source.** A `**/`-led pattern also matches a root-level file. Confirmed
  in `-p` sessions by five hook-instrumented trials, and in one
  interactive session by the harness's own load notice. See
  `docs/case-studies/claude-md-glob-zero-segment.md` for the full trial
  record.
- **`?` support, leading-`/` anchoring, and trailing-`/` semantics are not
  stated at this source** — recorded as `[unverified]` in the rule body
  (`rule-authoring-conventions.md`) rather than restated or inferred here.
- **One intermediate segment is still unmeasured.** The trials above cover
  zero and three intermediate segments, so whether `**/CLAUDE.md` subsumes
  `**/.claude/CLAUDE.md` is open. `claude-md-conventions.md` keeps both
  forms for that reason, not by oversight. A depth-1 trial on the same
  instrument would settle it.

## Python environment conventions

Source for `claude/.claude/rules/python-environment-conventions.md`. PEP
668 and the CPython `venv` reference fetched 2026-09-04 against
`peps.python.org` and `docs.python.org`; re-verify by 2026-12-04.
Triangulated against a second, independent first-tier origin per
`verify-sources`: PEP 668 (spec), CPython's `venv`/`ensurepip` docs
(implementation docs), and the PyPA Python Packaging User Guide.

- **`EXTERNALLY-MANAGED` marker and error condition** —
  [PEP 668](https://peps.python.org/pep-0668/):
  > Before a Python-specific package installer (that is, a tool such as pip
  > - not an external tool such as apt) installs a package into a certain
  > Python context, it should make the following checks by default:
  > 1. Is it running outside of a virtual environment? It can determine
  > this by whether `sys.prefix == sys.base_prefix` (but see Backwards
  > Compatibility).
  > 2. Is there an `EXTERNALLY-MANAGED` file in the directory identified by
  > `sysconfig.get_path("stdlib", sysconfig.get_default_scheme())`?
  >
  > If both of these conditions are true, the installer should exit with
  > an error message indicating that package installation into this Python
  > interpreter's directory are disabled outside of a virtual environment.

- **`--break-system-packages` is an intentionally risky override, not the
  fix** — [PEP 668](https://peps.python.org/pep-0668/):
  > The installer should have a way for the user to override these rules,
  > such as a command-line flag `--break-system-packages`. This option
  > should not be enabled by default and should carry some connotation
  > that its use is risky.

- **`python -m venv` usage** —
  [CPython `venv` reference](https://docs.python.org/3/library/venv.html):
  > Virtual environments are created by executing the `venv` module:
  > `python -m venv /path/to/new/virtual/environment` ... It also creates
  > a `bin` (or `Scripts` on Windows) subdirectory containing a copy or
  > symlink of the Python executable ...

- **`ensurepip` bootstraps pip into the venv** —
  [CPython `venv` reference](https://docs.python.org/3/library/venv.html):
  > Unless the `--without-pip` option is given, `ensurepip` will be
  > invoked to bootstrap `pip` into the virtual environment.

- **`ensurepip` can be absent — general fact only, not the exit-0-no-pip
  mechanic.** CPython's docs establish that `ensurepip` is optional and
  can be missing —
  [`ensurepip` reference](https://docs.python.org/3/library/ensurepip.html):
  > This is an optional module. If it is missing from your copy of
  > CPython, look for documentation from your distributor...
  They do not state, in these terms, that `python3 -m venv` can exit 0 and
  produce no pip on a distro that splits `python3-venv`/`ensurepip` into a
  separate package — the rule body grounds that specific mechanic in this
  repo's own working guard, the ensurepip guard in Step 5 of `install-dev.sh`, not in these docs.

- **Recommends a virtual environment over a system-wide install** — [PyPA
  Python Packaging User Guide, "Installing packages using pip and virtual
  environments"](https://packaging.python.org/en/latest/guides/installing-using-pip-and-virtual-environments/):
  > It is recommended to use a virtual environment when working with third
  > party packages. ... venv (for Python 3) allows you to manage separate
  > package installations for different projects.
  The same page uses `python3 -m pip install --upgrade pip` with no
  explicit rationale stated for the `-m` form there.

- **`python -m pip`'s own stated rationale is interpreter-pinning for a
  PATH-ambiguous `pip`, which doesn't apply to `<venv>/bin/pip`** — [pip
  user guide, "Running pip"](https://pip.pypa.io/en/stable/user_guide/),
  fetched 2026-09-04:
  > `python -m pip` executes pip using the Python interpreter you
  > specified as python. So `/usr/bin/python3.7 -m pip` means you are
  > executing pip for your interpreter located at `/usr/bin/python3.7`.
  An explicit `<venv>/bin/pip` path is already a venv-local executable,
  not a PATH-resolved `pip` — it is unambiguously interpreter-pinned by
  construction, so the ambiguity this quote solves doesn't apply there.
  This reasoning about `<venv>/bin/pip` is the rule body's own, not
  attributed to PyPA or pip's docs.
