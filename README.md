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

Open the Vite URL. Use `/admin/` for SCOPE Mission Control and `/django-admin/` for Django maintenance. Student accounts and admin accounts are independent of the original prototype.

### Admin accounts

For the hosted preview, run `.\.venv\Scripts\python.exe create_hosted_admin.py` from the v1 directory. Paste the Neon **direct** connection URL into its hidden prompt, then choose the administrator username and password. The helper requires encrypted database transport and never saves the URL or credentials. It checks that the deployed database migrations are complete before opening Django's account creation prompt. Sign in at `/admin/` on the hosted address afterward.

There is no shared/default admin password. Create the first administrator interactively from the project root with `python backend/manage.py createsuperuser` (use the project's virtual environment), then sign in at `/admin/` on the running SCOPE address. Django stores a password hash, so an existing password cannot be read back. Create another full administrator with the same command and a unique username. For a staff account with narrower access, create a user under **Authentication and Authorization → Users**, enable **Staff status**, and grant only the required model permissions or groups.

On Windows, after dependencies are installed, run `powershell -ExecutionPolicy Bypass -File .\start-scope.ps1`. It invokes the project's `.venv\Scripts\python.exe` directly, so you do not need to activate the virtual environment first. It starts or reuses the backend and Vite processes. If the terminal is in a remote VS Code workspace, forward the printed Vite port from the **Ports** panel and open that forwarded URL; `127.0.0.1` in the workspace is not automatically the browser computer's loopback address.

## Status

The core SCOPE workflow and deployment configuration are implemented. A live launch still needs the hosting services and provider configuration listed below, an operator-configured finalizer schedule, backup/restore validation, privacy/retention decisions, and load/security review. Registration contacts are not verified; age-filtering uses self-reported age and is not an age safeguard. Existing Flask data is not imported. See [ARCHITECTURE.md](ARCHITECTURE.md) for the target design.

## Deployment

The v1 repository is `https://github.com/AniketRB/SCOPE-VERSE.git`; its `main` branch is connected to `origin`. `Dockerfile` builds the React app and Django API/admin together and serves them on one origin. It runs Django as a non-root user and collects static assets during the image build.

### Free preview

`render.yaml` (also available as `render.preview.yaml`) is for a free preview, not a live exam service. It deploys one free Render Docker web service and uses an external Neon PostgreSQL connection. In Render, create a **New → Blueprint**, connect `AniketRB/SCOPE-VERSE`, select `main`, keep Blueprint Path as `render.yaml`, and review the service before deploying. Render supports selecting a custom Blueprint path. Create a Neon project, copy its pooled PostgreSQL connection string, and enter it as `DATABASE_URL`. Copy the direct connection string into `DATABASE_URL_UNPOOLED` for startup migrations. For password recovery, create a Brevo account, verify the sender address/domain, generate an SMTP key, and enter the SMTP login, key, and sender address when prompted. The blueprint sets `smtp-relay.brevo.com`, port 2525, and TLS; Brevo supports port 2525, and Render Free blocks outbound SMTP ports 25, 465, and 587. Brevo Free allows 300 email sends per day. Never put credentials in Git or chat.

The preview Blueprint runs migrations when the single web process starts. It has no scheduled attempt-finalizer; expired attempts are finalized when students visit the relevant activity/result endpoints. Render free services sleep after 15 minutes idle, can take about a minute to wake, and have an ephemeral filesystem. Neon Free currently provides 100 compute-hours, 1 GB database storage, 5 GB monthly public transfer, and scales its compute to zero after 5 minutes idle. Monitor Neon usage. Do not use this free setup for real timed institutional assessments or as the only copy of student records.

After the preview deploys, create the first admin locally against the Neon database (set `DATABASE_URL` to the same value in your PowerShell session, then run `python backend/manage.py createsuperuser`). This avoids relying on Render shell access, which is unavailable for free web services. Visit `/admin/` on the deployed app and sign in. Add the domain under the Render service's **Settings → Custom Domains**, then apply the DNS records Render provides at your registrar. The app uses Render's HTTPS hostname automatically; if you use a custom host, add it to `SCOPE_ALLOWED_HOSTS`, `CSRF_TRUSTED_ORIGINS`, and `SCOPE_PUBLIC_ORIGIN` in the service environment.

### Paid/live deployment

`render.production.yaml` describes the paid Render architecture: a non-sleeping web service, Render PostgreSQL, migrations in the pre-deploy step, and a one-minute attempt-finalizer cron job. The cron finalizes expired attempts and processes points/apples even when students do not return to the app. Create a Blueprint using the path `render.production.yaml` after choosing a paid plan. Configure the recovery provider and domain in Render; do not commit secrets. Production still needs database backup/restore validation, recovery delivery checks, privacy and retention decisions, and load/security review before real student data is collected.

Password recovery uses Twilio SMS when configured and falls back to SMTP when SMS cannot accept the request. SMTP is the required baseline for the free preview; configure a provider that allows port 2525. An accepted SMS is not a delivery receipt and will not trigger email fallback if it is later undelivered. Registration contacts are not verified. Age filtering uses self-reported age; it is not age verification.

The main registration, student profile, activity attempt, result release, NEUTON challenge, Momentum/apple, admin reporting, filtering, export, and account recovery flows are implemented. Before enrolling real students, validate production hosting, recovery delivery, database backups and restore, age/guardian safeguards, privacy/retention policy, monitoring, and load/security review. Age filtering uses editable, self-reported age; it is not age verification. Existing Flask data is not imported. Free hosting can sleep, expire its database or impose quotas; it must not be assumed safe for a live timed exam.

## Local review and sample data

Run `powershell -ExecutionPolicy Bypass -File .\start-scope.ps1` after installing dependencies and applying migrations. Create your own local administrator with `python backend/manage.py createsuperuser`. No default passwords are supplied.

Optional `seed_admin_demo` and `seed_student_dashboard --username YOUR_LOCAL_STUDENT` commands create labelled sample records only in SQLite. Demo passwords are not committed; local and hosted accounts are separate.

Signal Hunt is a daily memory practice game with a personal best for each signal set. It is separate from quiz reward points and challenge Momentum. The signal set refreshes at midnight Asia/Kolkata. Administrators can enable or hide it in Universe settings.
