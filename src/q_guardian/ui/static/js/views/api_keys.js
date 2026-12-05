/* Q-Guardian Console — API Keys view (administrators only).
 * Lists, creates, rotates and revokes API keys through /api/v1/api-keys, which the server
 * restricts to the `apikey:manage` permission even when authorization is in report mode.
 *
 * Handling of the key secret, in order of importance:
 *   - the raw key exists only in the response to create/rotate; it is held in memory for the
 *     one panel that shows it and is never written to storage, the URL, a toast or the console;
 *   - the panel stays until the user dismisses it or leaves the view, even if refreshing the
 *     list fails afterwards (the key could not be shown again);
 *   - the list never contains secrets, only the 8-character prefix.
 * The permission and role choices come from the server (`GET /api-keys/options`), so the form
 * can only offer what the API accepts. Failed requests are errors, never an empty list.
 */
(function () {
  "use strict";

  var QG = window.QG || (window.QG = {});
  QG.views = QG.views || {};
  var api = QG.api;
  var U = QG.ui;

  var TTL_CHOICES = [
    { value: "7", label: "7 days" },
    { value: "30", label: "30 days" },
    { value: "90", label: "90 days" },
    { value: "180", label: "180 days" },
    { value: "365", label: "365 days" },
    { value: "never", label: "Never expires" },
  ];
  var DEFAULT_TTL = "30";
  var NAME_MAX = 128;

  function statusOf(key) {
    if (key.revoked) return "revoked";
    if (key.expires_at) {
      var at = Date.parse(key.expires_at);
      if (!isNaN(at) && at <= Date.now()) return "expired";
    }
    return "active";
  }

  var STATUS_TONE = { active: "success", expired: "warn", revoked: "block" };

  function scopesText(key) {
    if (key.scopes == null) return "all permissions of its roles";
    if (!key.scopes.length) return "none (this key can do nothing)";
    return key.scopes.join(", ");
  }

  function options(choices, selected) {
    return choices
      .map(function (c) {
        return '<option value="' + U.esc(c.value) + '"' + (c.value === selected ? " selected" : "") + ">" + U.text(c.label) + "</option>";
      })
      .join("");
  }

  function keyedList(payload) {
    var data = api.data(payload);
    if (!Array.isArray(data)) throw new Error("The server returned an unexpected response.");
    return data;
  }

  function optionsOf(payload) {
    var data = api.data(payload);
    if (!data || !Array.isArray(data.roles) || !Array.isArray(data.permissions)) {
      throw new Error("The server returned an unexpected response.");
    }
    return data;
  }

  QG.views.api_keys = {
    title: "API Keys",
    group: "system",
    render: async function (el) {
      /* A newer render or leaving the view supersedes this one, and drops any shown secret. */
      if (typeof el._viewCleanup === "function") el._viewCleanup();
      var cancelled = false;
      var state = {
        keys: null,
        keysError: null,
        options: null,
        optionsError: null,
        includeRevoked: false,
        secret: null, // {value, name, action}
        actionError: null, // {info, label}
        pending: null, // {id, action, ttl}
        busy: false,
        form: {
          name: "",
          owner: "",
          role: "service",
          ttl: DEFAULT_TTL,
          scoped: false,
          scopes: {},
          error: "",
        },
      };
      el._viewCleanup = function () {
        cancelled = true;
        state.secret = null;
      };

      /* ---- Loading ---------------------------------------------------- */

      async function loadKeys() {
        try {
          var path = api.endpoints.apiKeys + "?include_revoked=" + (state.includeRevoked ? "true" : "false");
          state.keys = keyedList(await api.get(path));
          state.keysError = null;
        } catch (err) {
          state.keys = null;
          state.keysError = err;
        }
      }

      async function loadOptions() {
        try {
          state.options = optionsOf(await api.get(api.endpoints.apiKeyOptions));
          state.optionsError = null;
        } catch (err) {
          state.options = null;
          state.optionsError = err;
        }
      }

      async function loadAll() {
        await loadKeys();
        await loadOptions();
      }

      /* ---- Rendering -------------------------------------------------- */

      function secretPanel() {
        if (!state.secret) return "";
        return (
          '<div class="card" id="secretPanel" role="alert">' +
          '<div class="card-head"><div><div class="card-title">' +
          (state.secret.action === "rotate" ? "Key rotated: copy the new key now" : "Key created: copy it now") +
          '</div><div class="card-sub">' + U.text(state.secret.name) + "</div></div></div>" +
          U.note(
            "This is the only time the key is shown. Q-Guardian keeps only a SHA-256 digest, so it cannot be displayed again. Store it in a secret manager and never commit it."
          ) +
          '<pre class="code-block" id="newKeySecret">' + U.esc(state.secret.value) + "</pre>" +
          '<div class="row">' +
          '<button type="button" class="btn primary" data-copy-secret="1">Copy key</button> ' +
          '<button type="button" class="btn ghost" data-dismiss-secret="1">I have stored it</button>' +
          "</div></div>"
        );
      }

      function actionErrorBlock() {
        if (!state.actionError) return "";
        return U.sectionError(state.actionError.info, null, state.actionError.label);
      }

      function formCard() {
        var f = state.form;
        if (state.optionsError) {
          return (
            '<div class="card"><div class="card-head"><div class="card-title">Create API key</div></div>' +
            U.sectionError(U.classifyError(state.optionsError), "options", "Could not load key options") +
            "</div>"
          );
        }
        if (!state.options) return "";
        var roleChoices = state.options.roles.map(function (r) { return { value: r, label: r }; });
        var scopeChips = state.options.permissions
          .map(function (p) {
            var on = Boolean(f.scopes[p]);
            return (
              '<button type="button" class="chip' + (on ? " active" : "") + '" data-scope="' + U.esc(p) +
              '" aria-pressed="' + (on ? "true" : "false") + '">' + U.text(p) + "</button>"
            );
          })
          .join("");
        var granted = state.options.role_permissions && state.options.role_permissions[f.role];
        var roleHint = Array.isArray(granted)
          ? '<p class="field-hint" id="roleHint">' + U.text(f.role) + " allows: " +
            U.text(granted.length === 1 && granted[0] === "*" ? "everything (administrator)" : granted.join(", ")) + "</p>"
          : "";
        var warnings = "";
        if (f.role === "admin") {
          warnings += U.note("The admin role can manage API keys and everything else. Prefer a narrower role, or restrict it to specific permissions.");
        }
        if (f.ttl === "never") {
          warnings += U.note("A key that never expires stays valid until someone revokes it.");
        }
        return (
          '<div class="card"><div class="card-head"><div><div class="card-title">Create API key</div>' +
          '<div class="card-sub">The key is shown once, right after it is created.</div></div></div>' +
          '<form id="keyForm" autocomplete="off">' +
          '<div class="grid grid-2">' +
          '<div class="field"><label for="keyName">Name</label>' +
          '<input id="keyName" type="text" maxlength="' + NAME_MAX + '" value="' + U.esc(f.name) + '" placeholder="e.g. ci-scanner" /></div>' +
          '<div class="field"><label for="keyOwner">Owner (recorded in audit logs)</label>' +
          '<input id="keyOwner" type="text" maxlength="' + NAME_MAX + '" value="' + U.esc(f.owner) + '" placeholder="person or service" /></div>' +
          '<div class="field"><label for="keyRole">Role</label>' +
          '<select id="keyRole">' + options(roleChoices, f.role) + "</select>" +
          roleHint +
          "</div>" +
          '<div class="field"><label for="keyTtl">Expiry</label>' +
          '<select id="keyTtl">' + options(TTL_CHOICES, f.ttl) + "</select></div>" +
          "</div>" +
          '<div class="field"><label>Permissions</label>' +
          '<div class="chips" role="group" aria-label="Permission scope">' +
          '<button type="button" class="chip' + (f.scoped ? "" : " active") + '" data-scope-mode="role" aria-pressed="' + (f.scoped ? "false" : "true") + '">Everything the role allows</button>' +
          '<button type="button" class="chip' + (f.scoped ? " active" : "") + '" data-scope-mode="custom" aria-pressed="' + (f.scoped ? "true" : "false") + '">Only selected permissions</button>' +
          "</div>" +
          (f.scoped
            ? '<div class="chips" role="group" aria-label="Allowed permissions" style="margin-top:8px;">' + scopeChips + "</div>" +
              '<p class="field-hint">Scopes can only narrow what the role grants. Select at least one.</p>'
            : "") +
          "</div>" +
          warnings +
          (f.error ? U.errorState(f.error) : "") +
          '<div class="row end"><button type="submit" class="btn primary" id="createKeyBtn"' + (state.busy ? " disabled" : "") + ">Create key</button></div>" +
          "</form></div>"
        );
      }

      function actionsCell(key) {
        if (key.source === "environment") {
          return { html: '<span class="field-hint">Managed through the API_KEYS secret</span>' };
        }
        var status = statusOf(key);
        if (status === "revoked") return "—";
        var id = key.key_id;
        var disabled = state.busy ? " disabled" : "";
        var pending = state.pending && state.pending.id === id ? state.pending : null;
        var sessionNote = QG.auth && QG.auth.kind && QG.auth.kind() === "api_key"
          ? '<span class="field-hint">You are signed in with an API key. If it is this one, you will be signed out.</span> '
          : "";
        if (pending && pending.action === "revoke") {
          return {
            html:
              '<span class="field-hint">Revoke this key? It stops working immediately.</span> ' + sessionNote +
              '<button type="button" class="btn danger" data-confirm-revoke="' + U.esc(id) + '"' + disabled + ">Confirm revoke</button> " +
              '<button type="button" class="btn ghost" data-cancel="' + U.esc(id) + '"' + disabled + ">Cancel</button>",
          };
        }
        if (pending && pending.action === "rotate") {
          var expired = status === "expired";
          var choices = [{ value: "keep", label: expired ? "Choose an expiry" : "Keep current expiry" }].concat(
            TTL_CHOICES.filter(function (c) { return c.value !== "never"; })
          );
          return {
            html:
              '<span class="field-hint">Rotate: a new key replaces this one, which stops working immediately.</span> ' + sessionNote +
              '<select data-rotate-ttl="' + U.esc(id) + '" aria-label="New expiry">' + options(choices, pending.ttl) + "</select> " +
              '<button type="button" class="btn primary" data-confirm-rotate="' + U.esc(id) + '"' + disabled + ">Confirm rotate</button> " +
              '<button type="button" class="btn ghost" data-cancel="' + U.esc(id) + '"' + disabled + ">Cancel</button>",
          };
        }
        return {
          html:
            '<button type="button" class="btn ghost" data-rotate="' + U.esc(id) + '"' + disabled + ">Rotate</button> " +
            '<button type="button" class="btn ghost" data-revoke="' + U.esc(id) + '"' + disabled + ">Revoke</button>",
        };
      }

      function listCard() {
        var toggle =
          '<button type="button" class="chip' + (state.includeRevoked ? " active" : "") + '" data-toggle-revoked="1" aria-pressed="' +
          (state.includeRevoked ? "true" : "false") + '">Show revoked keys</button>';
        var head =
          '<div class="card-head"><div><div class="card-title">Keys</div>' +
          '<div class="card-sub">Only the 8-character prefix is stored in readable form. Secrets are never listed.</div></div>' + toggle + "</div>";
        if (state.keysError) {
          return (
            '<div class="card">' + head +
            U.sectionError(U.classifyError(state.keysError), "keys", "Could not load API keys") +
            "</div>"
          );
        }
        if (!state.keys) return "";
        var rows = state.keys.map(function (key) {
          var status = statusOf(key);
          var badges = U.badge(status, STATUS_TONE[status]);
          if (key.source === "environment") badges += " " + U.badge("environment", "info");
          return [
            { value: key.name, cls: "cell-strong" },
            { value: key.key_prefix + "…", cls: "cell-mono" },
            key.owner,
            (key.roles || []).join(", "),
            scopesText(key),
            { html: badges },
            U.fmtDateTime(key.created_at),
            key.expires_at ? U.fmtDateTime(key.expires_at) : "never",
            key.last_used_at ? U.fmtDateTime(key.last_used_at) : "never",
            actionsCell(key),
          ];
        });
        return (
          '<div class="card">' + head +
          (rows.length
            ? U.table(["Name", "Prefix", "Owner", "Roles", "Scopes", "Status", "Created", "Expires", "Last used", "Actions"], rows)
            : U.emptyState(state.includeRevoked ? "No API keys exist." : "No active API keys. Create one above.")) +
          "</div>"
        );
      }

      function paint() {
        if (cancelled) return;
        el.innerHTML =
          '<div class="page-head"><div>' +
          '<h2 class="page-title">API Keys</h2>' +
          '<p class="page-sub">Credentials for programmatic access to the Q-Guardian API. Administrators only: the server rejects everyone else.</p>' +
          "</div>" +
          '<button type="button" class="btn ghost" id="refreshKeys">Refresh</button></div>' +
          secretPanel() +
          actionErrorBlock() +
          formCard() +
          listCard();
        wire();
      }

      /* ---- Behaviour --------------------------------------------------- */

      function each(selector, handler) {
        el.querySelectorAll(selector).forEach(function (node) {
          node.addEventListener("click", function () { handler(node); });
        });
      }

      function attr(node, name) {
        return node.getAttribute(name);
      }

      async function reload() {
        await loadAll();
        paint();
      }

      async function mutate(label, run) {
        if (state.busy) return;
        state.busy = true;
        state.actionError = null;
        paint();
        try {
          await run();
        } catch (err) {
          if (!cancelled) state.actionError = { info: U.classifyError(err), label: label };
        }
        state.busy = false;
        if (cancelled) return;
        await loadKeys();
        paint();
      }

      function issued(payload, name, action) {
        var data = api.data(payload);
        if (!data || typeof data.api_key !== "string" || !data.api_key) {
          throw new Error("The server did not return the new key. Check the list before retrying.");
        }
        state.secret = { value: data.api_key, name: data.name || name, action: action };
      }

      function validateForm() {
        var f = state.form;
        var name = f.name.trim();
        if (!name) return "Enter a name for the key.";
        if (name.length > NAME_MAX) return "The name is too long (" + NAME_MAX + " characters at most).";
        if (!f.owner.trim()) return "Enter an owner: it is the identity recorded in audit logs.";
        if (f.owner.trim().length > NAME_MAX) return "The owner is too long (" + NAME_MAX + " characters at most).";
        if (f.scoped && !selectedScopes().length) {
          return "Select at least one permission, or choose “Everything the role allows”.";
        }
        return "";
      }

      function selectedScopes() {
        return state.options.permissions.filter(function (p) { return state.form.scopes[p]; });
      }

      async function create() {
        var problem = validateForm();
        state.form.error = problem;
        if (problem) {
          paint();
          return;
        }
        var f = state.form;
        var body = { name: f.name.trim(), owner: f.owner.trim(), roles: [f.role] };
        if (f.ttl !== "never") body.ttl_days = parseInt(f.ttl, 10);
        if (f.scoped) body.scopes = selectedScopes();
        await mutate("Could not create the key", async function () {
          var payload = await api.post(api.endpoints.apiKeys, body);
          issued(payload, body.name, "create");
          state.form.name = "";
          U.toast("API key created");
        });
      }

      async function revoke(id) {
        state.pending = null;
        await mutate("Could not revoke the key", async function () {
          await api.post(api.endpoints.apiKeyRevoke(id), {});
          U.toast("API key revoked");
        });
      }

      async function rotate(id) {
        var ttl = state.pending && state.pending.ttl;
        var body = {};
        if (ttl && ttl !== "keep") body.ttl_days = parseInt(ttl, 10);
        var key = (state.keys || []).filter(function (k) { return k.key_id === id; })[0];
        if (key && statusOf(key) === "expired" && body.ttl_days === undefined) {
          state.actionError = { info: U.classifyError(new Error("Choose a new expiry: an expired key cannot keep its old one.")), label: "Could not rotate the key" };
          paint();
          return;
        }
        state.pending = null;
        await mutate("Could not rotate the key", async function () {
          var payload = await api.post(api.endpoints.apiKeyRotate(id), body);
          issued(payload, key ? key.name : "", "rotate");
          U.toast("API key rotated");
        });
      }

      function copySecret() {
        var value = state.secret && state.secret.value;
        var clipboard = typeof navigator !== "undefined" && navigator.clipboard;
        if (!value || !clipboard || typeof clipboard.writeText !== "function") {
          U.toast("Could not copy automatically. Select the key text and copy it manually.", "error");
          return;
        }
        clipboard.writeText(value).then(
          function () { U.toast("Key copied to the clipboard"); },
          function () { U.toast("Could not copy automatically. Select the key text and copy it manually.", "error"); }
        );
      }

      function wire() {
        var refresh = el.querySelector("#refreshKeys");
        if (refresh) refresh.addEventListener("click", function () { reload(); });
        each("[data-retry]", function () { reload(); });
        each("[data-dismiss-secret]", function () { state.secret = null; paint(); });
        each("[data-copy-secret]", copySecret);
        each("[data-toggle-revoked]", function () {
          state.includeRevoked = !state.includeRevoked;
          state.pending = null;
          reload();
        });
        each("[data-scope-mode]", function (node) {
          state.form.scoped = attr(node, "data-scope-mode") === "custom";
          state.form.error = "";
          paint();
        });
        each("[data-scope]", function (node) {
          var name = attr(node, "data-scope");
          state.form.scopes[name] = !state.form.scopes[name];
          state.form.error = "";
          paint();
        });
        each("[data-revoke]", function (node) {
          state.pending = { id: attr(node, "data-revoke"), action: "revoke" };
          paint();
        });
        each("[data-rotate]", function (node) {
          state.pending = { id: attr(node, "data-rotate"), action: "rotate", ttl: "keep" };
          paint();
        });
        each("[data-cancel]", function () { state.pending = null; paint(); });
        each("[data-confirm-revoke]", function (node) { revoke(attr(node, "data-confirm-revoke")); });
        each("[data-confirm-rotate]", function (node) { rotate(attr(node, "data-confirm-rotate")); });

        el.querySelectorAll("[data-rotate-ttl]").forEach(function (node) {
          node.addEventListener("change", function (event) {
            var target = (event && event.target) || node;
            if (state.pending) state.pending.ttl = target.value;
          });
        });

        function field(id, apply, event) {
          var node = el.querySelector("#" + id);
          if (!node) return;
          node.addEventListener(event, function (e) {
            apply(((e && e.target) || node).value);
          });
        }
        field("keyName", function (v) { state.form.name = v; }, "input");
        field("keyOwner", function (v) { state.form.owner = v; }, "input");
        field("keyRole", function (v) { state.form.role = v; paint(); }, "change");
        field("keyTtl", function (v) { state.form.ttl = v; paint(); }, "change");

        var form = el.querySelector("#keyForm");
        if (form) {
          form.addEventListener("submit", function (event) {
            if (event && event.preventDefault) event.preventDefault();
            create();
          });
        }
      }

      /* ---- Start -------------------------------------------------------- */

      el.innerHTML = U.loadingState("Loading API keys…");
      await loadAll();
      paint();
    },
  };
})();
