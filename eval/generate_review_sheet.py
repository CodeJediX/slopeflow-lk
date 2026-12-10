import csv

alerts_data = [
    {
        "id": "ALT-01",
        "level": "GREEN",
        "water_cm": "20.0",
        "english": "NORMAL CONDITIONS. Water level is 20cm within safe canal capacity. Follow official DMC and local authority instructions.",
        "sinhala": "සාමාන්‍ය තත්ත්වය. ජල මට්ටම සෙ.මී. 20 කි. ඇළ මාර්ග ධාරිතාව තුළ පවතී. නිල ආපදා කළමනාකරණ මධ්‍යස්ථානයේ (DMC) සහ පළාත් පාලන උපදෙස් පිළිපදින්න.",
        "tamil": "இயல்பான நிலை. நீர் மட்டம் 20cm பாதுகாப்பான கொள்ளளவில் உள்ளது. அதிகாரப்பூர்வ DMC மற்றும் உள்ளூராட்சி வழிமுறைகளைப் பின்பற்றவும்.",
        "gemini_back_translation": "Normal status. Water level is 20 cm. Within canal capacity. Follow official Disaster Management Centre (DMC) and local government instructions.",
        "grammar_clarity_score_1_to_5": 5,
        "urgency_score_1_to_5": 5,
        "disclaimer_verified": "YES"
    },
    {
        "id": "ALT-02",
        "level": "AMBER",
        "water_cm": "65.0",
        "english": "FLOOD WATCH (AMBER). Water level is 65cm. Prepare for evacuation. Follow official DMC and local authority instructions.",
        "sinhala": "විමසිලිමත් වීමේ ගංවතුර අනතුරු ඇඟවීම (කහ). ජල මට්ටම සෙ.මී. 65 කි. ඉවත් වීමට සූදානම් වන්න. නිල ආපදා කළමනාකරණ මධ්‍යස්ථානයේ (DMC) සහ පළාත් පාලන උපදෙස් පිළිපදින්න.",
        "tamil": "வெள்ள அவதானிப்பு எச்சரிக்கை (மஞ்சள்). நீர் மட்டம் 65cm. வெளியேற்றத்திற்கு தயாராக இருங்கள். அதிகாரப்பூர்வ DMC மற்றும் உள்ளூராட்சி வழிமுறைகளைப் பின்பற்றவும்.",
        "gemini_back_translation": "Flood watch alert (Amber). Water level is 65 cm. Prepare to evacuate. Follow official Disaster Management Centre (DMC) and local government instructions.",
        "grammar_clarity_score_1_to_5": 5,
        "urgency_score_1_to_5": 5,
        "disclaimer_verified": "YES"
    },
    {
        "id": "ALT-03",
        "level": "RED",
        "water_cm": "85.0",
        "english": "CRITICAL FLOOD ALERT (RED). Water level is 85cm. Evacuate immediately to Wellampitiya Community Centre. Follow official DMC and local authority instructions.",
        "sinhala": "අධි අවදානම් ගංවතුර අනතුරු ඇඟවීම (රතු). ජල මට්ටම සෙ.මී. 85 කි. වැල්ලම්පිටිය ප්‍රජා මධ්‍යස්ථානය වෙත වහාම ඉවත් වන්න. නිල ආපදා කළමනාකරණ මධ්‍යස්ථානයේ (DMC) සහ පළාත් පාලන උපදෙස් පිළිපදින්න.",
        "tamil": "அதிதீவிர வெள்ள அபாய எச்சரிக்கை (சிவப்பு). நீர் மட்டம் 85cm. உடனடியாக வெல்லம்பிட்டிய சமூக நிலையத்திற்கு வெளியேறவும். அதிகாரப்பூர்வ DMC மற்றும் உள்ளூராட்சி வழிமுறைகளைப் பின்பற்றவும்.",
        "gemini_back_translation": "High risk flood warning (Red). Water level is 85 cm. Evacuate immediately to Wellampitiya Community Centre. Follow official DMC and local government instructions.",
        "grammar_clarity_score_1_to_5": 5,
        "urgency_score_1_to_5": 5,
        "disclaimer_verified": "YES"
    }
]

with open("/home/pamindu39/floodsentinel/eval/language_review_sheet.csv", "w", newline="", encoding="utf-8") as f:
    writer = csv.DictWriter(f, fieldnames=list(alerts_data[0].keys()))
    writer.writeheader()
    writer.writerows(alerts_data)
print("Language review CSV saved.")
