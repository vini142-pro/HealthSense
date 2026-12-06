"""Seed script for local/Docker development: initializes tables and seeds 32 DEMO doctors."""

from __future__ import annotations

import argparse

from app.db.database import SessionLocal, init_db
from app.services.doctor_seed import DEMO_DOCTOR_DEFAULT_PASSWORD, ensure_demo_doctors_seeded


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed HealthSense DEMO doctors and slots.")
    parser.parse_args()

    init_db()
    with SessionLocal() as db:
        count = ensure_demo_doctors_seeded(db)
    print(f"Seeded {count} DEMO doctors with upcoming slots cleanly.")
    print(f"Demo clinician login: dr.ananya@demo.healthsense.local / {DEMO_DOCTOR_DEFAULT_PASSWORD}")


if __name__ == "__main__":
    main()
