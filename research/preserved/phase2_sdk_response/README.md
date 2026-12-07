# Preserved: Phase 2 SDK guard + response coordinator

Source: `D:\Projects\Quantum\Q_Gaudrail_phase2` (uncommitted worktree). Status: **NOT_INTEGRATED_WITH_REASON / PRESERVED_RESEARCH**.

Contents: SDK authentication/authorisation/handle/audit modules (`sdk/{auth,permissions,handles,audit}.py`),
the guard-wired `Guardian` facade (`guardian_phase2.py`), `response/sdk_plugin.py`, `response/engine/coordinator.py`,
`response/notifications/_http.py`, and their Phase 2 tests.

Why not merged: the Phase 2 `Guardian` and response transports (e.g. `SmtpTransport`) evolved separately from
this repository's `sdk/guardian.py` + `sdk/client.py` (≈1,700 diff lines in `guardian.py` alone). The Phase 2 tests
(90 of 137 fail when only the standalone modules are copied) require that facade, so adopting the modules
without it would ship dead code, and replacing main's facade risks the API/auth behaviour already verified here.
A future merge should port `guardian_phase2.py`'s `authorize(...)` calls into `sdk/guardian.py` and bring the
tests across with it.
