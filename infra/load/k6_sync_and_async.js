// Osmosis k6 Load & Tail-Latency Verification Script (Act III)
// Usage: k6 run -e API_BASE_URL=http://127.0.0.1:8000 infra/load/k6_sync_and_async.js

import http from "k6/http";
import { check, sleep } from "k6";

const BASE_URL = __ENV.API_BASE_URL || "http://127.0.0.1:8000";

export const options = {
  scenarios: {
    sync_dashboard_reads: {
      executor: "constant-vus",
      vus: 25,
      duration: "30s",
      exec: "syncReadFlow",
    },
    async_url_captures: {
      executor: "ramping-arrival-rate",
      startRate: 2,
      timeUnit: "1s",
      preAllocatedVUs: 10,
      stages: [
        { target: 5, duration: "15s" },
        { target: 5, duration: "15s" },
      ],
      exec: "asyncCaptureFlow",
    },
  },
  thresholds: {
    "http_req_duration{scenario:sync_dashboard_reads}": ["p(95)<250"],
    "http_req_duration{scenario:async_url_captures}": ["p(95)<12000"],
    http_req_failed: ["rate==0.00"],
  },
};

export function syncReadFlow() {
  const res = http.get(`${BASE_URL}/v1/lifestyle/dashboard`, {
    headers: { "X-Osmosis-User-Id": "00000000-0000-4000-8000-000000000001" },
  });
  check(res, {
    "dashboard 200 OK": (r) => r.status === 200,
    "has 8 circadian slots": (r) => JSON.parse(r.body).slots.length === 8,
  });
  sleep(0.05);
}

export function asyncCaptureFlow() {
  const payload = JSON.stringify({
    url: "https://www.instagram.com/reel/MorningSunPMID/",
  });
  const sub = http.post(`${BASE_URL}/v1/captures/url`, payload, {
    headers: {
      "Content-Type": "application/json",
      "X-Osmosis-User-Id": "00000000-0000-4000-8000-000000000002",
    },
  });
  check(sub, {
    "capture 202 Accepted": (r) => r.status === 202,
  });
}
