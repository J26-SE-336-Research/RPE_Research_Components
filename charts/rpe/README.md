# RPE Helm chart (C3)

**Owner** C3 Kalhara. **Status** Initial chart implemented. Offline rendering tests pass. A fresh-cluster installation and the full e2e suite still need verification.

The chart packages the platform, with optional demo workloads and observability. It follows the service names and namespaces in `deploy/k8s` so the existing components and e2e scripts can communicate. The reference deployment remains available through `scripts/deploy.sh`.

## Local installation

Use Helm 3 or newer, kubectl, Docker, kind, and the repository's image build prerequisites. Start Docker first. From a shell that supports the repository's Bash scripts and Makefile, run the following from the repository root.

```bash
make cluster
make images
helm install rpe charts/rpe -n rpe-system --create-namespace --wait --wait-for-jobs --timeout 10m
kubectl -n rpe-system get pods
kubectl -n rpe-demo get pods
make test-e2e
```

Use a fresh cluster for the first Helm installation. The reference deployment creates resources with the same names and Helm will refuse to take ownership of them. Back up any data before planning a migration from an existing installation. Do not run `make deploy` on top of this release.

The hub serves the console. To open it locally, use `make console`, then visit the address printed by the script.

## Configuration

See `values.yaml` for all settings. The release namespace must be `rpe-system` because the platform currently uses fixed DNS names. Install one release per cluster. By default the chart also creates `rpe-demo` and `rpe-e2e`. If `namespaces.create=false`, create both namespaces beforehand and label `rpe-demo` with `rpe-injection=enabled`.

| Setting | Default | Purpose |
| --- | --- | --- |
| `webhook.enabled` | true | Admission webhook, TLS secret and webhook configuration |
| `webhook.failurePolicy` | Fail | Set to Fail or Ignore |
| `operator.enabled` | true | Operator, policy API and RBAC |
| `redis.enabled` | true | Disposable Redis fast path |
| `postgres.enabled` | true | Local PostgreSQL |
| `postgres.persistence` | true | Use a PVC for database data |
| `protocol.enabled` | true | C1 protocol service, including Java comparison |
| `intelligence.enabled` | true | C4 intelligence service |
| `hub.enabled` | true | Hub and bundled console |
| `observability.enabled` | true | Prometheus and Tempo |
| `observability.collector.enabled` | false | OTel collector forwarding traces to Tempo |
| `observability.grafana.enabled` | false | Grafana with Prometheus and Tempo data sources |
| `demo.enabled` | true | Demo service topology |
| `demo.traffic`, `demo.e2eClient` | true | Background traffic and test client |

The demo requires the webhook and protocol service. The operator requires Redis. Disabling observability also disables C4's Prometheus collection. Other components may depend on the services you disable. Override image references under `images` and the pull policy with `imagePullPolicy`.

For example, enable Grafana and the collector with the following upgrade. Supply a private Grafana password through a protected values file.

```bash
helm upgrade rpe charts/rpe -n rpe-system -f my-values.yaml \
  --set observability.collector.enabled=true,observability.grafana.enabled=true \
  --wait --wait-for-jobs --timeout 10m
```

## Database and credentials

The chart runs the numbered SQL migrations in a Job on install and each upgrade. The migrations are idempotent. PostgreSQL uses a PVC by default. Set `postgres.storageClass`, `postgres.storageSize`, or `postgres.existingClaim` before installation as appropriate. Setting `postgres.persistence=false` uses ephemeral storage.

For an external PostgreSQL server, set `postgres.enabled=false`, `database.existingSecret` to a Secret containing `password` and `database-url`, and `database.jdbcUrl` to the matching JDBC URL. The database user must be `rpe`. The user needs privileges to create the platform schemas, tables and triggers. The chart still runs migrations against that server.

Defaults are for local development. Replace `database.password`, `hub.users`, `hub.sessionSecret` and, if enabled, `observability.grafana.adminPassword` before shared use. Changing the PostgreSQL password in values does not change the password inside an existing database. Coordinate password rotation with the database. Helm release storage can contain secrets. Use appropriate access controls.

The shared control token is generated and reused on upgrades. To provide it externally, set `controlToken.existingSecret` to a Secret with a `token` key.

## Webhook TLS

Helm generates a CA and service certificate and stores the certificate, key and CA in `rpe-admission-webhook-tls`. The webhook configuration uses the same CA. A cluster-connected upgrade reuses the existing Secret. This chart uses Helm's certificate functions, so no separate certificate-generation Job is required.

To rotate the certificate, upgrade with `--set webhook.rotateTLS=true`, then return the setting to false on subsequent upgrades. Rotation updates the webhook CA and restarts its Deployment. With Fail policy, pod admission can briefly fail during the transition. Plan rotation accordingly. Offline `helm template` generates a new certificate on each run and is for inspection only.

## Validation and maintenance

```bash
helm lint charts/rpe --namespace rpe-system
helm template rpe charts/rpe -n rpe-system --include-crds
python3 -B charts/rpe/tests/test_render.py
```

The offline tests require PyYAML and Helm. They check resource coverage, duplicate identities, TLS material, toggles and image/secret overrides. For a live check, run the installation and `make test-e2e` on a fresh kind cluster.

The platform templates, CRDs and SQL files are checked into the chart. After changing the reference manifests, run `python3 charts/rpe/hack/sync-reference.py` from the repository root and review the diff. The script refreshes the operator, Redis, protocol, intelligence, hub, observability and demo templates plus CRDs and SQL. Review the hand-maintained webhook, PostgreSQL and optional observability templates separately.

CRDs are installed from `crds/`. Helm does not upgrade or delete existing CRDs automatically. Review and apply CRD changes explicitly before upgrading a release that needs them.

## Removal

`helm uninstall rpe -n rpe-system` removes the release resources. The chart marks the demo and e2e namespaces and the managed PostgreSQL PVC for retention by default. Review retained resources and back up the database before any manual cleanup. A retained PVC may need to be supplied through `postgres.existingClaim` when reinstalling.
