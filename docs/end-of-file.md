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
  - **end-of-file**
  - [no-ai-slop](no-ai-slop.md)
  - [require-braces](require-braces.md)
  - [trailing-whitespaces](trailing-whitespaces.md)

<!--TOC-->

## Summary ##

* Hook ID: `end-of-file`

## Description ##

Makes sure files end in a newline and only a newline.

## Arguments ##

* `--fix` if used, hook will correct invalid files in-place. Supported values are `yes` and `no` (
  default).

## Examples ##

```yaml
- repo: https://github.com/MarcinOrlowski/pre-commit-hooks
  rev: main
  hooks:
    - id: end-of-file
      # We do not want binary files to be touched
      exclude_types: [ 'xml','png','jpeg','svg' ]
      args: [ '--fix=yes' ]
```

