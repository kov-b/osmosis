variable "gcp_project_id" {
  description = "Google Cloud project ID hosting Osmosis AI Engine"
  type        = string
}

variable "gcp_region" {
  description = "Primary Cloud Run deployment region"
  type        = string
  default     = "us-central1"
}

variable "billing_account_id" {
  description = "GCP Billing Account ID for $10/month cost-cap alert"
  type        = string
}

variable "ai_engine_image" {
  description = "Immutable Artifact Registry container digest for Osmosis AI Engine"
  type        = string
}

variable "cors_origins" {
  description = "Comma-separated Vercel frontend origins permitted by FastAPI CORS"
  type        = string
  default     = "https://osmosis.app"
}

variable "cloudflare_account_id" {
  description = "Cloudflare Account ID for R2 user-namespaced artifact bucket"
  type        = string
}

variable "r2_bucket_name" {
  description = "Cloudflare R2 bucket storing users/{user_id}/* artifacts & exports"
  type        = string
  default     = "osmosis-artifacts-prod"
}

variable "monthly_budget_usd" {
  description = "Hard monthly cloud spend alert threshold in USD"
  type        = number
  default     = 10
}
