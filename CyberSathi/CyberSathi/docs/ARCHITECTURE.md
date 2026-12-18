# Threat model
Assets: local assessment history, application integrity and user privacy. Trust boundary: browser to local HTTP API. Risks include malformed inputs, unauthorized local access, misleading risk estimates and script injection. Controls: typed input, parameterized SQLite inserts, textContent rendering, restrictive CSP, local binding. Local machine compromise and multi-user access are out of scope.

Framework alignment (conceptual, not certification): NIST CSF Protect (account and device practices), Identify (risk awareness), Recover (backups); CIS Controls account management and security awareness; OWASP secure input handling. False positives and negatives are expected in heuristic tools.
