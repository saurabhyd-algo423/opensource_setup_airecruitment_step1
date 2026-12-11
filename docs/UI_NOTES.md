# UI Notes

## 1. Frontend Architecture
- **Framework**: React 19 (`react` 19.2.0, `react-dom` 19.2.0) with TypeScript and Vite 8 (`vite` 8.0.0-beta.13).
- **Styling / UI Library**: SCSS (`sass` 1.97.3) using component-level `.scss` files and global `index.css`. No external UI component library (e.g. MUI, AntD). Icons: `lucide-react` (0.577.0) and `react-icons` (5.5.0). Toasts: `react-toastify` (11.0.5).
- **Router**: React Router v7 (`react-router-dom` 7.13.0) using `<BrowserRouter>`, `<Routes>`, `<Route>`.
- **Navbar & Layout**: Navbar lives in `frontend/src/components/Navbar/Navbar.tsx` (`Navbar.scss`). There is no shared layout wrapper; each page component manually imports and renders `<Navbar />`.

## 2. Page Mapping
- **Job Descriptions (JD) tab**: `frontend/src/components/JDs/jd.tsx` (`Jd` component, route `/jds`).
- **Resumes tab**: `frontend/src/components/Resumes/resumes.tsx` (`Resumes` component, route `/resumes`).
- **Screening**: `frontend/src/components/Selectedresumes/Selectedresumes.tsx` (`SelectedResumes` component, route `/selected-resumes/:jdId`).
- **Scheduled Interviews**: `frontend/src/components/ScheduledInterviews/ScheduledInterviews.tsx` (`ScheduledInterviews` component, route `/scheduled-interviews`).
- **Evaluation**: `frontend/src/components/Evaluation/Evaluation.tsx` (`Evaluation` component, route `/evaluation`).
- **Status Dashboard**:
  - Overview / Cards: `frontend/src/components/StatusDashboard/JdStatus.tsx` (`JdStatus` component, route `/status-dashboard`).
  - JD Detail Candidates: `frontend/src/components/StatusDashboard/StatusDashboard.tsx` (`StatusDashboard` component, route `/status/:id`).

## 3. Backend Communication & Endpoints
- **API Helper**: `authFetch` is defined in `frontend/src/utils/authFetch.ts` (attaches Bearer token, handles 401), but existing pages call native `fetch()` directly with manual headers. URLs use either `VITE_API_BASE_URL` / `VITE_INTERVIEW_API` or a hardcoded Azure Container App URL. Per user instruction: keep existing API calls/URLs as they are (do not refactor to `authFetch`).
- **Endpoints Feeding Lists**:
  - Job Descriptions: `GET /jds`
  - Resumes tab: `GET /jds` (dropdown), `GET /resumes/by-jd/{jdId}` (card grid)
  - Screening: `POST /select-resumes/{jdId}`
  - Scheduled Interviews: `GET /resumes/scheduled`
  - Evaluation: `GET /resumes/completed`
  - Status Dashboard: `GET /jds` (`JdStatus`), `GET /jd/{jdId}/candidates-status` (`StatusDashboard`)

## 4. Backend Architecture, Database, Migrations & Auth
- **Framework**: FastAPI (Python 3.11+, Uvicorn, Pydantic).
- **Database**: Azure Cosmos DB (NoSQL API) with containers: `users`, `resumes`, `jobdescriptions`, `screened_resumes`, `evaluations`.
- **Migration Tool**: None (schema-less NoSQL; `cosmos_service.py:initialize_cosmos` creates containers and default admin user).
- **Login & Roles**:
  - `POST /login` validates credentials against Cosmos DB `users` container and returns JWT with `sub` (username) and `role` (`admin` or `viewer`).
  - Backend: `verify_token` checks JWT and `is_active`; `require_admin` dependency checks `user["role"] == "admin"` and enforces 403 on restricted routes.
  - Frontend: Role is stored in `localStorage` (`user_role` and `role`). `frontend/src/utils/pii.ts` exposes `getUserRole()` and `isAdmin()`. Admin actions (delete JD, bulk download/reject, cancel interview, user management) are conditionally rendered. `ProtectedRoute.tsx` guards `/users`.

## 5. File Storage & "View" Mechanism
- **Storage**: Azure Blob Storage containers:
  - Resumes: `AZURE_RESUME_CONTAINER` (`resumes`)
  - JDs: `AZURE_JD_CONTAINER` (`jobdescriptions`)
  - Screening reports: `AZURE_SCREENING_REPORTS_CONTAINER` (`resume-screening-reports`)
  - Interview reports: `AZURE_INTERVIEW_CONTAINER` (`interview-files`)
- **View Implementation**: Backend generates SAS URLs (`blob_service.py`). Frontend wraps SAS URL in Google Docs Viewer: `https://docs.google.com/gview?url=${encodeURIComponent(sasUrl)}&embedded=true` and displays it in an `<iframe>` inside `frontend/src/components/Modals/Pdfmodal.tsx`. Clicking a JD card in `jd.tsx` currently navigates to `/selected-resumes/:jdId` rather than opening a viewer.

## 6. Download Endpoints & Buttons
- **Bulk Endpoints (Admin only - untouched)**:
  - `POST /download-resumes`: Accepts `resume_ids: List[str]`, returns single resume file or ZIP.
  - `POST /download-evaluation-reports`: Accepts `resume_ids: List[str]`, returns single PDF or ZIP.
  - `GET /jd/{jd_id}/dashboard-export`: Returns Excel sheet (`.xlsx`).
  - Dashboard export sheets add Resume Uploaded after Location; Scheduled and Completed also include Interview Scheduled, and Completed includes Interviewed before Evaluation Score. Dates are Excel datetime values in Asia/Kolkata (UTC+05:30), with `—` for missing values.
  - Export date formats are `DD MMM YYYY` for upload/scheduled dates and `DD MMM YYYY HH:MM` for Interviewed; date columns are centered and sized 18 (22 for Interviewed), and title rows span each sheet's full column count.
- **Single Document Download Endpoints (Verify Token / same permissions as View)**:
  - `GET /resume/{resume_id}/download`: Returns the resume file with `Content-Disposition` header formatted as `{Name}_Resume.{ext}`.
  - `GET /jd/{jd_id}/download`: Returns the JD file with `Content-Disposition` header formatted as `{Role}_JD.{ext}`.
  - `GET /screening-report/{resume_id}/download`: Returns the screening report PDF with `Content-Disposition` header formatted as `{Name}_Screening_Report.pdf`.
  - `GET /interview-report/{resume_id}/download` (alias `/evaluation/{resume_id}/download`): Returns the interview report PDF with `Content-Disposition` header formatted as `{Name}_Interview_Report.pdf`.
- **Buttons & Components**:
  - `SplitButton` (`frontend/src/components/SplitButton/SplitButton.tsx`): Shared component with `View | ⬇` layout, thin white divider, soft shadow, keyboard focus outline, and accessible `aria-label`.
  - Used in Screening table (Resume, Screening Report), Scheduled table (Resume), and Evaluation table (Resume, Interview Report).
  - `PdfModal` (`frontend/src/components/Modals/Pdfmodal.tsx`): Has a Download button next to Close for every View popup (JD, Resume, Screening Report, Interview Report).
  - Bulk "Download Selected" buttons remain untouched.

## 7. Resume Event Dates
- Resume Cosmos documents now have nullable `resume_uploaded_at`, `interview_scheduled_at`, and `interview_taken_at` fields.
- New upload time comes from the resume blob's Azure `creation_time`, falling back to `last_modified`; scheduling time is recorded when `/schedule-interview/{resume_id}` changes the resume to scheduled.
- Interview-taken time comes from the related transcription blob's Azure `last_modified` timestamp, recorded when a transcript is uploaded. Evaluation/report timestamps are not used as interview dates.
- Startup backfill conditionally adds missing fields and uses resume blob creation/upload times and transcript blob `last_modified` times for old records. Historical schedule dates without a trustworthy source remain null; Cosmos `_ts` is not used because it changes on document updates.
- Date formatting is shared through `frontend/src/utils/date.ts` and the `EventDates` component. Missing dates display as `—`.
- JD Cosmos records store optional `jd_uploaded_at`, sourced from the JD Blob's `creation_time` or `last_modified`. `/jds` returns that field; for older Cosmos records and blob-only files it reads the same Blob properties, returning null if neither timestamp is available. `/jds` queries Cosmos and Blob directly on each request; no server-side JD-list cache is used.

## 8. How to Run & Test
- **Frontend**:
  - Run: `cd frontend && npm install && npm run dev` (http://localhost:5173)
  - Build: `cd frontend && npm run build`
  - Tests: No test runner configured (no test script in `package.json`).
- **Backend**:
  - Run: `cd backend/app && pip install -r ../requirements.txt && uvicorn main:app --reload --port 8000` (docs at http://localhost:8000/docs)
  - Tests: No automated test suite (no pytest). Manual credentials verification: `python backend/app/test_credentials.py`.
- **Docker**:
  - Run: `docker compose up --build` (serves app and backend on port 8000).

## 9. JD Association & Display (Task 5)
- Backend: `GET /resumes/scheduled` and `GET /resumes/completed` include `jd_id`, `jd_name`, `job_role`, and `jd_filename`, with an optional `jd_id` query filter.
- Frontend: Shared `JdPill` component (`frontend/src/components/JdPill/JdPill.tsx`) displays the role name in a rounded pill with 2-line wrap and hover tooltip showing full name/filename.
- Scheduled and Evaluation tables include the "Job Description" column and an "All JDs" dropdown filter (resets pagination to page 1 on selection change).
- Screening page renders a dedicated header box showing the JD label, role name, and a "View JD" button opening the PDF viewer modal.

## UNSURE
None (all previous questions confirmed by user).

## 10. Three-Dot (Kebab) Menu on Cards (Task 7)
- **Component**: `frontend/src/components/KebabMenu/KebabMenu.tsx` (`KebabMenu.scss`). One-file reusable component; accepts an `ariaLabel` string and an `items` array (`{ label, onClick, className?, hidden? }`).
- **Rendering**: Uses `ReactDOM.createPortal` into `document.body` so the dropdown is never clipped by card or grid `overflow`. Position is computed from `getBoundingClientRect` and set as `position:fixed`.
- **Closing**: Closes on outside `mousedown`, on `Escape` keypress, and on React Router `location.pathname` change.
- **Accessibility**: Trigger button has `aria-label`, `aria-expanded`, and `aria-haspopup="menu"`; list has `role="menu"`; items have `role="menuitem"`.
- **Styling**: White circle, `box-shadow`, always visible; turns blue (`#2563eb`) on hover or when open (`.kebab-btn--open`). Danger variant `.kebab-item--danger` used for Delete.
- **JD tab** (`jd.tsx`): View (opens `PdfModal` with Google Docs viewer), Download (calls `downloadJdFile`), Delete (calls existing `handleDelete`, shown only when `isAdmin()` — hidden via `hidden: !isAdmin()`).
- **Status Dashboard** (`JdStatus.tsx`): View and Download only — no Delete for anyone.
- **Backend**: `DELETE /jd/{jd_id}` already uses `Depends(require_admin)` — no change needed.

## 11. User Menu (Task 9)
- **Backend**: `POST /login` now returns `username` as an extra field (same value as the JWT `sub`). No existing fields were changed.
- **Frontend storage**: `Login.tsx` stores `username` in `localStorage` on successful login. Logout in `Navbar.tsx` also clears `username` from `localStorage`.
- **`pii.ts`**: Added `getUsername()` — reads `localStorage.username`, falls back to JWT `sub`. Does not affect `getUserRole()` or `isAdmin()`.
- **`UserMenu` component**: `frontend/src/components/UserMenu/UserMenu.tsx` (`UserMenu.scss`). Accepts `username`, `role`, `onLogout`, `logoutLoading` props. Trigger: initials badge, first name, chevron — **no role pill on the trigger**; `aria-label` and tooltip still include the role (e.g. "Signed in as rakhi, Admin"). Dropdown: full name, role pill, divider, Log out. Closing behaviour reuses the same patterns as `KebabMenu` (outside mousedown, Esc, location change).
- **`Navbar.tsx`**: Nav tabs converted to `NAV_TABS` array (label, path, activePaths?, adminOnly?). Adding a future tab is one line. Standalone LOGOUT button replaced by `<UserMenu>` which calls the same `handleLogout` function. All other navbar behaviour unchanged.
- **Permissions**: UserMenu is display-only. `isAdmin()` is still used for all permission checks.

## Status Dashboard
- Per-JD page: `frontend/src/components/StatusDashboard/StatusDashboard.tsx`; all three tables fetch `GET /jd/{jdId}/candidates-status`. Response groups are `{count, candidates}`; candidates have `id`, `name`, `email`, `phone`, `location`; completed adds `evaluation_score`, `hiring_recommendation`.
- **Screened Resumes** uses CandidateCell, Uploaded On (EventDates), and Resume/Screening Report SplitButtons.
- **Scheduled Interviews** uses CandidateCell, the shared two-event EventDates column, and a Resume SplitButton.
- **Completed Interviews** uses CandidateCell, the shared three-event EventDates column, Resume/Interview Report SplitButtons, Evaluation Score, and Hiring Recommendation.
- Status list rows now add optional resume date fields and file URLs to the existing authenticated response. Dates come from the same resume event fields and upload-time fallback used by the main lists; document URLs use the existing Blob SAS helpers. Existing grouped counts and candidate arrays are unchanged, so card counts still equal their table datasets.
- The three pipeline metric cards are equal-size native tab buttons with `aria-selected`, keyboard activation, and a visible active border/tint. Each tab has a specific empty message. Tables use compact fixed-layout columns with wrapping to avoid horizontal overflow at 1024px and above.
- Counts: Screened **yes**; Scheduled **yes**; Completed **yes**. Backend sets each count to `len(grouped_resumes[group])`, and the table maps that same candidate array (full table data; visible rows may be paginated). Completed candidates without an evaluation are excluded from both count and array.
- Card layout: three pipeline metric cards use auto-fit columns with 220px minimum (180px under 1024px), 24px padding, and 20px gaps; no fixed/equal card sizing or explicit alignment. The metric grid also includes a separate Total Resumes card, so four cards render, not only the three group cards. No viewport render was performed to confirm a specific visual misalignment.
