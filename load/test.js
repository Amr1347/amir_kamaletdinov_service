// Нагрузочный тест k6. Запуск и параметры: см. раздел "Нагрузочное испытание" в README.md
import http from "k6/http";
import { Trend, Rate, Counter } from "k6/metrics";

const BASE = __ENV.BASE_URL || "http://127.0.0.1:8080";
const SCENARIO = __ENV.SCENARIO || "mixed"; // mixed | heavy
const RATE = parseInt(__ENV.RATE || "2"); // запросов в секунду
const DURATION = __ENV.DURATION || "30s";
const OP = __ENV.OP || "summary"; // тяжёлая операция: summary | list_deep
const MAX_ID = parseInt(__ENV.MAX_ID || "75000");
const DEEP_PAGE = parseInt(__ENV.DEEP_PAGE || "1875");
const OUT = __ENV.SUMMARY_OUT || "results/k6_summary.json";

const opDuration = new Trend("op_duration", true);
const opFailed = new Rate("op_failed");
const STATUSES = [0, 400, 401, 404, 422, 500, 502, 503];
const OPS = ["list", "filter", "card", "create", "comment", "status", "summary", "categories", "list_deep"];
const errByStatus = {};
STATUSES.forEach((s) => (errByStatus[s] = new Counter("err_status_" + s)));
const errByOp = {};
OPS.forEach((o) => (errByOp[o] = new Counter("err_op_" + o)));

export const options = {
  scenarios: {
    [SCENARIO]: {
      executor: "constant-arrival-rate",
      rate: RATE,
      timeUnit: "1s",
      duration: DURATION,
      preAllocatedVUs: parseInt(__ENV.PRE_VUS || "20"),
      maxVUs: parseInt(__ENV.MAX_VUS || "300"),
      exec: SCENARIO === "mixed" ? "mixed" : "heavy",
    },
  },
  // единый порог курса: p95 < 500 мс и доля ошибок < 1 %
  thresholds: {
    op_duration: ["p(95)<500"],
    op_failed: ["rate<0.01"],
  },
};

export function setup() {
  const r = http.post(BASE + "/api/login", JSON.stringify({ username: "demo", password: "demo" }), {
    headers: { "Content-Type": "application/json" },
  });
  if (r.status !== 200) throw new Error("login failed: " + r.status);
  return { token: r.json("token") };
}

function rnd(a, b) {
  return a + Math.floor(Math.random() * (b - a + 1));
}
function pick(arr) {
  return arr[rnd(0, arr.length - 1)];
}

// Ожидаемые коды: 200/201; для смены статуса ещё 422 (переход запрещён правилами варианта)
function call(op, method, path, body, auth, expected) {
  const params = {
    headers: { Authorization: "Bearer " + auth.token, "Content-Type": "application/json" },
    responseCallback: http.expectedStatuses(...expected),
    tags: { op: op },
  };
  const url = BASE + path;
  let res;
  if (method === "GET") res = http.get(url, params);
  else if (method === "POST") res = http.post(url, JSON.stringify(body), params);
  else res = http.patch(url, JSON.stringify(body), params);
  const ok = expected.indexOf(res.status) !== -1;
  opDuration.add(res.timings.duration);
  opFailed.add(!ok);
  if (!ok) {
    if (errByStatus[res.status]) errByStatus[res.status].add(1);
    errByOp[op].add(1);
    console.error("ERR op=" + op + " status=" + res.status + " body=" + String(res.body).slice(0, 120));
  }
}

// Профиль нагрузки варианта 2 (вес = доля в потоке, сумма 100)
const PROFILE = [
  [28, (a) => call("list", "GET", "/api/tickets?page=" + rnd(1, 5) + "&size=20", null, a, [200])],
  [15, (a) => call("filter", "GET", "/api/tickets?status=" + pick(["new", "in_progress", "closed"]) + "&page=1&size=20", null, a, [200])],
  [25, (a) => call("card", "GET", "/api/tickets/" + rnd(1, MAX_ID), null, a, [200])],
  [8, (a) => call("create", "POST", "/api/tickets", { title: "load", body: "load test", category_id: rnd(1, 10) }, a, [201])],
  [12, (a) => call("comment", "POST", "/api/tickets/" + rnd(1, MAX_ID) + "/comments", { body: "load comment" }, a, [201])],
  [6, (a) => call("status", "PATCH", "/api/tickets/" + rnd(1, MAX_ID) + "/status", { status: pick(["in_progress", "closed"]) }, a, [200, 422])],
  [2, (a) => call("summary", "GET", "/api/summary", null, a, [200])],
  [4, (a) => call("categories", "GET", "/api/categories", null, a, [200])],
];

export function mixed(data) {
  let x = rnd(1, 100);
  for (const [w, fn] of PROFILE) {
    if (x <= w) return fn(data);
    x -= w;
  }
}

export function heavy(data) {
  if (OP === "list_deep") call("list_deep", "GET", "/api/tickets?page=" + DEEP_PAGE + "&size=20", null, data, [200]);
  else call("summary", "GET", "/api/summary", null, data, [200]);
}

function val(data, name, key) {
  const m = data.metrics[name];
  if (!m) return null;
  const v = m.values || m;
  return v[key] === undefined ? null : v[key];
}

export function handleSummary(data) {
  const out = {
    scenario: SCENARIO,
    op: SCENARIO === "heavy" ? OP : "mixed",
    rate_target: RATE,
    duration: DURATION,
    iterations: val(data, "iterations", "count"),
    rate_actual: val(data, "iterations", "rate"),
    dropped: val(data, "dropped_iterations", "count") || 0,
    p50: val(data, "op_duration", "med"),
    p95: val(data, "op_duration", "p(95)"),
    max: val(data, "op_duration", "max"),
    failed_rate: val(data, "op_failed", "rate"),
    vus_max: val(data, "vus_max", "max"),
    errors_by_status: {},
    errors_by_op: {},
  };
  STATUSES.forEach((s) => { const c = val(data, "err_status_" + s, "count"); if (c) out.errors_by_status[s] = c; });
  OPS.forEach((o) => { const c = val(data, "err_op_" + o, "count"); if (c) out.errors_by_op[o] = c; });
  const line = "rate=" + RATE + " actual=" + (out.rate_actual ? out.rate_actual.toFixed(1) : "?") + " p50=" + (out.p50 ? out.p50.toFixed(1) : "?") +
    " p95=" + (out.p95 ? out.p95.toFixed(1) : "?") + " failed=" + out.failed_rate + " dropped=" + out.dropped + "\n";
  return { [OUT]: JSON.stringify(out, null, 2), stdout: line };
}
