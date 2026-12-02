{{- define "sc.etiquettes" -}}
app.kubernetes.io/part-of: saint-charles
app.kubernetes.io/managed-by: {{ .Release.Service }}
app.kubernetes.io/version: {{ .Values.image.tag | quote }}
helm.sh/chart: {{ .Chart.Name }}-{{ .Chart.Version }}
{{- end -}}

{{- define "sc.image" -}}
{{ .Values.image.registre }}/{{ .composant }}:{{ .Values.image.tag }}
{{- end -}}

{{/* Contexte de sécurité « restricted » (Pod Security Standards, section 9.3). */}}
{{- define "sc.securitePod" -}}
securityContext:
  runAsNonRoot: true
  runAsUser: 10001
  runAsGroup: 10001
  fsGroup: 10001
  seccompProfile:
    type: RuntimeDefault
{{- end -}}

{{- define "sc.securiteConteneur" -}}
securityContext:
  allowPrivilegeEscalation: false
  readOnlyRootFilesystem: true
  capabilities:
    drop: ["ALL"]
{{- end -}}

{{/* Variables communes à l'API, aux workers et au Job de migration. */}}
{{- define "sc.envApi" -}}
envFrom:
  - configMapRef:
      name: saint-charles-api
  - secretRef:
      name: saint-charles-api      # créé par External Secrets depuis Vault
env:
  - name: DB_MOT_DE_PASSE
    valueFrom:
      secretKeyRef: { name: saint-charles-db-app, key: password }   # généré par CloudNativePG
  - name: DATABASE_URL
    value: "postgres://app:$(DB_MOT_DE_PASSE)@saint-charles-db-rw:5432/app?sslmode=require"
{{- end -}}
