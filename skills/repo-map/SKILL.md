---
name: repo-map
description: Map a Python repo's layout and signatures without reading full source. Python only. Use for "repo structure", "describe this project", "where is X defined", or exploring unfamiliar Python code.
---

# Repo Map

Script: `~/.config/opencode/skills/repo-map/scripts/repo_map.py`

## Workflow

1. Pick the mode that matches the question:
   - **Layout** ("repo structure", "what folders exist", "describe the project"): run
     `~/.config/opencode/skills/repo-map/scripts/repo_map.py --tree src/` (or the package directory if there is no `src/`).
   - **Signatures** ("what does X take", "where is Y defined", "what does module Z expose"): run
     `~/.config/opencode/skills/repo-map/scripts/repo_map.py <subdir>`. Add `--include-private` only if internal helpers are needed.
2. If the output ends with `... (+N more lines`, do not treat it as complete. Rerun on a narrower subdirectory, such as `src/<package>/adapters`, or pass `--max-lines 800`.
3. Use the output to identify the exact 1–3 files relevant to the request (more only if the task spans several modules).
4. Read **only** those files in full before making edits. Avoid broad `grep` or recursive reads unless searching for non-Python assets (SQL, templates, configs).
5. If the script prints `No Python definitions found.` or `Path not found`, fall back to `find` or `ls` and say that the map was empty.
