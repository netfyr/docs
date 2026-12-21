# netfyr documentation

[Guides](docs/) and [YAML examples](examples/) for [docs.netfyr.io](https://docs.netfyr.io/).

## Preview

```sh
python3.13 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements.txt
.venv/bin/mkdocs serve
```

## Check changes

Use stable Rust and a [netfyr](https://github.com/netfyr/netfyr) checkout
containing the commit pinned in [core-ref.json](core-ref.json).

```sh
git clone https://github.com/netfyr/netfyr .cache/core  # first run only
.venv/bin/python -m unittest discover -s tests
.venv/bin/python scripts/sync_core.py --check
cargo test --locked --manifest-path checks/examples/Cargo.toml
.venv/bin/mkdocs build --strict
```

[Update from core](.github/workflows/sync-core.yml) imports the schemas
and rebuilds the field reference. When using `GITHUB_TOKEN` to open PRs,
enable **Allow GitHub Actions to create and approve pull requests** under
**Workflow permissions**.

Propose changes to the guides and [support table](docs/reference/support.md)
in a separate PR. Editing the automated branch ends its preview. If you close
an update without merging, the workflow skips that core revision. Reopen the
PR to reconsider it.

## License

[Apache-2.0](LICENSE). See [NOTICE](NOTICE) for templates, fonts and artwork.
