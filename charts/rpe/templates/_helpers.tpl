{{- define "rpe.databaseSecret" -}}
{{- default "rpe-database" .Values.database.existingSecret -}}
{{- end -}}
{{- define "rpe.controlSecret" -}}
{{- default "rpe-control-token" .Values.controlToken.existingSecret -}}
{{- end -}}
