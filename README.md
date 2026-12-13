# SCOPE v1

The React/TypeScript and Django rebuild of SCOPE. This is the separate SCOPE v1 Git repository. The original Flask app is preserved in the sibling `scope-version-zero` folder; no legacy data has been imported here.

## Local development

Use Python 3.11+ and a Node version supported by Vite. From this directory:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r backend/requirements.txt
.\.venv\Scripts\python backend/manage.py migrate
.\.venv\Scripts\python backend/manage.py createsuperuser
.\.venv\Scripts\python backend/manage.py runserver
```

In a second terminal:

```powershell
cd frontend
npm install
npm run dev
```

Open the Vite URL. Use `/admin/` on the same local address for Django administration. Student accounts and admin accounts are independent of the original prototype.

### Admin accounts

There is no shared/default admin password. Create the first administrator interactively from the project root with `python backend/manage.py createsuperuser` (use the project's virtual environment), then sign in at `/admin/` on the running SCOPE address. Django stores a password hash, so an existing password cannot be read back. Create another full administrator with the same command and a unique username. For a staff account with narrower access, create a user under **Authentication and Authorization → Users**, enable **Staff status**, and grant only the required model permissions or groups.

On Windows, after dependencies are installed, run `powershell -ExecutionPolicy Bypass -File .\start-scope.ps1`. It invokes the project's `.venv\Scripts\python.exe` directly, so you do not need to activate the virtual environment first. It starts or reuses the backend and Vite processes. If the terminal is in a remote VS Code workspace, forward the printed Vite port from the **Ports** panel and open that forwarded URL; `127.0.0.1` in the workspace is not automatically the browser computer's loopback address.

## Status

The core SCOPE workflow and deployment configuration are implemented. A live launch still needs the hosting services and provider configuration listed below, an operator-configured finalizer schedule, backup/restore validation, privacy/retention decisions, and load/security review. Registration contacts are not verified; age-filtering uses self-reported age and is not an age safeguard. Existing Flask data is not imported. See [ARCHITECTURE.md](ARCHITECTURE.md) for the target design.

## Deployment configuration and remaining work

`Dockerfile` builds the React app and Django API/admin together, then serves them on one origin. It runs Django as a non-root user and collects Django static assets during the image build. `render.yaml` describes a paid Render web service, PostgreSQL database, pre-deploy migrations, and a one-minute expired-attempt finalizer. The v1 folder already has a local Git repository and commits, but no GitHub remote. To enable Git-based deployment, create a new GitHub repository, add it as `origin`, push `main`, connect it to Render, and create a Blueprint from `render.yaml`. Configure the domain, CSRF origins, public origin, and recovery provider in Render; do not commit production secrets. Render supplies the HTTPS proxy, PostgreSQL URL and service hostname. Production requires a secret, PostgreSQL, trusted origins, and at least one configured recovery provider.

The Blueprint uses a 0.5 CPU/512 MB web service, a 0.1 CPU/256 MB PostgreSQL database, and a short cron job. Current Render rates put the minimum around **$14/month** before usage beyond included bandwidth: $7 web service, $6 database, and at least $1/month for the cron job. A free Render setup is for preview only: free web services sleep after idle time and free PostgreSQL expires after 30 days. A custom domain and managed TLS are supported; DNS changes are made at the domain registrar after Render provisions the service.

The Render Blueprint schedules `python manage.py finalize_attempts` every minute. It finalizes expired attempts from saved responses, processes associated points/apples, and prunes old rate-limit records. The web process itself does not run a scheduler.

The password recovery adapter tries SMS through Twilio when `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`, `TWILIO_FROM`, and `SCOPE_PUBLIC_ORIGIN` are configured; if the provider does not accept the request, it falls back to SMTP when `EMAIL_HOST` is configured and the account has an email. An accepted SMS is not a delivery receipt and will not trigger email fallback if it is later undelivered. Indian SMS registration and charges depend on provider and route. Recovery returns the same message for all usernames and uses expiring single-use links. Do not configure real messaging until the delivery and recovery process has been reviewed and tested.

The main registration, student profile, activity attempt, result release, NEUTON challenge, Momentum/apple, admin reporting, filtering, export, and account recovery flows are implemented. Before enrolling real students, validate production hosting, recovery delivery, database backups and restore, age/guardian safeguards, privacy/retention policy, monitoring, and load/security review. Age filtering uses editable, self-reported age; it is not age verification. Existing Flask data is not imported. Free hosting can sleep, expire its database or impose quotas; it must not be assumed safe for a live timed exam.
