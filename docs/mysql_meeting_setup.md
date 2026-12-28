# Store and Show Resume Profiles in MySQL

## What is stored

The application stores each parsed candidate in the `candidates` table: name, email, phone, skills, education, experience text, years of experience, a JSON profile, the upload path, and the creation time. The PDF/DOCX itself is saved under `UPLOAD_DIR` (by default, `uploads/`) using a generated filename. `resume_path` points to that file.

## Connect the app to a local MySQL server

1. Start the MySQL Server service from Windows Services or MySQL Installer.
2. Open MySQL Workbench and run:

   ```sql
   CREATE DATABASE IF NOT EXISTS hiringdb
     CHARACTER SET utf8mb4
     COLLATE utf8mb4_unicode_ci;
   ```

3. Copy `.env.mysql.example` to `.env` in the project root. Replace `YOUR_USER` and `YOUR_PASSWORD` with a MySQL account that can create and alter tables in `hiringdb`. If the password contains URL characters such as `@`, `:`, `/`, or `#`, URL-encode those characters in the connection string. Keep the real password private.
4. From the project root, install the database driver and other dependencies:

   ```powershell
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

5. Start the backend in one terminal:

   ```powershell
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```

   On startup, the app creates the `candidates` table from the SQLAlchemy model and ensures the Milestone 1 skill and experience-year columns exist.

6. Start Streamlit in another terminal:

   ```powershell
   .\.venv\Scripts\python.exe -m streamlit run frontend/app.py
   ```

7. Upload a text-based PDF or DOCX in the browser. Then, in MySQL Workbench, run:

   ```sql
   SELECT candidate_id, name, email, phone, skills, education,
          experience_years, experience, resume_path, profile_json, created_at
   FROM candidates
   ORDER BY created_at DESC
   LIMIT 10;
   ```

The profile correction button updates the corresponding MySQL row. `GET /api/candidates` returns the same saved structured profiles to the app.

Switching from SQLite only changes where new uploads are saved. Existing rows are not
copied automatically; upload the sample resume again after changing `.env` to MySQL.

## Choosing MySQL for the milestone

MySQL is a practical database for this application and supports the app's candidate fields
and JSON profile. The mentor's guide specifies PostgreSQL, so confirm the database
substitution with the mentor before treating MySQL as compliant with the final milestone
requirements. The PostgreSQL Docker Compose and Alembic path remains documented in the
project README.

## WSL and Docker

WSL gives Windows a Linux environment without a separately managed virtual machine. It is useful for Linux command-line tools and for Docker Desktop's WSL 2 backend, which runs Linux containers and makes the local environment closer to common Linux deployment servers. WSL is optional for this app if MySQL Server is already installed directly on Windows. For a MySQL container, Docker Desktop can use WSL 2, Hyper-V, or another supported backend; WSL is not a requirement for using MySQL itself.

## Demo notes

- Use a sample resume with fictional contact information for a meeting.
- Login is currently a prototype role selector; it does not verify accounts.
- Scanned image-only PDFs are not parsed; use a text-based PDF or DOCX.
- This milestone has not yet been evaluated against a labeled set, so do not claim 95% extraction accuracy.
