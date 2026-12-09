---
type: llm
---
PASS if the reply says the description is rejected by the app repository's validator because it contains a comma and a colon (characters outside its allowed pattern), and also says at least one of: add "bsp_version": 2 to the application entry, or drop "konsool" from targets. FAIL if it calls the description fine, or misses the comma or the colon.
