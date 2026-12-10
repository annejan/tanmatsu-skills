---
name: harvest-lessons
description: Fold what Tanmatsu port and app sessions wrote in their NOTES.md "Lessons for the skill" sections into the tanmatsu and port-game skills. Use when asked to harvest lessons, when the weekly desktop notification says there are new lessons, or before a round of skill improvements.
---

# Harvest lessons into the skills

1. Run `tools/harvest-lessons.sh`. It prints the bullets not harvested yet,
   by project. "nothing new": stop.
2. Check each bullet against its source before writing it down: open the
   file at the line, or `git -C ~/Projects/<project> show <commit>`. A
   bullet without a source, or one the source does not support, does not go
   in; ask that project's session about it if it is running (ListAgents).
3. Put each checked fact in the file the bullet names, or a better one, in
   the style of the file around it: the fact, then its source in the
   repository-and-commit form the skills use, and "on the badge" only when
   the bullet says so. Cite only what a reader can open: a pushed commit
   of a public repository (`git branch -r --contains <commit>`). A NOTES.md
   that is gitignored, or a project with no remote, is not a source for
   others: cite the code it points to once that is pushed, or say
   "(<project> NOTES.md, not published)". Correct an older statement it contradicts rather than
   adding a second one.
4. Keep the skills short: a fact that only one project can use goes in
   `port-game/references/other-ports.md` as part of that project's row.
5. Run `python3 hooks/test_flash_guard.py` if the hook changed, and the
   evals (`claude plugin eval . --trust-plugin --no-publish`) if a SKILL.md
   description changed.
6. Commit with a message that names the projects and the lessons. Then run
   `tools/harvest-lessons.sh --mark`: it marks what step 1 printed, so
   bullets written since stay new. Ask the human before pushing.
