"""Read-only authentication check; no database connection or signing."""
from app.services.cardano import probe_auth
result = probe_auth()
print(f'{result["status"]}: {result["detail"]}')
raise SystemExit(0 if result['status']=='authenticated' else 1)
