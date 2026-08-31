# Verification Evidence

Verified on 2026-08-31 using Windows and Python 3.12.4.

## Clean Installation

The project was installed as a non-editable wheel into a new virtual
environment outside the repository:

```powershell
py -m venv <fresh-venv>
& "<fresh-venv>\Scripts\python.exe" -m pip install ".[dev]"
```

Observed result: `doorman-0.1.0` and `strands-agents-1.54.0` installed
successfully. The built wheel was 10,618 bytes with build SHA-256
`f0a2392cc06c5f23994dfdb43570523054f46c2d881fbd880c2a0e86c31637f9`.

## Tests

```powershell
& "<fresh-venv>\Scripts\python.exe" -m pytest -q --cov=doorman --cov-report=term
```

Observed result:

```text
13 passed in 1.59s
TOTAL 324 statements, 32 missed, 90% coverage
```

The suite includes a real Strands agent invocation that stops with
`stop_reason == "interrupt"`, resumes with an `interruptResponse`, executes the
approved tool, and ends with `stop_reason == "end_turn"`.

## Invoice Demo

```powershell
& "<fresh-venv>\Scripts\python.exe" "examples\invoice_agent\main.py" --auto
```

Observed result:

```text
invoice_001: processed
invoice_002: HUMAN_REQUIRED
invoice_003: processed
invoice_004: NEEDS_EVIDENCE
```

The `send_payment` attempt for `invoice_003` returned
`DENIED: insufficient authority`. Receipts were written to
`examples/invoice_agent/receipts/latest.json`.

## Source Hashes

| Artifact | SHA-256 |
|---|---|
| `src/doorman/gate.py` | `ceef01ee845a00ae765c73700a079913d5e9e5cc997735b235d1a4462c954d78` |
| `src/doorman/strands.py` | `3cac063df5b17e4ca19099f36c7a4be8f732dd71221d0e45d15f499baf0ac9a9` |
| `tests/test_core.py` | `2a297bd1e9bc0fb27096a805f9fba2374c35f2f7ce72cbb187fbcaaf00dd1b85` |
| `examples/invoice_agent/main.py` | `3503f500449491fda24d27a132eb314b5863c38b125d5923cd2ab505d749d36d` |
| `ARCHITECTURE.md` | `5591026515262c3b033c9b6d24f2ee2bd3190c91e9c746863457184a18fe1810` |

## Not Demonstrated

- Amazon Bedrock AgentCore deployment
- Public live application
- Public YouTube/Vimeo video
- Cross-platform execution beyond this Windows/Python environment
