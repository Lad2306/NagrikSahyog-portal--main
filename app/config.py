import os
from dotenv import load_dotenv

load_dotenv()

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_DATA = os.path.join(_ROOT, "data")
_DB = os.path.join(_DATA, "nagriksahyog.db").replace("\\", "/")


_env_db = os.getenv("DATABASE_URL") or f"sqlite+aiosqlite:///{_DB}"
if _env_db.startswith("sqlite+aiosqlite:///"):
    rest = _env_db.split("///", 1)[-1]
    if rest and not os.path.isabs(rest):
        _env_db = f"sqlite+aiosqlite:///{_DB}"


class Config:
    SECRET_KEY = os.getenv("SECRET_KEY", "nagriksahyog-dev-secret")
    JWT_SECRET = os.getenv("JWT_SECRET", "nagriksahyog-jwt-secret-key-32bytes")
    JWT_HOURS = 72
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    GOOGLE_MAPS_API_KEY = os.getenv("GOOGLE_MAPS_API_KEY", "")
    DATABASE_URL = _env_db
    MONGO_URI = os.getenv("MONGO_URI", "")
    UPLOAD_DIR = os.path.join(_ROOT, "uploads")
    NOSQL_DIR = os.path.join(_DATA, "nosql")
    DATA_DIR = _DATA
    MAX_CONTENT_LENGTH = 40 * 1024 * 1024
    GOV_SEAT_LIMIT = 5

    DISTRICTS = [
        ("Ahmedabad", "Gujarat"),
        ("Amreli", "Gujarat"),
        ("Anand", "Gujarat"),
        ("Aravalli", "Gujarat"),
        ("Banaskantha", "Gujarat"),
        ("Bharuch", "Gujarat"),
        ("Bhavnagar", "Gujarat"),
        ("Botad", "Gujarat"),
        ("Chhota Udaipur", "Gujarat"),
        ("Dahod", "Gujarat"),
        ("Dang", "Gujarat"),
        ("Devbhumi Dwarka", "Gujarat"),
        ("Gandhinagar", "Gujarat"),
        ("Gir Somnath", "Gujarat"),
        ("Jamnagar", "Gujarat"),
        ("Junagadh", "Gujarat"),
        ("Kachchh", "Gujarat"),
        ("Kheda", "Gujarat"),
        ("Mahisagar", "Gujarat"),
        ("Mehsana", "Gujarat"),
        ("Morbi", "Gujarat"),
        ("Narmada", "Gujarat"),
        ("Navsari", "Gujarat"),
        ("Panchmahal", "Gujarat"),
        ("Patan", "Gujarat"),
        ("Porbandar", "Gujarat"),
        ("Rajkot", "Gujarat"),
        ("Sabarkantha", "Gujarat"),
        ("Surat", "Gujarat"),
        ("Surendranagar", "Gujarat"),
        ("Tapi", "Gujarat"),
        ("Vadodara", "Gujarat"),
        ("Valsad", "Gujarat"),
        ("Vav-Tharad", "Gujarat"),
        ("Delhi", "Delhi"),
        ("New Delhi", "Delhi"),
        ("Mumbai", "Maharashtra"),
        ("Pune", "Maharashtra"),
        ("Nagpur", "Maharashtra"),
        ("Bengaluru", "Karnataka"),
        ("Mysuru", "Karnataka"),
        ("Hyderabad", "Telangana"),
        ("Chennai", "Tamil Nadu"),
        ("Coimbatore", "Tamil Nadu"),
        ("Kolkata", "West Bengal"),
        ("Jaipur", "Rajasthan"),
        ("Lucknow", "Uttar Pradesh"),
        ("Kanpur", "Uttar Pradesh"),
        ("Varanasi", "Uttar Pradesh"),
        ("Patna", "Bihar"),
        ("Bhopal", "Madhya Pradesh"),
        ("Indore", "Madhya Pradesh"),
        ("Chandigarh", "Chandigarh"),
        ("Thiruvananthapuram", "Kerala"),
        ("Kochi", "Kerala"),
        ("Bhubaneswar", "Odisha"),
        ("Guwahati", "Assam"),
        ("Ranchi", "Jharkhand"),
        ("Raipur", "Chhattisgarh"),
        ("Dehradun", "Uttarakhand"),
        ("Shimla", "Himachal Pradesh"),
        ("Srinagar", "Jammu and Kashmir"),
        ("Visakhapatnam", "Andhra Pradesh"),
        ("Vijayawada", "Andhra Pradesh"),
        ("Goa", "Goa"),
    ]

    DISTRICT_ALIASES = {
        "baroda": "Vadodara",
        "vadodara district": "Vadodara",
        "vaghodia": "Vadodara",
        "waghodia": "Vadodara",
        "savli": "Vadodara",
        "padra": "Vadodara",
        "dabhoi": "Vadodara",
        "karjan": "Vadodara",
        "kutch": "Kachchh",
        "kutchh": "Kachchh",
        "kutch district": "Kachchh",
        "the dangs": "Dang",
        "dangs": "Dang",
        "chhota udepur": "Chhota Udaipur",
        "chhotaudepur": "Chhota Udaipur",
        "panch mahals": "Panchmahal",
        "panch mahal": "Panchmahal",
        "banas kantha": "Banaskantha",
        "devbhoomi dwarka": "Devbhumi Dwarka",
        "gir-somnath": "Gir Somnath",
    }

    ROLES = ("citizen", "university", "funder", "government")
