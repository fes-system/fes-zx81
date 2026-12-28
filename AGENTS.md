# Working in fes-zx81

The shared rulebook is
[AGENTS.md in fes-system/fes](https://github.com/fes-system/fes/blob/main/AGENTS.md#pr-workflow-lanes-merge-gate-review-stacks-hil-ops):
lanes, merge gate, review, stacks and merge authority. It applies here, with
the differences below. PRs go into `main`. How fes builds this repository:
[native core repositories](https://github.com/fes-system/fes/blob/main/docs/native-core-repos.md).

## Handing a PR to Lander

Finish the `@codex review` cycle, mark the PR ready, add `lane:lander`, and
comment what was tested and what is left. Lander then reviews, tests and merges
it, the same as in fes. `lane:deano` keeps Lander off a PR.

## Merge gate here

- **CI:** `FES core CI` is green on the exact head. It assembles this
  repository into fes at `fes_ref` and runs the family's smoke simulations and
  Python tests. Quartus and nextpnr builds are not part of it; list any you ran.
- **HIL:** not owed on the PR. It is owed at the pin, where the nightly runs
  the core on a kit.

Never commit Sinclair or Timex ROM images or commercial software. The open ROMs
under `cores/fes-zx81/openrom*` are original code and are built from source.
