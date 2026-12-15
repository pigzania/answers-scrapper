# Working with teammates and their AI agents

This repository extracts model answers from past exam papers. Keep shared decisions and handoffs in GitHub so a teammate can resume work from a fresh checkout and a new agent session.

## Before editing

- Read `README.md` and the issue or pull request for the task. Check `git status` and the current branch before editing so you can identify work already in progress.
- Use the issue for scope, ownership, and decisions. Use the pull request for implementation details, verification, and review. If another task overlaps, link it and coordinate who will edit the shared files.
- Work on a task branch for changes that need review. Keep the change focused and preserve local edits you did not make.

## When handing off

Put the handoff in the existing issue or pull request. Include links or identifiers that work outside your session. If a decision changes how the repository should be used or maintained, record it in the relevant tracked documentation as well.

```markdown
### Handoff

- Goal: What should work when the task is complete?
- Status: What is done, in progress, or blocked?
- Work: Branch, commit, or pull request, plus the relevant file paths.
- Verification: Commands run and results, or what still needs checking.
- Decisions and blockers: Choices the next person needs to know and questions that need an answer.
- Next step: The next concrete action and its owner, if assigned.
```

When picking up a handoff, check the linked branch or commit and the latest discussion before making changes. Update the same thread when the status or next step changes so teammates have one place to look.
