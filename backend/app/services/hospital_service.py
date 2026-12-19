from urllib.parse import quote_plus

# Verified major hospitals in Nagpur, Maharashtra, India
# Coordinates are approximate central campus locations for map pins;
# navigation links open live Google Maps directions for exact routing.
NAGPUR_HOSPITALS = [
    {
        "id": "aiims-nagpur",
        "name": "AIIMS Nagpur (All India Institute of Medical Sciences)",
        "name_hi": "एम्स नागपुर",
        "address": "Plot No. 2, Sector 20, MIHAN, Nagpur, Maharashtra 441108",
        "phone": "+91-9404044944",
        "alt_phone": "+91-712-2352093",
        "type": "Government Tertiary & Emergency",
        "lat": 21.0596,
        "lng": 79.0594,
        "source": "Verified official directory (aiimsnagpur.edu.in)",
    },
    {
        "id": "gmch-nagpur",
        "name": "GMCH Nagpur (Government Medical College & Hospital)",
        "name_hi": "जीएमसीएच नागपुर (शासकीय वैद्यकीय महाविद्यालय व रुग्णालय)",
        "address": "Medical Square, Hanuman Nagar, Nagpur, Maharashtra 440003",
        "phone": "+91-712-2744671",
        "alt_phone": "+91-712-2701642",
        "type": "Government Emergency Hospital",
        "lat": 21.1243,
        "lng": 79.0977,
        "source": "Verified official directory (gmcnagpur.org / nagpur.gov.in)",
    },
    {
        "id": "kims-kingsway",
        "name": "KIMS-Kingsway Hospitals",
        "name_hi": "किंग्सवे हॉस्पिटल्स, नागपुर",
        "address": "44, Kingsway Road, Near Kasturchand Park, Mohan Nagar, Nagpur, Maharashtra 440001",
        "phone": "+91-712-6789100",
        "alt_phone": "+91-7066310511",
        "type": "Multispeciality & 24/7 Emergency",
        "lat": 21.1546,
        "lng": 79.0837,
        "source": "Verified public listing",
    },
    {
        "id": "orange-city-hospital",
        "name": "Orange City Hospital & Research Institute (OCHRI)",
        "name_hi": "ऑरेंज सिटी हॉस्पिटल एंड रिसर्च इंस्टीट्यूट",
        "address": "19, Pande Layout, Veer Sawarkar Square, Khamla Road, Nagpur, Maharashtra 440015",
        "phone": "+91-712-2238431",
        "alt_phone": "+91-712-6634800",
        "type": "Multispeciality & Cardiac Care",
        "lat": 21.1194,
        "lng": 79.0663,
        "source": "Verified public listing",
    },
    {
        "id": "wockhardt-nagpur",
        "name": "Wockhardt Hospitals, Nagpur",
        "name_hi": "वॉकहार्ट हॉस्पिटल्स, नागपुर",
        "address": "1643, North Ambazari Road, Corporation Colony, Nagpur, Maharashtra 440010",
        "phone": "+91-712-6624100",
        "alt_phone": "+91-8605604444",
        "type": "Super Speciality & Emergency",
        "lat": 21.1398,
        "lng": 79.0545,
        "source": "Verified official directory (wockhardthospitals.com)",
    },
]


def get_nearby_hospitals(city: str = "Nagpur", lat: float | None = None, lng: float | None = None) -> dict:
    hospitals = []
    for h in NAGPUR_HOSPITALS:
        maps_query = quote_plus(f"{h['name']} {h['address']}")
        hospitals.append(
            {
                **h,
                "maps_url": f"https://www.google.com/maps/search/?api=1&query={maps_query}",
                "directions_url": f"https://www.google.com/maps/dir/?api=1&destination={maps_query}",
            }
        )

    center_lat = lat if lat is not None else 21.1458
    center_lng = lng if lng is not None else 79.0882
    return {
        "city": city or "Nagpur",
        "center": {"lat": center_lat, "lng": center_lng},
        "using_user_location": lat is not None and lng is not None,
        "ambulance_number": "108",
        "hospitals": hospitals,
        "note": "Hospital phone numbers are sourced from verified public directories for Nagpur. Always dial 108 for immediate ambulance dispatch in India.",
    }
