![pre-commit-hooks logo](../artwork/logo.png)

Handy Git hooks to integrate with [pre-commit](http://pre-commit.com/) framework.

---

<!--TOC-->

* [« Main README](../README.md)

- [Configure pre-commit](../README.md#configure-pre-commit)
- [Two ways to invoke pre-commit](../README.md#two-ways-to-invoke-pre-commit)
- **Available hooks**
  - [branch-name](branch-name.md)
  - [checkstyle-jar](checkstyle-jar.md)
  - [commit-msg](commit-msg.md)
  - [composer-lock-in-sync](composer-lock-in-sync.md)
  - [end-of-file](end-of-file.md)
  - [no-ai-slop](no-ai-slop.md)
  - **require-braces**
  - [trailing-whitespaces](trailing-whitespaces.md)

<!--TOC-->

## Summary ##

* Hook ID: `require-braces`

## Description ##

Ensures each `if`, `else`, `for`, `while` and `do` of your QML and JavaScript files has braces
around its body, also when that body is a single line. `qmlformat` does not add them, so a
brace-less body survives formatting. For C++, `clang-format` does the same job with its
`InsertBraces` option.

The hook reads the code as tokens (names, strings, numbers, comments and signs). It does **not**
run the code, so it is safe on any file.

A statement the hook cannot change safely is reported but left alone, with the reason. This happens
when the body starts with `do`, `switch`, `try`, `function`, `class`, `else`, `case` or `default`:
wrapping those correctly is a judgement call, so it is work for a person.

Run `qmlformat` **after** this hook, to put the new braces of a QML file in the QML style.

By default the hook runs on files matching `\.(qml|js)$`.

## Arguments ##

* `--fix` if used, hook will add the missing braces in-place. Supported values are `yes` and `no` (
  default).

## Examples ##

### Detect only ###

```yaml
- repo: https://github.com/MarcinOrlowski/pre-commit-hooks
  rev: main
  hooks:
    - id: require-braces
```

### Fix in place ###

```yaml
- repo: https://github.com/MarcinOrlowski/pre-commit-hooks
  rev: main
  hooks:
    - id: require-braces
      args: [ '--fix=yes' ]
```

### QML only, and format afterwards ###

`qmlformat` comes with Qt. On Ubuntu it is in the `qt6-declarative-dev-tools` package. Order
matters: the braces must exist before `qmlformat` runs.

```yaml
- repo: https://github.com/MarcinOrlowski/pre-commit-hooks
  rev: main
  hooks:
    - id: require-braces
      args: [ '--fix=yes' ]
      files: '\.qml$'

- repo: local
  hooks:
    - id: qmlformat
      name: QML format
      entry: /usr/lib/qt6/bin/qmlformat --inplace
      language: system
      files: '\.qml$'
```

## What users see ##

Without `--fix=yes`, each statement is reported and the commit is blocked:

```
src/ui/Main.qml:14: "if" has no braces around its body
src/ui/Main.qml:16: "else" has no braces around its body
```

With `--fix=yes`, this source:

```qml
if (a > 1)
    console.log("one")
else
    console.log("two")
```

becomes:

```qml
if (a > 1) {
    console.log("one")
} else {
    console.log("two")
}
```

The hook then reports the file and fails, the same way `trailing-whitespaces` does, so you can
review the change and stage it:

```
Fixed src/ui/Main.qml
```

A body it must leave alone reads:

```
src/ui/Main.qml:22: "if" has no braces around its body, and it cannot get them here (the body starts with "switch"): add them by hand
```

## Exit codes ##

* `0` - every statement has braces.
* `1` - at least one statement has no braces (or the hook added them, or a file could not be read
  or parsed).
* `10` - invalid `--fix` value.
