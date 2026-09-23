/* Q-Guardian Console — API client.
 * Thin fetch wrapper around the v1 REST API. All responses use the
 * standard ResponseSchema envelope ({success, message, data, ...}) or the
 * paginated envelope ({data: [...], total, page, page_size, total_pages}).
 *
 * Authentication is centralized here: every request to a protected v1
 * endpoint automatically receives the current session's credentials from
 * QG.auth.headers() (Authorization: Bearer <JWT>, or X-API-Key). The
 * login/refresh bootstrap routes are the only requests that never attach
 * stored credentials and never trigger the 401 refresh flow.
 */
(function () {
  "use strict";

  var QG = (window.QG = window.QG || {});

  function isPlainObject(value) {
    return typeof value === "object" && value !== null && !Array.isArray(value);
  }

  /* Routes that bootstrap credentials themselves. They must never inherit
   * stored credentials (a stale session token could shadow a freshly pasted
   * credential) and their 401s (e.g. wrong password) must surface to the
   * caller instead of starting an automatic refresh cycle. */
  var PUBLIC_PATHS = { "/api/v1/auth/login": true, "/api/v1/auth/refresh": true };

  function isPublicPath(path) {
    return Boolean(PUBLIC_PATHS[path]);
  }

  async function request(path, options) {
    var opts = Object.assign({ headers: {}, method: "GET" }, options || {});
    var isPublic = opts.public === true || isPublicPath(path);

    /* Merge header layers: defaults <- authentication <- caller-supplied.
     * Caller headers win over session credentials; Content-Type is only
     * added when a JSON body is present. */
    var headers = Object.assign({}, opts.headers || {});
    if (opts.body) headers["Content-Type"] = "application/json";

    if (!isPublic && QG.auth && QG.auth.headers) {
      var authHeaders = QG.auth.headers();
      Object.keys(authHeaders).forEach(function (name) {
        if (headers[name] === undefined) headers[name] = authHeaders[name];
      });
    }

    var response;
    try {
      response = await fetch(path, Object.assign({}, opts, { headers: headers }));
    } catch (networkError) {
      var err = new Error(
        "Cannot reach the Q-Guardian API at " +
          path +
          ". Is the server running?"
      );
      err.cause = networkError;
      throw err;
    }

    var payload = null;
    try {
      payload = await response.json();
    } catch (parseError) {
      /* non-JSON body */
    }

    if (!response.ok || (isPlainObject(payload) && payload.success === false)) {
      /* Centralized 401 handling: for protected requests try one silent
       * token refresh (via QG.auth), then retry the request once with the
       * rotated credentials. Bootstrap (login/refresh) requests are exempt
       * so a failed login can never spin a refresh loop. */
      if (
        response.status === 401 &&
        !isPublic &&
        !opts._retried &&
        QG.auth &&
        QG.auth.handleUnauthorized
      ) {
        var rotated = await QG.auth.handleUnauthorized();
        if (rotated) {
          return request(path, Object.assign({}, opts, { _retried: true }));
        }
      }

      var detail =
        (payload && (payload.detail || payload.message || payload.error)) ||
        "Request failed (HTTP " + response.status + ")";
      var message = typeof detail === "string" ? detail : JSON.stringify(detail);
      if (response.status === 401 && !isPublic && (!QG.auth || !QG.auth.isAuthed())) {
        message = "Session expired. Please sign in again.";
      }
      var failure = new Error(message);
      failure.status = response.status;
      throw failure;
    }

    return payload;
  }

  QG.api = {
    request: request,

    get: function (path) {
      return request(path, { method: "GET" });
    },

    post: function (path, body, options) {
      var opts = Object.assign({}, options || {});
      opts.method = "POST";
      opts.body = JSON.stringify(body);
      return request(path, opts);
    },

    /* Unwrap the `data` field of a standard envelope. */
    data: function (payload) {
      return payload ? payload.data : null;
    },

    /* Normalize a paginated envelope (or a plain array) into a consistent
     * shape: { items, total, page, page_size, total_pages }. */
    envelope: function (payload) {
      if (isPlainObject(payload) && Array.isArray(payload.data)) {
        var data = payload.data;
        return {
          items: data,
          total:
            typeof payload.total === "number" ? payload.total : data.length,
          page: typeof payload.page === "number" ? payload.page : 1,
          page_size:
            typeof payload.page_size === "number" ? payload.page_size : data.length,
          total_pages:
            typeof payload.total_pages === "number"
              ? payload.total_pages
              : Math.max(1, data.length ? Math.ceil(data.length / (payload.page_size || data.length)) : 1),
        };
      }
      var items = Array.isArray(payload) ? payload : [];
      return {
        items: items,
        total: items.length,
        page: 1,
        page_size: items.length,
        total_pages: 1,
      };
    },

    endpoints: {
      login: "/api/v1/auth/login",
      refresh: "/api/v1/auth/refresh",
      health: "/api/v1/health",
      version: "/api/v1/system/version",
      status: "/api/v1/system/status",
      summary: "/api/v1/console/summary",
      rules: "/api/v1/console/rules",
      models: "/api/v1/console/models",
      components: "/api/v1/console/components",
      configuration: "/api/v1/console/configuration",
      research: "/api/v1/console/research",
      observability: "/api/v1/console/observability",
      analysis: "/api/v1/analysis",
      scan: "/api/v1/analysis/scan",
    },
  };
})();