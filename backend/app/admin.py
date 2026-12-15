import argparse

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import engine
from app.models.auth import User


def main():
    parser = argparse.ArgumentParser(description="Set the role of an existing account.")
    parser.add_argument("action", choices=["promote", "demote"])
    parser.add_argument("email")
    args = parser.parse_args()
    with Session(engine) as db:
        user = db.scalar(select(User).where(User.email == args.email.strip().casefold()).with_for_update())
        if user is None:
            parser.error("This account was not found.")
        user.role = "admin" if args.action == "promote" else "student"
        if args.action == "promote":
            user.disabled_at = None
        db.commit()
    print("Account role updated.")


if __name__ == "__main__":
    main()
