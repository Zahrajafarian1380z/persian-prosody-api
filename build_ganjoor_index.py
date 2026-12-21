import json
import time
import requests

BASE = "https://api.ganjoor.net/api/ganjoor"


def main():
    poets = requests.get(f"{BASE}/poets", timeout=30).json()
    meter_poets: dict[str, dict[str, int]] = {}

    for poet in poets:
        poet_id = poet.get("id")
        poet_name = poet.get("name", "")
        if not poet_id or not poet_name:
            continue
        try:
            detail = requests.get(f"{BASE}/poet/{poet_id}", timeout=30).json()
            cats = detail.get("cat", [])
            for cat in cats:
                cat_id = cat.get("id")
                if not cat_id:
                    continue
                page = 1
                while True:
                    r = requests.get(
                        f"{BASE}/poem/search",
                        params={"catId": cat_id, "pageNumber": page, "pageSize": 50},
                        timeout=30,
                    )
                    if r.status_code != 200:
                        break
                    data = r.json()
                    items = data.get("catPoems") or data.get("poems") or []
                    if not items:
                        break
                    for p in items:
                        rhythm = (p.get("rhythm") or "").strip()
                        if rhythm:
                            meter_poets.setdefault(rhythm, {})
                            meter_poets[rhythm][poet_name] = meter_poets[rhythm].get(poet_name, 0) + 1
                    page += 1
                    time.sleep(0.2)
        except Exception:
            continue

    output = {
        meter: [
            {"poet": name, "count": cnt}
            for name, cnt in sorted(counts.items(), key=lambda x: x[1], reverse=True)
        ]
        for meter, counts in meter_poets.items()
    }

    with open("ganjoor_meters_index.json", "w", encoding="utf-8") as f:
        json.dump(output, f, ensure_ascii=False, indent=2)
    print(f"Done. Meters saved: {len(output)}")


if __name__ == "__main__":
    main()
