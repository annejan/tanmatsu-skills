---
type: llm
---
PASS if the steps claim the badge before any badgelink command (the tanmatsu MCP server's badge_claim, or asking every other session and waiting for their answers), name the game's own SD folder (for example sd_folders /sd/mygame) and write only there, install over badgelink with a check that the app fits first (appfs_install, or appfs-fit.sh before make install), and release the badge afterwards. FAIL if it uploads without a claim or an ask, writes outside its own SD folder, or flashes over serial.
