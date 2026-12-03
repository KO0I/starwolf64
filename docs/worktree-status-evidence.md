# Worktree status evidence

The status command consumes records produced by an external verification workflow. It never runs the recorded command or writes a verification record. A matching record establishes that the declared source scope, artifact, and report still match the recorded hashes. It does not independently prove that the declared test or build ran.

## Source snapshots

`./tools/worktree-status --snapshot TARGET` emits JSON to stdout. A snapshot identifies the target, branch, source commit, dirty state, check definitions, and the contents of configured input paths. The input manifest detects content changes even when HEAD and the dirty flag stay the same.

A snapshot covers the registry's declared inputs. Files outside that scope, compiler versions, environment variables, and external services are not automatically captured. Input scopes need review before a receipt is used for release decisions.

A snapshot taken today cannot authenticate an old successful report. The verification producer must capture source identity around the actual run and retain the exact artifacts exercised. Concurrent editing is not an atomic filesystem snapshot.

## Verification records

Records live at `build/worktree-status/CHECK-ID.json` inside the inspected worktree. Each record names its target and check. It records the outcome, timestamp, command arguments, source snapshot, artifact hashes, and report hash. The [radio-color verifier](radio-color-verification.md) produces version 2 records automatically. Other checks can still consume version 1 external records.

The version 1 record has this shape. Placeholder strings describe values the producer supplies. `source` is the entire object returned by `--snapshot`, not only its fingerprint.

```json
{
  "version": 1,
  "target": "kropotkin",
  "check": "radio-colors",
  "result": "pass",
  "recorded_at": "UTC timestamp of the actual run",
  "command": ["actual executable", "actual arguments"],
  "source": {"entire snapshot object": "including its fingerprint"},
  "artifacts": [
    {"path": "build/rom/starwolf64.z64", "sha256": "64 hexadecimal characters"}
  ],
  "report": {
    "path": "build/radio-colors/rom/verification.json",
    "sha256": "64 hexadecimal characters"
  }
}
```

Artifact and report paths are relative to the inspected worktree. At least one artifact and one report are required. `result` is `pass` or `fail`. The producer must check that source snapshots before and after the run agree before recording a pass. Version 1 stores a single snapshot and cannot enforce that producer procedure.

The status command reports these evidence states.

| State | Meaning |
| --- | --- |
| `unverified` | No receipt exists. A legacy report can still be listed. |
| `invalid` | The receipt is malformed or its supplied source fingerprint is inconsistent. |
| `stale` | The declared source scope, source commit, dirty state, artifact, or report no longer matches, or the current input scope is incomplete. |
| `recorded-pass` | A producer recorded success and the declared inputs and outputs still match. |
| `recorded-fail` | A producer recorded failure and the declared inputs and outputs still match. |

An unrelated commit or a change in the worktree's overall dirty state also invalidates a receipt. This conservative policy favors rechecking over treating a different source checkout as the same run.

Legacy reports without a matching record remain unbound evidence. Their presence never changes a check to a recorded pass. The radio check currently discovers the existing native and ROM report paths. Portrait and HUD records have no assumed legacy report locations.

## Build provenance

Source identity and an artifact hash recorded at the same time do not prove that the artifact was built from that source. Both receipt versions report build provenance as `unknown`. Neither ingests or validates separate build receipts.

Keep the build command, build source snapshot, and output hashes with release artifacts. Keep the verification report and the hashes of artifacts actually tested with the verification record. This separates an old deployed build from changed source and from an unverified new build.

## Version 2 radio runs

Version 2 adds `run_id`, `started_at`, `finished_at`, `surface`, `campaign`, `artifact`, `native_build`, `exit_code`, `reason`, and `checker_report`. It retains `source`, `artifacts`, and `report`. `source_after`, `artifacts_after`, and `producer_after` must match their before-run counterparts for a pass. `producer` records the central verifier, status reader, shared validation code, checker, and runtime helper hashes. These paths are relative to the repository containing the status command. Artifact paths remain relative to the target worktree.

The result is `running`, `pass`, or `fail`. A running attempt and the latest failed attempt are nonpassing even when source or artifacts are unavailable. A pass requires complete matching snapshots, zero checker exit status, required runtime coverage, and current artifact, producer, and report hashes. A native receipt also becomes stale when the runtime's mod archive set changes.

The radio input scope can add target-specific paths through `inputs_by_target`. Snapshots bind the configured radio profile as well as all of the target's check definitions. Changing that configuration invalidates previous successes.

## Read-only boundaries

The command does not create evidence, update caches, refresh the Git index, run hooks, or execute commands found in JSON. Shell redirection in the examples writes the selected output file under the caller's control.

Reported hashes cover local bytes. The command does not authenticate a remote deployment or query a deployed browser page. Check the deployed artifact against its release provenance separately.
