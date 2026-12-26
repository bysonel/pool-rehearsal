# Pool Rehearsal

Test a Hydrapool upgrade on disposable copies of a synthetic share ledger. The checks compare the HTTP health response, a worker's ability to receive a job, the amounts in that job and the result of restoring a backup.

## Run the checks

Use Python 3.12 or later with pip, curl, tar, shasum and Docker with Linux arm64 support. Run these commands from the directory containing this README.

```sh
cd pool-rehearsal
./prepare.sh
python3 -B test_policy.py
./rehearse.sh
./controls.sh
python3 -B compare.py .evidence/replay.jsonl
../historical/replay.sh
```

Setup downloads pinned releases, two block templates and Python packages. Docker may also download the image on first use. The test container has no external network access. It runs the release binaries against a local RPC stub. It never submits work or sends funds. Keep real pool data and credentials out of this directory.

## Read the results

The first suite checks 22 cases with Hydrapool 2.6.0 and 2.7.0. A successful suite run means the recorded behavior matched the test expectations, including expected failures. It does not authorize a deployment.

To inspect one case, run `python3 -B audit.py .evidence/replay.jsonl h49` from the pool-rehearsal directory. Exit code 1 is expected. The ledger still contains both contributors. The job assigns the entire amount to one. The test assumes that all work within seven days counts. The release stops at the first empty daily window. Use compare.py to see both interpretations. Neither establishes what a pool promised its users.

For the same_second case, the HTTP response is incomplete. The audit returns 2. Append `--offline` to use the official CLI export from a stopped copy of the store. With all 101 rows available the split matches and the audit returns 0.

The historical suite starts with 2.5.8. It tries the old configuration, the mode setting alone, explicit sync settings and the 2.7.0 example on separate copies. WAIT means the server logged a sync wait and refused the worker connection during the observation period. The suite also tries the old binary on the migrated store and on the original backup.

## Limits and license

The lab adjusts the difficulty of public Signet templates for a simulated testnet4 setup. It seeds synthetic rows directly in a temporary database. It does not test share acceptance, live mining or actual payouts. The proportional checks assume zero fees, integer splits and total share difficulty below 256.

Pool Rehearsal is licensed under Apache License 2.0. The [Hydrapool releases](https://github.com/256foundation/hydrapool/releases), [P2Poolv2 templates](https://github.com/p2poolv2/p2poolv2/tree/a7122aaff145d89aff5d70d956c644e42a435c04/p2poolv2_tests/test_data) and downloaded dependencies retain their own licenses.
