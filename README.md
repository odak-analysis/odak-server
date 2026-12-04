# odak-server

The central server of ODAK (Observe, Detect, Analyze, Know). It receives the aggregated numbers that the edge modules in the stores send, and it manages accounts and store links. It never receives video.

The [aggregate data format](docs/aggregate-format.md) describes what the edge sends to the server. Its [JSON Schema](schemas/aggregate-v1.schema.json) validates example payloads.

## Development setup

Use Python 3.13. From the repository root, create a virtual environment and activate it.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

On Linux or macOS:

```sh
python3.13 -m venv .venv
source .venv/bin/activate
```

Install the pinned dependencies and run the tests with the environment active.

```sh
python -m pip install -r requirements.lock
python -m pytest
```

### Add or update a dependency

1. Add or change the package in `pyproject.toml` with an exact version (`==`).
2. Regenerate `requirements.lock` with [uv](https://docs.astral.sh/uv/) (`python -m pip install uv`). The `--universal` option writes one lock for Windows, Linux and macOS.

   ```sh
   uv pip compile pyproject.toml --extra dev --universal --python 3.13 --output-file requirements.lock
   ```

3. Run the tests, and commit `pyproject.toml` and `requirements.lock` together.

## Related repositories

| Repository | Content |
|---|---|
| [`odak-edge`](https://github.com/odak-analysis/odak-edge) | In-store edge analysis module and setup tool |
| [`odak-dashboard`](https://github.com/odak-analysis/odak-dashboard) | Web dashboard |
| [`odak-docs`](https://github.com/odak-analysis/odak-docs) | Submitted project documents |

## Contributing

Branch, commit, pull request and review rules: https://github.com/odak-analysis/.github/blob/main/CONTRIBUTING.md
