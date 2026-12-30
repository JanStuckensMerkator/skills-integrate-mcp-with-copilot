# Mergington High School Activities API

A super simple FastAPI application that allows students to view and sign up for extracurricular activities.

## Features

- View all available extracurricular activities
- Sign up for and unregister from activities
- Persist activity definitions, accounts and roles, proposals, and registrations
- Maintain activity definitions in `activities.json` without editing Python code

## Getting Started

1. Install the dependencies:

   ```
   pip install -r requirements.txt
   ```

2. Run the application:

   ```
   uvicorn app:app --app-dir src --reload
   ```

3. Open your browser and go to:
   - API documentation: http://localhost:8000/docs
   - Alternative documentation: http://localhost:8000/redoc

## API Endpoints

| Method | Endpoint                                                          | Description                                                         |
| ------ | ----------------------------------------------------------------- | ------------------------------------------------------------------- |
| GET    | `/activities`                                                     | Get all activities with their details and current participant count |
| POST   | `/activities/{activity_name}/signup?email=student@mergington.edu` | Sign up for an activity                                             |
| DELETE | `/activities/{activity_name}/unregister?email=student@mergington.edu` | Unregister from an activity                                      |

## Data Model

Activity definitions are loaded from `activities.json` at startup and stored in
SQLite. Edit that JSON file to add activities or update their descriptions,
schedules, and capacity; changes are applied when the application restarts.
The initial `participants` list seeds registrations when an activity is first
added. Later edits to that list do not overwrite registrations in the database.
Activities removed from the JSON file are retained in the database so their
registrations are not discarded.

By default, the database is `src/activities.sqlite3`. Set
`ACTIVITIES_DB_PATH` to use a different location. Keep the database file when
restarting or upgrading the application. Invalid activity definitions or
database errors stop startup or return an explicit API error; stored
registrations are not silently reset.

Accounts and roles, activity proposals, and registrations are also stored in
SQLite. Existing API routes for signup and unregister remain unchanged.
