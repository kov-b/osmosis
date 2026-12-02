output "ai_engine_cloud_run_url" {
  description = "Public HTTPS endpoint for Osmosis FastAPI + LangGraph service"
  value       = google_cloud_run_v2_service.ai_engine.uri
}

output "runtime_service_account_email" {
  description = "Least-privilege runtime service account email"
  value       = google_service_account.ai_engine_runtime.email
}

output "r2_bucket_name" {
  description = "Provisioned Cloudflare R2 artifact bucket"
  value       = cloudflare_r2_bucket.artifacts.name
}
