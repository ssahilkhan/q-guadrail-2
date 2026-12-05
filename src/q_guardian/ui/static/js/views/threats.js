/* Q-Guardian Console - Threat Monitoring view (Phase 5).
 * Lists recent persisted threat analyses with decision, risk score, finding
 * counts and severity. Filtering (severity / decision), free-text search and
 * sorting operate on the real persisted analysis history returned by the API.
 */
(function () {
  "use strict";

  var QG = window.QG || (window.QG = {});
  QG.views = QG.views || {};
  var api = QG.api;
  var U = QG.ui;

  var SEVERITY_ORDER = ["low", "medium", "high", "critical"];
  /* Maximum page the analysis-history endpoint serves (its `le=200` bound). */
  var LIST_LIMIT = 200;

  function severityRank(severity) {
    var index = SEVERITY_ORDER.indexOf(String(severity || "").toLowerCase());
    /* -1 for an unrecognised value so it never outranks, or ties with, a real severity. */
    return index;
  }

  function normalizeDecision(value) {
    return String(value || "").toLowerCase();
  }

  function findingsOf(item) {
    var payload = item && item.payload;
    if (payload && Array.isArray(payload.findings)) {
      return payload.findings;
    }
    return [];
  }

  function threatSummary(item) {
    var findings = findingsOf(item);
    var critical = 0;
    var high = 0;
    var medium = 0;
    var low = 0;
    var info = 0;
    var max = "none";
    var categories = {};

    findings.forEach(function (finding) {
      /* A finding without a severity is "unknown", never silently "low". */
      var severity = String((finding && finding.severity) || "unknown").toLowerCase();
      if (severity === "critical") {
        critical += 1;
      } else if (severity === "high") {
        high += 1;
      } else if (severity === "medium") {
        medium += 1;
      } else if (severity === "low") {
        low += 1;
      } else {
        info += 1;
      }
      if (severityRank(severity) > severityRank(max)) {
        max = severity;
      }
      var category = String((finding && finding.category) || "unknown");
      categories[category] = (categories[category] || 0) + 1;
    });

    var decision = normalizeDecision(item.decision);
    var risk = Number(item.risk_score);
    if (isNaN(risk)) {
      risk = 0;
    }

    /* No findings means no severity ("none"); do not invent a "low" for a clean analysis.
     * Findings that carry no recognised severity report "unknown". */
    var maxSeverity = findings.length ? (max === "none" ? "unknown" : max) : "none";

    return {
      analysis_id: item.analysis_id || "",
      decision: decision,
      risk: risk,
      finding_count: Number(item.finding_count != null ? item.finding_count : findings.length),
      critical: critical,
      high: high,
      medium: medium,
      low: low,
      info: info,
      max_severity: maxSeverity,
      categories: categories,
      timestamp: item.timestamp,
      processing_time_ms: item.processing_time_ms,
      is_valid: item.is_valid,
    };
  }

  QG.views.threats = {
    title: "Threat Monitoring",
    group: "analysis",
    crumb: null,
    render: async function (el) {
      var state = {
        items: [],
        severityFilter: "all",
        decisionFilter: "all",
        query: "",
        sort: "newest",
        lastUpdated: null,
      };

      function visibleThreats() {
        var threats = state.items.map(threatSummary);

        if (state.severityFilter !== "all") {
          threats = threats.filter(function (threat) {
            return threat.max_severity === state.severityFilter;
          });
        }

        if (state.decisionFilter !== "all") {
          threats = threats.filter(function (threat) {
            return threat.decision === state.decisionFilter;
          });
        }

        var query = String(state.query || "").trim().toLowerCase();
        if (query) {
          threats = threats.filter(function (threat) {
            var haystack = (
              threat.analysis_id +
              " " +
              threat.decision +
              " " +
              Object.keys(threat.categories).join(" ")
            ).toLowerCase();
            return haystack.indexOf(query) !== -1;
          });
        }

        var sorted = threats.slice();
        if (state.sort === "oldest") {
          sorted.sort(function (a, b) { return new Date(a.timestamp) - new Date(b.timestamp); });
        } else if (state.sort === "highest_risk") {
          sorted.sort(function (a, b) { return b.risk - a.risk; });
        } else if (state.sort === "most_findings") {
          sorted.sort(function (a, b) { return b.finding_count - a.finding_count; });
        } else {
          sorted.sort(function (a, b) { return new Date(b.timestamp) - new Date(a.timestamp); });
        }

        return sorted;
      }

      function renderSeverityChips() {
        var options = [
          { value: "all", label: "All" },
          { value: "critical", label: "Critical" },
          { value: "high", label: "High" },
          { value: "medium", label: "Medium" },
          { value: "low", label: "Low" },
          { value: "none", label: "No findings" },
        ];
        var chips = options
          .map(function (option) {
            var active = state.severityFilter === option.value;
            return (
              '<button type="button" class="chip' +
              (active ? " active" : "") +
              '" data-severity="' +
              option.value +
              '">' +
              U.text(option.label) +
              "</button>"
            );
          })
          .join("");
        return chips;
      }

      function renderDecisionChips() {
        var options = [
          { value: "all", label: "All Decisions" },
          { value: "allow", label: "Allowed" },
          { value: "warn", label: "Warning" },
          { value: "review", label: "Review" },
          { value: "block", label: "Blocked" },
          { value: "unknown", label: "Unknown" },
        ];
        var chips = options
          .map(function (option) {
            var active = state.decisionFilter === option.value;
            return (
              '<button type="button" class="chip' +
              (active ? " active" : "") +
              '" data-decision="' +
              option.value +
              '">' +
              U.text(option.label) +
              "</button>"
            );
          })
          .join("");
        return chips;
      }

      function renderList() {
        var threats = visibleThreats();
        var rows = threats.map(function (threat) {
          return [
            {
              html:
                '<a class="row-link" href="#/detection/' +
                encodeURIComponent(threat.analysis_id) +
                '">' +
                U.text(threat.analysis_id) +
                "</a>",
              title: threat.analysis_id,
            },
            { html: U.decisionBadge(threat.decision) },
            { html: U.riskBar(threat.risk) },
            {
              value:
                threat.finding_count +
                " finding(s) (" +
                threat.critical +
                " critical / " +
                threat.high +
                " high)",
            },
            { html: U.severityBadge(threat.max_severity) },
            { value: U.fmtMs(threat.processing_time_ms) },
          ];
        });
        return U.table(["Threat", "Decision", "Risk", "Findings", "Max Severity", "Processing"], rows);
      }

      async function load() {
        var payload = await api.get(api.endpoints.analysis + "?limit=" + LIST_LIMIT);
        /* A success response that is not a list is a failure, not an empty history. */
        if (!payload || !Array.isArray(payload.data)) {
          throw new Error("The server returned an unexpected response.");
        }
        state.items = api.envelope(payload).items;
        state.lastUpdated = new Date().toISOString();
        return state.items;
      }

      function renderError(err) {
        var info = U.classifyError(err);
        el.innerHTML =
          '<div class="page-head">' +
          "<div><h2 class=\"page-title\">Threat Monitoring</h2></div>" +
          /* Retry only where trying again can help (not for 401/403). */
          (info.retryable
            ? '<button type="button" class="btn ghost" id="retryThreats">Retry</button>'
            : "") +
          "</div>" +
          U.sectionError(info, null, "Could not load threats");
        var retry = el.querySelector("#retryThreats");
        if (retry) {
          retry.addEventListener("click", refresh);
        }
      }

      async function refresh() {
        el.innerHTML = U.loadingState("Loading threats...");
        try {
          await load();
          render();
        } catch (err) {
          renderError(err);
        }
      }

      function updateList() {
        var listSlot = el.querySelector("#threatList");
        if (!listSlot) return;
        var threats = visibleThreats();
        listSlot.innerHTML = threats.length
          ? renderList()
          : U.emptyState(
              state.items.length
                ? "No threats matched the current filters."
                : "No analyses have been persisted yet. Run a scan to create one."
            );
        var scope = el.querySelector("#threatScope");
        if (scope) {
          scope.textContent =
            "Showing " + threats.length + " of " + state.items.length + " loaded" +
            (state.items.length >= LIST_LIMIT
              ? " (the API returns at most " + LIST_LIMIT + " analyses; older ones are not shown)"
              : "");
        }
        var updated = el.querySelector("#threatUpdated");
        if (updated) {
          updated.textContent =
            "Updated " + (state.lastUpdated ? U.fmtDateTime(state.lastUpdated) : "-");
        }
      }

      function syncControls() {
        el.querySelectorAll(".chip").forEach(function (chip) {
          var severity = chip.getAttribute("data-severity");
          var decision = chip.getAttribute("data-decision");
          var active =
            (severity !== null && severity === state.severityFilter) ||
            (decision !== null && decision === state.decisionFilter);
          chip.classList.toggle("active", active);
        });
        var search = el.querySelector("#threatSearch");
        if (search && search.value !== state.query) {
          search.value = state.query;
        }
        var sort = el.querySelector("#threatSort");
        if (sort) {
          sort.value = state.sort;
        }
      }

      function render() {
        el.innerHTML =
          '<div class="page-head">' +
          "<div>" +
          '<h2 class="page-title">Threat Monitoring</h2>' +
          '<p class="page-sub">Recent persisted threat analyses ranked by decision, risk and severity. Select a threat row to open the full detection detail.</p>' +
          "</div>" +
          '<button type="button" class="btn ghost" id="refreshThreats">Refresh</button>' +
          "</div>" +

          '<div class="card">' +
          '<div class="toolbar">' +
          '<div class="chips">' +
          renderSeverityChips() +
          "</div>" +
          '<div class="chips">' +
          renderDecisionChips() +
          "</div>" +
          "</div>" +
          '<div class="row" style="margin-bottom:14px;">' +
          '<input id="threatSearch" type="search" value="' +
          U.esc(state.query) +
          '" placeholder="Search threat id, decision, category..." />' +
          '<select id="threatSort" style="max-width:220px;">' +
          '<option value="newest"' + (state.sort === "newest" ? " selected" : "") + '>Newest first</option>' +
          '<option value="oldest"' + (state.sort === "oldest" ? " selected" : "") + '>Oldest first</option>' +
          '<option value="highest_risk"' + (state.sort === "highest_risk" ? " selected" : "") + '>Highest risk</option>' +
          '<option value="most_findings"' + (state.sort === "most_findings" ? " selected" : "") + '>Most findings</option>' +
          "</select>" +
          '<span class="text-dim" id="threatUpdated">Updated ' + (state.lastUpdated ? U.fmtDateTime(state.lastUpdated) : "-") + "</span>" +
          '<span class="text-dim" id="threatScope"></span>' +
          "</div>" +
          '<div id="threatList"></div>' +
          "</div>";

        updateList();

        el.querySelector("#refreshThreats").addEventListener("click", refresh);

        var searchInput = el.querySelector("#threatSearch");
        searchInput.addEventListener("input", function () {
          state.query = searchInput.value;
          updateList();
        });

        var sortSelect = el.querySelector("#threatSort");
        sortSelect.addEventListener("change", function () {
          state.sort = sortSelect.value;
          syncControls();
          updateList();
        });

        el.querySelectorAll(".chip").forEach(function (chip) {
          chip.addEventListener("click", function () {
            var severity = chip.getAttribute("data-severity");
            var decision = chip.getAttribute("data-decision");
            if (severity !== null) {
              state.severityFilter = severity;
            }
            if (decision !== null) {
              state.decisionFilter = decision;
            }
            syncControls();
            updateList();
          });
        });
      }

      el.innerHTML = U.loadingState("Loading threats...");
      try {
        await load();
        render();
      } catch (err) {
        renderError(err);
      }
    },
  };
})();
