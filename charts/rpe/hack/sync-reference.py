"""Refresh chart copies of reference manifests, CRDs and SQL (Python 3)."""
from pathlib import Path
import shutil

ROOT = Path(__file__).resolve().parents[3]
CHART = ROOT / 'charts/rpe'
PLATFORM = ROOT / 'deploy/k8s/platform'
TEMPLATES = CHART / 'templates'
TEMPLATES.mkdir(parents=True, exist_ok=True)

components = {
    'operator': ('operator', {'rpe/operator:dev': 'images.operator'}),
    'redis': ('redis', {'redis:7.4-alpine': 'images.redis'}),
    'protocol': ('protocol', {'rpe/protocol-service:dev': 'images.protocol'}),
    'intelligence': ('intelligence', {'rpe/intelligence:dev': 'images.intelligence'}),
    'hub': ('hub', {'rpe/hub:dev': 'images.hub'}),
    'observability': ('observability', {'prom/prometheus:v2.55.1': 'images.prometheus', 'grafana/tempo:2.6.1': 'images.tempo'}),
}

def transform(source, images):
    for image, value in images.items():
        source = source.replace('image: ' + image, 'image: {{ .Values.' + value + ' | quote }}')
    source = source.replace('imagePullPolicy: IfNotPresent', 'imagePullPolicy: {{ .Values.imagePullPolicy }}')
    source = source.replace('value: "postgres://rpe:rpe-dev-password@rpe-postgres.rpe-system:5432/rpe?sslmode=disable"',
                            'valueFrom: {secretKeyRef: {name: {{ include "rpe.databaseSecret" . }}, key: database-url}}')
    source = source.replace('value: rpe-dev-password',
                            'valueFrom: {secretKeyRef: {name: {{ include "rpe.databaseSecret" . }}, key: password}}')
    source = source.replace('value: "jdbc:postgresql://rpe-postgres.rpe-system:5432/rpe"',
                            'value: {{ .Values.database.jdbcUrl | quote }}')
    source = source.replace('value: "admin:admin:admin,sre:sre:sre,viewer:viewer:viewer"',
                            'value: {{ .Values.hub.users | quote }}')
    source = source.replace('value: "rpe-dev-session-secret-change-me"',
                            'value: {{ .Values.hub.sessionSecret | quote }}')
    source = source.replace('name: rpe-control-token', 'name: {{ include "rpe.controlSecret" . }}')
    source = source.replace('name: PROMETHEUS_COLLECTION_ENABLED, value: "true"',
                            'name: PROMETHEUS_COLLECTION_ENABLED, value: {{ .Values.observability.enabled | quote }}')
    return source

for name, (flag, images) in components.items():
    source = (PLATFORM / (name + '.yaml')).read_text(encoding='utf-8')
    # The hub, protocol and Prometheus own Roles in rpe-demo, even when demo workloads are disabled.
    source = transform(source, images)
    (TEMPLATES / (name + '.yaml')).write_text('{{- if .Values.' + flag + '.enabled }}\n' + source + '\n{{- end }}\n', encoding='utf-8')

demo = transform((ROOT / 'deploy/k8s/demo/demo-app.yaml').read_text(encoding='utf-8'), {'rpe/demo-app:dev': 'images.demo'})
(TEMPLATES / 'demo.yaml').write_text('{{- if .Values.demo.enabled }}\n' + demo + '\n{{- end }}\n', encoding='utf-8')

for source, destination in [(ROOT / 'k8s/operator/config/crd', CHART / 'crds'),
                            (ROOT / 'k8s/policy-store/migrations', CHART / 'files/migrations')]:
    destination.mkdir(parents=True, exist_ok=True)
    for item in source.iterdir():
        if item.name in ('rpepolicies.yaml', 'rperollouts.yaml') or item.suffix == '.sql':
            shutil.copyfile(item, destination / item.name)
