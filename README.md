# ICMS Enterprise
Greenfield education group ERP by IKRGY Infotech. This release is a development foundation, not a production ERP.

## Run locally
Python 3.11+:
```sh
python -m venv .venv
# Activate the virtual environment
pip install -r requirements.txt
python bootstrap.py
uvicorn app:app --host 127.0.0.1 --port 8000
```
Open http://127.0.0.1:8000/docs. Use platform-admin and the password chosen at bootstrap. Create a group, provision its administrator, then authenticate as that administrator to create institutions, campuses, departments and programs. HTTP Basic is for local development only. No default credentials.
For PostgreSQL set DATABASE_URL to a postgresql+psycopg:// connection string before bootstrap. PostgreSQL has not been verified.
Run `python -m pytest -q` for group and hierarchy isolation tests.

## Implemented
- Group and institution registry
- Group administrator provisioning
- Campus, department and program registry
- Group-scoped authorization, unique names within parent, transactional audit records
- Argon2 password hashing, database health endpoint, CI configuration

## Outstanding
Production identity (OIDC/MFA), scoped institution memberships, row-level security, migrations, UI, all admissions/student/academic/exam/finance/HR/campus workflows, integrations, reporting, recovery, and production acceptance testing. Never expose this development build publicly.
