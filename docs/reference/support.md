---
description: What netfyr can query and change, and what to check before applying a plan.
---

# Current support

Use the Rust libraries to inspect a Linux network namespace and preview or
apply static policies. The command-line tool and dynamic providers are still in
development. The [state field reference](fields.md) identifies the core revision
for these guides.

## Library workflow

| Library | Purpose |
| --- | --- |
| `netfyr-engine` | Query the current network namespace and preview or apply static policies. |
| `netfyr-state` | Represent observed and desired state, decode YAML with schemas, and validate field values. |
| `netfyr-policy` | Load files or directories and separate static state from provider declarations. |
| `netfyr-reconcile` | Combine contributions for matching interfaces, plan changes, and report conflicts and the source of each change. |
| `netfyr-backend` | Query a Linux network namespace, preview explicit operations, and apply supported changes over netlink. |

### Use the engine

Open a backend with `NetlinkBackend::current()` and create the engine with
`netfyr_engine::Engine::new(&backend)`. Await each operation in that same
network namespace.

1. Call `query(&selector)` to get a structured observation and its YAML rendering. Use `Match::default()` to query all interfaces. Query does not load policy files.
2. Call `preview(&options)` to load policies, compare them with a fresh observation and validate the plan without writing. `diff` and `plan` are aliases for preview.
3. Inspect the report with `render_text()` or `render_json()`. Check removals, conflicts and backend diagnostics before calling `apply(&options)`.

`OperationOptions::default()` uses the [policy search path](../configuration/policies.md#policy-search-path)
and allows writes on apply. Set `policy_roots` to select different directories,
highest precedence first. Set `dry_run` to `true` to validate an apply without
writing. A selected [dynamic provider](../configuration/providers.md) stops
preview and apply before the engine queries the network.

Apply reloads policy files and plans again, so changes since preview can affect
the result. It provides no checkpoint or automatic rollback. Keep a separate
way to regain access when changing the interface that carries your connection.

For a single runtime change, see [partial updates](../configuration/reconciliation.md#partial-updates).

### Build a plan directly

If your application handles policy selection itself, call `produce()` on the
loaded policies. Give each static contribution a unique key and pass the
contributions to `reconcile()` with a backend observation. Review the plan and
call `dry_run(plan.diff())` before deciding whether to call `apply(plan.diff())`.

Build the library API reference with `make docs` in the
[core checkout](https://github.com/netfyr/netfyr). Open
`target/doc/netfyr_engine/index.html` and use the Crates sidebar to select a library.

## Supported changes

The current backend modifies existing Ethernet and veth interfaces. veth
interfaces use the device type `ethernet`.

| Operation | Support |
| --- | --- |
| Query interfaces and IPv4 addresses | Reads the selected network namespace. IPv4 inventories cover Ethernet and veth interfaces. The backend observes other interface types but cannot change them. Diagnostics identify incomplete information. |
| Set `mtu` | Supports values allowed by the schema, kernel and device. [Partial updates](../configuration/reconciliation.md#mtu-requirements) have additional restrictions. |
| Set `enabled` | Brings an interface administratively up or down. Bringing it up does not guarantee carrier or connectivity. |
| Add, remove, or replace IPv4 addresses | Supports explicit address operations, including lifetimes and ordered changes within address groups. |
| Set `ethernet.speed`, `ethernet.duplex`, or `ethernet.autoneg` | These are read-only observation fields. Policies cannot set them. |
| Create or remove interfaces | Not implemented. A policy can only configure an interface that already exists. |
| Configure routes, gateways, DNS, or IPv6 addresses | Not implemented. DHCPv6 and RA declarations do not enable IPv6 configuration. |

Check the backend's diagnostics before changing an MTU or bringing an interface
down. An MTU below 1280 disables IPv6 and removes its addresses. Bringing an
interface down removes its IPv4 routes and, unless `keep_addr_on_down` is set,
its IPv6 addresses. The kernel makes these changes even though the backend
cannot configure those routes or IPv6 addresses.

The [field reference](fields.md) tells you which fields a policy can set.
The backend must also support the device and the requested operation.

Each `NetlinkBackend` instance uses one network namespace. A regular query in
the current namespace needs no extra privilege. Entering another namespace
and applying changes require permission. You can use the library without a
netfyr daemon.

## Preview and apply

A dry run queries the network and checks each operation against the state the
preceding operations would leave behind, without making changes. It reports
which operations would write, be skipped, or fail. A later write can still fail,
including when the caller lacks permission to make the change.

Plans identify an interface by its namespace, index, and generation, along with
other observed identity fields. The backend rechecks that identity and the
expected state of each address group. If either has changed, query again and
rebuild the plan.

The apply report lists which operations succeeded, failed, or were skipped.
When an operation fails, the backend skips operations that depend on it and
continues with independent ones. It does not roll back changes already made.

Dropping an apply future requests cancellation. The backend checks for
cancellation before each write. A write already submitted to the kernel may
still take effect without a reported result. After an interruption or an
`OutcomeUnknown` result, query the network before retrying or undoing the change.
See [troubleshooting](../troubleshooting.md) for help with these reports and
other errors.
