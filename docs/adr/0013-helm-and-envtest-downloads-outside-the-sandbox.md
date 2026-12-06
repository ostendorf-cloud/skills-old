# 0013 Run helm chart downloads and setup-envtest outside the sandbox

Status: accepted
Date: 2026-12-06

## Context

- Inside the sandbox every Go binary that talks TLS can fail with `x509: OSStatus -26276`.
  Go on macOS verifies certificates through the Security framework, and the sandbox blocks it.
- `helm dependency update` against an OCI registry fails this way, issue 436. The agent then
  cannot read the library chart, render the chart or run helm-unittest.
- `setup-envtest list` fails the same way, see the baseline sandbox traps.
- ADR 0008 moved `go get` outside the sandbox for the same cause.
- The research on issue 436 found these options: an excluded command, `allowMachLookup`,
  `enableWeakerNetworkIsolation` and `SSL_CERT_FILE` with Go 1.27. None was tested.

## Decision drivers

- An agent finishes a chart dependency change without a hand over.
- The widening stays as narrow as the failing commands need.

## Options considered

- Hand the command to the owner each time. Safe, blocks the work every time.
- `network.allowMachLookup` for the certificate service. Not tested, the service names are not
  verified, and the service is then reachable by every sandboxed command.
- `enableWeakerNetworkIsolation`. The docs warn of an exfiltration vector and document it only
  with a proxy and a MITM certificate.
- `SSL_CERT_FILE` with Go 1.27. Needs no permission, helps only binaries built with Go 1.27.
- Excluded commands. Chosen by the owner on 2026-12-06, see the decision comment on issue 436.

## Decision

- `sandbox.excludedCommands` in `settings/claude.json` gets:
  - `helm dependency update`, `helm dependency build` and `helm pull`
  - `setup-envtest list` and `setup-envtest use`
- The CI profile gets nothing. CI has no sandbox.

## Consequences

- These commands run with full access and the stored credentials of the user.
- `Chart.yaml` names the registry. A chart file an agent wrote can steer the pull to another
  host. This is the same exposure as `go.mod` for `go get` in ADR 0008.
- The pattern matches the command text. A wrapper such as `mise x --` does not match, so the
  command stays inside the sandbox and fails. Run it from the directory that carries the pin.
- Not verified: that each pattern leaves the sandbox on a real call. That needs `task install`
  and a new session. Issues 436 and 394 stay open until a pull succeeds.
- `helm template`, `helm lint` and `helm unittest` stay inside the sandbox.
