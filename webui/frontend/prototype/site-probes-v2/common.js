(function () {
  "use strict";

  const ICONS = {
    radar: '<circle cx="12" cy="12" r="9"/><path d="M12 3v9l6 3"/><circle cx="12" cy="12" r="1.5" fill="currentColor" stroke="none"/>',
    plus: '<path d="M12 5v14M5 12h14"/>',
    search: '<circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/>',
    settings: '<path d="M4 21v-7M4 10V3M12 21v-9M12 8V3M20 21v-5M20 12V3M1 14h6M9 8h6M17 16h6"/>',
    shield: '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
    play: '<polygon points="6 4 20 12 6 20 6 4" fill="currentColor" stroke="none"/>',
    stop: '<rect x="5" y="5" width="14" height="14" rx="2" fill="currentColor" stroke="none"/>',
    refresh: '<path d="M21 12a9 9 0 0 1-15.5 6.2L3 16"/><path d="M3 21v-5h5"/><path d="M3 12a9 9 0 0 1 15.5-6.2L21 8"/><path d="M21 3v5h-5"/>',
    download: '<path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/>',
    history: '<path d="M3 12a9 9 0 1 0 3-6.7L3 8"/><path d="M3 3v5h5"/><path d="M12 7v5l3 2"/>',
    x: '<path d="M18 6 6 18M6 6l12 12"/>',
    check: '<path d="m5 12 4 4L19 6"/>',
    alert: '<path d="M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z"/><path d="M12 9v4M12 17h.01"/>',
    clock: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    globe: '<circle cx="12" cy="12" r="9"/><path d="M3 12h18"/><path d="M12 3a15 15 0 0 1 0 18"/><path d="M12 3a15 15 0 0 0 0 18"/>',
    info: '<circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/>',
    edit: '<path d="M12 20h9"/><path d="M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4z"/>',
    trash: '<path d="M3 6h18"/><path d="M8 6V4h8v2"/><path d="M19 6l-1 14H6L5 6"/><path d="M10 11v6M14 11v6"/>',
    chevronRight: '<path d="m9 18 6-6-6-6"/>',
    cloud: '<path d="M17.5 19a4.5 4.5 0 0 0 .5-8.97A6 6 0 0 0 6.1 9.4 4 4 0 0 0 6 19z"/>',
    list: '<path d="M8 6h13M8 12h13M8 18h13M3 6h.01M3 12h.01M3 18h.01"/>',
    activity: '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>'
  };

  function icon(name, size) {
    var s = size || 16;
    return '<svg class="icon" width="' + s + '" height="' + s + '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">' + (ICONS[name] || "") + "</svg>";
  }

  function esc(value) {
    return String(value == null ? "" : value)
      .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;").replace(/'/g, "&#39;");
  }

  function deepCopy(value) {
    return JSON.parse(JSON.stringify(value));
  }

  var VERDICTS = {
    ok: { label: "正常", tone: "ok", rank: 4 },
    suspected_suspended: { label: "疑似停止解析", tone: "danger", rank: 0 },
    dns_error: { label: "解析异常", tone: "warn", rank: 2 },
    web_unreachable: { label: "无法访问", tone: "web", rank: 1 },
    probe_error: { label: "探测失败", tone: "neutral", rank: 3 }
  };
  var VERDICT_KEYS = ["ok", "suspected_suspended", "dns_error", "web_unreachable", "probe_error"];

  var REASONS = {
    ok: "DNS 与 Web 探测正常",
    suspected_suspended: "DNS 解析正常，命中停放特征：正文「domain is parked」",
    dns_error: "DNS 返回 SERVFAIL",
    web_unreachable: "robots.txt 在 HTTPS 与 HTTP 回退后均无响应",
    probe_error: "DoH 主备解析器均不可达（探测端问题）"
  };

  var MODE_LABELS = {
    standard: "标准（GET）",
    head: "轻量（HEAD）",
    minimal: "极简（仅 DNS + robots.txt）"
  };

  function verdictInfo(verdict) {
    if (!verdict) return { label: "未拨测", tone: "muted", rank: 5 };
    return VERDICTS[verdict] || { label: verdict, tone: "neutral", rank: 6 };
  }

  function verdictBadge(verdict) {
    var info = verdictInfo(verdict);
    return '<span class="badge ' + info.tone + '"><span class="dot"></span>' + info.label + "</span>";
  }

  function modeLabel(mode) {
    return MODE_LABELS[mode] || mode;
  }

  function dohLabel(doh) {
    return doh === "google" ? "Google DoH" : "Cloudflare DoH";
  }

  function egressModeLabel(mode) {
    return mode === "proxy" ? "拨测代理池" : "直连";
  }

  function triggerLabel(trigger) {
    return trigger === "scheduled" ? "定时" : "手动";
  }

  function statusLabel(status) {
    if (status === "running") return "进行中";
    if (status === "done") return "已完成";
    if (status === "cancelled") return "已取消";
    if (status === "interrupted") return "已中断";
    return status;
  }

  function statusBadge(status) {
    var tone = status === "done" ? "ok" : status === "running" ? "accent" : status === "interrupted" ? "warn" : "warn";
    return '<span class="badge ' + tone + '"><span class="dot"></span>' + statusLabel(status) + "</span>";
  }

  function nowStamp(offsetMinutes) {
    var d = new Date(Date.now() + (offsetMinutes || 0) * 60000);
    var p = function (n) { return String(n).padStart(2, "0"); };
    return p(d.getMonth() + 1) + "-" + p(d.getDate()) + " " + p(d.getHours()) + ":" + p(d.getMinutes());
  }

  function formatElapsed(ms) {
    if (ms == null) return "—";
    if (ms < 1000) return ms + "ms";
    if (ms < 60000) return (ms / 1000).toFixed(1) + "s";
    var m = Math.floor(ms / 60000);
    var s = Math.round((ms % 60000) / 1000);
    return m + "m " + s + "s";
  }

  function stageData(verdict) {
    if (!verdict) {
      return { dnsSummary: "—", dnsDetail: "尚未拨测", robotsSummary: "—", robotsDetail: "尚未拨测", homeSummary: "—", homeDetail: "尚未拨测" };
    }
    if (verdict === "dns_error") {
      return {
        dnsSummary: "SERVFAIL",
        dnsDetail: "状态：SERVFAIL\n解析器：Cloudflare DoH（已尝试备用 Google DoH）\n错误：权威 DNS 服务器暂时失败\n耗时：1240ms",
        robotsSummary: "未探测", robotsDetail: "DNS 阶段未通过，跳过 robots.txt",
        homeSummary: "未探测", homeDetail: "DNS 阶段未通过，跳过首页"
      };
    }
    if (verdict === "probe_error") {
      return {
        dnsSummary: "DoH 不可用",
        dnsDetail: "状态：unavailable\n主解析器：Cloudflare DoH 请求超时\n备用解析器：Google DoH 请求超时\n说明：探测端网络或出口异常，不代表站点故障",
        robotsSummary: "未探测", robotsDetail: "DoH 阶段不可用，跳过 robots.txt",
        homeSummary: "未探测", homeDetail: "DoH 阶段不可用，跳过首页"
      };
    }
    if (verdict === "web_unreachable") {
      return {
        dnsSummary: "192.0.2.10",
        dnsDetail: "状态：ok (NOERROR)\n解析器：Cloudflare DoH\nA：192.0.2.10\n耗时：46ms",
        robotsSummary: "连接失败 · 5012ms",
        robotsDetail: "未收到 HTTP 响应\n协议：HTTPS → HTTP 回退\n请求方法：HEAD → GET\n错误：连接失败\n耗时：5012ms",
        homeSummary: "未探测", homeDetail: "robots.txt 未响应，跳过首页"
      };
    }
    if (verdict === "suspected_suspended") {
      return {
        dnsSummary: "185.199.108.153",
        dnsDetail: "状态：ok (NOERROR)\n解析器：Cloudflare DoH\nA：185.199.108.153\n耗时：58ms",
        robotsSummary: "200 · 210ms",
        robotsDetail: "已收到 HTTP 响应\n协议：HTTPS\n请求方法：GET\n状态码：200\n最终 URL：https://parking.example/\n耗时：210ms\n特征：正文命中「domain is parked」",
        homeSummary: "200 · 520ms",
        homeDetail: "已收到 HTTP 响应\n协议：HTTPS\n请求方法：GET\n状态码：200\n耗时：520ms\n特征：正文命中「domain is parked」"
      };
    }
    return {
      dnsSummary: "93.184.216.34",
      dnsDetail: "状态：ok (NOERROR)\n解析器：Cloudflare DoH\nA：93.184.216.34\n耗时：52ms",
      robotsSummary: "200 · 142ms",
      robotsDetail: "已收到 HTTP 响应\n协议：HTTPS\n请求方法：HEAD\n状态码：200\n耗时：142ms",
      homeSummary: "200 · 318ms",
      homeDetail: "已收到 HTTP 响应\n协议：HTTPS\n请求方法：HEAD\n状态码：200\n耗时：318ms"
    };
  }

  function makeSite(o) {
    var stages = stageData(o.verdict);
    var base = {
      id: 0, host: "", note: "", enabled: true, source: "manual", cfAccount: "",
      verdict: null, reason: "尚未拨测", failures: 0, checked: "—",
      egressOverride: "inherit", modeOverride: "inherit"
    };
    var site = Object.assign(base, o);
    Object.assign(site, stages);
    if (!o.reason) site.reason = o.verdict ? (REASONS[o.verdict] || "") : "尚未拨测";
    return site;
  }

  function cloneSites() {
    return [
      makeSite({ id: 1, host: "example.com", note: "主站", verdict: "ok", checked: "12-27 15:20" }),
      makeSite({ id: 2, host: "www.example.com", note: "官网静态站", verdict: "ok", egressOverride: "direct", checked: "12-27 15:20" }),
      makeSite({ id: 3, host: "shop.example.com", note: "商城", verdict: "ok", egressOverride: "proxy", source: "cloudflare", cfAccount: "主账号", checked: "12-27 15:20" }),
      makeSite({ id: 4, host: "blog.example.com", note: "博客", verdict: "suspected_suspended", failures: 2, source: "cloudflare", cfAccount: "主账号", checked: "12-27 15:20" }),
      makeSite({ id: 5, host: "old.example.com", note: "旧站", verdict: "web_unreachable", failures: 4, source: "cloudflare", cfAccount: "主账号", checked: "12-27 15:20" }),
      makeSite({ id: 6, host: "api.example.com", note: "接口站", verdict: "dns_error", failures: 1, egressOverride: "direct", checked: "12-27 15:20" }),
      makeSite({ id: 7, host: "proxy-site.example.com", note: "仅代理可访问", verdict: "ok", checked: "12-27 15:20" }),
      makeSite({ id: 8, host: "paused.example.com", note: "归档站，暂停自动拨测", verdict: "ok", enabled: false, checked: "12-26 18:10" }),
      makeSite({ id: 9, host: "new.example.com", note: "新注册，等待首轮拨测", verdict: null, checked: "—" }),
      makeSite({ id: 10, host: "probe-fail.example.com", note: "探测端异常示例", verdict: "probe_error", failures: 1, source: "cloudflare", cfAccount: "备用账号", checked: "12-27 15:20" })
    ];
  }

  function defaultSettings() {
    return {
      scheduleEnabled: true,
      interval: 60,
      probeMode: "head",
      doh: "cloudflare",
      egressMode: "proxy",
      proxies: [
        { id: "p1", url: "http://127.0.0.1:7897", enabled: true, test: null },
        { id: "p2", url: "http://user:secret@10.0.0.8:8080", enabled: false, test: null }
      ]
    };
  }

  function maskProxyUrl(url) {
    return String(url || "").replace(/\/\/[^@/]+@/, "//***:***@");
  }

  function effectiveEgress(site, settings) {
    if (site.egressOverride === "direct" || site.egressOverride === "proxy") return site.egressOverride;
    return settings.egressMode === "proxy" ? "proxy" : "direct";
  }

  function effectiveMode(site, settings) {
    if (site.modeOverride === "standard" || site.modeOverride === "head" || site.modeOverride === "minimal") return site.modeOverride;
    return settings.probeMode;
  }

  function enabledProxyCount(settings) {
    return settings.proxies.filter(function (p) { return p.enabled; }).length;
  }

  function normalizeHost(raw) {
    var v = String(raw || "").trim().toLowerCase();
    if (!v) return "";
    v = v.replace(/^https?:\/\//, "").split("/")[0].split("?")[0].split("#")[0];
    v = v.replace(/:\d+$/, "").replace(/\.$/, "");
    if (!v || /\s/.test(v) || !v.includes(".") || v.startsWith(".") || v.endsWith(".") || v.indexOf("..") >= 0) return "";
    if (!/^[a-z0-9.-]+$/.test(v)) return "";
    if (!/^[a-z0-9]/.test(v) || !/[a-z0-9]$/.test(v)) return "";
    return v;
  }

  function parseHostList(text) {
    var tokens = String(text || "").split(/[\r\n,;]+/);
    var valid = [];
    var seen = {};
    var invalid = [];
    tokens.forEach(function (token) {
      var raw = token.trim();
      if (!raw) return;
      var host = normalizeHost(raw);
      if (!host) { invalid.push(raw); return; }
      if (!seen[host]) { seen[host] = true; valid.push(host); }
    });
    return { valid: valid, invalid: invalid };
  }

  function verdictForHost(host) {
    var h = String(host || "").toLowerCase();
    if (h.includes("blog") || h.includes("promo")) return "suspected_suspended";
    if (h.includes("old")) return "web_unreachable";
    if (h.includes("api")) return "dns_error";
    if (h.includes("probe-fail") || h.includes("bad")) return "probe_error";
    return "ok";
  }

  function resultForHost(host, verdict) {
    var v = verdict || verdictForHost(host);
    var stages = stageData(v);
    return Object.assign({
      host: host, verdict: v, reason: REASONS[v] || "", checked: nowStamp()
    }, stages);
  }

  var CF_ZONES = [
    { zone: "example.com", account: "主账号" },
    { zone: "www.example.com", account: "主账号" },
    { zone: "shop.example.com", account: "主账号" },
    { zone: "blog.example.com", account: "主账号" },
    { zone: "old.example.com", account: "主账号" },
    { zone: "new-site.example.com", account: "主账号" },
    { zone: "cdn.example.com", account: "主账号" },
    { zone: "img.example.com", account: "主账号" },
    { zone: "promo.example.com", account: "主账号" },
    { zone: "api.example.com", account: "备用账号" },
    { zone: "probe-fail.example.com", account: "备用账号" },
    { zone: "backup.example.com", account: "备用账号" },
    { zone: "static.example.com", account: "备用账号" }
  ];

  function addSitesFromHosts(sites, hosts, meta) {
    meta = meta || {};
    var existing = {};
    sites.forEach(function (s) { existing[s.host] = true; });
    var maxId = sites.reduce(function (m, s) { return Math.max(m, s.id); }, 0);
    var added = [];
    hosts.forEach(function (host) {
      if (existing[host]) return;
      existing[host] = true;
      maxId += 1;
      var site = makeSite({
        id: maxId, host: host, note: "", enabled: true,
        source: meta.source || "manual", cfAccount: meta.cfAccount || "",
        verdict: null, checked: "—"
      });
      sites.push(site);
      added.push(site);
    });
    return added;
  }

  function emptyCounts() {
    return { ok: 0, suspected_suspended: 0, dns_error: 0, web_unreachable: 0, probe_error: 0 };
  }

  function countRunItems(items) {
    var counts = emptyCounts();
    (items || []).forEach(function (it) {
      if (it.status === "done" && it.verdict && counts[it.verdict] != null) counts[it.verdict] += 1;
    });
    return counts;
  }

  function retryableHosts(run) {
    return (run.items || []).filter(function (it) {
      return it.status === "cancelled" || (it.status === "done" && it.verdict === "probe_error");
    }).map(function (it) { return it.host; });
  }

  function applyRunToSites(sites, run) {
    var map = {};
    sites.forEach(function (s) { map[s.host] = s; });
    (run.items || []).forEach(function (it) {
      if (it.status !== "done" || !it.result) return;
      var site = map[it.host];
      if (!site) return;
      var r = it.result;
      site.verdict = r.verdict;
      site.reason = r.reason;
      site.dnsSummary = r.dnsSummary;
      site.dnsDetail = r.dnsDetail;
      site.robotsSummary = r.robotsSummary;
      site.robotsDetail = r.robotsDetail;
      site.homeSummary = r.homeSummary;
      site.homeDetail = r.homeDetail;
      site.checked = r.checked;
      if (r.verdict === "ok") site.failures = 0;
      else if (!site.failures) site.failures = 1;
    });
    return sites;
  }

  function cloneRun(run) {
    return deepCopy(run);
  }

  var runSeq = 0;
  function newRunId() {
    runSeq += 1;
    return "r-" + String(Date.now()).slice(-6) + "-" + runSeq;
  }

  function createRunController(options) {
    var hosts = options.hosts || [];
    var run = {
      id: options.id || newRunId(),
      startedAt: nowStamp(),
      finishedAt: "",
      elapsedMs: 0,
      trigger: options.trigger || "manual",
      scope: options.scope || "selected",
      scopeLabel: options.scopeLabel || scopeLabel(options.scope || "selected"),
      status: "running",
      total: hosts.length,
      processed: 0,
      egressOverride: options.egressOverride || "inherit",
      mode: options.mode || "inherit",
      retryOf: options.retryOf || null,
      items: hosts.map(function (h) { return { host: h, status: "pending", verdict: "", result: null }; }),
      counts: emptyCounts()
    };
    var i = 0;
    var cancelled = false;
    var timer = null;
    var startTimer = null;
    var t0 = Date.now();
    var stepDelay = options.stepDelay || 480;

    function emit() {
      run.elapsedMs = Date.now() - t0;
      run.processed = run.items.filter(function (it) { return it.status === "done"; }).length;
      run.counts = countRunItems(run.items);
      var running = null;
      for (var k = 0; k < run.items.length; k++) {
        if (run.items[k].status === "running") { running = run.items[k]; break; }
      }
      run.currentHost = running ? running.host : "";
      if (options.onTick) options.onTick(cloneRun(run));
    }

    function finish(status) {
      run.status = status;
      run.finishedAt = nowStamp();
      run.elapsedMs = Date.now() - t0;
      run.processed = run.items.filter(function (it) { return it.status === "done"; }).length;
      run.counts = countRunItems(run.items);
      run.currentHost = "";
      var snap = cloneRun(run);
      if (options.onTick) options.onTick(snap);
      if (options.onDone) options.onDone(snap);
    }

    function next() {
      if (cancelled) return;
      if (i >= hosts.length) { finish("done"); return; }
      var item = run.items[i];
      item.status = "running";
      emit();
      timer = setTimeout(function () {
        if (cancelled) return;
        var verdict = verdictForHost(item.host);
        item.status = "done";
        item.verdict = verdict;
        item.result = resultForHost(item.host, verdict);
        i += 1;
        run.items.forEach(function (it) { if (it.status === "running") it.status = "done"; });
        emit();
        if (i >= hosts.length) { finish("done"); return; }
        next();
      }, stepDelay);
    }

    startTimer = setTimeout(next, 180);

    return {
      cancel: function () {
        if (cancelled || run.status !== "running") return;
        cancelled = true;
        clearTimeout(startTimer);
        clearTimeout(timer);
        run.items.forEach(function (it) {
          if (it.status !== "done") it.status = "cancelled";
        });
        finish("cancelled");
      }
    };
  }

  function scopeLabel(scope) {
    if (scope === "all") return "全部启用站点";
    if (scope === "adhoc") return "一次性拨测";
    if (scope === "retry") return "重试失败/未完成";
    return "已选站点";
  }

  function makeStaticRun(cfg) {
    var items = (cfg.hosts || []).map(function (host, idx) {
      if (cfg.cancelFrom != null && idx >= cfg.cancelFrom) {
        return { host: host, status: "cancelled", verdict: "", result: null };
      }
      var v = verdictForHost(host);
      return { host: host, status: "done", verdict: v, result: resultForHost(host, v) };
    });
    return {
      id: cfg.id, startedAt: cfg.startedAt, finishedAt: cfg.finishedAt || cfg.startedAt,
      elapsedMs: cfg.elapsedMs || 20000, trigger: cfg.trigger || "manual",
      scope: cfg.scope || "selected", scopeLabel: cfg.scopeLabel || scopeLabel(cfg.scope || "selected"),
      status: cfg.status || "done", total: items.length,
      processed: items.filter(function (x) { return x.status === "done"; }).length,
      egressOverride: cfg.egressOverride || "inherit", mode: cfg.mode || "inherit",
      retryOf: cfg.retryOf || null, items: items, counts: countRunItems(items)
    };
  }

  function sampleRuns() {
    var allHosts = ["example.com", "www.example.com", "shop.example.com", "blog.example.com", "old.example.com", "api.example.com", "proxy-site.example.com", "probe-fail.example.com"];
    return [
      makeStaticRun({ id: "r-sample-1", startedAt: "12-27 15:00", finishedAt: "12-27 15:00", elapsedMs: 42000, trigger: "scheduled", scope: "all", scopeLabel: "全部启用站点", hosts: allHosts, status: "done" }),
      makeStaticRun({ id: "r-sample-2", startedAt: "12-27 14:10", finishedAt: "12-27 14:10", elapsedMs: 14600, trigger: "manual", scope: "adhoc", scopeLabel: "一次性拨测（3 个域名，不加入清单）", hosts: ["promo.example.com", "new-site.example.com", "static.example.com"], egressOverride: "proxy", status: "done" }),
      makeStaticRun({ id: "r-sample-4", startedAt: "12-27 13:12", finishedAt: "12-27 13:12", elapsedMs: 21300, trigger: "manual", scope: "retry", scopeLabel: "重试失败/未完成（2 个站点）", hosts: ["api.example.com", "new.example.com"], retryOf: "r-sample-3", status: "done" }),
      makeStaticRun({ id: "r-sample-3", startedAt: "12-27 13:05", finishedAt: "12-27 13:05", elapsedMs: 28600, trigger: "manual", scope: "selected", scopeLabel: "已选 4 个站点", hosts: ["blog.example.com", "old.example.com", "api.example.com", "new.example.com"], cancelFrom: 2, status: "cancelled" }),
      makeStaticRun({ id: "r-sample-5", startedAt: "12-26 23:00", finishedAt: "12-26 23:00", elapsedMs: 11800, trigger: "scheduled", scope: "all", scopeLabel: "全部启用站点", hosts: ["example.com", "www.example.com", "shop.example.com", "blog.example.com", "old.example.com", "api.example.com", "proxy-site.example.com", "new.example.com", "probe-fail.example.com"], cancelFrom: 4, status: "interrupted" })
    ];
  }

  function siteHistoryFor(site, settings) {
    if (!site.verdict) return [];
    var effEgress = effectiveEgress(site, settings);
    var effMode = effectiveMode(site, settings);
    var times = ["12-27 14:00", "12-27 13:00", "12-27 12:00", "12-27 11:00"];
    var rows = [{ time: site.checked || "12-27 15:20", trigger: "手动", verdict: site.verdict, reason: site.reason, egress: effEgress, mode: effMode }];
    var older;
    if (site.verdict === "ok") older = ["ok", "ok", "ok", "ok"];
    else if (site.verdict === "suspected_suspended") older = ["suspected_suspended", "ok", "ok"];
    else older = [site.verdict, site.verdict, "ok"];
    older.forEach(function (v, idx) {
      rows.push({ time: times[idx], trigger: idx % 2 === 0 ? "定时" : "手动", verdict: v, reason: REASONS[v] || "", egress: effEgress, mode: effMode });
    });
    return rows.slice(0, 5);
  }

  /* toast */
  function toast(message, tone) {
    var root = document.getElementById("sp-toasts");
    if (!root) {
      root = document.createElement("div");
      root.id = "sp-toasts";
      root.className = "sp-toasts";
      root.setAttribute("aria-live", "polite");
      document.body.appendChild(root);
    }
    var el = document.createElement("div");
    el.className = "sp-toast" + (tone ? " " + tone : "");
    el.textContent = message;
    root.appendChild(el);
    setTimeout(function () { el.remove(); }, 3200);
  }

  /* modal */
  var modalRoot = null;
  function openModal(html, opts) {
    opts = opts || {};
    closeModal();
    modalRoot = document.createElement("div");
    modalRoot.className = "sp-modal-backdrop";
    modalRoot.innerHTML = '<div class="sp-modal ' + (opts.size || "") + '" role="dialog" aria-modal="true">' + html + "</div>";
    document.body.appendChild(modalRoot);
    if (opts.dismissible) {
      modalRoot.addEventListener("mousedown", function (e) {
        if (e.target === modalRoot) closeModal();
      });
    }
    modalRoot.querySelectorAll("[data-modal-close]").forEach(function (btn) {
      btn.addEventListener("click", closeModal);
    });
    var focusEl = modalRoot.querySelector("[data-autofocus]") || modalRoot.querySelector("input:not([type=hidden]), select, textarea, button");
    if (focusEl) setTimeout(function () { focusEl.focus(); }, 20);
    return modalRoot;
  }
  function closeModal() {
    if (modalRoot) { modalRoot.remove(); modalRoot = null; }
  }
  document.addEventListener("keydown", function (e) {
    if (e.key !== "Escape" || !modalRoot) return;
    var cancel = modalRoot.querySelector("[data-modal-cancel]");
    if (cancel) { cancel.click(); return; }
    var closeBtn = modalRoot.querySelector("[data-modal-close]");
    if (closeBtn) closeBtn.click();
  });

  function modalHeader(title, subtitle, iconName) {
    return '<div class="sp-modal-head"><div><h2 class="sp-modal-title">' + (iconName ? icon(iconName, 16) : "") + esc(title) + "</h2>" +
      (subtitle ? '<p class="sp-modal-sub">' + subtitle + "</p>" : "") +
      '</div><button type="button" class="icon-btn" data-modal-close aria-label="关闭">' + icon("x", 17) + "</button></div>";
  }

  /* site detail */
  function stageCard(name, summary, detail, toneClass) {
    return '<div class="stage-card"><div class="stage-head"><span class="stage-name">' + name + '</span><span class="stage-sum ' + (toneClass || "") + '">' + esc(summary) + '</span></div><div class="stage-lines">' + esc(detail) + "</div></div>";
  }

  function renderSiteDetailBody(site, settings) {
    var v = verdictInfo(site.verdict);
    var effEgress = effectiveEgress(site, settings);
    var effMode = effectiveMode(site, settings);
    var sourceLabel = site.source === "cloudflare" ? ("Cloudflare · " + (site.cfAccount || "域名目录")) : "手动添加";
    var modeOpts = [
      ["inherit", "跟随默认（" + modeLabel(settings.probeMode) + "）"],
      ["standard", modeLabel("standard")],
      ["head", modeLabel("head")],
      ["minimal", modeLabel("minimal")]
    ];
    var egressOpts = [
      ["inherit", "跟随默认（" + egressModeLabel(settings.egressMode) + "）"],
      ["direct", "直连"],
      ["proxy", "拨测代理池"]
    ];
    var historyRows = siteHistoryFor(site, settings);
    var historyHtml = historyRows.length ? historyRows.map(function (row) {
      return '<div class="history-row"><span class="h-time">' + esc(row.time) + '</span><span class="sub">' + row.trigger + '</span><span class="h-reason" title="' + esc(row.reason) + '">' + esc(row.reason) + "</span>" +
        '<span class="h-cond">' + egressModeLabel(row.egress) + " · " + esc(modeLabel(row.mode).replace(/（.*/, "")) + "</span></div>";
    }).join("") : '<div class="empty-inline">尚无拨测历史</div>';

    return '<div class="site-detail" data-site-detail data-site-id="' + site.id + '">' +
      '<div class="detail-top"><div><div class="detail-host-row"><code class="detail-host">' + esc(site.host) + "</code>" + verdictBadge(site.verdict) +
        (site.enabled ? "" : '<span class="tag">已暂停自动拨测</span>') +
        '<span class="tag">' + esc(sourceLabel) + "</span></div>" +
        (site.note ? '<div class="sub" style="margin-top:3px">' + esc(site.note) + "</div>" : "") +
      "</div>" +
      '<button type="button" class="btn primary" data-detail-run>' + icon("play", 13) + "立即拨测该站</button></div>" +
      '<div class="reason-box tone-' + v.tone + '"><div class="reason-main">' + icon("info", 15) + "<div><strong>" + v.label + "</strong>：" + esc(site.reason) + "</div></div>" +
      '<div class="conditions"><span>生效出口：<b>' + egressModeLabel(effEgress) + "</b></span><span>探测方式：<b>" + esc(modeLabel(effMode)) + "</b></span><span>DoH：<b>" + esc(dohLabel(settings.doh)) + '</b></span><span>拨测时间：<b>' + esc(site.checked || "—") + "</b></span></div></div>" +
      '<div class="stage-grid">' +
        stageCard("DNS 解析", site.dnsSummary, site.dnsDetail, "") +
        stageCard("robots.txt", site.robotsSummary, site.robotsDetail, "") +
        stageCard("首页（参考）", site.homeSummary, site.homeDetail, "") +
      "</div>" +
      '<div class="detail-section"><h3 class="section-title">单站设置</h3><div class="detail-form-grid">' +
        '<label class="switch-row"><span class="switch"><input type="checkbox" id="sp-detail-enabled" ' + (site.enabled ? "checked" : "") + '><span></span></span><span><b>参与定时拨测</b><small>暂停后不进入定时与“立即拨测全部启用”范围；仍可在列表中手动立即拨测。</small></span></label>' +
        '<label class="field"><span class="field-label">探测方式</span><select class="select" id="sp-detail-mode">' + modeOpts.map(function (o) { return '<option value="' + o[0] + '" ' + (site.modeOverride === o[0] ? "selected" : "") + ">" + esc(o[1]) + "</option>"; }).join("") + '</select><span class="hint">单站覆盖优先于全局默认探测方式</span></label>' +
        '<label class="field"><span class="field-label">拨测出口</span><select class="select" id="sp-detail-egress">' + egressOpts.map(function (o) { return '<option value="' + o[0] + '" ' + (site.egressOverride === o[0] ? "selected" : "") + ">" + esc(o[1]) + "</option>"; }).join("") + '</select><span class="hint">优先级：单次拨测选择 &gt; 单站覆盖 &gt; 全局默认</span></label>' +
      "</div></div>" +
      '<div class="detail-section"><h3 class="section-title">最近结果 <span class="sub">站点历史保留 30 天</span></h3><div class="history-mini">' + historyHtml + "</div></div>" +
    "</div>";
  }

  function bindSiteDetail(root, site, settings, handlers) {
    var enabled = root.querySelector("#sp-detail-enabled");
    if (enabled) enabled.addEventListener("change", function () { handlers.onUpdate({ enabled: enabled.checked }); });
    var mode = root.querySelector("#sp-detail-mode");
    if (mode) mode.addEventListener("change", function () { handlers.onUpdate({ modeOverride: mode.value }); });
    var egress = root.querySelector("#sp-detail-egress");
    if (egress) egress.addEventListener("change", function () { handlers.onUpdate({ egressOverride: egress.value }); });
    var runBtn = root.querySelector("[data-detail-run]");
    if (runBtn) runBtn.addEventListener("click", function () { handlers.onRun(site); });
  }

  function openSiteDetail(site, opts) {
    function render() {
      var root = openModal(modalHeader("站点详情 · " + site.host, "查看最新结论、各阶段详情与单站覆盖设置；更改即时保存（原型演示）。", "globe") +
        '<div class="sp-modal-body" data-detail-mount></div>', { size: "wide", dismissible: true });
      var mount = root.querySelector("[data-detail-mount]");
      mount.innerHTML = renderSiteDetailBody(site, opts.settings);
      bindSiteDetail(mount, site, opts.settings, {
        onUpdate: function (patch) {
          opts.onUpdate(site, patch);
          render();
        },
        onRun: function (s) { opts.onRun(s); }
      });
    }
    render();
  }

  /* egress editor */
  function mountEgressEditor(container, opts) {
    var draft = deepCopy(opts.settings);
    var newUrl = "";
    var error = "";

    function render() {
      var enabledCount = draft.proxies.filter(function (p) { return p.enabled; }).length;
      container.innerHTML = '<div class="egress-editor">' +
        '<div class="egress-note">' + icon("info", 15) + '<div>拨测出口仅用于网站拨测，与 Cloudflare API 出口代理<b>相互独立</b>；不共用配置，也不会自动回退。生效顺序：单次拨测显式选择 &gt; 单站覆盖 &gt; 全局默认。</div></div>' +
        '<section class="egress-section"><h3 class="section-title">默认出口</h3><div class="egress-options">' +
          '<label class="radio-card ' + (draft.egressMode === "direct" ? "is-checked" : "") + '"><input type="radio" name="spDefaultEgress" value="direct" ' + (draft.egressMode === "direct" ? "checked" : "") + '><span><b>直连</b><small>不经过任何代理，适合可直接访问的站点</small></span></label>' +
          '<label class="radio-card ' + (draft.egressMode === "proxy" ? "is-checked" : "") + '"><input type="radio" name="spDefaultEgress" value="proxy" ' + (draft.egressMode === "proxy" ? "checked" : "") + '><span><b>拨测代理池</b><small>按站点轮询使用已启用的拨测代理；需要至少启用一个代理</small></span></label>' +
        "</div>" + (draft.egressMode === "proxy" && enabledCount === 0 ? '<div class="msg warn">' + icon("alert", 15) + "<div>默认出口为拨测代理池，但还没有启用的代理。请至少启用或添加一个代理。</div></div>" : "") + "</section>" +
        '<section class="egress-section"><div class="section-row"><h3 class="section-title">拨测代理 <span class="sub">已启用 ' + enabledCount + " / " + draft.proxies.length + '</span></h3><button type="button" class="btn small" data-egress-discover>' + icon("search", 13) + '发现本机代理</button></div>' +
        '<div class="proxy-list">' + (draft.proxies.length ? draft.proxies.map(function (p) {
          return '<div class="proxy-row" data-proxy-id="' + p.id + '">' +
            '<span class="switch"><input type="checkbox" data-proxy-toggle ' + (p.enabled ? "checked" : "") + ' aria-label="启用代理 ' + esc(maskProxyUrl(p.url)) + '"><span></span></span>' +
            '<code class="proxy-url" title="' + esc(maskProxyUrl(p.url)) + '">' + esc(maskProxyUrl(p.url)) + "</code>" +
            '<span class="proxy-state ' + (p.enabled ? "" : "is-off") + '">' + (p.enabled ? "已启用" : "已停用") + "</span>" +
            '<span class="proxy-test ' + (p.test ? (p.test.ok ? "ok" : "error") : "") + '">' + (p.test ? esc(p.test.text) : "") + "</span>" +
            '<button type="button" class="btn small ghost" data-proxy-test>测试</button>' +
            '<button type="button" class="icon-btn" data-proxy-delete aria-label="删除代理 ' + esc(maskProxyUrl(p.url)) + '">' + icon("trash", 14) + "</button></div>";
        }).join("") : '<div class="empty-inline">还没有拨测代理。</div>') + "</div>" +
        '<div class="add-proxy-row"><input class="input" data-proxy-input placeholder="http(s)://[user:pass@]host:port" value="' + esc(newUrl) + '" aria-label="添加代理地址"><button type="button" class="btn" data-proxy-add>添加代理</button></div>' +
        '<p class="hint">仅支持 HTTP/HTTPS 代理；地址脱敏显示，凭据不回显，不进入日志、导出或错误信息。本机发现只读查询代理进程、mihomo 配置与控制口，不保存结果（原型模拟）。</p></section>' +
        (error ? '<div class="msg error">' + icon("alert", 15) + "<div>" + esc(error) + "</div></div>" : "") +
        '<div class="egress-actions"><span class="hint">' + icon("shield", 13) + "配置仅作用于拨测模块</span><span class=\"spacer\"></span>" +
          (opts.onCancel ? '<button type="button" class="btn" data-egress-cancel data-modal-cancel>取消</button>' : "") +
          '<button type="button" class="btn primary" data-egress-save>保存出口配置</button></div>' +
      "</div>";
      bind();
    }

    function bind() {
      container.querySelectorAll('input[name="spDefaultEgress"]').forEach(function (radio) {
        radio.addEventListener("change", function () {
          draft.egressMode = radio.value;
          error = "";
          render();
        });
      });
      container.querySelectorAll("[data-proxy-id]").forEach(function (row) {
        var id = row.getAttribute("data-proxy-id");
        var proxy = draft.proxies.find(function (p) { return p.id === id; });
        if (!proxy) return;
        var toggle = row.querySelector("[data-proxy-toggle]");
        if (toggle) toggle.addEventListener("change", function () {
          proxy.enabled = toggle.checked;
          error = "";
          render();
        });
        var testBtn = row.querySelector("[data-proxy-test]");
        if (testBtn) testBtn.addEventListener("click", function () {
          proxy.test = { ok: true, text: "测试中…" };
          render();
          setTimeout(function () {
            var target = draft.proxies.find(function (p) { return p.id === id; });
            if (!target) return;
            target.test = { ok: true, text: "成功 · 86ms" };
            if (document.body.contains(container)) render();
          }, 320);
        });
        var delBtn = row.querySelector("[data-proxy-delete]");
        if (delBtn) delBtn.addEventListener("click", function () {
          draft.proxies = draft.proxies.filter(function (p) { return p.id !== id; });
          error = "";
          render();
        });
      });
      var input = container.querySelector("[data-proxy-input]");
      if (input) input.addEventListener("input", function () { newUrl = input.value; });
      var addBtn = container.querySelector("[data-proxy-add]");
      if (addBtn) addBtn.addEventListener("click", function () {
        var value = newUrl.trim();
        if (!/^https?:\/\/[^\s/@]+(:\d+)?(\/[^\s]*)?$/i.test(value) && !/^https?:\/\/[^\s/@]+@[^\s/]+:\d+$/i.test(value)) {
          error = "请输入合法的 HTTP/HTTPS 代理地址，例如 http://127.0.0.1:7897。";
          render();
          return;
        }
        if (draft.proxies.some(function (p) { return p.url === value; })) {
          error = "该代理地址已在列表中。";
          render();
          return;
        }
        draft.proxies.push({ id: "p-" + Date.now(), url: value, enabled: true, test: null });
        newUrl = "";
        error = "";
        render();
      });
      var discover = container.querySelector("[data-egress-discover]");
      if (discover) discover.addEventListener("click", function () {
        if (draft.proxies.some(function (p) { return p.url === "http://127.0.0.1:7890"; })) {
          toast("未发现新的可用本机代理（原型模拟）");
          return;
        }
        draft.proxies.push({ id: "p-" + Date.now(), url: "http://127.0.0.1:7890", enabled: true, test: { ok: true, text: "已发现 · 可用" } });
        error = "";
        render();
        toast("已添加本机代理 http://127.0.0.1:7890（原型模拟）", "ok");
      });
      var save = container.querySelector("[data-egress-save]");
      if (save) save.addEventListener("click", function () {
        if (draft.egressMode === "proxy" && enabledProxyCount(draft) === 0) {
          error = "当前默认出口为拨测代理池，至少需要启用一个代理；或把默认出口改为直连。";
          render();
          return;
        }
        opts.onSave(deepCopy(draft));
      });
      var cancel = container.querySelector("[data-egress-cancel]");
      if (cancel) cancel.addEventListener("click", function () { if (opts.onCancel) opts.onCancel(); });
    }

    render();
  }

  function openEgressDialog(opts) {
    var root = openModal(modalHeader("拨测出口配置", "独立于 Cloudflare API 出口代理，仅作用于网站拨测。", "shield") +
      '<div class="sp-modal-body"><div data-egress-mount></div></div>', { size: "wide" });
    mountEgressEditor(root.querySelector("[data-egress-mount]"), {
      settings: opts.settings,
      onSave: function (next) { closeModal(); opts.onSave(next); },
      onCancel: closeModal
    });
  }

  /* defaults dialog */
  function openDefaultsDialog(opts) {
    var draft = deepCopy(opts.settings);
    var root = openModal(modalHeader("拨测设置", "全局默认策略；单站可在站点详情中覆盖探测方式与出口。", "settings") +
      '<div class="sp-modal-body"><div class="form-stack">' +
        '<label class="switch-row"><span class="switch"><input type="checkbox" id="sp-def-schedule" ' + (draft.scheduleEnabled ? "checked" : "") + '><span></span></span><span><b>开启定时拨测</b><small>所有启用站点按全局间隔参与定时拨测；默认关闭。</small></span></label>' +
        '<div class="form-grid-2">' +
          '<label class="field"><span class="field-label">定时间隔（分钟）</span><input class="input" id="sp-def-interval" type="number" min="5" max="1440" value="' + draft.interval + '"><span class="hint">范围 5–1440；开启后到期立刻补跑，活动轮次时跳过并顺延。</span></label>' +
          '<label class="field"><span class="field-label">默认探测方式</span><select class="select" id="sp-def-mode">' + [["standard", modeLabel("standard")], ["head", modeLabel("head")], ["minimal", modeLabel("minimal")]].map(function (o) { return '<option value="' + o[0] + '" ' + (draft.probeMode === o[0] ? "selected" : "") + ">" + esc(o[1]) + "</option>"; }).join("") + '</select><span class="hint">轻量 HEAD 为默认；单站可覆盖。</span></label>' +
          '<label class="field"><span class="field-label">DoH 主解析器</span><select class="select" id="sp-def-doh">' + [["cloudflare", "Cloudflare DoH"], ["google", "Google DoH"]].map(function (o) { return '<option value="' + o[0] + '" ' + (draft.doh === o[0] ? "selected" : "") + ">" + o[1] + "</option>"; }).join("") + '</select><span class="hint">请求层失败时切换另一个解析器一次。</span></label>' +
        "</div>" +
        '<div class="msg info">' + icon("info", 15) + '<div>拨测出口在独立入口“出口配置”中维护，不在此处混合配置。定时轮次只包含已启用站点。</div></div>' +
        '<div class="msg error" id="sp-def-error" hidden></div>' +
      '</div></div><div class="sp-modal-foot"><button type="button" class="btn" data-modal-cancel id="sp-def-cancel">取消</button><button type="button" class="btn primary" id="sp-def-save">保存设置</button></div>', {});
    root.querySelector("#sp-def-cancel").addEventListener("click", closeModal);
    root.querySelector("#sp-def-mode").addEventListener("change", function (e) { draft.probeMode = e.target.value; });
    root.querySelector("#sp-def-doh").addEventListener("change", function (e) { draft.doh = e.target.value; });
    root.querySelector("#sp-def-save").addEventListener("click", function () {
      var err = root.querySelector("#sp-def-error");
      draft.scheduleEnabled = root.querySelector("#sp-def-schedule").checked;
      var interval = Number(root.querySelector("#sp-def-interval").value);
      if (!Number.isInteger(interval) || interval < 5 || interval > 1440) {
        err.hidden = false;
        err.textContent = "定时间隔必须是 5–1440 的整数分钟。";
        root.querySelector("#sp-def-interval").focus();
        return;
      }
      draft.interval = interval;
      opts.onSave(deepCopy(draft));
      closeModal();
    });
  }

  /* add sites dialog */
  function openAddSitesDialog(opts) {
    var error = "";
    var root = openModal(modalHeader("添加站点", "单个添加与批量粘贴共用：每行一个域名或 URL，自动规范化、去重并跳过已存在站点。", "plus") +
      '<div class="sp-modal-body"><div class="form-stack">' +
        '<label class="field"><span class="field-label">域名或 URL</span><textarea class="textarea" id="sp-add-text" data-autofocus placeholder="example.com&#10;https://www.example.org/path&#10;shop.example.com" aria-label="域名或 URL，每行一个"></textarea><span class="hint">支持单个添加与批量粘贴；未入清单的域名按“手动添加”记录来源。</span></label>' +
        '<div class="msg error" id="sp-add-error" hidden></div>' +
      '</div></div><div class="sp-modal-foot"><button type="button" class="btn" data-modal-cancel id="sp-add-cancel">取消</button><button type="button" class="btn primary" id="sp-add-save">添加站点</button></div>', {});
    root.querySelector("#sp-add-cancel").addEventListener("click", closeModal);
    root.querySelector("#sp-add-save").addEventListener("click", function () {
      var text = root.querySelector("#sp-add-text").value;
      var parsed = parseHostList(text);
      var existing = {};
      (opts.sites || []).forEach(function (s) { existing[s.host] = true; });
      var fresh = parsed.valid.filter(function (h) { return !existing[h]; });
      var duplicates = parsed.valid.length - fresh.length;
      var err = root.querySelector("#sp-add-error");
      if (!fresh.length) {
        err.hidden = false;
        err.textContent = parsed.valid.length ? "输入的域名都已在站点清单中。" : "没有识别到有效域名，请检查输入格式（例如 example.com）。";
        return;
      }
      opts.onAdd(fresh, { duplicates: duplicates, invalid: parsed.invalid.length });
      closeModal();
    });
  }

  /* Cloudflare import dialog */
  function openCfImportDialog(opts) {
    var sites = opts.sites || [];
    var state = {
      action: opts.defaultAction || "join",
      account: "all",
      q: "",
      egressOverride: "inherit",
      selected: {}
    };
    CF_ZONES.forEach(function (z) { state.selected[z.zone] = true; });
    var root = openModal(modalHeader("从 Cloudflare 域名导入", "拨测模块只接收主机名列表；一次性导入或拨测，不同步 Cloudflare 后续变更。", "cloud") +
      '<div class="sp-modal-body" id="sp-cf-root"></div>', { size: "wide" });
    var body = root.querySelector("#sp-cf-root");

    function existingMap() {
      var map = {};
      sites.forEach(function (s) { map[s.host] = true; });
      return map;
    }
    function visibleZones() {
      var q = state.q.trim().toLowerCase();
      return CF_ZONES.filter(function (z) {
        return (state.account === "all" || z.account === state.account) && (!q || z.zone.toLowerCase().indexOf(q) >= 0);
      });
    }
    function selectedHosts() {
      return CF_ZONES.filter(function (z) { return state.selected[z.zone]; }).map(function (z) { return z.zone; });
    }
    function actionOptions() {
      return [
        { v: "join", title: "加入清单", desc: "只加入站点清单，不立即拨测；后续参与定时拨测。" },
        { v: "run", title: "立即拨测", desc: "不加入清单；仅生成一条一次性轮次记录。" },
        { v: "join-run", title: "加入并拨测", desc: "加入清单并立即拨测所选域名。" }
      ];
    }
    function confirmLabel() {
      var ex = existingMap();
      var hosts = selectedHosts();
      var newCount = hosts.filter(function (h) { return !ex[h]; }).length;
      if (state.action === "join") return "加入所选（" + newCount + " 个新增）";
      if (state.action === "run") return "立即拨测所选（" + hosts.length + "）";
      return "加入并拨测所选（新增 " + newCount + " / 共 " + hosts.length + "）";
    }
    function refreshSummary() {
      var ex = existingMap();
      var hosts = selectedHosts();
      var newCount = hosts.filter(function (h) { return !ex[h]; }).length;
      var sum = body.querySelector(".cf-summary");
      if (sum) {
        sum.innerHTML = "<span>已选 <strong>" + hosts.length + "</strong> 个</span><span>新增 <strong>" + newCount + "</strong></span><span>已在清单 <strong>" + (hosts.length - newCount) + "</strong></span><span>无效 <strong>0</strong></span>" +
          (state.action === "run" ? '<span class="sub">— 不加入站点清单</span>' : "");
      }
      var confirm = body.querySelector("[data-cf-confirm]");
      if (confirm) {
        confirm.textContent = confirmLabel();
        confirm.disabled = hosts.length === 0;
      }
      var all = body.querySelector("#cfAll");
      if (all) {
        var zones = visibleZones();
        var sel = zones.filter(function (z) { return state.selected[z.zone]; }).length;
        all.checked = zones.length > 0 && sel === zones.length;
        all.indeterminate = sel > 0 && sel < zones.length;
      }
    }
    function render() {
      var ex = existingMap();
      var zones = visibleZones();
      var hosts = selectedHosts();
      var newCount = hosts.filter(function (h) { return !ex[h]; }).length;
      var allSel = zones.length > 0 && zones.every(function (z) { return state.selected[z.zone]; });
      body.innerHTML = '<div class="cf-import">' +
        '<div class="action-cards">' + actionOptions().map(function (a) {
          return '<label class="radio-card ' + (state.action === a.v ? "is-checked" : "") + '"><input type="radio" name="cfAction" value="' + a.v + '" ' + (state.action === a.v ? "checked" : "") + '><span><b>' + a.title + "</b><small>" + a.desc + "</small></span></label>";
        }).join("") + "</div>" +
        (state.action !== "join" ? '<div class="field" style="max-width:320px"><label class="field-label" for="cfEgress">本次拨测出口</label><select class="select" id="cfEgress">' +
          '<option value="inherit" ' + (state.egressOverride === "inherit" ? "selected" : "") + '>跟随默认与单站设置</option>' +
          '<option value="direct" ' + (state.egressOverride === "direct" ? "selected" : "") + '>直连（单次覆盖）</option>' +
          '<option value="proxy" ' + (state.egressOverride === "proxy" ? "selected" : "") + '>拨测代理池（单次覆盖）</option></select>' +
          '<span class="hint">单次选择优先于单站覆盖与全局默认，不修改已保存配置。</span></div>' : "") +
        '<div class="cf-toolbar"><div class="field"><label class="field-label" for="cfAccount">账号范围</label><select class="select" id="cfAccount">' +
          '<option value="all" ' + (state.account === "all" ? "selected" : "") + '>全部账号</option>' +
          '<option value="主账号" ' + (state.account === "主账号" ? "selected" : "") + '>主账号</option>' +
          '<option value="备用账号" ' + (state.account === "备用账号" ? "selected" : "") + '>备用账号</option></select></div>' +
          '<div class="field" style="flex:1;min-width:160px"><label class="field-label" for="cfSearch">搜索域名</label><div class="search-wrap">' + icon("search", 14) + '<input class="input" id="cfSearch" type="search" placeholder="过滤域名" value="' + esc(state.q) + '"></div></div></div>' +
        '<div class="cf-list">' +
          '<div class="cf-row is-head"><label><input type="checkbox" id="cfAll" ' + (allSel ? "checked" : "") + ' aria-label="全选当前可见域名"></label><span>域名</span><span>账号</span><span>状态</span></div>' +
          (zones.length ? zones.map(function (z) {
            var isEx = !!ex[z.zone];
            return '<label class="cf-row ' + (isEx ? "is-existing" : "") + '"><input type="checkbox" data-cf-zone="' + esc(z.zone) + '" ' + (state.selected[z.zone] ? "checked" : "") + '><span class="cf-zone" title="' + esc(z.zone) + '">' + esc(z.zone) + '</span><span class="sub">' + esc(z.account) + "</span><span>" + (isEx ? '<span class="tag">已在清单</span>' : '<span class="tag accent">新增</span>') + "</span></label>";
          }).join("") : '<div class="empty-inline">没有匹配的域名</div>') +
        "</div>" +
        '<div class="cf-summary"><span>已选 <strong>' + hosts.length + "</strong> 个</span><span>新增 <strong>" + newCount + "</strong></span><span>已在清单 <strong>" + (hosts.length - newCount) + '</strong></span><span>无效 <strong>0</strong></span>' + (state.action === "run" ? '<span class="sub">— 不加入站点清单</span>' : "") + "</div>" +
        '<div class="msg info">' + icon("info", 15) + "<div>" + (state.action === "run" ? "立即拨测不会把这些域名加入站点清单；结果保留在拨测记录中。已在清单的站点会同步更新最新结果与站点历史。" : state.action === "join" ? "已存在站点不会被覆盖或重复添加；新增站点来源标记为“Cloudflare · 账号”。" : "新增站点与已存在站点都会参与本次立即拨测；已存在站点不重复添加。") + "</div></div>" +
        '<div class="cf-foot"><span class="foot-left">仅一次性操作，不建立持续同步</span><button type="button" class="btn" data-cf-cancel data-modal-cancel>取消</button><button type="button" class="btn primary" data-cf-confirm ' + (hosts.length ? "" : "disabled") + ">" + confirmLabel() + "</button></div>" +
      "</div>";
      bind();
    }
    function bind() {
      body.querySelectorAll('input[name="cfAction"]').forEach(function (radio) {
        radio.addEventListener("change", function () { state.action = radio.value; render(); });
      });
      var egressSel = body.querySelector("#cfEgress");
      if (egressSel) egressSel.addEventListener("change", function () { state.egressOverride = egressSel.value; });
      var account = body.querySelector("#cfAccount");
      if (account) account.addEventListener("change", function () { state.account = account.value; render(); });
      var search = body.querySelector("#cfSearch");
      if (search) search.addEventListener("change", function () { state.q = search.value; render(); });
      var all = body.querySelector("#cfAll");
      if (all) all.addEventListener("change", function () {
        var zones = visibleZones();
        zones.forEach(function (z) { state.selected[z.zone] = all.checked; });
        body.querySelectorAll("[data-cf-zone]").forEach(function (cb) { cb.checked = all.checked; });
        refreshSummary();
      });
      body.querySelectorAll("[data-cf-zone]").forEach(function (cb) {
        cb.addEventListener("change", function () {
          state.selected[cb.getAttribute("data-cf-zone")] = cb.checked;
          refreshSummary();
        });
      });
      var cancel = body.querySelector("[data-cf-cancel]");
      if (cancel) cancel.addEventListener("click", closeModal);
      var confirm = body.querySelector("[data-cf-confirm]");
      if (confirm) confirm.addEventListener("click", function () {
        var hosts = selectedHosts();
        if (!hosts.length) return;
        var ex = existingMap();
        var payload = {
          action: state.action,
          hosts: hosts,
          existingHosts: hosts.filter(function (h) { return !!ex[h]; }),
          newHosts: hosts.filter(function (h) { return !ex[h]; }),
          egressOverride: state.egressOverride || "inherit"
        };
        closeModal();
        opts.onImport(payload);
      });
    }
    render();
  }

  /* run detail dialog */
  function runCountsTags(run) {
    var parts = [];
    var c = run.counts || emptyCounts();
    if (c.ok) parts.push('<span class="tag">正常 ' + c.ok + "</span>");
    if (c.suspected_suspended) parts.push('<span class="tag danger">疑似停止解析 ' + c.suspected_suspended + "</span>");
    if (c.dns_error) parts.push('<span class="tag warn">解析异常 ' + c.dns_error + "</span>");
    if (c.web_unreachable) parts.push('<span class="tag warn">无法访问 ' + c.web_unreachable + "</span>");
    if (c.probe_error) parts.push('<span class="tag">探测失败 ' + c.probe_error + "</span>");
    var unfinished = run.total - run.items.filter(function (it) { return it.status === "done"; }).length;
    if (unfinished) parts.push('<span class="tag warn">未完成 ' + unfinished + "</span>");
    return parts.join("") || '<span class="sub">—</span>';
  }

  function openRunDetailDialog(run, opts) {
    opts = opts || {};
    var selected = {};
    var filterKind = "all";
    var q = "";
    var root = openModal(modalHeader("拨测记录详情", "轮次完成后快照不再修改；取消或中断的未完成项与探测失败项可重试。", "history") +
      '<div class="sp-modal-body" data-run-mount></div><div class="sp-modal-foot" data-run-foot></div>', { size: "wide", dismissible: true });
    var body = root.querySelector("[data-run-mount]");
    var foot = root.querySelector("[data-run-foot]");

    function rowKind(it) {
      if (it.status !== "done") return "unfinished";
      if (it.verdict === "probe_error") return "failed";
      if (it.verdict === "ok") return "ok";
      return "bad";
    }
    function rowHtml(it) {
      var done = it.status === "done";
      var badge = done ? verdictBadge(it.verdict) : '<span class="tag">' + (it.status === "cancelled" ? "未完成" : "未执行") + "</span>";
      var dns = done && it.result ? esc(it.result.dnsSummary) : "—";
      var robots = done && it.result ? esc(it.result.robotsSummary) : "—";
      var home = done && it.result ? esc(it.result.homeSummary) : "—";
      var reason = done && it.result ? esc(it.result.reason) : (run.status === "interrupted" ? "服务重启中断，未执行" : "已取消，未执行");
      return '<tr data-run-row data-host="' + esc(it.host) + '" data-kind="' + rowKind(it) + '">' +
        '<td class="col-check"><input type="checkbox" data-run-check aria-label="选择 ' + esc(it.host) + '"></td>' +
        '<td><code style="font-size:11.5px">' + esc(it.host) + "</code></td>" +
        "<td>" + badge + '</td><td><span class="stage-sum">' + dns + '</span></td><td><span class="stage-sum">' + robots + '</span></td><td><span class="stage-sum">' + home + "</span></td>" +
        '<td><span class="run-reason">' + reason + "</span></td></tr>";
    }

    function render() {
      var retryable = retryableHosts(run);
      var items = run.items || [];
      var meta = [
        ["状态", statusBadge(run.status)],
        ["触发方式", triggerLabel(run.trigger) + (run.retryOf ? " · 重试" : "")],
        ["范围", esc(run.scopeLabel || scopeLabel(run.scope))],
        ["开始 / 结束", esc(run.startedAt) + (run.finishedAt ? " → " + esc(run.finishedAt) : "")],
        ["耗时", formatElapsed(run.elapsedMs)],
        ["出口", run.egressOverride === "inherit" ? "跟随默认与单站设置" : (run.egressOverride === "direct" ? "直连（单次覆盖）" : "拨测代理池（单次覆盖）")],
        ["探测方式", run.mode === "inherit" ? "跟随默认与单站设置" : esc(modeLabel(run.mode))],
        ["重试来源", run.retryOf ? "轮次 " + esc(run.retryOf) : "—"]
      ];
      body.innerHTML = '<div class="run-meta-grid">' + meta.map(function (m) { return '<div class="meta-item"><span>' + m[0] + "</span><b>" + m[1] + "</b></div>"; }).join("") + "</div>" +
        '<div class="run-summary-row">' + runCountsTags(run) + (retryable.length ? '<span class="sub">· 可重试 ' + retryable.length + " 个（探测失败或未完成）</span>" : "") + "</div>" +
        '<div class="run-filter-row"><div class="search-wrap">' + icon("search", 14) + '<input class="input" id="sp-run-q" type="search" placeholder="搜索域名" value="' + esc(q) + '" aria-label="搜索记录中的域名"></div>' +
          '<select class="select" id="sp-run-kind" aria-label="筛选结果类型">' +
            [["all", "全部结果"], ["bad", "异常结论"], ["failed", "探测失败"], ["unfinished", "未完成"], ["ok", "正常"]].map(function (o) { return '<option value="' + o[0] + '" ' + (filterKind === o[0] ? "selected" : "") + ">" + o[1] + "</option>"; }).join("") +
          '</select><span class="sub" id="sp-run-visible-count"></span></div>' +
        '<div class="run-items-wrap"><table class="data-table"><thead><tr><th class="col-check"><input type="checkbox" id="sp-run-all" aria-label="全选记录项"></th><th>站点</th><th>结论 / 状态</th><th class="hide-narrow">DNS</th><th class="hide-narrow">robots.txt</th><th class="hide-narrow">首页</th><th>说明</th></tr></thead><tbody id="sp-run-tbody">' +
          (items.length ? items.map(rowHtml).join("") : '<tr><td colspan="7"><div class="empty-inline">没有记录项</div></td></tr>') + "</tbody></table></div>";
      renderFoot();
      bind();
      applyFilter();
    }

    function renderFoot() {
      var retryable = retryableHosts(run);
      var active = run.status === "running";
      foot.innerHTML = '<div class="foot-left"><span id="sp-run-sel">已选 0 项</span>' +
        '<button type="button" class="btn small" id="sp-run-export-selected" disabled>导出所选 CSV</button>' +
        '<button type="button" class="btn small" id="sp-run-export-all" ' + (active ? "disabled" : "") + '>导出全部 CSV</button></div>' +
        '<button type="button" class="btn" data-modal-close>关闭</button>' +
        (retryable.length && !active ? '<button type="button" class="btn primary" id="sp-run-retry">重试失败/未完成（' + retryable.length + "）</button>" : "");
      foot.querySelector("#sp-run-export-all").addEventListener("click", function () {
        if (active) return;
        toast("已导出全部记录 CSV（原型模拟）", "ok");
      });
      var exportSelected = foot.querySelector("#sp-run-export-selected");
      exportSelected.addEventListener("click", function () {
        var n = Object.keys(selected).length;
        if (!n) return;
        toast("已导出所选 " + n + " 项 CSV（原型模拟）", "ok");
      });
      var retry = foot.querySelector("#sp-run-retry");
      if (retry) retry.addEventListener("click", function () {
        if (opts.onRetry) opts.onRetry(run);
      });
      foot.querySelectorAll("[data-modal-close]").forEach(function (btn) { btn.addEventListener("click", closeModal); });
    }

    function applyFilter() {
      var rows = body.querySelectorAll("[data-run-row]");
      var visible = 0;
      var selectedVisible = 0;
      rows.forEach(function (row) {
        var host = row.getAttribute("data-host").toLowerCase();
        var kind = row.getAttribute("data-kind");
        var kindOk = filterKind === "all" || kind === filterKind;
        var qOk = !q || host.indexOf(q.toLowerCase()) >= 0;
        row.hidden = !(kindOk && qOk);
        if (!row.hidden) {
          visible += 1;
          if (selected[host]) selectedVisible += 1;
        }
      });
      var countEl = body.querySelector("#sp-run-visible-count");
      if (countEl) countEl.textContent = visible + " / " + rows.length + " 项";
      var all = body.querySelector("#sp-run-all");
      if (all) {
        all.checked = visible > 0 && selectedVisible === visible;
        all.indeterminate = selectedVisible > 0 && selectedVisible < visible;
      }
      updateSelectionUI();
    }

    function updateSelectionUI() {
      var n = Object.keys(selected).filter(function (k) { return selected[k]; }).length;
      var el = foot.querySelector("#sp-run-sel");
      if (el) el.textContent = "已选 " + n + " 项";
      var exp = foot.querySelector("#sp-run-export-selected");
      if (exp) {
        exp.disabled = n === 0;
        exp.textContent = "导出所选 CSV" + (n ? "（" + n + "）" : "");
      }
    }

    function bind() {
      var qInput = body.querySelector("#sp-run-q");
      if (qInput) qInput.addEventListener("input", function () { q = qInput.value; applyFilter(); });
      var kindSel = body.querySelector("#sp-run-kind");
      if (kindSel) kindSel.addEventListener("change", function () { filterKind = kindSel.value; applyFilter(); });
      var all = body.querySelector("#sp-run-all");
      if (all) all.addEventListener("change", function () {
        var rows = body.querySelectorAll("[data-run-row]");
        rows.forEach(function (row) {
          if (row.hidden) return;
          var host = row.getAttribute("data-host");
          selected[host] = all.checked;
          var cb = row.querySelector("[data-run-check]");
          if (cb) cb.checked = all.checked;
        });
        applyFilter();
      });
      body.querySelectorAll("[data-run-row]").forEach(function (row) {
        var host = row.getAttribute("data-host");
        var cb = row.querySelector("[data-run-check]");
        if (!cb) return;
        cb.addEventListener("change", function () {
          selected[host] = cb.checked;
          applyFilter();
        });
      });
    }

    render();
  }

  /* runs table */
  function mountRunsTable(container, runs, opts) {
    opts = opts || {};
    if (!runs || !runs.length) {
      container.innerHTML = '<div class="empty-state">' + icon("history", 26) + "<strong>还没有拨测记录</strong><span>完成一次手动、定时、一次性或重试轮次后会在这里保留快照（最近 30 天）。</span></div>";
      return;
    }
    container.innerHTML = '<div class="table-wrap"><table class="data-table"><thead><tr><th>开始时间</th><th>触发 / 范围</th><th>状态</th><th>结论</th><th>出口 / 探测方式</th><th>耗时</th><th class="col-actions">操作</th></tr></thead><tbody>' +
      runs.map(function (run) {
        var retryable = retryableHosts(run).length;
        var egressText = run.egressOverride === "inherit" ? "跟随站点 / 默认" : (run.egressOverride === "direct" ? "直连（单次覆盖）" : "拨测代理池（单次覆盖）");
        var modeText = run.mode === "inherit" ? "跟随站点 / 默认" : modeLabel(run.mode).replace(/（.*/, "");
        return '<tr><td><div class="time-cell"><strong>' + esc(run.startedAt) + '</strong><span class="sub mono">' + esc(run.id) + "</span></div></td>" +
          "<td><div class=\"verdict-cell\"><span><strong style=\"font-size:12px\">" + triggerLabel(run.trigger) + (run.retryOf ? " · 重试" : "") + "</strong></span><span class=\"sub\">" + esc(run.scopeLabel || scopeLabel(run.scope)) + "</span></div></td>" +
          "<td>" + statusBadge(run.status) + (retryable ? '<div style="margin-top:3px"><span class="tag warn">可重试 ' + retryable + "</span></div>" : "") + "</td>" +
          '<td><div class="chips" style="gap:4px">' + runCountsTags(run) + "</div></td>" +
          '<td><div class="eff-egress"><span>' + esc(egressText) + "</span><small>" + esc(modeText) + "</small></div></td>" +
          "<td><span class=\"stage-sum\">" + formatElapsed(run.elapsedMs) + "</span></td>" +
          '<td class="col-actions"><button type="button" class="btn small" data-open-run="' + esc(run.id) + '">查看详情</button></td></tr>';
      }).join("") + "</tbody></table></div>";
    container.querySelectorAll("[data-open-run]").forEach(function (btn) {
      btn.addEventListener("click", function () {
        var id = btn.getAttribute("data-open-run");
        var run = runs.find(function (r) { return r.id === id; });
        if (run && opts.onOpen) opts.onOpen(run);
      });
    });
  }

  window.SP = {
    icon: icon, esc: esc, deepCopy: deepCopy,
    VERDICTS: VERDICTS, VERDICT_KEYS: VERDICT_KEYS,
    verdictInfo: verdictInfo, verdictBadge: verdictBadge,
    modeLabel: modeLabel, dohLabel: dohLabel, egressModeLabel: egressModeLabel,
    triggerLabel: triggerLabel, statusLabel: statusLabel, statusBadge: statusBadge,
    nowStamp: nowStamp, formatElapsed: formatElapsed,
    cloneSites: cloneSites, defaultSettings: defaultSettings,
    maskProxyUrl: maskProxyUrl, effectiveEgress: effectiveEgress, effectiveMode: effectiveMode,
    enabledProxyCount: enabledProxyCount, normalizeHost: normalizeHost, parseHostList: parseHostList,
    verdictForHost: verdictForHost, resultForHost: resultForHost,
    CF_ZONES: CF_ZONES, addSitesFromHosts: addSitesFromHosts,
    emptyCounts: emptyCounts, countRunItems: countRunItems, retryableHosts: retryableHosts,
    applyRunToSites: applyRunToSites, createRunController: createRunController,
    sampleRuns: sampleRuns, scopeLabel: scopeLabel, siteHistoryFor: siteHistoryFor,
    toast: toast, openModal: openModal, closeModal: closeModal, modalHeader: modalHeader,
    renderSiteDetailBody: renderSiteDetailBody, bindSiteDetail: bindSiteDetail, openSiteDetail: openSiteDetail,
    mountEgressEditor: mountEgressEditor, openEgressDialog: openEgressDialog,
    openDefaultsDialog: openDefaultsDialog, openAddSitesDialog: openAddSitesDialog,
    openCfImportDialog: openCfImportDialog, openRunDetailDialog: openRunDetailDialog,
    mountRunsTable: mountRunsTable, runCountsTags: runCountsTags
  };
})();
