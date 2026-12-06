# Security Architecture

## Threat Model & Protections

Rewind AI treats imported source code, comments, logs, archives, and LLM outputs as untrusted input.

1. **No Host Execution of Untrusted Code**
   - `DockerSandboxBackend` executes imported code exclusively inside Docker containers (`user=10001:10001`, `network_disabled=True`, `privileged=False`, `cap_drop=["ALL"]`, `security_opt=["no-new-privileges:true"]`, memory/CPU/PID limits, no `docker.sock` mount).
   - If Docker is unavailable, Rewind AI disables container execution (`BLOCKED`) and stays in read-only investigation mode rather than silently falling back to host execution.

2. **Filesystem & Archive Guards (`backend/app/security/path_guard.py`)**
   - `safe_resolve_within`: rejects `..` traversal, absolute paths, drive-letter escapes, and symlinks pointing outside the workspace.
   - `safe_extract_zip`: enforces max file count, max uncompressed size (ZIP bomb defense), compression ratio threshold, and rejects symlinks and ZIP-slip entries.
   - `validate_git_url`: restricts clones to `https://` / `http://` without embedded credentials or argument injection, and requires explicit `authorized=True`.

3. **Secret Redaction & Exclusion (`backend/app/security/redaction.py`)**
   - Automatically excludes `.env`, `*.pem`, `*.key`, `credentials.json`, etc. during project import, file viewing, and hashing (while allowing `.env.example`/templates).
   - Redacts API keys (`gsk_...`, `sk-...`, `ghp_...`, `AIza...`, `AKIA...`), JWTs, Bearer tokens, and secret assignments before storing logs or sending excerpts to Groq.

4. **Typed Action & Command Policy (`backend/app/security/command_guard.py`)**
   - Blocks shell chaining metacharacters (`&&`, `||`, `;`, `|`, `` ` ``, `$(`, `>`, `<`) and forbidden command patterns.
   - Rejects LLM-generated actions outside `allowed_recovery_action_types` or targeting `.git` or secret files.

5. **Safe Application & Conflict-Aware Rollback**
   - Checks SHA-256 snapshot integrity before applying approved patches.
   - Creates per-transaction backups before writing.
   - Checks modified file SHA-256 hashes before rollback and aborts with `ROLLBACK_CONFLICT` if external edits occurred.

## Residual Risks

- Running untrusted code even inside containers carries residual kernel-level container escape risks; keep Docker Desktop and OS kernels patched, keep `network_disabled=True` unless explicitly needed, and avoid importing untrusted archives on sensitive hosts.
