"""
Idempotent startup database seeding (PostgreSQL & MySQL compatible).
Seeds diseases, alert thresholds, 36 Indian states/UTs, default users,
and 56 weeks of surveillance + weather data when tables are empty.
"""
import math
import random
from datetime import date, datetime, timedelta
import logging

from sqlalchemy.orm import Session
from config import DISEASES_CONFIG
from models import (
    AlertThreshold,
    CaseSurveillance,
    Disease,
    EnvironmentalData,
    Location,
    User,
    UserRole,
)

logger = logging.getLogger(__name__)

# Bcrypt hash for "Admin@1234"
DEFAULT_PASSWORD_HASH = "$2b$12$g/QiIawYtU4rsoVbq1JZieRQ3K0sP1oDZYqcIBvOAkOqS8gnhce1W"

INDIA_LOCATIONS = [
    ("AN", "Andaman and Nicobar Islands", 11.7401, 92.6586, 403000),
    ("AP", "Andhra Pradesh", 15.9129, 79.7400, 53903000),
    ("AR", "Arunachal Pradesh", 28.2180, 94.7278, 1570000),
    ("AS", "Assam", 26.2006, 92.9376, 35607000),
    ("BR", "Bihar", 25.0961, 85.3131, 124799000),
    ("CH", "Chandigarh", 30.7333, 76.7794, 1179000),
    ("CT", "Chhattisgarh", 21.2787, 81.8661, 29436000),
    ("DH", "Dadra and Nagar Haveli and Daman and Diu", 20.1809, 73.0169, 959000),
    ("DL", "Delhi", 28.7041, 77.1025, 19814000),
    ("GA", "Goa", 15.2993, 74.1240, 1586000),
    ("GJ", "Gujarat", 22.2587, 71.1924, 63872000),
    ("HP", "Himachal Pradesh", 31.1048, 77.1734, 7451000),
    ("HR", "Haryana", 29.0588, 76.0856, 28204000),
    ("JH", "Jharkhand", 23.6102, 85.2799, 38593000),
    ("JK", "Jammu and Kashmir", 33.7782, 76.5762, 13606000),
    ("KA", "Karnataka", 15.3173, 75.7139, 67562000),
    ("KL", "Kerala", 10.8505, 76.2711, 35699000),
    ("LA", "Ladakh", 34.1526, 77.5771, 289000),
    ("LD", "Lakshadweep", 10.5667, 72.6417, 68000),
    ("MH", "Maharashtra", 19.7515, 75.7139, 123144000),
    ("ML", "Meghalaya", 25.4670, 91.3662, 3366000),
    ("MN", "Manipur", 24.6637, 93.9063, 3091000),
    ("MP", "Madhya Pradesh", 22.9734, 78.6569, 85358000),
    ("MZ", "Mizoram", 23.1645, 92.9376, 1239000),
    ("NL", "Nagaland", 26.1584, 94.5624, 2249000),
    ("OD", "Odisha", 20.9517, 85.0985, 46356000),
    ("PB", "Punjab", 31.1471, 75.3412, 30141000),
    ("PY", "Puducherry", 11.9416, 79.8083, 1504000),
    ("RJ", "Rajasthan", 27.0238, 74.2179, 81032000),
    ("SK", "Sikkim", 27.5330, 88.5122, 690000),
    ("TG", "Telangana", 18.1124, 79.0193, 39362000),
    ("TN", "Tamil Nadu", 11.1271, 78.6569, 77841000),
    ("TR", "Tripura", 23.9408, 91.9882, 4169000),
    ("UP", "Uttar Pradesh", 26.8467, 80.9462, 237882000),
    ("UT", "Uttarakhand", 30.0668, 79.0193, 11250000),
    ("WB", "West Bengal", 22.9868, 87.8550, 99609000),
]


def seed_initial_data(db: Session) -> None:
    """Sync diseases & thresholds and seed locations/users/sample data if empty."""
    # 1. Diseases & Alert Thresholds
    disease_id_by_slug = {}
    for item in DISEASES_CONFIG:
        d = db.query(Disease).filter(Disease.name == item["name"]).first()
        if not d:
            d = Disease(
                name=item["name"],
                transmission_type=item["transmission_type"],
                incubation_days=item["incubation_days"],
                description=item["description"],
            )
            db.add(d)
            db.flush()
        disease_id_by_slug[item["slug"]] = d.id

        if not db.query(AlertThreshold).filter(AlertThreshold.disease_id == d.id).first():
            db.add(AlertThreshold(disease_id=d.id))
    db.commit()

    # 2. Locations (36 Indian states & UTs)
    if db.query(Location).count() == 0:
        for code, name, lat, lon, pop in INDIA_LOCATIONS:
            db.add(
                Location(
                    state_code=code,
                    state_name=name,
                    district_name=None,
                    latitude=lat,
                    longitude=lon,
                    population=pop,
                )
            )
        db.commit()
        logger.info("Seeded 36 Indian states & UTs")

    # 3. Default Users
    if db.query(User).count() == 0:
        db.add_all([
            User(
                username="admin",
                email="admin@diseaseoutbreak.in",
                password_hash=DEFAULT_PASSWORD_HASH,
                role=UserRole.admin,
                organization="NCDC India (IDSP)",
                is_active=True,
            ),
            User(
                username="epidemiologist1",
                email="epi1@diseaseoutbreak.in",
                password_hash=DEFAULT_PASSWORD_HASH,
                role=UserRole.epidemiologist,
                organization="Maharashtra State Health Dept",
                is_active=True,
            ),
            User(
                username="viewer1",
                email="viewer1@diseaseoutbreak.in",
                password_hash=DEFAULT_PASSWORD_HASH,
                role=UserRole.viewer,
                organization="WHO India",
                is_active=True,
            ),
        ])
        db.commit()
        logger.info("Seeded default India user accounts")

    # 4. Sample weekly surveillance + weather data (56 weeks across 6 states)
    if db.query(CaseSurveillance).count() == 0:
        rng = random.Random(2026)
        seed_states = ["MH", "KA", "TN", "KL", "DL", "OD"]
        loc_map = {
            loc.state_code: loc.id
            for loc in db.query(Location).filter(Location.state_code.in_(seed_states)).all()
        }
        today = date.today()
        surv_batch = []
        env_batch = []

        for s_idx, code in enumerate(seed_states, start=1):
            loc_id = loc_map.get(code)
            if not loc_id:
                continue
            for wk in range(56, 0, -1):
                dt = datetime.combine(today - timedelta(weeks=wk), datetime.min.time())
                iso_wk = dt.isocalendar().week
                monsoon = max(0.0, math.sin((iso_wk - 18) * math.pi / 22.0))
                temp_val = round(24.0 + 7.0 * math.cos((iso_wk - 20) * math.pi / 26.0) + rng.uniform(0.0, 2.5), 1)
                rain_val = round(10.0 + (220.0 * monsoon) + rng.uniform(0.0, 35.0), 1)
                hum_val = round(48.0 + (36.0 * monsoon) + rng.uniform(0.0, 8.0), 1)

                env_batch.append(
                    EnvironmentalData(
                        location_id=loc_id,
                        measurement_date=dt,
                        temperature=temp_val,
                        rainfall=rain_val,
                        humidity=hum_val,
                        wind_speed=round(6.0 + rng.uniform(0.0, 12.0), 1),
                    )
                )

                for item in DISEASES_CONFIG:
                    did = disease_id_by_slug[item["slug"]]
                    prof = item["template_profile"]
                    low_b, _ = prof["base"]
                    cases = max(
                        1,
                        int(low_b + (s_idx * 10) + (90 * monsoon) + rng.randint(0, 25)),
                    )
                    surv_batch.append(
                        CaseSurveillance(
                            disease_id=did,
                            location_id=loc_id,
                            report_date=dt,
                            case_count=cases,
                            death_count=max(0, int(cases * prof["death_rate"])),
                            hospitalized_count=int(cases * prof["hosp_rate"]),
                            source="IDSP",
                        )
                    )

        db.bulk_save_objects(env_batch)
        db.bulk_save_objects(surv_batch)
        db.commit()
        logger.info("Seeded %d surveillance and %d weather rows", len(surv_batch), len(env_batch))
