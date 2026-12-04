import json
import time
import requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

# --- CONFIGURATION ---
BASE_API = "https://servercourses.ffslc.fr/fr/events/ws_public"
HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Authorization": "Token 50e0fe749399d976e884f21121fc711152cb8419",
    "Origin": "https://courses.ffslc.fr",
    "Referer": "https://courses.ffslc.fr/",
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
}

CLUB_KEYWORD = "frappa"  # Insensible à la casse
OUTPUT_FILE = "data.json"
PARIS_TZ = ZoneInfo("Europe/Paris")

# Utilisation d'une session HTTP persistante (plus rapide et mieux acceptée par le serveur)
session = requests.Session()
session.headers.update(HEADERS)

def fetch_json(url, retries=3):
    for attempt in range(retries):
        try:
            resp = session.get(url, timeout=25)
            if resp.status_code == 200:
                return resp.json()
            elif resp.status_code == 429:
                wait_time = int(resp.headers.get("Retry-After", 3)) + 1
                print(f"   [Pause API] Trop de requêtes, attente de {wait_time}s...")
                time.sleep(wait_time)
            else:
                print(f"   [HTTP {resp.status_code}] sur {url}")
                time.sleep(1)
        except Exception as e:
            print(f"   [Erreur réseau] Tentative {attempt+1}/{retries} sur {url} : {e}")
            time.sleep(2)
    return None

def main():
    print("1. Récupération de la liste des compétitions FFSLC...")
    events_payload = fetch_json(f"{BASE_API}/GetEventsList/")
    if not events_payload:
        print("Impossible de récupérer la liste des événements.")
        return

    all_events = [
        e for e in events_payload.get("events", [])
        if e.get("data_type") == "event" and e.get("isPublished", True)
    ]
    print(f"   -> {len(all_events)} compétitions publiées trouvées.")

    club_events = []
    now_paris = datetime.now(PARIS_TZ)
    cutoff_date = (now_paris - timedelta(days=15)).strftime("%Y-%m-%d")

    for ev in all_events:
        start_date = ev.get("date_time_start", "")
        if start_date < cutoff_date:
            continue

        event_id = ev.get("id")
        event_name = ev.get("name")
        
        fiche = fetch_json(f"{BASE_API}/{event_id}/GetEventFiche/")
        time.sleep(0.2)
        if not fiche:
            continue

        tests = fiche.get("tests", [])
        event_club_entries = []

        for test in tests:
            if test.get("type") != "test":
                continue

            test_id = test.get("testId")
            test_name = test.get("testName") or test.get("testTypeName", "Épreuve")
            
            dates_info = test.get("dates", [])
            distance_km = dates_info[0].get("length_km") if dates_info else None

            reg_data = fetch_json(f"{BASE_API}/{test_id}/GetEventRegistrationsForTest/")
            time.sleep(0.2)
            if not reg_data:
                continue

            for group in reg_data.get("registrations", []):
                is_paid = group.get("isPaid", False)
                for reg in group.get("registrations", []):
                    club_field = reg.get("club")
                    club_name = ""
                    if isinstance(club_field, dict):
                        club_name = club_field.get("name", "")
                    elif isinstance(club_field, str):
                        club_name = club_field

                    if CLUB_KEYWORD in club_name.lower():
                        dogs = [
                            {"nom": d.get("name", ""), "race": d.get("race", "")}
                            for d in reg.get("dogs", [])
                        ]
                        event_club_entries.append({
                            "epreuve": test_name,
                            "discipline": test.get("testTypeName", ""),
                            "distance_km": distance_km,
                            "prenom": reg.get("firstName", "").strip(),
                            "nom": reg.get("lastName", "").strip().upper(),
                            "categorie": reg.get("categoryAbreviation", ""),
                            "club": club_name,
                            "chiens": dogs,
                            "paiement_ok": is_paid,
                            "licence_ok": reg.get("licenseValidated", False),
                            "vaccins_ok": reg.get("vaccinesValidated", False)
                        })

        if event_club_entries:
            print(f"   [OK] {start_date} - {event_name} : {len(event_club_entries)} inscription(s) Frappa'Dogs !")
            club_events.append({
                "id": event_id,
                "nom": event_name,
                "date_debut": start_date,
                "date_fin": ev.get("date_time_end", start_date),
                "departement": ev.get("postal_code", ""),
                "organisateur": ev.get("club_name", ""),
                "chien_dor": ev.get("is_chien_dor", False),
                "url_ffslc": f"https://courses.ffslc.fr/event-fiche/{event_id}",
                "nb_inscrits": len(event_club_entries),
                "inscrits": event_club_entries
            })

    club_events.sort(key=lambda x: x["date_debut"])

    output = {
        "maj": datetime.now(PARIS_TZ).strftime("%d/%m/%Y à %H:%M"),
        "club": "Frappa'Dogs 276",
        "total_courses": len(club_events),
        "total_inscriptions": sum(c["nb_inscrits"] for c in club_events),
        "courses": club_events
    }

    with open(OUTPUT_FILE, "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\nTerminé ! {output['total_inscriptions']} inscriptions trouvées sur {output['total_courses']} courses.")

if __name__ == "__main__":
    main()