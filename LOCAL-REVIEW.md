# SCOPE universe review

Local development and review instructions for the SCOPE universe release.

- Website: http://localhost:5173/
- Student sign-in: http://localhost:5173/login
- Custom Mission Control: http://localhost:5173/admin/
- Private Django maintenance interface: http://localhost:5173/django-admin/

Local sample credentials are in `.run/local-review-credentials.txt`, excluded from Git. These accounts belong only to the local SQLite database. Sample activities are labelled **Preview** and the student institution is **Local preview only**.

Run `powershell -ExecutionPolicy Bypass -File .\start-scope.ps1` from this folder. The launcher uses the project's Python environment and starts Django and Vite in the background. It now checks HTTP readiness and enables Django code reload. Use `stop-scope.ps1` to stop services owned by the launcher.

Review the student planet: open **Design my planet** to launch Creation Studio. Four tabs share live previews and undo/redo:

- **Planet:** five terrain types, editable ocean/land/detail colours, seeded terrain variation, surface rotation, size, star density, atmosphere colour and strength, clouds, rings, ring tilt, and up to three moons.
- **Objects:** add up to 48 objects; drag with a mouse or touch; use arrow keys to nudge a focused object. Change its position, size, rotation, tint, mirror state, and layer order. Duplicate or remove objects. Milestone objects remain subject to server-validated unlocks.
- **Avatar:** choose skin, hair, outfit, trim, visor and backdrop colours, hairstyle, expression, outfit, headgear, accessories, badge, and frame. The saved character appears in the Passport.
- **Passport:** callsign, motto, cover/text/milestone colours, pattern, format, and the details displayed. Cosmetic controls do not change recorded achievements or account information.

The student portal uses a fixed menu: Overview, Activities, My planet, Passport, and Results. Dashboard dragging and layout controls have been removed. My planet explains how earned points unlock permanent discoveries, shows the next milestone and a collection shelf, and links to the planet, object, avatar, and Passport editors.

Six starter worlds, space weather, ring styles, and a planet tagline extend the planet tools. Avatar options include eye colour, face shape, braids, buns, headphones, freckles, and a backpack. Designs live in each student's own database record. Saves update only the relevant design sections. Reload to confirm persistence. Points and apples are not spent. Games in NEUTON challenges are deferred.

Review Mission Control: create a draft quiz, add/reorder questions, preview it, configure dates and rewards, and publish. Hide activities to retain history. Content and scoring lock after attempts start. Search students, edit their details or disable access, inspect attempts, filter results and export Excel. Export uses the applied filters, including start-date ranges in Asia/Kolkata. It includes student results, unique-student school summaries, report totals, and recorded answers. Duplicate existing activities into independent drafts with a fresh schedule. Owner accounts can add standard administrators; only owners can manage admin accounts. Changes to content, student details, and settings are recorded in Django's audit log.

New API permissions separate student and staff entry points. `/admin/` is now the React control panel; `/manage` redirects there. No admin link appears in the public footer. The landing page has paired account creation and sign-in actions.

The new migrations store each student's planet and administrator-configurable decoration thresholds, plus validated customization data. Apply migrations before running a deployed revision. Migrations are additive and retain existing student, activity, and result records.

Discovery maps, story chapters, and games are later features and are not part of this review.
