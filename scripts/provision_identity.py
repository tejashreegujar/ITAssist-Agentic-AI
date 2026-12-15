import argparse, getpass
from pathlib import Path
from app.security.identity import SecureStore
from app.database.employee_repository import get_employee

def main():
    p=argparse.ArgumentParser(); p.add_argument('employee_id'); p.add_argument('role',choices=['employee','support','admin']); a=p.parse_args()
    if not get_employee(a.employee_id.upper()): raise SystemExit('Unknown employee')
    password=getpass.getpass('Password (12–128 characters): ')
    if password!=getpass.getpass('Confirm password: '): raise SystemExit('Passwords differ')
    path=Path('data/api_sessions.db'); path.parent.mkdir(exist_ok=True)
    SecureStore(path).provision(a.employee_id,a.role,password)
    print('Identity provisioned.')
if __name__=='__main__': main()
