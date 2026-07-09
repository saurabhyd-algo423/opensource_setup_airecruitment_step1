# Recruitment Assistant UI

This frontend provides the recruiter-facing web interface for the AI recruitment platform.

## Overview

The UI allows recruiters to:
- log in and manage sessions
- upload and review resumes
- manage job descriptions
- view shortlisted candidates
- monitor interview scheduling and evaluation status
- inspect interview reports and dashboards

## Tech Stack

- React
- TypeScript
- Vite
- React Router
- SCSS
- React Toastify

## Project Structure

- src/main.tsx - application entry point
- src/App.tsx - main routing and app shell
- src/pages/ - page-level components such as Login and Dashboard
- src/components/ - reusable UI components for interviews, resumes, evaluation, and modals
- src/utils/ - helper utilities such as authFetch

## Prerequisites

- Node.js 20+
- npm

## Installation

```bash
npm install
```

## Run Locally

```bash
npm run dev
```

The app will be available at:
- http://localhost:5173

## Build for Production

```bash
npm run build
```

## Run with Docker

```bash
docker compose up --build
```

## Notes

- The frontend expects the backend API to be reachable at the configured endpoint.
- Authentication uses a bearer token stored in local storage.
- The app relies on environment configuration and backend endpoints for data operations.

