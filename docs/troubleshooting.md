---
description: Resolve netfyr policy validation errors, reconciliation diagnostics, and network backend failures.
---

# Troubleshooting

## Configuration errors

Validation errors identify the field and, for address lists, the entry that
failed. A file can have several errors at once.

| Problem | What to check |
| --- | --- |
| Unknown field | Check the spelling and location against the [field reference](reference/fields.md). Configuration fields belong directly beside `match`, not inside `state`. |
| Read-only field | Remove observation fields such as `carrier` from the policy. To select by driver or MAC address, put the value under `match`. |
| MTU out of range | Use an integer between 68 and 65535. |
| Invalid IPv4 address | Include an IPv4 address and prefix, such as `192.0.2.10/24`. |
| Wrong value type | Use `true` or `false` for booleans and unquoted numbers for integer fields. |
| Missing match | Give an explicit policy at least one field under `match`, such as `name`. |
| Duplicate policy name | Choose unique explicit names, or different filenames for unnamed policies. |
| Invalid priority | Use an unquoted integer from -2147483648 to 2147483647. |
| More than one YAML document | Replace `---`-separated documents with a single list of mappings. |

The [policy tier loader](configuration/policies.md#policy-search-path) rejects
duplicate names within a tier. Across tiers, it keeps the definition from the
first tier in the search path. Correct invalid files in lower tiers too; they
can fail the load even when another tier overrides their policies.

## Reconciliation diagnostics

| Report | What to check |
| --- | --- |
| `UnmatchedPolicy` | Compare the selector with the observation from the intended network namespace. Every selector field must match. An unmatched policy cannot create an interface. |
| `ValueConflict` | Check the competing values and which contribution won. Adjust the policies or their [priority](configuration/reconciliation.md#choose-field-values) if that value is wrong. With `ConflictPolicy::Reject`, any conflict prevents a plan. |
| Duplicate contribution keys | Assign a unique key to every contribution the application passes to `reconcile()`. |
| Incomplete IPv4 inventory | Get a complete observation before managing `ipv4.addresses`. If only changing another field, omit the address list. |
| Unsafe address group | The planned operations cannot safely preserve the observed peer, scope, grouping, or flags. Inspect the reported group; discarding observation details to force a plan can hide changes to addresses you want to keep. |
| Invalid IPv4 lifetime | Use a positive valid lifetime and a preferred lifetime no greater than it. See [address lifetimes](configuration/ipv4.md#address-lifetimes). |

## Backend reports

For `EngineError::BackendDryRun` or `EngineError::BackendApply`, inspect the
report in the error. It preserves the available operation results even when
the overall request failed.

| Report | Next step |
| --- | --- |
| `UnsupportedEntityType` | The current backend modifies existing Ethernet and veth interfaces. Check the selected interface type. |
| `UnsupportedOperation` | Check [supported changes](reference/support.md#supported-changes). The backend can reject an operation even when its fields pass schema validation. |
| `PermissionDenied` | Check the caller's permissions to enter or modify the selected network namespace. A successful dry run does not prove write permission. |
| `NamespaceMismatch` | Run the engine in the network namespace where you opened its backend. |
| `NotFound` on query | Check the interface name in the selected namespace. An existing interface that fails another selector condition gives an empty result, as does a broader selector with no matches. |
| `NotFound` or `StaleState` during execution | Query the intended namespace again and rebuild the plan from the current interface identity and address inventory. |
| `ApplyFailed` | Inspect the failed operation, kernel error number, and extended acknowledgement when present. Earlier operations may have succeeded. |
| `OutcomeUnknown` | A write may have taken effect. Query the network before retrying or attempting to undo it. |
| `DependencyFailed` | Resolve the earlier failed or blocked operation, then query and rebuild the plan. Independent operations may already have succeeded. |

An apply can leave some changes in place when others fail; it does not roll
back earlier writes. After an interruption, query the network before building
another plan.

If you cannot resolve an error, include the configuration and full message
when [reporting a problem](https://github.com/netfyr/netfyr/issues). Remove
private addresses or other details you do not want to share.
