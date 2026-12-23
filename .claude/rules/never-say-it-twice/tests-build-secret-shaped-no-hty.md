---
paths:
  - "tests/**"
nsit-id: "tests-build-secret-shaped-no-hty"
who: "muhametkaqandolli"
when: "2026-12-23T15:07Z"
source: "file: tests/helpers.py"
anchors: "./check"
status: "active"
---

Tests build secret-shaped strings at runtime, so no file holds one.

Why: ./check fails on any file with a secret-shaped string.
