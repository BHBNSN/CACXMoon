from pydantic import BaseModel, Field
from typing import List, Optional

class OreInfo(BaseModel):
    type_id: int
    level: int  # 矿石等级
    minerals: List[dict]  # Composition: [{"type_id": 16633, "quantity": 100}, {"type_id": 16634, "quantity": 50}]

class PriceItem(BaseModel):
    type_id: int
    jita_buy: float
    jita_sell: float

class Item(BaseModel):
    type_id: int
    name_zh: str
    name_en: str

class Systems(BaseModel):
    system_id: int
    system_zh: str
    system_en: str

class Constellations(BaseModel):
    constellation_id: int
    constellation_zh: str
    constellation_en: str

class Regions(BaseModel):
    region_id: int
    region_zh: str
    region_en: str

class AnalysisFilter(BaseModel):
    region_ids: Optional[List[int]] = []
    constellation_ids: Optional[List[int]] = []
    system_ids: Optional[List[int]] = []
    ore_ids: Optional[List[int]] = []
    min_level: Optional[int] = 0
    sort_by: Optional[str] = "name" # total_value_drill, total_value_manual, name
    sort_order: Optional[str] = "asc" # asc, desc
    limit: Optional[int] = 300

class MoonOreEntry(BaseModel):
    ore_id: int
    quantity: float
    solar_system_id: int
    planet_index: int
    moon_index: int
    moon_level: Optional[int] = 0
    
class AnalysisResult(BaseModel):
    moon_name: str
    moon_id: int
    moon_level: int
    total_value_manual: float
    total_value_drill: float
    ores: List[dict]

class StructRecord(BaseModel):
    system_id: Optional[int] = None
    system_name: Optional[str] = ""
    name: str
    corp: str
    moon: Optional[str] = ""
    reinforce_time_utc: Optional[str] = ""
    out_reinforce_utc: Optional[str] = ""
    new_reinforce_utc: Optional[str] = ""
    new_reinforce_effective_utc: Optional[str] = ""
    raw: Optional[str] = ""
    created_at: Optional[str] = ""
