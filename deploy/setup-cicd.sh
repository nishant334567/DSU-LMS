#!/usr/bin/env bash
# One-time setup so GitHub Actions can deploy to Cloud Run without stored keys (Workload Identity Federation).
# Run it from Cloud Shell; safe to re-run. Only the two repos below can use the deployer account.
set -euo pipefail

PROJECT=$(gcloud config get-value project 2>/dev/null)
PROJECT_NUMBER=$(gcloud projects describe "$PROJECT" --format 'value(projectNumber)')
REPOS=("nishant334567/DSU-LMS" "DSU-AI-First/RAG")
POOL="github"
DEPLOYER="github-deployer@$PROJECT.iam.gserviceaccount.com"

gcloud services enable iamcredentials.googleapis.com sts.googleapis.com

# Identity pool and provider that trust GitHub's OIDC tokens, restricted to our repos.
gcloud iam workload-identity-pools describe "$POOL" --location global >/dev/null 2>&1 \
  || gcloud iam workload-identity-pools create "$POOL" --location global --display-name "GitHub Actions"
condition="assertion.repository in ['${REPOS[0]}', '${REPOS[1]}']"
gcloud iam workload-identity-pools providers describe github --location global \
  --workload-identity-pool "$POOL" >/dev/null 2>&1 \
  || gcloud iam workload-identity-pools providers create-oidc github --location global \
    --workload-identity-pool "$POOL" --issuer-uri "https://token.actions.githubusercontent.com" \
    --attribute-mapping "google.subject=assertion.sub,attribute.repository=assertion.repository" \
    --attribute-condition "$condition"

# Deployer account: build from source, deploy Cloud Run, and run services as their runtime account.
gcloud iam service-accounts describe "$DEPLOYER" >/dev/null 2>&1 \
  || gcloud iam service-accounts create github-deployer --display-name "GitHub Actions deployer"
# roles/viewer lets gcloud stream the Cloud Build logs during a source deploy.
for role in roles/run.admin roles/cloudbuild.builds.editor roles/artifactregistry.writer \
  roles/storage.admin roles/iam.serviceAccountUser roles/serviceusage.serviceUsageConsumer roles/viewer; do
  gcloud projects add-iam-policy-binding "$PROJECT" --member "serviceAccount:$DEPLOYER" --role "$role" \
    --condition None --quiet >/dev/null
done

# Let each repo's workflows act as the deployer.
for repo in "${REPOS[@]}"; do
  gcloud iam service-accounts add-iam-policy-binding "$DEPLOYER" --role roles/iam.workloadIdentityUser \
    --member "principalSet://iam.googleapis.com/projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/$POOL/attribute.repository/$repo" \
    --quiet >/dev/null
done

echo "Provider: projects/$PROJECT_NUMBER/locations/global/workloadIdentityPools/$POOL/providers/github"
echo "Deployer: $DEPLOYER"
