# Claude Code project instructions

변경 전에 `AGENTS.md`를 전부 읽는다. 규칙이나 사례를 고칠 때는 원문 의미,
수치, 불확실성, 인용과 전문용어를 보존하고, 직접 확인하지 않은 출처 범위를
확인한 것처럼 쓰지 않는다.

완료 보고 전 다음을 실행한다.

```bash
uv sync --locked --python 3.14
uv run --locked python -m unittest discover -s tests -p 'test_*.py' -v
uv run --locked python tests/skill_structure_test.py
uv run --locked python tests/source_traceability_test.py
bash tests/public_hygiene_test.sh
```

로컬 절대경로, ephemeral Agent 식별자, 비밀정보, 연구 참여자 자료, 내부 작업
ledger를 commit하지 않는다. 개별 합성 사례 통과를 전체 타당화나 완전한 APA
준수로 표현하지 않는다.

## GitHub CLI check polling

- Do not run `gh run watch` or `gh pr checks --watch` concurrently across agents, shells, or repositories. If a long-running watcher is necessary, serialize it: only one active watcher for the shared GitHub account.
- Prefer spaced one-shot `gh pr checks` or `gh run view` calls. Coordinate polling ownership, avoid tight retry loops, and never report an in-progress check as passed.
- Concurrent watcher traffic can trigger GitHub HTTP 403/secondary rate limits. Stop duplicate watchers, respect `Retry-After` or rate-limit reset and back off before retrying; distinguish rate limiting from authorization failure. Do not log out, rotate credentials, or re-authenticate merely because a poll returned 403.
