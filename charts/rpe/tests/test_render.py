"""Offline chart tests. Requires Helm and PyYAML."""
import base64
import ssl
import subprocess
import tempfile
import unittest
from pathlib import Path

import yaml

CHART = Path(__file__).resolve().parents[1]
ROOT = CHART.parents[1]


def render(*settings, check=True):
    command = ["helm", "template", "rpe", str(CHART), "-n", "rpe-system", "--include-crds"]
    for setting in settings:
        command.extend(["--set", setting])
    result = subprocess.run(command, capture_output=True, text=True, check=check)
    if not check:
        return result
    return [doc for doc in yaml.safe_load_all(result.stdout) if doc]


def identity(doc):
    meta = doc["metadata"]
    return doc["kind"], meta.get("namespace", "rpe-system"), meta["name"]


class ChartTests(unittest.TestCase):
    def test_default_resources_and_reference_coverage(self):
        docs = render()
        ids = [identity(doc) for doc in docs]
        self.assertEqual(len(ids), len(set(ids)))
        for filename in ("operator", "redis", "protocol", "intelligence", "hub", "observability", "webhook", "postgres"):
            path = ROOT / "deploy/k8s/platform" / (filename + ".yaml")
            for doc in yaml.safe_load_all(path.read_text(encoding="utf-8")):
                if doc:
                    self.assertIn(identity(doc), ids, str(path))
        for name in ("rpepolicies.resilience.rpe.dev", "rperollouts.resilience.rpe.dev"):
            self.assertIn(("CustomResourceDefinition", "rpe-system", name), ids)
        self.assertIn(("PersistentVolumeClaim", "rpe-system", "rpe-postgres-data"), ids)
        self.assertIn(("MutatingWebhookConfiguration", "rpe-system", "rpe-sidecar-injector"), ids)

    def test_webhook_tls(self):
        docs = render()
        secret = next(d for d in docs if d["kind"] == "Secret" and d["metadata"]["name"] == "rpe-admission-webhook-tls")
        webhook = next(d for d in docs if d["kind"] == "MutatingWebhookConfiguration")
        ca = base64.b64decode(secret["data"]["ca.crt"])
        self.assertEqual(webhook["webhooks"][0]["clientConfig"]["caBundle"], secret["data"]["ca.crt"])
        with tempfile.TemporaryDirectory() as directory:
            cert = Path(directory) / "tls.crt"
            key = Path(directory) / "tls.key"
            cert.write_bytes(base64.b64decode(secret["data"]["tls.crt"]))
            key.write_bytes(base64.b64decode(secret["data"]["tls.key"]))
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
            context.load_cert_chain(cert, key)
            context.load_verify_locations(cadata=ca.decode())
            decoded = ssl._ssl._test_decode_cert(str(cert))
            self.assertIn(("DNS", "rpe-admission-webhook.rpe-system.svc"), decoded["subjectAltName"])

    def test_optional_components(self):
        docs = render("demo.enabled=false", "observability.enabled=false", "intelligence.enabled=false")
        names = {d["metadata"]["name"] for d in docs}
        for name in ("gateway", "rpe-traffic", "e2e-client", "rpe-prometheus", "rpe-tempo", "rpe-intelligence"):
            self.assertNotIn(name, names)
        docs = render("observability.collector.enabled=true", "observability.grafana.enabled=true")
        names = {d["metadata"]["name"] for d in docs}
        self.assertIn("rpe-otel-collector", names)
        self.assertIn("rpe-grafana", names)

    def test_external_database_and_image_override(self):
        docs = render("postgres.enabled=false", "database.existingSecret=external-db",
                      "controlToken.existingSecret=external-token", "images.sidecar=example/sidecar:test")
        names = {d["metadata"]["name"] for d in docs}
        self.assertNotIn("rpe-postgres", names)
        self.assertNotIn("rpe-database", names)
        self.assertNotIn("rpe-control-token", names)
        operator = next(d for d in docs if d["kind"] == "Deployment" and d["metadata"]["name"] == "rpe-operator")
        env = operator["spec"]["template"]["spec"]["containers"][0]["env"]
        self.assertEqual(next(e for e in env if e["name"] == "DATABASE_URL")["valueFrom"]["secretKeyRef"]["name"], "external-db")
        webhook = next(d for d in docs if d["kind"] == "Deployment" and d["metadata"]["name"] == "rpe-admission-webhook")
        env = webhook["spec"]["template"]["spec"]["containers"][0]["env"]
        self.assertEqual(next(e for e in env if e["name"] == "SIDECAR_IMAGE")["value"], "example/sidecar:test")

    def test_invalid_combinations(self):
        for setting in ("webhook.enabled=false", "redis.enabled=false", "postgres.enabled=false", "webhook.failurePolicy=Invalid"):
            self.assertNotEqual(render(setting, check=False).returncode, 0, setting)


if __name__ == "__main__":
    unittest.main()
