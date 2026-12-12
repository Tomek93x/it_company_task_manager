{{- define "tm.fullname" -}}
{{- if contains .Chart.Name .Release.Name -}}
{{- .Release.Name | trunc 63 | trimSuffix "-" -}}
{{- else -}}
{{- printf "%s-%s" .Release.Name .Chart.Name | trunc 63 | trimSuffix "-" -}}
{{- end -}}
{{- end -}}

{{- define "tm.labels" -}}
app.kubernetes.io/name: {{ .Chart.Name }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
helm.sh/chart: {{ printf "%s-%s" .Chart.Name .Chart.Version }}
{{- end -}}

{{- define "tm.selector" -}}
app.kubernetes.io/name: {{ .root.Chart.Name }}
app.kubernetes.io/instance: {{ .root.Release.Name }}
app.kubernetes.io/component: {{ .component }}
{{- end -}}

{{- define "tm.image" -}}
{{ .Values.image.repository }}:{{ .Values.image.tag | default .Chart.AppVersion }}
{{- end -}}

{{- define "tm.secretName" -}}
{{- if .Values.secrets.create -}}{{ include "tm.fullname" . }}-secrets{{- else -}}{{ .Values.secrets.existingSecret }}{{- end -}}
{{- end -}}

{{/* Environment shared by every pod. */}}
{{- define "tm.env" -}}
envFrom:
  - configMapRef:
      name: {{ include "tm.fullname" . }}-config
  - secretRef:
      name: {{ include "tm.secretName" . }}
{{- end -}}

{{/* Restart pods when the configuration changes. */}}
{{- define "tm.podAnnotations" -}}
checksum/config: {{ include (print .Template.BasePath "/configmap.yaml") . | sha256sum }}
{{- end -}}

{{/* Wait until the database answers (and, with migrated=true, has every migration). */}}
{{- define "tm.waitForDb" -}}
- name: wait-for-db
  image: {{ include "tm.image" .root }}
  imagePullPolicy: {{ .root.Values.image.pullPolicy }}
  command: ["python", "manage.py", "wait_for_db", "--timeout", "900"{{ if .migrated }}, "--migrated"{{ end }}]
  {{- include "tm.env" .root | nindent 2 }}
  securityContext: {{- toYaml .root.Values.securityContext | nindent 4 }}
  resources:
    requests: {cpu: 10m, memory: 64Mi}
    limits: {memory: 192Mi}
{{- end -}}

{{- define "tm.mediaVolume" -}}
{{- if .Values.media.persistence }}
- name: media
  persistentVolumeClaim: {claimName: {{ include "tm.fullname" . }}-media}
{{- else }}
- {name: media, emptyDir: {}}
{{- end }}
{{- end -}}
