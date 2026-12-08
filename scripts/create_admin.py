"""Create (or promote) an admin account from the command line.

Usage:
    python -m scripts.create_admin <username> <email>
    (you will be prompted for the password)
"""

import getpass
import sys

from app.database import SessionLocal, init_db
from app.models import User
from app.security import hash_password


def main():
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)
    username, email = sys.argv[1], sys.argv[2]
    password = getpass.getpass("Password (min 8 chars): ")
    if len(password) < 8:
        sys.exit("Password too short.")

    init_db()
    db = SessionLocal()
    try:
        user = db.query(User).filter_by(username=username).first()
        if user:
            user.role, user.is_active = "admin", True
            user.hashed_password = hash_password(password)
            print(f"Promoted existing user '{username}' to admin and reset password.")
        else:
            db.add(User(username=username, email=email, hashed_password=hash_password(password), role="admin"))
            print(f"Created admin '{username}'.")
        db.commit()
    finally:
        db.close()


if __name__ == "__main__":
    main()
