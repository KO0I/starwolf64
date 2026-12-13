# Check Starwolf worktree drift

Run the report from the repository root.

```sh
./tools/worktree-status
```

Read the target's current branch and mapping before acting on a finding. The names `sargasso`, `voline`, `kropotkin`, and `malatesta` identify planned development efforts. Their initial mappings in [the registry](../tools/worktrees.json) are provisional. The command does not create or rename branches. In particular, the `malatesta` mapping does not establish that the existing multiplayer code builds as a couch co-op ROM.

Inspect one target or save the complete report for comparison.

```sh
./tools/worktree-status --target kropotkin
./tools/worktree-status --json > /tmp/starwolf-worktrees.json
```

Use strict mode when a script needs a nonzero exit for findings that need attention.

```sh
./tools/worktree-status --strict
```

The report only reads local files and Git metadata. It does not fetch, copy files, merge, build, or execute a check. Its history observations reflect local refs, not the latest remote state. Unregistered worktrees appear separately so an old experiment does not silently become one of the four active efforts.

## Follow a shared fix

1. Make the fix a focused commit, separate from experimental features.
2. Add its full commit ID, affected paths, and applicable targets to `shared_fixes` in the registry. Explain intentional exclusions in `notes`.
3. Integrate the fix into `starwolf/dev`.
4. Merge or selectively backport it into each applicable branch.
5. Run the behavior checks for each affected campaign and build target. For the supported reverse ROM radio check, follow [radio-color verification](radio-color-verification.md).
6. Record the run with source and artifact identity as described in [the evidence reference](worktree-status-evidence.md).
7. Run the status command again.

marain glyph support is native/WASM-only. Exclude it from ROM worktrees and ROM backports.

Treat history results as propagation clues. A commit can be present and later reverted. A copied or rewritten fix can work without sharing the original commit. Check affected dirty paths and runtime evidence before deciding that a fix is missing or correct.

Review possible overlaps before merging. The report combines paths changed since each target's merge base with the integration branch and paths with local edits. Two branches can touch the same file without conflicting. Changes in different files can still interact.

For the radio-color fix, keep the campaign distinction. The reversed campaign and OEM campaign have different allegiance policies. A selectable build needs both policies. Copying an entire radio source file from another worktree can erase that distinction.

## Maintain the registry

After you create or rename a branch, update its exact `branch` value in `tools/worktrees.json`. Set `mapping` to `current` once the assignment is settled. Keep `planned_branch` as the intended name until the transition is complete.

Add new shared fixes as they land. This registry is an explicit ledger. The command cannot infer that an arbitrary commit belongs in every target.

Before recording a check, expand its `inputs` and `inputs_by_target` to include the source, assets, build definitions, and verifier files that affect that result. Kropotkin's radio scope includes source, headers, portrait assets, and ROM patch helpers. Portrait and HUD scopes remain limited as described in the registry. A matching receipt is not whole-build validation.

Use `--repo PATH` to inspect another checkout of the same repository. Use `--registry PATH` to read a different registry. Use `--help` for the complete command interface.
