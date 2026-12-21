---
description: Write your first netfyr policy to select an interface and declare its network configuration.
---

# Write a policy

Use the [Rust engine](reference/support.md#use-the-engine) to preview these
policies, or load them with `netfyr-policy`. Saving a file alone does not
change the network. The command-line tool is still in development.

Save this example as `office.yaml` in a directory of its own.

```yaml
--8<-- "office.yaml"
```

`name` identifies the policy and `match.name` selects the interface. Replace `eth0`
with your interface name and `192.0.2.10/24` with your address and prefix.
The policy requests an enabled interface with a 1500-byte MTU.

Applying the [merged address list](configuration/ipv4.md#existing-addresses)
replaces the interface's existing IPv4 addresses. Include every address you want
to keep, or omit `ipv4.addresses` to leave addresses unchanged.

To preview just this policy, start with `OperationOptions::default()` and
set `options.policy_roots` to a list containing only that directory. Call
`preview(&options)` and check for address removals or an unmatched selector.

To set only the MTU, replace the example with `uplink.yaml`. Put configuration
fields beside `match` and omit fields you do not need to set.

```yaml
--8<-- "uplink.yaml"
```

This policy gets its name, `uplink`, from the filename. See
[policy files](configuration/policies.md) for multiple policies and other ways
to select an interface, and [reconciliation](configuration/reconciliation.md)
for what happens when several policies match.
