"""Standalone seed / reset script for FestRescue AI."""
import argparse
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend"))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from app.core.database import Base, SessionLocal, engine
from app.services.seed_service import seed_festival


def main():
    parser = argparse.ArgumentParser(description="Seed or reset FestRescue AI database.")
    parser.add_argument("--reset", action="store_true", help="Reset existing festival data cleanly.")
    parser.add_argument("--no-optimize", action="store_true", help="Skip initial OR-Tools optimization.")
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        fest = seed_festival(
            db,
            reset=args.reset,
            generate_initial_schedule=not args.no_optimize,
            generate_ai=True,
        )
        print(f"Seeded festival: {fest.name} (status={fest.status}, budget=INR {fest.revised_budget:,.0f})")
    finally:
        db.close()


if __name__ == "__main__":
    main()

