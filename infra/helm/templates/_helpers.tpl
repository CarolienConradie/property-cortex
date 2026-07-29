{{- define "property-cortex.name" -}}
{{- default .Chart.Name .Values.nameOverride | trunc 63 | trimSuffix "-" }}
{{- end }}

{{- define "property-cortex.fullname" -}}
{{- if .Values.fullnameOverride }}
{{- .Values.fullnameOverride | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- $name := default .Chart.Name .Values.nameOverride }}
{{- if contains $name .Release.Name }}
{{- .Release.Name | trunc 63 | trimSuffix "-" }}
{{- else }}
{{- printf "%s-%s" .Release.Name $name | trunc 63 | trimSuffix "-" }}
{{- end }}
{{- end }}
{{- end }}

{{- define "property-cortex.chart" -}}
{{- printf "%s-%s" .Chart.Name .Chart.Version | replace "+" "_" | trunc 63 | trimSuffix "-" }}
{{- end }}

{{- define "property-cortex.labels" -}}
helm.sh/chart: {{ include "property-cortex.chart" . }}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/managed-by: {{ .Release.Service }}
app.kubernetes.io/part-of: property-cortex
app.kubernetes.io/version: {{ .Chart.AppVersion | quote }}
{{- end }}

{{- define "property-cortex.selectorLabels" -}}
app.kubernetes.io/instance: {{ .Release.Name }}
app.kubernetes.io/part-of: property-cortex
{{- end }}

{{- define "property-cortex.backendSelectorLabels" -}}
{{ include "property-cortex.selectorLabels" . }}
app.kubernetes.io/component: backend
{{- end }}

{{- define "property-cortex.frontendSelectorLabels" -}}
{{ include "property-cortex.selectorLabels" . }}
app.kubernetes.io/component: frontend
{{- end }}

{{- define "property-cortex.mlflowSelectorLabels" -}}
{{ include "property-cortex.selectorLabels" . }}
app.kubernetes.io/component: mlflow
{{- end }}

{{- define "property-cortex.postgresSelectorLabels" -}}
{{ include "property-cortex.selectorLabels" . }}
app.kubernetes.io/component: postgres
{{- end }}

{{- define "property-cortex.redisSelectorLabels" -}}
{{ include "property-cortex.selectorLabels" . }}
app.kubernetes.io/component: redis
{{- end }}

{{- define "property-cortex.imagePullSecrets" -}}
{{- if .Values.global.imagePullSecrets }}
imagePullSecrets:
{{- range .Values.global.imagePullSecrets }}
  - name: {{ . }}
{{- end }}
{{- end }}
{{- end }}

{{- define "property-cortex.backendImage" -}}
{{- $registry := .Values.global.imageRegistry | default "ghcr.io" -}}
{{- $repo := .Values.image.backend.repository -}}
{{- $tag := .Values.image.backend.tag | default .Chart.AppVersion -}}
{{- printf "%s/%s:%s" $registry $repo $tag -}}
{{- end }}

{{- define "property-cortex.frontendImage" -}}
{{- $registry := .Values.global.imageRegistry | default "ghcr.io" -}}
{{- $repo := .Values.image.frontend.repository -}}
{{- $tag := .Values.image.frontend.tag | default .Chart.AppVersion -}}
{{- printf "%s/%s:%s" $registry $repo $tag -}}
{{- end }}
