import re
from typing import List, Dict, Optional
from .database import col_moon_data, col_ore_info, col_prices, col_id_mapping, col_systems, col_constellations, col_regions, col_map
from .models import MoonOreEntry, AnalysisFilter

# Regex for parsing
# Matches: <localized hint="Moon Name">...*</localized>
MOON_HEADER_REGEX = re.compile(r'<localized hint="([^"]+)">.*?</localized>')
# Matches: \t<localized hint="Ore Name">...*</localized>\tQuantity\tTypeID\tSystemID\tPlanetID\tMoonID
ORE_ROW_REGEX = re.compile(r'\s*<localized hint="([^"]+)">.*?</localized>\s+([\d.]+)\s+(\d+)\s+(\d+)\s+(\d+)\s+(\d+)')



def roman_to_int(s: str) -> int:
    """
    :type s: str
    :rtype: int
    """
    result = 0
    temp_dict = {"I":1,"V":5,"X":10,"L":50,"C":100,"D":500,"M":1000}
    for i in range(len(s)-1):
        if temp_dict[s[i]]<temp_dict[s[i+1]]:
            result -= temp_dict[s[i]]
        else:
            result += temp_dict[s[i]]
    result += temp_dict[s[-1]]
    return result

def int_to_roman(num: int) -> str:
    int_to_roman_dict = [(1000,"M"),(900,"CM"),(500,"D"),(400,"CD"),
                    (100,"C"),(90,"XC"),(50,"L"),(40,"XL"),
                    (10,"X"),(9,"IX"),(5,"V"),(4,"IV"),(1,"I")]
    #用来保存整数转罗马数字的信息
    roman_num = ""
    for number,roman in int_to_roman_dict:
        #用来保存整数和余数部分
        #整数表示重复的次数
        count,num = divmod(num,number)
        roman_num += roman * count
        #当余数为0时结束循环
        if num == 0:
            break
    return roman_num


def parse_struct_line(line: str) -> Optional[dict]:
    if not line:
        return None
    idx = line.find(" - ")
    if idx == -1:
        return None
    system = line[:idx].strip()
    rest = line[idx + 3:].strip()

    corp = ""
    last_open = rest.rfind("(")
    last_close = rest.rfind(")")
    if last_open != -1 and last_close != -1 and last_close > last_open:
        corp = rest[last_open + 1:last_close].strip()
        rest = rest[:last_open].strip()

    name = rest
    return {"system": system, "name": name, "corp": corp, "raw": line}


def parse_struct_lines(lines: List[str]) -> List[dict]:
    results = []
    for line in lines:
        parsed = parse_struct_line(line.strip())
        if parsed:
            results.append(parsed)
    return results



async def parse_and_save_scan(raw_text: str):
    lines = raw_text.strip().split('\n')
    current_planet_index = 0
    current_moon_index = 0
    entries = []
    
    for line in lines:
        line = line.strip()
        if not line:
            continue

        moon_match = MOON_HEADER_REGEX.match(line)
        if moon_match and len(moon_match.group(1).split(' - ')) == 2:
            current_moon_name = moon_match.group(1)
            current_planet_index = roman_to_int(current_moon_name.split(' - ')[-2].split(' ')[-1])
            current_moon_index = int(current_moon_name.split(' - ')[-1].split(' ')[-1])
            pass

        ore_match = ORE_ROW_REGEX.search(line)
        if ore_match:
            ore_name = ore_match.group(1)
            quantity = float(ore_match.group(2))
            type_id = int(ore_match.group(3))
            system_id = int(ore_match.group(4))
            planet_id = int(ore_match.group(5))
            moon_id = int(ore_match.group(6))
            
            # Mapping update removed as per requirement (static data)

            ore_info = await col_ore_info.find_one({"type_id": type_id})

            # if not ore_info:
            #    return f"Not found ore info for type_id: {type_id}"

            entry = MoonOreEntry(
                ore_id=type_id,
                quantity=quantity,
                solar_system_id=system_id,
                planet_index=current_planet_index,
                moon_index=current_moon_index,
                moon_level=ore_info['level'] if ore_info else 0,
            )
            entries.append(entry)
        else:
            # If not an ore row, maybe a moon header?
            header_match = MOON_HEADER_REGEX.search(line)
            if header_match:
                current_moon_name = header_match.group(1)

    # Save to DB
    if entries:
        # Remove existing entries for these moons to avoid duplicates
        # Use composite key: solar_system_id + planet_index + moon_index
        unique_keys = set((e.solar_system_id, e.planet_index, e.moon_index) for e in entries)
        
        if unique_keys:
            query = {"$or": [
                {"solar_system_id": s, "planet_index": p, "moon_index": m} 
                for s, p, m in unique_keys
            ]}
            await col_moon_data.delete_many(query)
        
        # Insert new
        await col_moon_data.insert_many([e.dict() for e in entries])
    
    return len(entries)

async def calculate_analysis(filter_params: Optional[AnalysisFilter] = None):
    # 1. Prepare Location Filter
    allowed_system_ids = None
    
    if filter_params:
        # Build query for map
        map_query = {}
        if filter_params.region_ids:
            map_query["region_id"] = {"$in": filter_params.region_ids}
        if filter_params.constellation_ids:
            map_query["constellation_id"] = {"$in": filter_params.constellation_ids}
        if filter_params.system_ids:
            map_query["system_id"] = {"$in": filter_params.system_ids}
            
        if map_query:
            valid_maps = await col_map.find(map_query, {"system_id": 1}).to_list(length=100000)
            allowed_system_ids = set(m["system_id"] for m in valid_maps)
            if not allowed_system_ids:
                return [] # No systems match filter

    # 2. Fetch Moon Data
    query = {}
    if allowed_system_ids is not None:
        query["solar_system_id"] = {"$in": list(allowed_system_ids)}
        
    # Optimization: If ore filter exists, we could filter here too, but ore_id is per entry.
    # A moon is composed of multiple entries. We need to group first.
    # So we fetch all entries for the allowed systems.
    
    cursor = col_moon_data.find(query)
    moon_entries = await cursor.to_list(length=1000000)
    
    # 3. Fetch Reference Data (Prices, Ores, Names, Map Info)
    # Prices
    prices_cursor = col_prices.find({})
    prices_list = await prices_cursor.to_list(length=10000)
    price_map = {p['type_id']: p['jita_buy'] for p in prices_list}
    
    # Ore Info
    ore_cursor = col_ore_info.find({})
    ore_list = await ore_cursor.to_list(length=1000)
    ore_info_map = {o['type_id']: o for o in ore_list}
    
    # ID Mapping (Names)
    mapping_cursor = col_id_mapping.find({})
    mapping_list = await mapping_cursor.to_list(length=10000)
    name_map = {}
    for m in mapping_list:
        name = m.get('name_zh') or m.get('name_en') or m.get('name') or str(m['type_id'])
        name_map[m['type_id']] = name
        
    # Systems, Constellations, Regions
    # We need to enrich the result with Region/Constellation names
    # Fetch Map for the systems we have
    # Get unique system IDs from moon_entries
    unique_sys_ids = set(e['solar_system_id'] for e in moon_entries)
    
    # Fetch Map info for these systems
    if unique_sys_ids:
        maps = await col_map.find({"system_id": {"$in": list(unique_sys_ids)}}).to_list(length=10000)
        sys_map_info = {m['system_id']: m for m in maps}
        
        # Fetch Region/Constellation names
        r_ids = set(m['region_id'] for m in maps)
        c_ids = set(m['constellation_id'] for m in maps)
        
        regions = await col_regions.find({"region_id": {"$in": list(r_ids)}}).to_list(length=1000)
        region_name_map = {r['region_id']: r.get('region_zh') or r.get('region_en') for r in regions}
        
        constellations = await col_constellations.find({"constellation_id": {"$in": list(c_ids)}}).to_list(length=1000)
        constellation_name_map = {c['constellation_id']: c.get('constellation_zh') or c.get('constellation_en') for c in constellations}
        
        systems = await col_systems.find({"system_id": {"$in": list(unique_sys_ids)}}).to_list(length=10000)
        system_name_map = {s['system_id']: s.get('system_zh') or s.get('system_en') for s in systems}
    else:
        sys_map_info = {}
        region_name_map = {}
        constellation_name_map = {}
        system_name_map = {}

    # Group by Moon
    moons = {}
    for entry in moon_entries:
        key = (entry['solar_system_id'], entry['planet_index'], entry['moon_index'])
        if key not in moons:
            moons[key] = []
        moons[key].append(entry)

    results = []

    # Fuel Costs
    nitrogen_price = price_map.get(4051, 0)
    magmatic_price = price_map.get(81143, 0)
    drill_fuel_cost = (120 * 56 * nitrogen_price) + (200 * 24 * 56 * magmatic_price)
    manual_fuel_cost = 120 * 56 * nitrogen_price

    # Calculate Ore Unit Prices
    for ore_id, ore in ore_info_map.items():
        minerals = ore.get('minerals', [])
        each_ore_unit_value_drill = 0
        each_ore_unit_value_manual = 0
        for mineral in minerals:
            min_type_id = mineral.get('type_id')
            min_qty = mineral.get('quantity', 0)
            p = price_map.get(min_type_id, 0)
            if int(min_type_id) not in [35, 36]:
                each_ore_unit_value_drill += min_qty * p * 0.906 / 100
            each_ore_unit_value_manual += min_qty * p * 0.906 / 100
        ore_drill_price = each_ore_unit_value_drill * 0.4 * 0.1
        ore_manual_price = each_ore_unit_value_manual * 0.1
        ore_info_map[ore_id]['drill_price'] = ore_drill_price
        ore_info_map[ore_id]['manual_price'] = ore_manual_price

    # Process Moons
    for key, entries in moons.items():
        system_id, planet_idx, moon_idx = key
        
        # Determine Moon Level
        max_ore_level = 0
        moon_ore_ids = set()
        for e in entries:
            moon_ore_ids.add(e['ore_id'])
            info = ore_info_map.get(e['ore_id'], {})
            lvl = info.get('level', 0)
            if lvl > max_ore_level:
                max_ore_level = lvl
        
        moon_level = max_ore_level
        
        # Apply Filters (Ore and Level)
        if filter_params:
            # Level Filter: Exact match (0 means ignore)
            if filter_params.min_level and filter_params.min_level > 0:
                if moon_level != filter_params.min_level:
                    continue

            # Ore Filter: Must contain ALL requested ores (AND logic)
            if filter_params.ore_ids:
                if not all(oid in moon_ore_ids for oid in filter_params.ore_ids):
                    continue

        # Location Info
        map_info = sys_map_info.get(system_id, {})
        r_name = region_name_map.get(map_info.get('region_id'), "")
        c_name = constellation_name_map.get(map_info.get('constellation_id'), "")
        s_name = system_name_map.get(system_id, f"System {system_id}")
        
        location_str = f"{r_name} / {c_name}"
        moon_name = f"{s_name} {int_to_roman(planet_idx)} - Moon {moon_idx}"
        
        total_val_manual = 0
        total_val_drill = 0
        processed_ores = []

        for e in entries:
            info = ore_info_map.get(e['ore_id'], {})
            base_vol = 32000000 if moon_level <= 4 else 40296528
            cycle_vol = base_vol * e['quantity']
            
            val_manual = cycle_vol * info.get('manual_price', 0)
            val_drill = cycle_vol * info.get('drill_price', 0)
            
            total_val_manual += val_manual
            total_val_drill += val_drill
            
            processed_ores.append({
                "name": name_map.get(e['ore_id'], f"Ore {e['ore_id']}"),
                "quantity": e['quantity'],
                "base_vol": base_vol,
                "cycle_volume": cycle_vol,
                "unit_price_drill": info.get('drill_price', 0),
                "unit_price_manual": info.get('manual_price', 0),
                "value_manual": val_manual,
                "value_drill": val_drill
            })

        results.append({
            "location": location_str,
            "moon_name": moon_name,
            "moon_level": moon_level,
            "total_value_manual": total_val_manual - manual_fuel_cost,
            "total_value_drill": total_val_drill - drill_fuel_cost,
            "ores": processed_ores,
            "region_id": map_info.get('region_id', 0),
            "constellation_id": map_info.get('constellation_id', 0),
            "system_id": system_id,
            "planet_index": planet_idx,
            "moon_index": moon_idx
        })
        
    # Sort and Limit
    if filter_params:
        sort_key = filter_params.sort_by or "name"
        reverse = (filter_params.sort_order == "desc")
        
        if sort_key == "name":
            results.sort(key=lambda x: (
                x.get('region_id', 0),
                x.get('constellation_id', 0),
                x.get('system_id', 0),
                x.get('planet_index', 0),
                x.get('moon_index', 0)
            ), reverse=reverse)
        else:
            results.sort(key=lambda x: x.get(sort_key, 0), reverse=reverse)
        
        if filter_params.limit:
            results = results[:filter_params.limit]
            
    return results
