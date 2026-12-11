# UI Refresh: Rules and Spec

Save this file in the repo as `docs/UI_SPEC_AND_RULES.md`.
The AI tool reads it at the start of every task.

---

## A. Rules for the AI (read before every task)

1. **Scope.** Do only the task you were given. Do not refactor, rename, reformat or "clean up" other code. Do not add or upgrade libraries unless the task needs it. If it does, say why before doing it.
2. **Do not break working features.** Before changing a shared component, function, API or table, find everything that uses it. Keep that behaviour the same.
3. **Read first.** If you are not sure how the backend, database, login/roles or file storage works, read the code and write what you found in `docs/UI_NOTES.md`. Ask me only for business decisions the code cannot answer.
4. **Bugs.** Find the root cause first. Do not try random changes. Explain the cause in 1-2 lines. Make the smallest fix. If a change makes things worse, undo it with git. Do not patch on top of it.
5. **Backend: add, do not change.** New fields must be optional (nullable). Never drop, rename or change existing columns, endpoints or response fields. Reuse the existing permission checks. Migrations must be safe on existing data.
6. **Follow the project style.** Use the existing folder layout, naming, state handling, API helper, styling method and UI library. Reuse existing components before making new ones. A new reusable piece goes in the shared components folder, one file each, with a one-line comment saying what it does.
7. **One pattern, one component.** Do not copy and paste the same UI into several pages. Build it once and use it everywhere.
8. **Commits.** One commit per task. Message: `Task N: <title>`, then a short body with `Backend: ...`, `Frontend: ...`, `Not touched: ...`. Never mix two tasks in one commit.
9. **Finish short.** End with a summary of at most 10 lines: files changed, what I should test by hand, anything you were unsure about.
10. **Blocked?** If you cannot finish a task safely, stop and say what is blocking. Do not guess.

---

## B. Ignore these (they only exist in the HTML demo)

- Auto-filling old demo data with dates.
- The demo rule "interview slot is 2 days later at 11:00".
- The note about old View buttons passing a wrong variable.
- A "report generated" date. We do not want it anywhere.
- Anything about testing browser widths in a script. The only target is: no sideways scroll at 1024px wide or more.

---

## C. Spec (what the screens should do)

Page names below come from the demo. Map them to the real page names in `docs/UI_NOTES.md`.

### S1. Navbar
- The top bar is fixed. It stays visible while scrolling.
- Page content must not hide behind it (add space under it).
- On narrower screens (under about 1250px) use less padding and a smaller font so all links still fit.

### S2. View / Download (one pattern everywhere)
- Every document has one split button: **View | ⬇**. A thin white divider sits between the two parts, and there is a soft shadow around the whole button. View opens the popup. ⬇ downloads directly.
- Where it appears:
  - Screening page: Resume, Screening Report
  - Scheduled page: Resume
  - Evaluation page: Resume, Interview Report
- Column names are the document names: Resume, Screening Report, Interview Report.
- Every View popup (JD, resume, screening report, interview report) has a **Download** button next to Close.
- Download saves the real file, not a copy made on the page. File names: `Name_Resume.pdf`, `Name_Screening_Report.pdf`, `Name_Interview_Report.pdf`, `Role_JD.pdf`.
- A toast confirms the download, or shows an error if it fails.
- Backend: the download must use the same login and permission checks as View.
- **Bulk download (admin only):** A **"Download Selected (N) ▾"** button replaces the old single "Download Selected" button on both the Screening and Evaluation pages. It opens a dropdown:
  - Screening: "Resumes", "Screening reports", "Resumes + Screening reports".
  - Evaluation: "Resumes", "Interview reports", "Resumes + Interview reports".
  - Each item shows the available file count for the selected candidates (for "both", the combined count; e.g. "3 files"). The button is disabled and grey when nothing is selected.
  - Zip names identify their contents and include the job title and date, e.g. `Resumes_<JobTitle>_<YYYY-MM-DD>.zip`. For "both", the zip contains two sub-folders (`Resumes/` and `Screening_Reports/` or `Interview_Reports/`). File names inside follow the Task 2 pattern (`Name_Resume.pdf`, `Name_Screening_Report.pdf`, `Name_Interview_Report.pdf`). Duplicate names get an `_(N)` suffix.
  - If some selected candidates have no file of a chosen type, they are skipped and a warning toast reports the downloaded and unavailable file counts. Available files still download.
  - Dropdown closes on outside click, Esc, and page navigation. Trigger has `aria-haspopup="menu"` and `aria-expanded`; arrow keys, Home and End navigate its menu items.
  - `BulkDownloadMenu` is one reusable component (`frontend/src/components/BulkDownloadMenu/`) used on both pages.

### S3. Cards (JD tab, Resumes tab, Status Dashboard)
- **JD tab:** a three-dot menu (⋮) with View, Download, Delete. Delete is for admins only. Viewer-role users see View and Download.
- **Status Dashboard:** the same menu, but with no Delete for anyone.
- JD tab and Status Dashboard cards show the JD upload date under the name using the S5 card date style.
- The dots are always visible, slightly above the top-right corner of the file icon. They are a white circle with a soft shadow, and turn blue on hover or when open.
- The menu closes on an outside click, on Esc, and when the page changes.
- An open menu must not be hidden behind the card or row below it.
- **Resumes tab cards:**
  - A three-dot menu (⋮) in the same white-circle position as JD and Status Dashboard cards. Menu items: View, Download, Delete. Delete is for admins only. Viewer-role users see View and Download.
  - Clicking the card body still opens the viewer (card click is separate from the menu).
  - A line under the name shows `Uploaded 11 Sep 2026`.

### S4. File icon and name
- A fixed-size icon (120 wide, 140 tall) that looks the same in every browser. A red "PDF" strip for PDF files, a blue "W" for Word files. Do not use emoji.
- The name sits below the icon in a fixed one-line slot, with "..." for long names.
- Hovering the name shows the full name in a small white box. Nothing else on the page moves.

### S5. Dates
- **Date style guide:** Use the shared `EventDates` component and date helper only. Cards show one centered `Uploaded ...` line at 12px in grey, with the full date and time in the hover title and no visible time. This applies to Resumes, JD tab, and Status Dashboard cards. Screening shows the date at 13px in dark grey and the time below at 12px in light grey. Scheduled and Evaluation show one line per date, with a fixed-width 12px grey label and a 13px dark-grey date; only `Interviewed` includes its time inline in 12px light grey. Use the page font, normal weight, and a single dash for missing dates. Month abbreviations are fixed to Jan, Feb, Mar, Apr, May, Jun, Jul, Aug, Sep, Oct, Nov, Dec. Do not add dates to other pages.
- Three dates per candidate: resume uploaded, interview scheduled, interview taken (date and time).
- Format: `11 Sep 2026`. Where a time is shown, put it in small grey text.
- If a date is missing, show `—`.
- Resumes cards: `Uploaded ...` (see S3).
- Screening page: new column **Uploaded On**.
- Scheduled page: one **Dates** column with two lines, "Resume uploaded" and "Interview scheduled". No interview date here (the interview has not happened yet).
- Evaluation page: one **Dates** column with three lines: "Resume uploaded", "Interview scheduled", "Interviewed" (with time).
- Scheduled list order: keep the current order. Ask me before changing it.
- Backend: add what is missing as optional fields and return them in the list responses.

### S6. JD name
- Scheduled and Evaluation pages: a **Job Description** column. Show the role name in a small rounded pill. Long names wrap onto two lines. Hovering shows the full file name.
- Both pages also get an **All JDs** dropdown filter. Changing it goes back to page 1.
- Screening page (it is for one JD only): a header box with the label "Job Description", the role name, and a **View JD** button. No column.
- Backend: the Scheduled and Evaluation list responses must include the JD id and name.

### S7. Candidate column and contact popup
- One **Candidate** column replaces the separate Name, Email, Phone and Location columns. It shows the name in bold, with the location in small grey text under it.
- A small ✉ button next to the name opens a popup with Email, Mobile and Location. Email and Mobile have copy buttons. Email and phone are clickable links (`mailto:` and `tel:`).
- Applies to the Screening, Scheduled and Evaluation pages.
- Search by name or location must still work.
- No sideways scrolling at 1024px wide or more: remove fixed minimum table widths and "no wrap" rules, and reduce cell padding.
- The "no results" row must span the real number of columns.
- The line under each Candidate ID cell must line up with the rest of the row.

### S8. Accessibility
- Icon-only buttons have a text label (`aria-label`).
- Keyboard focus shows a clear outline on the split button, the dots menu and the ✉ button.
- The dots menu says whether it is open (`aria-expanded`).

### S9. User menu (who is logged in)
- A `UserMenu` component sits in the navbar to the right of the Status Dashboard button, replacing the standalone LOGOUT button.
- **Trigger**: round initials badge, first name (hidden below 1250 px), small chevron. No role pill on the trigger. Same font and size as the rest of the navbar. The `aria-label` and tooltip still include the role (e.g. `"Signed in as rakhi, Admin"`) so screen readers and hover still inform the user.
- **Dropdown** (right-aligned, opens below the trigger): full username in bold, role pill (admin = blue, any other role = grey), a divider, then "Log out".
- "Log out" calls exactly the same logout logic as the old LOGOUT button — same token clearing, same redirect. Do not change that logic.
- The dropdown closes on outside click, Esc, page navigation, and after Log out.
- Keyboard: Tab reaches the trigger; Enter/Space opens it; Tab moves to Log out. `aria-haspopup="menu"`, `aria-expanded`, and `aria-label` like "Signed in as rakhi, Admin".
- If the name is missing, show the email. If both are missing, show only the role. Never show "undefined".
- The menu is **display only** and must not be used to decide permissions.
- `username` is returned by `POST /login` as an extra field (additive, non-breaking). The frontend stores it in `localStorage` as `username`. `getUsername()` in `pii.ts` reads it from there, falling back to the JWT `sub` claim.
- Nav tabs are defined in one `NAV_TABS` array in `Navbar.tsx`. Adding a future tab (e.g. "Cost Dashboard") is a one-line addition to that array.

### S10. Duplicate uploads (JDs and Resumes)
- **Backend as source of truth**: Duplicate detection is enforced on the backend during processing; frontend-only name pre-checks are not used.
- **Job Descriptions (JDs)**: Scope is all JDs. Duplicates match existing job title or file name. If duplicate, the backend skips saving and alerts: `"This job description already exists (<name>, uploaded <date>). It was not uploaded again."`
- **Resumes**: Scope is the same JD. Duplicates match existing candidate name for that job description. In batch uploads, duplicates are skipped while non-duplicate files upload normally.
- **Resume alert**: Alert displays: `"<N> of <M> resumes were skipped because they already exist for this job: <files>. The other <K> were uploaded."` (this message shows even when only 1 resume was uploaded).
- **Toast pattern**: Uses the standard toast notification system (warning toast), no separate toast containers or custom popups.


### S11. Pipeline stages (one rule, used everywhere)
- The stage of a candidate is DERIVED. Do not add new status values.
  - rejected: rejected_at is set.
  - hired: interview completed and final_decision == "hired".
  - interviewed: interview completed (evaluation exists), decision pending.
  - scheduled: interview scheduled.
  - review ("To review"): everything else, including a cancelled interview.
- Labels: "To review", "Scheduled", "Interviewed", "Hired", "Rejected". On the Evaluation page the pending label is "Decision pending".
- Counts always add up: All = To review + Scheduled + Interviewed + Hired + Rejected.
- New optional fields on the resume record (old records do not have them, treat missing as null):
  rejected_at, rejected_stage ("screening" | "scheduled" | "completed"), reject_reason, rejected_by,
  final_decision ("hired" or null), decision_at, decision_by, reschedule_count, interview_cancelled_at.
- Never delete anything when rejecting, hiring, cancelling or rescheduling.

### S12. JD page (route /selected-resumes/:jdId)
- Row 1: left = Job Description box + View JD. Right = Search, Filter, Download Report, + Upload Resume (admin only).
- Row 2: left = chips: All, To review, Scheduled, Interviewed, Hired, Rejected (each with a count).
  Right (admin) = the existing "Download Selected (N) ▾" dropdown (DO NOT CHANGE it in any way) and "Reject Selected (N)".
- Columns: checkbox (admin), Candidate Id, Candidate, Status, Resume Score, Interview Score, Uploaded On, Resume, Screening Report, Actions (admin).
  The "Select Avatar" column is removed (the default avatar is set in the backend).
- Interview Score shows only for interviewed, hired and rejected-after-interview candidates, otherwise a dash. Hover shows the AI recommendation.
- Order in "All": To review (best resume score first), Scheduled, Interviewed, Hired, Rejected last. No section header rows.
- Top N, Min Score and similar filters apply only to "To review". Scheduled, Interviewed, Hired and Rejected rows are never hidden by them.
- Status cell: label. Rejected rows are greyed and show "At: <stage>" and "Reason: <reason>" in the row. Hired rows show the decision date.
  Cancelled-interview rows show a small "Interview cancelled" label (in To review).
- Actions: To review = Schedule, Reject, Delete. Scheduled = Reschedule, Reject, Delete. Interviewed and Hired = View evaluation, Reject, Delete. Rejected = Undo reject, Delete.
- Delete asks a stronger confirmation when the candidate is not in To review.
- Viewer role: read-only (no checkbox, no Actions, no Upload).

### S13. Reject
- Allowed from the JD page (any stage) and the Evaluation page. Admin only.
- Popup shows the stage and an optional reason dropdown. Stage names: "Screening", "Before interview", "After interview".
- Reasons by stage:
  - Screening: Skills mismatch, Low experience, Location / relocation, Salary expectations, Position filled, Other.
  - Before interview: Not responding, Withdrew, Profile no longer fits, Position filled, Other.
  - After interview: Failed technical round, Communication skills, Cultural fit, Low evaluation score, Salary expectations, Position filled, Other.
  - Mixed stages in one bulk reject: Salary expectations, Position filled, Other.
- Rejected candidates stay in the lists (never deleted). "Undo reject" brings them back to the stage they were in.

### S14. Evaluation page and Hired decision
- Chips: All, Decision pending, Hired, Rejected (each with a count). Order: pending, hired, rejected last. Filters apply to pending only.
- New column "Final Decision" (Decision pending / Hired + date / Rejected + reason). It is separate from the AI "Hiring Recommendation".
- Actions (admin): Hire (confirm popup), Change decision (back to pending), Reject, Undo reject.
- Only candidates rejected AFTER the interview appear here.
- Keep the existing "Download Selected" dropdown unchanged.

### S15. Schedule, Reschedule, Cancel
- The interview link does not expire. Schedule and Reschedule have no date or time input (the candidate picks their own time).
- Schedule: one click (existing endpoint).
- Reschedule (JD page, scheduled rows): popup with a checkbox "Email the link to the candidate" (checked). It re-sends the same link and records the time.
- Cancel (Scheduled page): the candidate goes back to To review (with the "Interview cancelled" label) and can be scheduled again. Nothing is deleted.
- Scheduled page: no "missed" label, no interview date, no Reject and no Reschedule. Columns: Candidate Id, Candidate, Job Description, Scheduled On (+ "Rescheduled Nx" if any), Resume, Notify Candidate, Cancel Interview.

### S16. Excel report (same format as today, new sheets)
- Endpoint: GET /jd/{jd_id}/dashboard-export (existing). Same permissions as today.
- One sheet per stage: Screening, Scheduled, Completed, Hired, Rejected.
- Each sheet keeps today's layout: row 1 title "Job Description: <role>" (merged over all columns), row 2 "State: <Sheet> (Count: N)", row 3 headers, data from row 4.
- Screening and Scheduled: columns exactly as today.
- Completed: today's columns, then add at the end "Final Decision" (Hired / Pending) and "Decision Date". Hired candidates ALSO stay in Completed.
- Hired: same columns as Completed, only hired candidates.
- Rejected: ID, Name, Email, Phone, Location, Resume Uploaded, Rejected At (Screening / Before interview / After interview), Reject Reason, Rejected On, Evaluation Score (only if interviewed).
- A rejected candidate appears ONLY in the Rejected sheet.
- Same date rules as today: Excel datetime in Asia/Kolkata, "DD MMM YYYY", dash for missing, date columns centered, title rows span the full column count.

### S17. Status Dashboard removed
- Remove the "Status Dashboard" button from the navbar. Old links (/status-dashboard and /status/:id) redirect to /jds.
- Keep the old component files and the backend endpoints for one release (nothing is deleted).
- "Download Report" on the JD page uses the same export endpoint.

### S18. Auto logout
- Log out only after real inactivity: 15 minutes (ASSUMED, one constant in one place). Activity = mousemove, mousedown, keydown, scroll, touchstart.
- One minute before logout show a popup "Still there?" with a live countdown, "Stay signed in" and "Log out now".
- Logout uses exactly the same logic as the old LOGOUT button.
- While the user is active, the session token is silently refreshed (at most every 10 minutes, ASSUMED) so an active user is never logged out by token expiry.

### S19. Upload and delete
- "+ Upload Resume" on the JD page uses the SAME upload code as the Resumes tab (one shared piece, not copied). It uploads to this JD (no JD dropdown).
- The duplicate rule from S10 applies (backend decides). Duplicates are skipped, the rest upload, and the warning toast from S10 is shown.
- Resumes tab: keep upload and delete there. No schedule option, no status labels.
- JD tab cards: no stage counts.

