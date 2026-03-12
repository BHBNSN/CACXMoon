import traceback
from datetime import datetime

from fastapi import FastAPI, Request, Form, Depends
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
import httpx
import json
import os
from .database import col_moon_data, col_ore_info, col_prices, col_id_mapping, settings, col_systems, col_constellations, col_regions, col_map, col_structs
from .services import parse_and_save_scan, calculate_analysis, parse_struct_lines
from .models import AnalysisFilter
from .data import ItemIdNameList, DefaultOresInfoDict
from bson import ObjectId

app = FastAPI()

templates = Jinja2Templates(directory="templates")

@app.get("/", response_class=HTMLResponse)
async def read_root(request: Request):
    # Prepare Ore List for Frontend
    ores = []
    name_map = {item['type_id']: item.get('name_zh') or item.get('name_en') for item in ItemIdNameList}
    
    for type_id, info in DefaultOresInfoDict.items():
        ores.append({
            "id": type_id,
            "name": name_map.get(type_id, f"Ore {type_id}"),
            "level": info.get('level', 0)
        })
    
    # Sort by level then name
    ores.sort(key=lambda x: (x['level'], x['name']))
    
    return templates.TemplateResponse("index.html", {"request": request, "ores": ores})

@app.post("/upload")
async def upload_scan(raw_text: str = Form(...)):
    count = await parse_and_save_scan(raw_text)
    if count is None or count == 0:
        return JSONResponse({"status": "error", "message": "Failed to parse scan data"}, status_code=400)
    return JSONResponse({"status": "success", "entries_processed": count})

@app.post("/analysis")
async def get_analysis(filter_params: AnalysisFilter = AnalysisFilter()):
    results = await calculate_analysis(filter_params)
    return results

@app.post("/parse_struct")
async def parse_struct(payload: dict):
    lines = payload.get("lines", [])
    if not isinstance(lines, list):
        return JSONResponse({"status": "error", "message": "lines must be a list"}, status_code=400)
    items = parse_struct_lines([str(l) for l in lines])
    return {"status": "success", "items": items}

@app.post("/structs")
async def save_structs(payload: dict):
    items = payload.get("items", [])
    if not isinstance(items, list) or not items:
        return JSONResponse({"status": "error", "message": "items must be a non-empty list"}, status_code=400)

    now = datetime.utcnow().isoformat()
    docs = []
    for item in items:
        system_name = item.get("system", "")
        system_id = None
        if system_name:
            system_doc = await col_systems.find_one({
                "$or": [
                    {"system_zh": system_name},
                    {"system_en": system_name}
                ]
            })
            if system_doc:
                system_id = system_doc.get("system_id")

        docs.append({
            "system_id": system_id,
            "system_name": system_name,
            "name": item.get("name", ""),
            "corp": item.get("corp", ""),
            "moon": item.get("moon", ""),
            "reinforce_time_utc": item.get("reinforce_time_utc", ""),
            "out_reinforce_utc": item.get("out_reinforce_utc", ""),
            "new_reinforce_utc": item.get("new_reinforce_utc", ""),
            "new_reinforce_effective_utc": item.get("new_reinforce_effective_utc", ""),
            "raw": item.get("raw", ""),
            "created_at": now,
        })

    result = await col_structs.insert_many(docs)
    ids = [str(i) for i in result.inserted_ids]
    return {"status": "success", "ids": ids, "inserted": len(ids)}

@app.get("/structs")
async def list_structs(limit: int = 1000):
    cursor = col_structs.find({}).sort("_id", -1).limit(limit)
    items = []
    system_ids = set()
    async for doc in cursor:
        doc["_id"] = str(doc["_id"])
        if doc.get("system_id") is not None:
            system_ids.add(doc["system_id"])
        items.append(doc)

    system_map = {}
    if system_ids:
        systems = await col_systems.find({"system_id": {"$in": list(system_ids)}}).to_list(length=10000)
        system_map = {s["system_id"]: (s.get("system_zh") or s.get("system_en") or "") for s in systems}

    for item in items:
        sid = item.get("system_id")
        if sid is not None:
            item["system_display"] = system_map.get(sid, item.get("system_name", ""))
        else:
            item["system_display"] = item.get("system_name", "")

    return {"status": "success", "items": items}

@app.delete("/structs/{struct_id}")
async def delete_struct(struct_id: str):
    try:
        oid = ObjectId(struct_id)
    except Exception:
        return JSONResponse({"status": "error", "message": "invalid id"}, status_code=400)
    result = await col_structs.delete_one({"_id": oid})
    if result.deleted_count == 0:
        return JSONResponse({"status": "error", "message": "not found"}, status_code=404)
    return {"status": "success"}

@app.get("/locations")
async def get_locations():
    # Build hierarchy: Region -> Constellation -> System
    # Only include systems that are in the map (which should be all)
    
    # Fetch all regions
    regions = await col_regions.find({}).to_list(length=10000)
    region_map = {r['region_id']: r for r in regions}
    
    # Fetch all constellations
    constellations = await col_constellations.find({}).to_list(length=10000)
    constellation_map = {c['constellation_id']: c for c in constellations}
    
    # Fetch all systems
    systems = await col_systems.find({}).to_list(length=10000)
    system_map = {s['system_id']: s for s in systems}
    
    # Fetch map
    maps = await col_map.find({}).to_list(length=10000)
    
    hierarchy = {}
    
    for m in maps:
        rid = m['region_id']
        cid = m['constellation_id']
        sid = m['system_id']
        
        if rid not in hierarchy:
            r_info = region_map.get(rid, {})
            hierarchy[rid] = {
                "id": rid,
                "name": r_info.get('region_zh') or r_info.get('region_en') or str(rid),
                "constellations": {}
            }
            
        if cid not in hierarchy[rid]["constellations"]:
            c_info = constellation_map.get(cid, {})
            hierarchy[rid]["constellations"][cid] = {
                "id": cid,
                "name": c_info.get('constellation_zh') or c_info.get('constellation_en') or str(cid),
                "systems": []
            }
            
        s_info = system_map.get(sid, {})
        hierarchy[rid]["constellations"][cid]["systems"].append({
            "id": sid,
            "name": s_info.get('system_zh') or s_info.get('system_en') or str(sid)
        })
        
    # Convert dicts to lists for JSON response
    result = []
    for r in hierarchy.values():
        r["constellations"] = list(r["constellations"].values())
        result.append(r)
        
    return result

@app.post("/update_prices")
async def update_prices():
    # 1. Get all type_ids from prices collection
    cursor = col_prices.find({}, {"type_id": 1})
    items = await cursor.to_list(length=10000)
    type_ids = [str(item['type_id']) for item in items if 'type_id' in item]
    
    if not type_ids:
        return JSONResponse({"status": "error", "message": "No items to update"}, status_code=400)

    # 2. Prepare request to Janice API
    url = 'https://janice.e-351.com/api/rest/v2/pricer?market=2'
    headers = {
        'accept': 'application/json',
        'X-ApiKey': settings.JANICE_API_KEY,
        'Content-Type': 'text/plain'
    }
    body = "\n".join(type_ids)

    async with httpx.AsyncClient() as client:
        try:
            response = await client.post(url, headers=headers, content=body)
            response.raise_for_status()
            price_data = response.json()
        except httpx.HTTPError as e:
            return JSONResponse({"status": "error", "message": f"Failed to fetch prices: {str(e)}"}, status_code=500)

    # 3. Update DB
    updated_count = 0
    for item in price_data:
        type_id = item.get('itemType', {}).get('eid')
        if not type_id:
            continue
            
        immediate_prices = item.get('immediatePrices', {})
        jita_buy = immediate_prices.get('buyPrice', 0)
        jita_sell = immediate_prices.get('sellPrice', 0)
        
        await col_prices.update_one(
            {"type_id": type_id},
            {"$set": {"jita_buy": jita_buy, "jita_sell": jita_sell}},
            upsert=True
        )
        updated_count += 1

    return {"status": "success", "message": f"Updated prices for {updated_count} items"}

@app.post("/seed")
async def seed_db():
    # Seed Ores
    for tid, info in DefaultOresInfoDict.items():
        await col_ore_info.update_one(
            {"type_id": tid}, 
            {"$set": {"type_id": tid, **info}}, 
            upsert=True
        )
    
    for item in ItemIdNameList:
        await col_id_mapping.update_one(
            {"type_id": item["type_id"]},
            {"$set": item},
            upsert=True
        )

        await col_prices.update_one(
            {"type_id": item["type_id"]},
            {"$set": {"type_id": item["type_id"], "jita_buy": 0.0, "jita_sell": 0.0}},
            upsert=True
        )

    # Seed Systems
    # Fetch data from remote URLs
    async with httpx.AsyncClient() as client:
        try:
            # Systems
            resp_zh = await client.get("https://eve.c3q.cc/market/data/systems/zh/")
            resp_zh.raise_for_status()
            text_zh = resp_zh.text
            if "eve_systems=" in text_zh:
                json_str_zh = text_zh.split("eve_systems=", 1)[1]
                eve_systems_zh = json.loads(json_str_zh)
            else:
                eve_systems_zh = resp_zh.json()

            resp_en = await client.get("https://eve.c3q.cc/market/data/systems/")
            resp_en.raise_for_status()
            text_en = resp_en.text
            if "eve_systems=" in text_en:
                json_str_en = text_en.split("eve_systems=", 1)[1]
                eve_systems_en = json.loads(json_str_en)
            else:
                eve_systems_en = resp_en.json()
            
            # Constellations
            resp_c_zh = await client.get("https://eve.c3q.cc/market/data/constellations/zh/")
            resp_c_zh.raise_for_status()
            text_c_zh = resp_c_zh.text
            if "eve_constellations=" in text_c_zh:
                json_str_c_zh = text_c_zh.split("eve_constellations=", 1)[1]
                eve_constellations_zh = json.loads(json_str_c_zh)
            else:
                eve_constellations_zh = resp_c_zh.json()

            resp_c_en = await client.get("https://eve.c3q.cc/market/data/constellations/")
            resp_c_en.raise_for_status()
            text_c_en = resp_c_en.text
            if "eve_constellations=" in text_c_en:
                json_str_c_en = text_c_en.split("eve_constellations=", 1)[1]
                eve_constellations_en = json.loads(json_str_c_en)
            else:
                eve_constellations_en = resp_c_en.json()

            # Regions
            resp_r_zh = await client.get("https://eve.c3q.cc/market/data/regions/zh/")
            resp_r_zh.raise_for_status()
            text_r_zh = resp_r_zh.text
            if "eve_regions=" in text_r_zh:
                json_str_r_zh = text_r_zh.split("eve_regions=", 1)[1]
                eve_regions_zh = json.loads(json_str_r_zh)
            else:
                eve_regions_zh = resp_r_zh.json()

            resp_r_en = await client.get("https://eve.c3q.cc/market/data/regions/")
            resp_r_en.raise_for_status()
            text_r_en = resp_r_en.text
            if "eve_regions=" in text_r_en:
                json_str_r_en = text_r_en.split("eve_regions=", 1)[1]
                eve_regions_en = json.loads(json_str_r_en)
            else:
                eve_regions_en = resp_r_en.json()
                
        except Exception as e:
            return JSONResponse({"status": "error", "message": f"Failed to fetch system data: {str(e)}"}, status_code=500)

    # Save Systems
    for sys_id_str, data in eve_systems_zh.items():
        sys_id = int(sys_id_str)
        name_zh = data[1]
        name_en = eve_systems_en.get(sys_id_str, ["", ""])[1]
        await col_systems.update_one(
            {"system_id": sys_id},
            {"$set": {"system_id": sys_id, "system_zh": name_zh, "system_en": name_en}},
            upsert=True
        )
        
    # Save Constellations
    for c_id_str, data in eve_constellations_zh.items():
        c_id = int(c_id_str)
        name_zh = data
        name_en = eve_constellations_en.get(c_id_str, ["", ""])
        await col_constellations.update_one(
            {"constellation_id": c_id},
            {"$set": {"constellation_id": c_id, "constellation_zh": name_zh, "constellation_en": name_en}},
            upsert=True
        )

    # Save Regions
    for r_id_str, data in eve_regions_zh.items():
        r_id = int(r_id_str)
        name_zh = data
        name_en = eve_regions_en.get(r_id_str, ["", ""])
        await col_regions.update_one(
            {"region_id": r_id},
            {"$set": {"region_id": r_id, "region_zh": name_zh, "region_en": name_en}},
            upsert=True
        )

    # Seed Map from JSON file
    try:
        map_file_path = os.path.join(os.path.dirname(__file__), "SystemConstellationRegionMap.json")
        with open(map_file_path, "r", encoding="utf-8") as f:
            map_data = json.load(f)
            
        # Batch insert/update is better, but for simplicity loop
        # Or delete all and insert
        await col_map.delete_many({})
        if map_data:
            await col_map.insert_many(map_data)
            
    except Exception as e:
        tb = traceback.format_exc()
        print(tb)
        return JSONResponse({"status": "error", "message": f"Failed to seed map: {str(e)}"}, status_code=500)

    return {"status": "seeded"}




