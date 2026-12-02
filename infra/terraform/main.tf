provider "google" {
  project = var.gcp_project_id
  region  = var.gcp_region
}

# 1. Dedicated least-privilege runtime service account (never default compute SA)
resource "google_service_account" "ai_engine_runtime" {
  account_id   = "osmosis-ai-engine-sa"
  display_name = "Osmosis AI Engine Least-Privilege Runtime SA"
}

# 2. Managed Secret Manager containers (values populated out-of-band, never in Terraform state)
locals {
  managed_secrets = toset([
    "osmosis-database-url-rls",
    "osmosis-gemini-api-key",
    "osmosis-jwt-secret-key",
    "osmosis-redis-url",
    "osmosis-tavily-api-key",
    "osmosis-neo4j-password",
    "osmosis-langfuse-secret-key",
  ])
}

resource "google_secret_manager_secret" "runtime_secrets" {
  for_each  = local.managed_secrets
  secret_id = each.value

  replication {
    auto {}
  }
}

resource "google_secret_manager_secret_iam_member" "runtime_secret_access" {
  for_each  = local.managed_secrets
  secret_id = google_secret_manager_secret.runtime_secrets[each.key].id
  role      = "roles/secretmanager.secretAccessor"
  member    = "serviceAccount:${google_service_account.ai_engine_runtime.email}"
}

# 3. Cloud Run v2 API + SSE Service (min 0 scale-to-zero laptop/indie budget friendly)
resource "google_cloud_run_v2_service" "ai_engine" {
  name     = "osmosis-ai-engine"
  location = var.gcp_region
  ingress  = "INGRESS_TRAFFIC_ALL"

  template {
    service_account = google_service_account.ai_engine_runtime.email
    timeout         = "60s"

    scaling {
      min_instance_count = 0
      max_instance_count = 4
    }

    containers {
      image = var.ai_engine_image

      resources {
        limits = {
          cpu    = "1"
          memory = "1Gi"
        }
      }

      env {
        name  = "APP_ENV"
        value = "production"
      }
      env {
        name  = "REQUIRE_AUTH_IN_PROD"
        value = "true"
      }
      env {
        name  = "MOCK_AI"
        value = "false"
      }
      env {
        name  = "PRIMARY_MODEL"
        value = "gemini/gemini-4-carbon"
      }
      env {
        name  = "LITELLM_LOCAL_MODEL_COST_MAP"
        value = "True"
      }
      env {
        name  = "ENABLE_PROVIDER_FALLBACK"
        value = "true"
      }
      env {
        name  = "USE_POSTGRES_STORAGE"
        value = "true"
      }
      env {
        name  = "CORS_ORIGINS"
        value = var.cors_origins
      }
      env {
        name  = "R2_BUCKET_NAME"
        value = var.r2_bucket_name
      }

      env {
        name = "DATABASE_URL"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.runtime_secrets["osmosis-database-url-rls"].secret_id
            version = "latest"
          }
        }
      }
      env {
        name = "GEMINI_API_KEY"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.runtime_secrets["osmosis-gemini-api-key"].secret_id
            version = "latest"
          }
        }
      }
      env {
        name = "JWT_SECRET_KEY"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.runtime_secrets["osmosis-jwt-secret-key"].secret_id
            version = "latest"
          }
        }
      }
      env {
        name = "REDIS_URL"
        value_source {
          secret_key_ref {
            secret  = google_secret_manager_secret.runtime_secrets["osmosis-redis-url"].secret_id
            version = "latest"
          }
        }
      }

      startup_probe {
        http_get {
          path = "/health"
        }
        initial_delay_seconds = 3
        period_seconds        = 5
        failure_threshold     = 6
      }
    }
  }
}

resource "google_cloud_run_v2_service_iam_member" "public_invoker" {
  name     = google_cloud_run_v2_service.ai_engine.name
  location = google_cloud_run_v2_service.ai_engine.location
  role     = "roles/run.invoker"
  member   = "allUsers"
}

# 4. Cloudflare R2 Artifact Bucket (users/{user_id}/* isolated prefixes)
resource "cloudflare_r2_bucket" "artifacts" {
  account_id = var.cloudflare_account_id
  name       = var.r2_bucket_name
  location   = "WNAM"
}

# 5. Monthly Cloud Spend Guardrail ($10/mo budget alert at 50%, 80%, 100%)
resource "google_billing_budget" "osmosis_cost_guard" {
  billing_account = var.billing_account_id
  display_name    = "Osmosis Monthly Spend Guardrail"

  budget_filter {
    projects = ["projects/${var.gcp_project_id}"]
  }

  amount {
    specified_amount {
      currency_code = "USD"
      units         = tostring(var.monthly_budget_usd)
    }
  }

  threshold_rules {
    threshold_percent = 0.5
  }
  threshold_rules {
    threshold_percent = 0.8
  }
  threshold_rules {
    threshold_percent = 1.0
  }
}
