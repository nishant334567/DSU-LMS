#!/usr/bin/env bash
# Creates or reconfigures one environment (RAG + LENA backend) on Cloud Run. Run it from Cloud Shell; safe to re-run.
# Usage: ENV=staging|prod GOOGLE_CLIENT_ID=<oauth client id> deploy/cloudrun.sh <path-to-RAG-repo>
# After this first setup, code changes are deployed by GitHub Actions on every push (see deploy/setup-cicd.sh).
set -euo pipefail

ENV=${ENV:-staging}
PROJECT=$(gcloud config get-value project 2>/dev/null)
PROJECT_NUMBER=$(gcloud projects describe "$PROJECT" --format 'value(projectNumber)')
REGION=${REGION:-asia-south1}
LLM_MODEL=${LLM_MODEL:-gemini-3-flash-preview}
GOOGLE_CLIENT_ID=${GOOGLE_CLIENT_ID:?Set GOOGLE_CLIENT_ID (the web OAuth client ID used for sign-in)}
RAG_DIR=$(cd "${1:?Usage: deploy/cloudrun.sh <path-to-RAG-repo>}" && pwd)
LENA_DIR=$(cd "$(dirname "$0")/.." && pwd)
SA="lena-run@$PROJECT.iam.gserviceaccount.com"
# Chat models are served from "global"; embedding models only from regions such as us-central1.
VERTEX_ENV="GOOGLE_GENAI_USE_VERTEXAI=true,GOOGLE_CLOUD_PROJECT=$PROJECT"

# Per-environment names: staging keeps the original services and data, prod gets its own of each.
case "$ENV" in
  staging) SUFFIX="";      LENA_DB="DSU-LMS";      RAG_DB_ENV="";                    INDEX="rag-hybrid-gemini";      RAG_SITE="https://dsu-rag-staging.vercel.app" ;;
  prod)    SUFFIX="-prod"; LENA_DB="DSU-LMS-prod"; RAG_DB_ENV=",MONGODB_DB=rag-prod"; INDEX="rag-hybrid-gemini-prod"; RAG_SITE="https://dsu-rag.vercel.app" ;;
  *) echo "ENV must be staging or prod" >&2; exit 1 ;;
esac
RAG_SERVICE="rag$SUFFIX"
LENA_SERVICE="lena-backend$SUFFIX"
QUEUE_NAME="rag-ingestion$SUFFIX"
QUEUE="projects/$PROJECT/locations/$REGION/queues/$QUEUE_NAME"

# Enable the APIs, create the runtime service account and this environment's ingestion queue.
setup_project() {
  gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com \
    secretmanager.googleapis.com cloudtasks.googleapis.com aiplatform.googleapis.com discoveryengine.googleapis.com
  gcloud iam service-accounts describe "$SA" >/dev/null 2>&1 \
    || gcloud iam service-accounts create lena-run --display-name "LENA and RAG on Cloud Run"
  # discoveryengine.viewer covers the Vertex AI ranking API used by RAG's reranker.
  grant "serviceAccount:$SA" roles/aiplatform.user roles/cloudtasks.enqueuer roles/secretmanager.secretAccessor \
    roles/discoveryengine.viewer
  # Source deploys build with the default compute service account, which needs the builder role.
  grant "serviceAccount:$PROJECT_NUMBER-compute@developer.gserviceaccount.com" roles/run.builder
  gcloud tasks queues describe "$QUEUE_NAME" --location "$REGION" >/dev/null 2>&1 \
    || gcloud tasks queues create "$QUEUE_NAME" --location "$REGION" --max-attempts 4 --min-backoff 10s
}

# Give a member one or more project roles.
grant() {
  local member=$1; shift
  for role in "$@"; do
    gcloud projects add-iam-policy-binding "$PROJECT" --member "$member" --role "$role" \
      --condition None --quiet >/dev/null
  done
}

# Create a secret once: ask for its value, or generate a random one.
ensure_secret() {
  local name=$1 mode=${2:-ask} value
  gcloud secrets describe "$name" >/dev/null 2>&1 && return
  if [ "$mode" = generate ]; then
    value=$(openssl rand -hex 32)
  else
    read -rsp "Paste $name and press Enter: " value; echo
  fi
  printf '%s' "$value" | gcloud secrets create "$name" --data-file=- >/dev/null
}

# Fail early if this project can't call the chosen Gemini model.
check_model() {
  curl -sf -o /dev/null -H "Authorization: Bearer $(gcloud auth print-access-token)" \
    -H "Content-Type: application/json" -d '{"contents":[{"role":"user","parts":[{"text":"ping"}]}]}' \
    "https://aiplatform.googleapis.com/v1/projects/$PROJECT/locations/global/publishers/google/models/$LLM_MODEL:generateContent" \
    || { echo "Gemini model $LLM_MODEL is not available here; set LLM_MODEL and re-run." >&2; exit 1; }
}

# RAG API: Gemini chat and embeddings, Cloud Tasks ingestion that calls back into the service itself.
deploy_rag() {
  # "^;^" switches gcloud's list separator so FRONTEND_ORIGINS can contain commas.
  gcloud run deploy "$RAG_SERVICE" --source "$RAG_DIR/backend-fastapi" --region "$REGION" --quiet \
    --service-account "$SA" --allow-unauthenticated --memory 2Gi --timeout 1800 \
    --set-env-vars "^;^EMBEDDING_PROVIDER=gemini;PINECONE_INDEX=$INDEX;CLOUD_TASKS_QUEUE=$QUEUE;${VERTEX_ENV//,/;};GOOGLE_CLOUD_LOCATION=us-central1${RAG_DB_ENV//,/;};FRONTEND_ORIGINS=$RAG_SITE,http://localhost:3000,http://127.0.0.1:3000" \
    --set-secrets "MONGODB_URI=rag-mongodb-uri:latest,PINECONE_API_KEY=pinecone-api-key:latest,LMS_INGEST_API_KEY=lms-ingest-api-key:latest"
  RAG_URL=$(gcloud run services describe "$RAG_SERVICE" --region "$REGION" --format 'value(status.url)')
  gcloud run services update "$RAG_SERVICE" --region "$REGION" --update-env-vars "SERVICE_URL=$RAG_URL" --quiet
}

# LENA API: Gemini chat model on Vertex AI, talks to this environment's RAG service.
deploy_lena() {
  gcloud run deploy "$LENA_SERVICE" --source "$LENA_DIR/backend" --region "$REGION" --quiet \
    --service-account "$SA" --allow-unauthenticated --memory 1Gi --timeout 300 \
    --set-env-vars "LLM_PROVIDER=google_genai,LLM_MODEL=$LLM_MODEL,$VERTEX_ENV,GOOGLE_CLOUD_LOCATION=global,DB_NAME=$LENA_DB,RAG_BASE_URL=$RAG_URL,GOOGLE_CLIENT_ID=$GOOGLE_CLIENT_ID" \
    --set-secrets "MONGODB_URI=lena-mongodb-uri:latest,LMS_INGEST_API_KEY=lms-ingest-api-key:latest,AUTH_SECRET=lena-auth-secret:latest"
}

setup_project
check_model
ensure_secret lena-mongodb-uri
ensure_secret rag-mongodb-uri
ensure_secret pinecone-api-key
ensure_secret lms-ingest-api-key generate
ensure_secret lena-auth-secret generate
deploy_rag
deploy_lena
echo "[$ENV] RAG:  $RAG_URL"
echo "[$ENV] LENA: $(gcloud run services describe "$LENA_SERVICE" --region "$REGION" --format 'value(status.url)')"
