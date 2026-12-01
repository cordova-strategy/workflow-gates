---
paths:
  - "**/*.go"
  - "**/go.mod"
  - "**/go.work"
---

## Go conventions

`docs/rules-references.md` in the claude-config repo holds the sources and
verbatim quotes for the guidance below. Effective Go says it "is not
actively updated" and does not cover generics or modules. Check the
module's `go` directive before applying advice that names a Go version.

**Naming and layout**

- **Avoid meaningless package names** like `util`, `common`, `misc`, `api`,
  `types`, `interfaces`.
- **Package names are lowercase single words by convention,** with no need
  for underscores or mixedCaps.
- **Avoid package names that clients commonly use as variable names.** The
  buffered I/O package is `bufio`, not `buf`.
- **Identifiers need not repeat the package name.** `chubby.File`, not
  `chubby.ChubbyFile`.
- **Putting `Get` in a getter's name is neither idiomatic nor necessary.** A
  field `owner` gets the method `Owner`.
- **Initialisms keep one case:** `URL`/`url`, `ServeHTTP`, `appID`.
- **Receivers:**
  - Often a one- or two-letter abbreviation of the type suffices, and the
    name can be very short.
  - Be consistent across a type's methods.
  - Don't use `me`, `this`, or `self`.
  - Don't mix receiver types.
  - Use a pointer receiver when the struct contains a `sync.Mutex` or
    similar synchronizing field.
- **Put a server's logic packages in `internal/`.** The module layout guide
  (`go.dev/doc/modules/layout`) recommends it, since a server typically has
  no packages to export.
- **Keep all Go commands together in `cmd/`.** The module layout guide calls
  it a good idea.
- **Aim for a useful zero value, and document it when it isn't obvious.**
- **Give every exported name a doc comment that begins with that name.**
- **Begin a package comment's first sentence with `Package <name>`.**
- **A paragraph starting `Deprecated:` marks an identifier as deprecated.**
  Some tools warn when deprecated identifiers are used.
- **Expect a type to be safe for only one goroutine at a time** unless its
  doc comment says otherwise.

**Errors**

- **Don't discard an error with `_`.**
- **Don't use `panic` for normal error handling;** use `error` and multiple
  return values.
- **Error strings should not be capitalized (unless beginning with proper
  nouns or acronyms) or end with punctuation,** since they are usually
  printed following other context.
- **Try to keep the normal code path at minimal indentation:** handle the
  error first.
- **Wrap an error with `%w` to expose it to callers; don't wrap when that
  would expose implementation details.**
  - Which to do depends on context.
  - `%w` is otherwise identical to `%v`.
- **`errors.Is` and `errors.As` are usually better than calling `Unwrap` by
  hand,** since they examine the entire chain in a single call (Go 1.13+).
  `Unwrap` also does not unwrap errors returned by `errors.Join`.
- **For most uses, prefer `errors.AsType` to `errors.As` (Go 1.26+).** `As`
  sets its target argument, where `AsType` returns the matching error.

**Interfaces**

- **Interfaces generally belong in the package that uses them,** not the
  package that implements them. The implementing package should return
  concrete (usually pointer or struct) types.
- **Don't define an interface on the implementor side "for mocking".**
  Design the API so it can be tested through the real implementation's
  public API.
- **Don't define an interface before it is used.**

**Concurrency and context**

- **Pass `context.Context` as the first parameter, typically named `ctx`;
  don't store it in a struct.**
  - A stored context obscures lifetime from callers.
  - For an API that predates `context`, prefer a `…Context`-suffixed
    duplicate method over a struct field.
    - Duplicating a large API can be infeasible.
- **Call `cancel` as soon as the operations running in the context
  complete,** typically `defer cancel()` right after
  `WithCancel`/`WithTimeout`/`WithDeadline`.
- **Make it clear when, or whether, each goroutine exits.** Goroutines
  aren't garbage collected, so one blocked on a channel send or receive can
  leak.
  - Closing a done channel can unblock all the senders.
  - When a request is canceled or times out, the goroutines working on it
    should exit quickly.
- **Close a channel only after every send to it is done.** A send on a
  closed channel panics.
- **A program that modifies data being simultaneously accessed by multiple
  goroutines must serialize that access** with channels, `sync`, or
  `sync/atomic`. Concurrent reads and writes of the same map are not safe.
- **Use the race detector (`go test -race`).** It only finds races that
  happen at runtime, so it can't find races in code paths that are not
  executed.
- **`log/slog` brings structured logging to the standard library (Go
  1.21+).** A vet check covers the correct usage of its alternating keys and
  values.

**Testing**

- **Use table-driven tests when many cases share similar testing logic.**
  - Don't use a case's index as a substitute for naming it or printing its
    inputs.
- **Avoid assert libraries.**
  - Prefer `t.Error` over `t.Fatal`, which is usually appropriate only when
    test setup fails.
  - Compare with `cmp.Equal`/`cmp.Diff` from `github.com/google/go-cmp/cmp`,
    a package outside the standard library that the Go team maintains.
- **In most tests, failure messages should include the function name and,
  when they are short, the inputs.**
  - Print the actual value before the expected one.
  - A usual format is `YourFunc(%v) = %v, want %v`.
- **Call `t.Helper()` in a test helper that takes a `*testing.T`** so
  failures are attributed to the helper's call site.
  - Don't use it to implement assert libraries.
- **Call `t.FailNow` and `t.Fatal` only from the goroutine running the
  test.** `FailNow` does not stop goroutines the test created.
- **`t.Cleanup` registers a function to run when the test and its subtests
  complete.**
- **`t.TempDir` returns a temporary directory** that is removed when the
  test and its subtests complete.
- **`t.Setenv` restores the environment variable afterwards.** It cannot be
  used in parallel tests or tests with parallel ancestors.
- **Loop variables are per-iteration from Go 1.22** (module `go` line
  1.22 or later). Before that, copy the loop variable (`tc := tc`) ahead of
  a parallel subtest.
- **New benchmarks should prefer `B.Loop` (Go 1.24+).**
- **Consider fuzzing:** it can often reach edge cases that programmers miss.

**Modules and tooling**

- **Include `go.mod` and `go.sum` in the repository.**
- **`go mod tidy` adds missing modules and removes unused ones.**
- **`replace` points Go tools at a local copy or fork of a required
  module.**
  - It applies only in the main module's `go.mod` and is ignored in other
    modules.
  - Go tools don't authenticate external modules it replaces.
- **The `go` directive is a mandatory minimum since Go 1.21,** and the
  compiler rejects language features introduced after it.
- **`govulncheck` scans code for vulnerabilities.**
- **`go vet ./...` flags potential issues in your source code.**
- **Update to the latest minor Go version** for the latest security fixes.
- **Each major Go release is supported until two newer major releases
  exist.**
- **A module's major version number signals backward-incompatible public API
  changes.**
- **As a best practice, let Go tools generate pseudo-versions rather than
  writing your own.**
- **A tool dependency can be added with `go get -tool` (Go 1.24+),** which
  adds a `tool` directive to `go.mod`.
