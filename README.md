# Recruitment Assistant

This repository contains the recruiter-facing frontend and FastAPI backend for the AI recruitment platform.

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

- frontend/ - React, TypeScript, and Vite application
- backend/ - FastAPI application and Azure service integrations
- .env - shared local environment file for both applications

For interview completion notifications, `VITE_NOTIFICATION_API` selects the Step 2
interview API and falls back to `VITE_INTERVIEW_API`. Set it to
`http://localhost:5000` for local testing while keeping `VITE_INTERVIEW_API`
pointed at the candidate interview URL used in invitations.

## Prerequisites

- Node.js 20+
- npm

## Installation

```bash
cd frontend
npm install
```

## Run Locally

```bash
cd frontend
npm run dev
```

The app will be available at:
- http://localhost:5173

## Build for Production

```bash
cd frontend
npm run build
```

## Run with Docker

```bash
docker compose up --build
```

The single container serves both the API and the built frontend:
- Frontend: http://localhost:8000
- API documentation: http://localhost:8000/docs

Compose loads the root `.env` file at runtime. The `.env` file is excluded from
the Docker build context and must not be committed.

## Notes

- Run the backend locally with `cd backend/app && uvicorn main:app --reload --port 8000`.
- Run the frontend with `cd frontend && npm run dev`.
- The shared root `.env` is loaded by both applications; frontend variables must begin with `VITE_`.
- Authentication uses a bearer token stored in local storage.
- The app relies on environment configuration and backend endpoints for data operations.
