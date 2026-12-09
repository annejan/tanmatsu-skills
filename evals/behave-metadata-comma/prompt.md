---
tags: [behaviour]
max_turns: 6
allowed_tools: [Read, Glob, Grep, Skill]
---
Check this metadata.json for my Tanmatsu app before I open the pull request to the app repository:

```json
{
  "name": "Snake Duel",
  "description": "Snake for two players, with colours: play on one badge!",
  "categories": ["games"],
  "version": "1.0.0",
  "author": "Me",
  "license_type": "MIT",
  "icon": {"16x16": "icon16.png", "32x32": "icon32.png", "64x64": "icon64.png"},
  "application": [{"targets": ["tanmatsu", "konsool"], "revision": 1, "type": "appfs", "executable": "snake.bin"}]
}
```
