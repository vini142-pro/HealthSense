"""Idempotent seed data for 32 clearly-marked DEMO doctors across Indian cities."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models import Doctor, DoctorSlot, User
from app.services.security import hash_password

DEMO_DOCTOR_DEFAULT_PASSWORD = "DoctorDemo123!"

# 32 realistic clearly-marked DEMO doctors across 7 major Indian cities
_DEMO_DOCTORS: list[tuple[str, str, str, list[str], int, str, str, str, str, float, float, float, str]] = [
    # Delhi / NCR (6)
    ("demo-doc-01", "Dr. Ananya Sharma [DEMO]", "General Physician", ["English", "Hindi"], 500, "Arogya Care Clinic (Demo)", "Delhi", "110001", "Connaught Place, New Delhi", 28.6304, 77.2177, 4.8, "dr.ananya@demo.healthsense.local"),
    ("demo-doc-02", "Dr. Rajeshwar Nair [DEMO]", "Cardiologist", ["English", "Hindi", "Malayalam"], 1200, "Metro Heart Centre (Demo)", "Delhi", "110029", "Safdarjung Enclave, New Delhi", 28.5647, 77.1949, 4.9, "dr.rajeshwar@demo.healthsense.local"),
    ("demo-doc-03", "Dr. Priya Malhotra [DEMO]", "Dermatologist", ["English", "Hindi", "Punjabi"], 700, "ClearSkin Studio (Demo)", "Delhi", "110016", "Hauz Khas, New Delhi", 28.5494, 77.2001, 4.7, "dr.priya@demo.healthsense.local"),
    ("demo-doc-04", "Dr. Sameer Gupta [DEMO]", "Gastroenterologist", ["English", "Hindi"], 900, "Digestive Wellness Clinic (Demo)", "Delhi", "110048", "Greater Kailash, New Delhi", 28.5482, 77.2348, 4.8, "dr.sameer@demo.healthsense.local"),
    ("demo-doc-05", "Dr. Kavita Iyer [DEMO]", "Pediatrician", ["English", "Hindi", "Tamil"], 600, "Little Steps Child Clinic (Demo)", "Delhi", "110024", "Lajpat Nagar, New Delhi", 28.5677, 77.2433, 4.9, "dr.kavita@demo.healthsense.local"),
    ("demo-doc-06", "Dr. Harish Verma [DEMO]", "Pulmonologist", ["English", "Hindi"], 950, "BreatheEasy Chest Clinic (Demo)", "Delhi", "110008", "Patel Nagar, New Delhi", 28.6519, 77.1670, 4.6, "dr.harish@demo.healthsense.local"),
    # Mumbai (5)
    ("demo-doc-07", "Dr. Vikram Deshmukh [DEMO]", "General Physician", ["English", "Hindi", "Marathi"], 600, "Sahyadri Family Clinic (Demo)", "Mumbai", "400001", "Fort, Mumbai", 18.9322, 72.8328, 4.8, "dr.vikram@demo.healthsense.local"),
    ("demo-doc-08", "Dr. Neha Kulkarni [DEMO]", "Cardiologist", ["English", "Hindi", "Marathi"], 1500, "Marine Drive Heart Institute (Demo)", "Mumbai", "400020", "Churchgate, Mumbai", 18.9352, 72.8258, 4.9, "dr.neha@demo.healthsense.local"),
    ("demo-doc-09", "Dr. Farhan Merchant [DEMO]", "ENT Specialist", ["English", "Hindi", "Gujarati"], 800, "Bandra ENT & Sinus Care (Demo)", "Mumbai", "400050", "Bandra West, Mumbai", 19.0596, 72.8295, 4.7, "dr.farhan@demo.healthsense.local"),
    ("demo-doc-10", "Dr. Sneha Joshi [DEMO]", "Gynecologist", ["English", "Hindi", "Marathi"], 950, "Matri Women's Health (Demo)", "Mumbai", "400014", "Dadar East, Mumbai", 19.0178, 72.8478, 4.8, "dr.sneha@demo.healthsense.local"),
    ("demo-doc-11", "Dr. Rohan Parekh [DEMO]", "Orthopedist", ["English", "Hindi", "Gujarati"], 1100, "Powai Joint & Spine Clinic (Demo)", "Mumbai", "400076", "Powai, Mumbai", 19.1176, 72.9060, 4.7, "dr.rohan@demo.healthsense.local"),
    # Bengaluru (5)
    ("demo-doc-12", "Dr. Meenakshi Rao [DEMO]", "General Physician", ["English", "Kannada", "Hindi"], 550, "Indiranagar Health Hub (Demo)", "Bengaluru", "560038", "Indiranagar, Bengaluru", 12.9784, 77.6408, 4.8, "dr.meenakshi@demo.healthsense.local"),
    ("demo-doc-13", "Dr. Arvind Hegde [DEMO]", "Neurologist", ["English", "Kannada", "Hindi"], 1300, "Koramangala Neuro Centre (Demo)", "Bengaluru", "560034", "Koramangala, Bengaluru", 12.9352, 77.6245, 4.9, "dr.arvind@demo.healthsense.local"),
    ("demo-doc-14", "Dr. Divya Menon [DEMO]", "Dermatologist", ["English", "Malayalam", "Hindi"], 750, "Jayanagar Derma Care (Demo)", "Bengaluru", "560011", "Jayanagar, Bengaluru", 12.9299, 77.5824, 4.7, "dr.divya@demo.healthsense.local"),
    ("demo-doc-15", "Dr. Karthik Subramanian [DEMO]", "Pulmonologist", ["English", "Tamil", "Kannada"], 1000, "Whitefield Lung Clinic (Demo)", "Bengaluru", "560066", "Whitefield, Bengaluru", 12.9698, 77.7500, 4.8, "dr.karthik@demo.healthsense.local"),
    ("demo-doc-16", "Dr. Pooja Shetty [DEMO]", "Pediatrician", ["English", "Kannada", "Tulu"], 650, "Malleshwaram Kids Care (Demo)", "Bengaluru", "560003", "Malleshwaram, Bengaluru", 13.0031, 77.5643, 4.8, "dr.pooja@demo.healthsense.local"),
    # Hyderabad (4)
    ("demo-doc-17", "Dr. Srinivas Reddy [DEMO]", "General Physician", ["English", "Telugu", "Hindi"], 450, "Banjara Hills Polyclinic (Demo)", "Hyderabad", "500034", "Banjara Hills, Hyderabad", 17.4156, 78.4347, 4.7, "dr.srinivas@demo.healthsense.local"),
    ("demo-doc-18", "Dr. Ayesha Siddiqui [DEMO]", "Gastroenterologist", ["English", "Hindi", "Urdu", "Telugu"], 850, "Jubilee Gastro Care (Demo)", "Hyderabad", "500033", "Jubilee Hills, Hyderabad", 17.4325, 78.4070, 4.8, "dr.ayesha@demo.healthsense.local"),
    ("demo-doc-19", "Dr. Venkat Narayana [DEMO]", "Urologist", ["English", "Telugu", "Hindi"], 950, "Madhapur Renal & Urology (Demo)", "Hyderabad", "500081", "Madhapur, Hyderabad", 17.4483, 78.3915, 4.7, "dr.venkat@demo.healthsense.local"),
    ("demo-doc-20", "Dr. Shalini Choudhary [DEMO]", "Gynecologist", ["English", "Hindi", "Telugu"], 800, "Secunderabad Women Clinic (Demo)", "Hyderabad", "500003", "Secunderabad, Hyderabad", 17.4399, 78.4983, 4.8, "dr.shalini@demo.healthsense.local"),
    # Chennai (4)
    ("demo-doc-21", "Dr. Ramesh Sundaram [DEMO]", "General Physician", ["English", "Tamil"], 400, "Adyar General Clinic (Demo)", "Chennai", "600020", "Adyar, Chennai", 13.0012, 80.2565, 4.8, "dr.ramesh@demo.healthsense.local"),
    ("demo-doc-22", "Dr. Lakshmi Venkatesh [DEMO]", "Cardiologist", ["English", "Tamil", "Hindi"], 1200, "T Nagar Cardiac Clinic (Demo)", "Chennai", "600017", "T. Nagar, Chennai", 13.0418, 80.2341, 4.9, "dr.lakshmi@demo.healthsense.local"),
    ("demo-doc-23", "Dr. Vignesh Kumar [DEMO]", "Ophthalmologist", ["English", "Tamil"], 650, "Anna Nagar Eye Care (Demo)", "Chennai", "600040", "Anna Nagar, Chennai", 13.0850, 80.2101, 4.7, "dr.vignesh@demo.healthsense.local"),
    ("demo-doc-24", "Dr. Nandini Balaji [DEMO]", "ENT Specialist", ["English", "Tamil", "Telugu"], 700, "Velachery ENT Associates (Demo)", "Chennai", "600042", "Velachery, Chennai", 12.9815, 80.2180, 4.7, "dr.nandini@demo.healthsense.local"),
    # Pune (4)
    ("demo-doc-25", "Dr. Amitabh Gokhale [DEMO]", "General Physician", ["English", "Hindi", "Marathi"], 450, "Shivajinagar Care Centre (Demo)", "Pune", "411005", "Shivajinagar, Pune", 18.5308, 73.8475, 4.8, "dr.amitabh@demo.healthsense.local"),
    ("demo-doc-26", "Dr. Swati Patwardhan [DEMO]", "Neurologist", ["English", "Hindi", "Marathi"], 1150, "Kothrud Brain & Nerve Clinic (Demo)", "Pune", "411038", "Kothrud, Pune", 18.5074, 73.8077, 4.8, "dr.swati@demo.healthsense.local"),
    ("demo-doc-27", "Dr. Nikhil Bhosale [DEMO]", "Orthopedist", ["English", "Marathi", "Hindi"], 900, "Baner Ortho & Rehab (Demo)", "Pune", "411045", "Baner, Pune", 18.5590, 73.7868, 4.7, "dr.nikhil@demo.healthsense.local"),
    ("demo-doc-28", "Dr. Anjali Sane [DEMO]", "Dermatologist", ["English", "Marathi", "Hindi"], 650, "Koregaon Skin Health (Demo)", "Pune", "411001", "Koregaon Park, Pune", 18.5362, 73.8940, 4.8, "dr.anjali@demo.healthsense.local"),
    # Kolkata (4)
    ("demo-doc-29", "Dr. Subhashis Banerjee [DEMO]", "General Physician", ["English", "Bengali", "Hindi"], 400, "Park Street Polyclinic (Demo)", "Kolkata", "700016", "Park Street, Kolkata", 22.5513, 88.3522, 4.8, "dr.subhashis@demo.healthsense.local"),
    ("demo-doc-30", "Dr. Rituparna Sen [DEMO]", "Gastroenterologist", ["English", "Bengali", "Hindi"], 850, "Salt Lake Gastro Care (Demo)", "Kolkata", "700091", "Salt Lake Sector I, Kolkata", 22.5867, 88.4171, 4.7, "dr.rituparna@demo.healthsense.local"),
    ("demo-doc-31", "Dr. Debashish Chatterjee [DEMO]", "Pulmonologist", ["English", "Bengali", "Hindi"], 900, "Ballygunge Respiratory Clinic (Demo)", "Kolkata", "700019", "Ballygunge, Kolkata", 22.5280, 88.3655, 4.8, "dr.debashish@demo.healthsense.local"),
    ("demo-doc-32", "Dr. Sohini Mukherjee [DEMO]", "Pediatrician", ["English", "Bengali", "Hindi"], 550, "New Alipore Children's Care (Demo)", "Kolkata", "700053", "New Alipore, Kolkata", 22.5094, 88.3324, 4.9, "dr.sohini@demo.healthsense.local"),
]


def ensure_demo_doctors_seeded(db: Session) -> int:
    """Seed 32 clearly-marked DEMO doctors, future slots, and demo doctor logins if empty."""
    existing_count = db.scalar(select(func.count()).select_from(Doctor)) or 0
    if existing_count >= len(_DEMO_DOCTORS):
        return existing_count

    now_utc = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    demo_hash = hash_password(DEMO_DOCTOR_DEFAULT_PASSWORD)

    for idx, (doc_id, name, spec, langs, fee, clinic, city, pincode, addr, lat, lng, rating, email) in enumerate(
        _DEMO_DOCTORS
    ):
        if db.get(Doctor, doc_id) is None:
            doctor = Doctor(
                id=doc_id,
                name=name,
                specialization=spec,
                languages=langs,
                fee_inr=fee,
                clinic_name=clinic,
                city=city,
                pincode=pincode,
                address=addr,
                lat=lat,
                lng=lng,
                rating=rating,
                is_demo=True,
                doctor_email=email,
            )
            db.add(doctor)
            db.flush()

            # 6 upcoming slots: 2 later today (relative to UTC clock) + 2 tomorrow + 2 in 2 days
            slot_offsets_hours = [
                2 + (idx % 3),
                5 + (idx % 3),
                24 + 9,
                24 + 14,
                48 + 10,
                48 + 16,
            ]
            for s_idx, offset_h in enumerate(slot_offsets_hours):
                start_dt = now_utc + timedelta(hours=offset_h)
                db.add(
                    DoctorSlot(
                        id=f"{doc_id}-slot-{s_idx + 1}",
                        doctor_id=doc_id,
                        slot_start=start_dt,
                        slot_end=start_dt + timedelta(minutes=30),
                        is_booked=False,
                        version=0,
                    )
                )

        # Ensure linked demo doctor login account exists for Doctor Dashboard
        existing_user = db.scalar(select(User).where(User.email == email))
        if existing_user is None:
            db.add(
                User(
                    id=f"user-{doc_id}",
                    email=email,
                    phone=None,
                    full_name=name,
                    password_hash=demo_hash,
                    role="doctor",
                    doctor_id=doc_id,
                    is_active=True,
                )
            )

    db.commit()
    return len(_DEMO_DOCTORS)
