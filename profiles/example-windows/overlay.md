## Machine Profile: Example Windows (T3 Code)

This is a generic Windows T3 Code profile template. Keep personal machine details (repo lists, local paths, themes) out of the public repo by placing your own profile in `profiles.local/<name>/` (gitignored) or an external directory pointed to by `CENTAUR_PROFILES_DIR`, and setting `CENTAUR_PROFILE=<name>`.

- **User-visible endings:** end every user-visible change with one copy-paste PowerShell command (or T3 saved script name) and what to look for.
- **Worktrees & junctions:** never run PowerShell 5.1 `Remove-Item -Recurse` on worktrees or skill folders that contain directory junctions (it follows junctions and can wipe targets) — unlink junctions non-recursively first.
- **Workspace boundaries:** stay inside `{{WORKSPACE_ROOT}}` and `{{TOOLCHAINS_ROOT}}` unless the user explicitly asks otherwise.
- **T3 saved scripts:** plain PowerShell 7 only; never nest `powershell -Command "$var ..."`; test inside `pwsh -NoProfile -Command "& { ... }"` before saving.
