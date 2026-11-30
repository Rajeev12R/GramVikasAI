# GramVikas AI – upgraded project

### Deployment Link: https://gramvikasai.onrender.com/

## New capabilities
- Custom staff workspace at `/operations/admin/` (requires a Django staff account).
- User and business directories, report review queue, government scheme library.
- Entrepreneurs can submit a saved advisory report for internal review and track its status.
- Review decisions create an in-app notification for the entrepreneur.
- Monthly actual revenue/expense tracker for each business.
- What-if simulator for revenue and fixed-cost sensitivity.
- Scheme directory for published scheme records.
- Audit log for key admin actions.

## Setup
1. Create and activate a virtual environment.
2. Install dependencies: `pip install -r requirements.txt`.
3. Copy `.env.example` to `.env` and set `SECRET_KEY`, `DEBUG`, and optionally `GEMINI_API_KEY`.
4. Run `python manage.py migrate`.
5. (Optional) Load the existing project scheme registry into the editable directory: `python manage.py seed_schemes`.
6. Create an administrator: `python manage.py createsuperuser`.
7. Run `python manage.py runserver`.

## Main routes
- Entrepreneur dashboard: `/dashboard/`
- Custom admin: `/operations/admin/`
- Django admin: `/admin/`
- Applications: `/operations/applications/`
- Scheme directory: `/operations/schemes/`

## Roles and permissions
The project uses Django's built-in user model. Ordinary accounts are entrepreneurs. Accounts with `is_staff=True` can access the staff workspace and review reports. Use Django admin or `python manage.py createsuperuser` to grant staff access deliberately.

## Important notes
- Admin review status means the report was reviewed within GramVikas AI; it is not a bank loan sanction or government subsidy approval.
- Scheme information is admin-maintained. Verify official eligibility, benefits, deadlines and documents with the linked authority before relying on it.
- Financial scenario outputs are estimates based on user-entered assumptions.
- The project uses SQLite by default. For deployment, configure a production database, secure `SECRET_KEY`, set `DEBUG=False`, and restrict `ALLOWED_HOSTS`.
